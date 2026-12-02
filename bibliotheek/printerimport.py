import json
from decimal import Decimal
from math import isfinite, pi
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import NAMESPACE_URL, uuid4, uuid5

from django import forms
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import IntegrityError, OperationalError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .models import Opdracht, Printer, Rol, Verbruik
from .opslag import RolKeuze
from .verbruiksboeking import boek_verbruik
from .voorraadplanning import geraakte_opdrachten

SALT = "spoelboek.printerimport"


class GeenDoorverwijzing(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def configuratie(printer_pk):
    gegevens = settings.PRINTERIMPORT.get(str(printer_pk), {})
    return gegevens if isinstance(gegevens, dict) and gegevens.get("type") in {"moonraker", "octoprint"} else None


def _brondata(config):
    adres = config["url"].rstrip("/")
    url = urlsplit(adres)
    if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError("Ongeldig printeradres.")
    pad = "/server/history/list?limit=20&order=desc" if config["type"] == "moonraker" else "/api/job"
    headers = {"X-Api-Key": config["api_key"]} if config.get("api_key") else {}
    with build_opener(GeenDoorverwijzing).open(Request(adres + pad, headers=headers), timeout=5) as antwoord:
        return json.loads(antwoord.read(1024 * 1024))


def _millimeters(waarde):
    if type(waarde) in (int, float) and 0 < waarde <= 10**9 and isfinite(waarde):
        return waarde
    return None


def _voorstellen(config, data):
    if config["type"] == "moonraker":
        return [
            {"naam": str(job.get("filename") or "Print")[:150], "mm": job["filament_used"],
             "mislukt": job["status"] != "completed", "id": str(job["job_id"])}
            for job in data["result"]["jobs"]
            if job.get("status") in {"completed", "cancelled", "error"} and job.get("job_id") is not None
            and _millimeters(job.get("filament_used")) is not None
        ]
    job = data.get("job") or {}
    bestand = (job.get("file") or {}).get("name")
    lengtes = [
        item["length"] for item in (job.get("filament") or {}).values()
        if isinstance(item, dict) and _millimeters(item.get("length")) is not None
    ]
    if bestand and lengtes:
        return [{"naam": bestand[:150], "mm": sum(lengtes), "mislukt": False, "id": ""}]
    return []


class PrinterverbruikForm(forms.Form):
    voorstel = forms.CharField(widget=forms.HiddenInput, max_length=2048)
    rol = RolKeuze(queryset=Rol.objects.none())
    opdracht = forms.ModelChoiceField(queryset=Opdracht.objects.none(), required=False)
    dichtheid = forms.DecimalField(
        label="Dichtheid (g/cm³)", min_value=Decimal("0.01"), max_value=25, max_digits=5, decimal_places=2,
        required=False, help_text="Vul de dichtheid in om de lengte om te rekenen, of geef het gewicht zelf op.",
    )
    gram = forms.IntegerField(label="Werkelijk verbruik (g)", min_value=1, max_value=2147483647, required=False)
    mislukt = forms.BooleanField(required=False, label="Mislukte print")
    tekort_akkoord = forms.CharField(required=False, widget=forms.HiddenInput, max_length=8192)

    def __init__(self, *args, printer, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rol"].queryset = Rol.objects.op_voorraad().select_related(
            "filament", "opslagplek__locatie", "printerpositie__printer",
        )
        self.fields["opdracht"].queryset = Opdracht.objects.filter(printer=printer)


def _token(request, printer, config, voorstel):
    return signing.dumps([request.user.pk, printer.pk, config["type"], voorstel], salt=SALT)


def _boekingscode(printer, voorstel):
    return uuid5(NAMESPACE_URL, f"spoelboek:moonraker:{printer.pk}:{voorstel['id']}") if voorstel["id"] else None


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def overzicht(request, pk):
    printer = get_object_or_404(Printer, pk=pk)
    config = configuratie(pk)
    if config is None:
        raise Http404
    bron = "Moonraker" if config["type"] == "moonraker" else "OctoPrint"
    voorstellen = []
    bronfout = False
    form = None
    voorstel = None
    geraakt = []
    bevestiging = ""
    if request.method == "GET":
        try:
            voorstellen = _voorstellen(config, _brondata(config))
        except (URLError, OSError, ValueError, KeyError, TypeError, AttributeError):
            bronfout = True
        codes = [_boekingscode(printer, item) for item in voorstellen]
        geboekt = set(Verbruik.objects.filter(boekingscode__in=[code for code in codes if code]).values_list("boekingscode", flat=True))
        for item, code in zip(voorstellen, codes):
            if code is None:
                item["nonce"] = str(uuid4())
            item["geboekt"] = code in geboekt
            item["token"] = _token(request, printer, config, item)
    else:
        selectie = request.POST.get("voorstel", "")
        try:
            gebruiker, printer_pk, soort, voorstel = signing.loads(selectie, salt=SALT, max_age=3600)
            if (gebruiker, printer_pk, soort) != (request.user.pk, pk, config["type"]):
                raise signing.BadSignature
        except (signing.BadSignature, ValueError, TypeError):
            return render(request, "printerimport.html", {"printer": printer, "bron": bron, "verlopen": True})
        if "boeken" not in request.POST:
            geladen = printer.posities.filter(rol__isnull=False).values_list("rol_id", flat=True)[:2]
            geladen = list(geladen)
            form = PrinterverbruikForm(printer=printer, initial={
                "voorstel": selectie, "mislukt": voorstel["mislukt"], "rol": geladen[0] if len(geladen) == 1 else None,
            })
        else:
            form = PrinterverbruikForm(request.POST, printer=printer)
            if form.is_valid():
                data = form.cleaned_data
                code = _boekingscode(printer, voorstel) or uuid5(NAMESPACE_URL, voorstel["nonce"])
                try:
                    with transaction.atomic():
                        rol = Rol.objects.op_voorraad().select_related("filament", "aankoopregel__aankoop").select_for_update(
                            of=("self",),
                        ).filter(pk=data["rol"].pk).first()
                        if Verbruik.objects.filter(boekingscode=code).exists():
                            raise forms.ValidationError("Deze meting is al geboekt.")
                        if rol is None:
                            raise forms.ValidationError("Deze rol is niet meer beschikbaar.")
                        gram = data["gram"]
                        if gram is None and data["dichtheid"]:
                            diameter = float(rol.filament.diameter)
                            gram = max(1, round(voorstel["mm"] * pi * (diameter / 2) ** 2 * float(data["dichtheid"]) / 1000))
                        if gram is None:
                            raise forms.ValidationError("Vul het werkelijke gewicht of de dichtheid in.")
                        if rol.restgewicht_gram is not None and gram > rol.restgewicht_gram:
                            raise forms.ValidationError("Het verbruik is hoger dan het geregistreerde restgewicht.")
                        geraakt = geraakte_opdrachten(rol, {**data, "gram": gram, "mislukte_print": data["mislukt"]})
                        controle = [selectie, rol.pk, gram, data["mislukt"],
                                    data["opdracht"].pk if data["opdracht"] else None,
                                    [[order.pk, tekort] for order, tekort in geraakt]]
                        try:
                            akkoord = signing.loads(data["tekort_akkoord"], salt=SALT + ".tekort", max_age=900)
                        except signing.BadSignature:
                            akkoord = None
                        if geraakt and akkoord != controle:
                            bevestiging = signing.dumps(controle, salt=SALT + ".tekort", compress=True)
                        else:
                            boek_verbruik(request, rol, gram=gram, opdracht=data["opdracht"], mislukte_print=data["mislukt"],
                                          projectnaam=f"{bron} · {voorstel['naam']}"[:160], boekingscode=code)
                            return redirect("verbruik_boeken", pk=rol.pk)
                except forms.ValidationError as fout:
                    form.add_error(None, fout)
                except (IntegrityError, OperationalError):
                    form.add_error(None, "De boeking kon niet worden opgeslagen. Controleer het verbruikslog voor je opnieuw probeert.")
    return render(request, "printerimport.html", {
        "printer": printer, "bron": bron, "voorstellen": voorstellen, "voorstel": voorstel,
        "bronfout": bronfout, "form": form, "geraakt": geraakt, "bevestiging": bevestiging,
    })
