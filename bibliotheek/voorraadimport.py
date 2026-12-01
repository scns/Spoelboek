import csv
from hashlib import sha256
import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from io import StringIO

from django import forms
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import IntegrityError, OperationalError, transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .logboek import momentopname, registreer
from .models import Filament, GeimporteerdeRol, Rol
from .opslagzoeken import zoek_vakken


class ImportForm(forms.Form):
    bron = forms.CharField(max_length=60, help_text="Gebruik bij een herimport dezelfde bronnaam.")
    bestand = forms.FileField(help_text="CSV met kolomkoppen of een JSON-lijst van Spoolman /api/v1/spool.")

    def clean_bestand(self):
        bestand = self.cleaned_data["bestand"]
        if bestand.size > 2_000_000:
            raise forms.ValidationError("Het bestand mag maximaal 2 MB zijn.")
        return bestand


def _spoolman_rij(rol):
    variant = rol["filament"]
    return {
        "id": rol["id"], "merk": (variant.get("vendor") or {}).get("name"), "kleur": variant.get("name"),
        "materiaal": variant.get("material"), "diameter": variant.get("diameter"),
        "restgewicht": rol.get("remaining_weight"), "batch": rol.get("lot_nr"), "locatie": rol.get("location"),
    }


def _tekst(rij, veld, limiet, verplicht=False):
    waarde = rij.get(veld)
    if waarde is None:
        waarde = ""
    if not isinstance(waarde, (str, int)) or isinstance(waarde, bool):
        raise ValueError(f"Ongeldige waarde voor {veld}.")
    waarde = str(waarde).strip()
    if (verplicht and not waarde) or len(waarde) > limiet:
        raise ValueError(f"Vul een geldige waarde voor {veld} in.")
    return waarde


def _normaliseer(rij):
    rest = rij.get("restgewicht")
    rest = Decimal(str(rest).strip().replace(",", ".")) if rest is not None and str(rest).strip() else None
    if rest is not None and (not rest.is_finite() or not 0 <= rest <= 2147483647):
        raise ValueError("Ongeldig restgewicht.")
    diameter = Decimal(str(rij.get("diameter") or "1.75").strip().replace(",", "."))
    if not diameter.is_finite() or not Decimal("0.01") <= diameter <= Decimal("99.99"):
        raise ValueError("Ongeldige diameter.")
    return {
        "id": _tekst(rij, "id", 80, True), "merk": _tekst(rij, "merk", 100, True),
        "kleur": _tekst(rij, "kleur", 100, True), "materiaal": _tekst(rij, "materiaal", 40, True),
        "diameter": str(diameter.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "restgewicht": None if rest is None else int(rest.to_integral_value(rounding=ROUND_HALF_UP)),
        "batch": _tekst(rij, "batch", 80), "locatie": _tekst(rij, "locatie", 120),
    }


def lezen(bestand):
    inhoud = bestand.read().decode("utf-8-sig")
    if bestand.name.lower().endswith(".json"):
        bron = json.loads(inhoud)
        if not isinstance(bron, list):
            raise ValueError("Verwacht een JSON-lijst met Spoolman-rollen.")
        spoolman = True
    else:
        dialect = csv.Sniffer().sniff(inhoud.splitlines()[0], delimiters=",;")
        bron = csv.DictReader(StringIO(inhoud), dialect=dialect, strict=True)
        if not {"id", "merk", "kleur", "materiaal"}.issubset(bron.fieldnames or ()):
            raise ValueError("CSV mist een verplichte kolom: id, merk, kleur of materiaal.")
        spoolman = False

    rijen, fouten, nummers = [], [], set()
    for i, rij in enumerate(bron, start=1):
        if i > 500:
            raise ValueError("Importeer maximaal 500 rollen per bestand.")
        try:
            rij = _normaliseer(_spoolman_rij(rij) if spoolman else rij)
            if rij["id"] in nummers:
                raise ValueError("Dit rolnummer komt dubbel voor in het bestand.")
            nummers.add(rij["id"])
            rijen.append(rij)
        except (ValueError, KeyError, TypeError, AttributeError, InvalidOperation) as fout:
            melding = str(fout) if isinstance(fout, ValueError) else "Onvolledige of ongeldige rolgegevens."
            fouten.append(f"Rij {i} · {melding}")
    if not rijen and not fouten:
        fouten.append("Het bestand bevat geen rollen.")
    return rijen, fouten


def _filament(rij):
    return Filament.objects.filter(
        merk__iexact=rij["merk"], kleur__iexact=rij["kleur"], materiaal__iexact=rij["materiaal"],
        diameter=Decimal(rij["diameter"]),
    )


def beoordelen(bron, rijen):
    bekend = {record.extern_nummer: record for record in GeimporteerdeRol.objects.filter(bron=bron).select_related("rol__filament")}
    voorstellen = []
    gereserveerde_vakken = set()
    vakken = {}
    for rij in rijen:
        record = bekend.get(rij["id"])
        rol = record.rol if record else None
        varianten = list(_filament(rij)[:2])
        actie = "Bijwerken" if rol else "Toevoegen"
        if len(varianten) > 1 or (rol and (not varianten or varianten[0].pk != rol.filament_id)):
            actie = "Overslaan · afwijkende of dubbele filamentvariant"
        if rol and rol.besteld:
            actie = "Overslaan · deze rol is nog niet binnen"
        plek = None
        locatie = rij["locatie"].casefold()
        if locatie and actie in {"Bijwerken", "Toevoegen"}:
            if locatie not in vakken:
                vakken[locatie] = next((vak for vak in zoek_vakken(locatie).select_related("locatie")
                                        if vak.vaknummer.casefold() == locatie), None)
            doel = vakken[locatie]
            if doel and doel.pk not in gereserveerde_vakken and doel.rol_id in (None, rol.pk if rol else None):
                if not rol or not (hasattr(rol, "printerpositie") or hasattr(rol, "opslagplek")) or doel.rol_id == rol.pk:
                    plek = doel
                    gereserveerde_vakken.add(doel.pk)
        voorstellen.append((rij, record, varianten[0] if len(varianten) == 1 else None, actie, plek))
    return voorstellen


def _controle(bron, voorstellen):
    gegevens = [
        [rij, record.pk if record else None, variant.pk if variant else None, actie, plek.pk if plek else None,
         [record.rol.restgewicht_gram, record.rol.batch, record.rol.op] if record else None]
        for rij, record, variant, actie, plek in voorstellen
    ]
    tekst = json.dumps([bron, gegevens], sort_keys=True, ensure_ascii=False)
    return sha256(tekst.encode()).hexdigest()


@login_required
@require_http_methods(["GET", "POST"])
def importeren(request):
    form = ImportForm(request.POST if request.method == "POST" and request.FILES else None, request.FILES or None)
    sessie = request.session.get("voorraadimport", {})
    if form.is_valid():
        try:
            rijen, fouten = lezen(form.cleaned_data["bestand"])
            bron = form.cleaned_data["bron"].casefold()
            if len(bron) > 60:
                raise ValueError("De bronnaam is te lang.")
        except (IndexError, ValueError, UnicodeError, csv.Error) as fout:
            form.add_error("bestand", str(fout) or "Het bestand is leeg of ongeldig.")
            sessie = {}
        else:
            sessie = {"bron": bron, "rijen": rijen, "fouten": fouten, "gebruiker": request.user.pk}
        request.session["voorraadimport"] = sessie
    if sessie.get("gebruiker") != request.user.pk:
        sessie = {}
    voorstellen = beoordelen(sessie["bron"], sessie["rijen"]) if sessie else []
    bevestiging = ""
    melding = ""
    if voorstellen and not sessie["fouten"]:
        controle = _controle(sessie["bron"], voorstellen)
        bevestiging = signing.dumps(controle, salt="voorraadimport")
        if request.method == "POST" and "bevestig" in request.POST:
            try:
                akkoord = signing.loads(request.POST["bevestig"], salt="voorraadimport", max_age=900)
                if akkoord != controle:
                    raise signing.BadSignature
                bron = sessie["bron"]
                with transaction.atomic():
                    if _controle(bron, beoordelen(bron, sessie["rijen"])) != controle:
                        raise signing.BadSignature
                    for rij, record, variant, actie, plek in voorstellen:
                        if actie not in {"Bijwerken", "Toevoegen"}:
                            continue
                        if variant is None:
                            gegevens = {veld: rij[veld] for veld in ("merk", "kleur", "materiaal", "diameter")}
                            variant = _filament(rij).first() or Filament.objects.create(**gegevens)
                        rol = record.rol if record else Rol(filament=variant)
                        voor = momentopname(rol) if record else None
                        rol.batch = rij["batch"]
                        rol.restgewicht_gram = rij["restgewicht"]
                        rol.op = rij["restgewicht"] == 0
                        rol.save(update_fields=["batch", "restgewicht_gram", "op"] if record else None)
                        GeimporteerdeRol.objects.update_or_create(
                            bron=bron, extern_nummer=rij["id"], defaults={"rol": rol, "bronlocatie": rij["locatie"]},
                        )
                        if plek:
                            plek.rol = rol
                            plek.save(update_fields=["rol"])
                        registreer(request, rol, "Bewerkt" if record else "Toegevoegd", voor)
                request.session.pop("voorraadimport", None)
                return redirect("rollen")
            except (signing.BadSignature, IntegrityError, OperationalError):
                melding = "De import is niet opgeslagen. Bekijk het bijgewerkte voorbeeld en bevestig opnieuw."
    return render(request, "voorraadimport.html", {
        "form": form, "voorstellen": voorstellen, "melding": melding, "fouten": sessie.get("fouten", []), "bevestiging": bevestiging,
    })
