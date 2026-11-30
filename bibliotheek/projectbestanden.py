from decimal import Decimal, ROUND_CEILING
from io import BytesIO
from urllib.parse import urlencode

from django import forms
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.paginator import Paginator
from django.http import FileResponse, Http404
from django.db import transaction
from django.db.models import Case, Value, When
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .drie_mf import analyseer
from .kleurplanning import voorraadplan
from .logboek import momentopname, registreer
from .models import Berekening3MF, Filament
from .opdrachten import PLAN_SALT, STLForm
from .stl import materiaalraming


class ProjectUploadForm(forms.Form):
    naam = forms.CharField(max_length=160, required=False, label="Naam in het overzicht")
    bestand = forms.FileField(label="Origineel 3MF-project", widget=forms.ClearableFileInput(attrs={"accept": ".3mf"}))

    def clean_bestand(self):
        bestand = self.cleaned_data["bestand"]
        if not bestand.name.lower().endswith(".3mf") or bestand.size > 25_000_000:
            raise forms.ValidationError("Kies een 3MF-bestand van maximaal 25 MB.")
        return bestand


class Berekeningsform(forms.Form):
    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        varianten = list(Filament.objects.all())
        opgeslagen = {rij["nummer"]: rij for rij in project.berekening.get("invoer", [])}
        for sleuf in project.sleuven:
            nummer = sleuf["nummer"]
            rij = opgeslagen.get(nummer)
            matches = [
                variant.pk for variant in varianten
                if sleuf["kleur"] and sleuf["kleur"] in (hex.upper() for hex in variant.hexkleuren)
                and (not sleuf["materiaal"] or variant.materiaal.casefold() == sleuf["materiaal"].casefold())
            ]
            self.fields[f"filament_{nummer}"] = forms.ModelChoiceField(
                queryset=Filament.objects.all(), label="Filament uit je collectie",
                initial=rij["filament"] if rij else matches[0] if len(matches) == 1 else None,
            )
            self.fields[f"gram_{nummer}"] = forms.DecimalField(
                label="Verbruik (g)", min_value=0, max_digits=9, decimal_places=2,
                localize=True, widget=forms.TextInput(attrs={"inputmode": "decimal"}),
                initial=rij["gram"] if rij else sleuf["gram"],
            )

    def sleufvelden(self, sleuven):
        return [
            (sleuf, self[f"filament_{sleuf['nummer']}"], self[f"gram_{sleuf['nummer']}"])
            for sleuf in sleuven
        ]


def _berekening(form, sleuven):
    invoer = []
    totaal_per_variant = {}
    for sleuf in sleuven:
        nummer = sleuf["nummer"]
        variant = form.cleaned_data[f"filament_{nummer}"]
        gram = form.cleaned_data[f"gram_{nummer}"]
        invoer.append({"nummer": nummer, "filament": variant.pk, "gram": str(gram)})
        rij = totaal_per_variant.setdefault(variant.pk, {"filament": variant.pk, "naam": str(variant), "gram": Decimal(0)})
        rij["gram"] += gram
    kleurplan = [
        dict(rij, gram=int(rij["gram"].to_integral_value(rounding=ROUND_CEILING)))
        for rij in totaal_per_variant.values()
    ]
    planning = [
        {
            **{veld: rij[veld] for veld in ("filament", "naam", "gram", "bekend", "onbekend", "tekort")},
            "rollen": [
                {"nummer": voorstel["rol"].pk, "gram": voorstel["gram"],
                 "kosten": str(voorstel["kosten"]) if voorstel["kosten"] is not None else None,
                 "valuta": voorstel["valuta"]}
                for voorstel in rij["rollen"]
            ],
        }
        for rij in voorraadplan(kleurplan)
    ]
    return {
        "invoer": invoer, "planning": planning, "kleurplan": kleurplan,
        "gram": str(sum(Decimal(rij["gram"]) for rij in invoer)),
    }


def _projecten():
    return Berekening3MF.objects.defer("origineel", "stl_origineel", "preview").annotate(
        heeft_preview=Case(When(preview=b"", then=Value(False)), default=Value(True)),
    )


@login_required
@require_http_methods(["GET", "POST"])
def projecten(request):
    data = request.POST if request.method == "POST" else None
    form = ProjectUploadForm(data, request.FILES if data is not None else None)
    if form.is_valid():
        bestand = form.cleaned_data["bestand"]
        inhoud = bestand.read()
        try:
            sleuven, preview = analyseer(inhoud)
        except ValueError as fout:
            form.add_error("bestand", str(fout))
        else:
            with transaction.atomic():
                project = Berekening3MF.objects.create(
                    naam=form.cleaned_data["naam"] or bestand.name[:-4][:160], bestandsnaam=bestand.name,
                    origineel=inhoud, preview=preview, sleuven=sleuven,
                )
                registreer(request, project, "Toegevoegd")
            return redirect("project3mf", pk=project.pk)
    lijst = _projecten().defer("sleuven")
    pagina = Paginator(lijst, 20).get_page(request.GET.get("pagina"))
    return render(request, "projecten3mf.html", {"form": form, "pagina": pagina})


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def project_detail(request, pk):
    project = get_object_or_404(_projecten().select_for_update(), pk=pk)
    data = request.POST if request.method == "POST" else None
    form = Berekeningsform(data, project=project)
    if form.is_valid():
        voor = momentopname(project)
        project.berekening = _berekening(form, project.sleuven)
        project.save(update_fields=["berekening", "bijgewerkt"])
        registreer(request, project, "Bewerkt", voor)
        return redirect("project3mf", pk=project.pk)

    opdracht_url, stl_opdracht_url = None, None
    url = reverse("opdracht_nieuw")
    if project.berekening:
        plan = project.berekening["kleurplan"]
        gegevens = {
            "gebruiker": request.user.pk, "opdracht": None,
            "kleurplan": [{"filament": rij["filament"], "gram": rij["gram"]} for rij in plan],
        }
        token = signing.dumps(gegevens, salt=PLAN_SALT, compress=True)
        opdracht_url = f"{url}?{urlencode({'plan': token})}"
        if project.stl_raming:
            token = signing.dumps(dict(gegevens, materiaal_gram=project.stl_raming["gram"]), salt=PLAN_SALT, compress=True)
            stl_opdracht_url = f"{url}?{urlencode({'plan': token})}"
    elif project.stl_raming:
        stl_opdracht_url = f"{url}?{urlencode({'gram': project.stl_raming['gram']})}"
    return render(request, "project3mf.html", {
        "project": project, "form": form, "sleufvelden": form.sleufvelden(project.sleuven),
        "opdracht_url": opdracht_url, "stl_opdracht_url": stl_opdracht_url,
    })


@login_required
@require_http_methods(["GET", "POST"])
def project_stl(request, pk):
    project = get_object_or_404(_projecten(), pk=pk)
    data = request.POST if request.method == "POST" else None
    form = STLForm(data, request.FILES if data is not None else None, initial=project.stl_raming)
    form.fields.pop("filament")
    form.fields["aantal"].help_text = "Hoe vaak moet het hele STL-model worden geprint?"
    if form.is_valid():
        invoer = form.cleaned_data
        bestand = invoer["stl"]
        try:
            volume, gram = materiaalraming(bestand, invoer["dichtheid"], invoer["vulling"], invoer["aantal"])
        except ValueError as fout:
            form.add_error("stl", str(fout))
        else:
            bestand.seek(0)
            with transaction.atomic():
                project = get_object_or_404(_projecten().select_for_update(), pk=pk)
                voor = momentopname(project)
                project.stl_bestandsnaam = bestand.name
                project.stl_origineel = bestand.read()
                project.stl_raming = {
                    "volume": str(volume), "gram": gram, "aantal": invoer["aantal"],
                    "dichtheid": str(invoer["dichtheid"]), "vulling": str(invoer["vulling"]),
                }
                project.save(update_fields=["stl_bestandsnaam", "stl_origineel", "stl_raming", "bijgewerkt"])
                registreer(request, project, "Bewerkt", voor)
            return redirect("project3mf", pk=project.pk)
    return render(request, "project_stl.html", {"project": project, "form": form})


@login_required
def project_bestand(request, pk, preview=False, stl=False):
    veld = "preview" if preview else "stl_origineel" if stl else "origineel"
    naamveld = "stl_bestandsnaam" if stl else "bestandsnaam"
    project = get_object_or_404(Berekening3MF.objects.only(veld, naamveld), pk=pk)
    inhoud = getattr(project, veld)
    if not inhoud:
        raise Http404
    reactie = FileResponse(
        BytesIO(inhoud), as_attachment=not preview, filename="voorbeeld.png" if preview else getattr(project, naamveld),
        content_type="image/png" if preview else "application/octet-stream",
    )
    reactie["Cache-Control"] = "private, no-store"
    return reactie
