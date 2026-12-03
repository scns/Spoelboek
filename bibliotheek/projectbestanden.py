from decimal import Decimal, ROUND_CEILING
from io import BytesIO
from urllib.parse import urlencode

from django import forms
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.paginator import Paginator
from django.http import FileResponse, Http404
from django.db import IntegrityError, transaction
from django.db.models import Case, Q, Value, When
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from .drie_mf import analyseer
from .kleurplanning import voorraadplan
from .logboek import momentopname, registreer
from .models import Berekening3MF, Filament, Opdracht, ProjectCategorie
from .opdrachten import PLAN_SALT, STLForm
from .stl import materiaalraming


class CategorieForm(forms.Form):
    categorieen = forms.ModelMultipleChoiceField(
        queryset=ProjectCategorie.objects.all(), required=False, widget=forms.CheckboxSelectMultiple,
        label="Bestaande categorieën",
    )
    categorie = forms.CharField(
        max_length=1000, required=False, label="Nieuwe categorieën",
        help_text="Scheid nieuwe categorienamen met komma’s.",
    )

    def clean_categorie(self):
        namen = [naam.strip() for naam in self.cleaned_data["categorie"].split(",") if naam.strip()]
        if any(len(naam) > 100 for naam in namen):
            raise forms.ValidationError("Een categorienaam mag maximaal 100 tekens bevatten.")
        return namen

    def bewaar_categorieen(self, project):
        gekozen = {categorie.pk for categorie in self.cleaned_data["categorieen"]}
        for naam in self.cleaned_data["categorie"]:
            categorie, _ = ProjectCategorie.objects.get_or_create(sleutel=naam.casefold(), defaults={"naam": naam})
            gekozen.add(categorie.pk)
        project.categorieen.set(gekozen)


class ProjectnaamForm(forms.Form):
    naam = forms.CharField(max_length=160, label="Naam in het overzicht")


class ProjectUploadForm(CategorieForm):
    field_order = ["naam", "bestand", "categorieen", "categorie"]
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
    return Berekening3MF.objects.defer("origineel", "stl_origineel", "preview").prefetch_related("categorieen").annotate(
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
                form.bewaar_categorieen(project)
                registreer(request, project, "Toegevoegd")
            return redirect("project3mf", pk=project.pk)
    zoekterm = request.GET.get("q", "").strip()[:255]
    archief = request.GET.get("archief") == "1"
    lijst = _projecten().defer("sleuven").filter(gearchiveerd=archief)
    if zoekterm:
        lijst = lijst.filter(Q(naam__icontains=zoekterm) | Q(bestandsnaam__icontains=zoekterm) |
                            Q(stl_bestandsnaam__icontains=zoekterm))
    categorieen = list(ProjectCategorie.objects.all())
    categorie = request.GET.get("categorie", "")
    filter_keuze = request.GET.get("filter", "")
    if filter_keuze == "zonder":
        lijst = lijst.filter(categorieen__isnull=True)
        categorie = ""
    elif categorie:
        gekozen = next((optie for optie in categorieen if optie.sleutel == categorie.casefold()), None)
        if gekozen:
            lijst = lijst.filter(categorieen=gekozen)
            categorie = gekozen.naam
        else:
            categorie = ""
    pagina = Paginator(lijst, 20).get_page(request.GET.get("pagina"))
    return render(request, "projecten3mf.html", {
        "form": form, "pagina": pagina, "categorieen": categorieen,
        "categorie": categorie, "zonder_categorie": filter_keuze == "zonder",
        "zoekterm": zoekterm, "archief": archief,
        "filters": urlencode({"categorie": categorie, "filter": filter_keuze, "q": zoekterm, "archief": int(archief)}),
        "zonder_filters": urlencode({"filter": "zonder", "q": zoekterm, "archief": int(archief)}),
    })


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
        opdracht_url = f"{url}?{urlencode({'plan': token, 'project': project.pk})}"
        if project.stl_raming:
            token = signing.dumps(dict(gegevens, materiaal_gram=project.stl_raming["gram"]), salt=PLAN_SALT, compress=True)
            stl_opdracht_url = f"{url}?{urlencode({'plan': token, 'project': project.pk})}"
    elif project.stl_raming:
        stl_opdracht_url = f"{url}?{urlencode({'gram': project.stl_raming['gram'], 'project': project.pk})}"
    return render(request, "project3mf.html", {
        "project": project, "gekoppelde_orders": _gekoppelde_orders(project.pk), "form": form, "sleufvelden": form.sleufvelden(project.sleuven),
        "opdracht_url": opdracht_url, "stl_opdracht_url": stl_opdracht_url,
    })


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def project_gegeven_wijzigen(request, pk, veld):
    project = get_object_or_404(_projecten().select_for_update(), pk=pk)
    data = request.POST if request.method == "POST" else None
    is_categorie = veld == "categorie"
    formulier = CategorieForm if is_categorie else ProjectnaamForm
    initial = {"categorieen": [categorie.pk for categorie in project.categorieen.all()]} if is_categorie else {"naam": project.naam}
    form = formulier(data, initial=initial)
    if form.is_valid():
        voor = momentopname(project)
        if is_categorie:
            form.bewaar_categorieen(project)
            project.save(update_fields=["bijgewerkt"])
        else:
            project.naam = form.cleaned_data["naam"]
            project.save(update_fields=["naam", "bijgewerkt"])
        registreer(request, project, "Bewerkt", voor)
        return redirect("project3mf", pk=pk)
    return render(request, "project_gegeven.html", {
        "project": project, "form": form,
        "titel": "Categorieën wijzigen" if is_categorie else "Projectnaam wijzigen",
    })


WISBARE_BEREKENINGEN = {
    "stl": ("stl_raming", "STL-totaalraming"),
    "kleur": ("berekening", "Berekening per kleur"),
}


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def project_berekening_wissen(request, pk, soort):
    if soort not in WISBARE_BEREKENINGEN:
        raise Http404
    veld, titel = WISBARE_BEREKENINGEN[soort]
    project = get_object_or_404(_projecten().select_for_update(), pk=pk)
    if request.method == "POST":
        if getattr(project, veld):
            voor = momentopname(project)
            setattr(project, veld, {})
            project.save(update_fields=[veld, "bijgewerkt"])
            registreer(request, project, "Bewerkt", voor)
        return redirect("project3mf", pk=pk)
    if not getattr(project, veld):
        return redirect("project3mf", pk=pk)
    return render(request, "verwijderen.html", {
        "soort": titel, "naam": project.naam,
        "uitleg": "Alleen deze opgeslagen berekening wordt gewist. De bestanden en preview blijven beschikbaar.",
        "annuleren": reverse("project3mf", args=[pk]),
    })


def _gekoppelde_orders(pk):
    return Opdracht.objects.filter(project_3mf_id=pk).only("ordernummer", "naam", "status")


@login_required
@require_POST
@transaction.atomic
def project_archiveren(request, pk):
    project = get_object_or_404(Berekening3MF.objects.defer("origineel", "stl_origineel", "preview").select_for_update(), pk=pk)
    waarde = request.POST.get("archief")
    if waarde not in {"0", "1"}:
        return redirect("project3mf", pk=pk)
    gearchiveerd = waarde == "1"
    if project.gearchiveerd != gearchiveerd:
        voor = momentopname(project)
        project.gearchiveerd = gearchiveerd
        project.save(update_fields=["gearchiveerd", "bijgewerkt"])
        registreer(request, project, "Bewerkt", voor)
    return redirect("project3mf", pk=pk)


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def project_stl_verwijderen(request, pk):
    project = get_object_or_404(Berekening3MF.objects.defer("origineel", "stl_origineel", "preview").select_for_update(), pk=pk)
    if not project.stl_bestandsnaam:
        return redirect("project3mf", pk=pk)
    if request.method == "POST":
        voor = momentopname(project)
        project.stl_bestandsnaam = ""
        project.stl_origineel = b""
        project.stl_raming = {}
        project.save(update_fields=["stl_bestandsnaam", "stl_origineel", "stl_raming", "bijgewerkt"])
        registreer(request, project, "Bewerkt", voor)
        return redirect("project3mf", pk=pk)
    return render(request, "verwijderen.html", {
        "soort": "STL-bestand", "naam": project.stl_bestandsnaam,
        "uitleg": "Het STL-bestand en de STL-totaalraming worden gewist. Het 3MF-bestand en de kleurberekening blijven beschikbaar.",
        "annuleren": reverse("project3mf", args=[pk]),
    })


class ProjectCategorieBeheerForm(forms.Form):
    naam = forms.CharField(max_length=100, required=False, label="Nieuwe naam")
    doel = forms.ModelChoiceField(queryset=ProjectCategorie.objects.none(), required=False, label="Samenvoegen met")

    def __init__(self, *args, categorie=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["naam"].initial = categorie.naam
        self.fields["doel"].queryset = ProjectCategorie.objects.exclude(pk=categorie.pk)


@login_required
@require_http_methods(["GET", "POST"])
def categoriebeheer(request, pk=None):
    categorie = get_object_or_404(ProjectCategorie, pk=pk) if pk else None
    form = ProjectCategorieBeheerForm(request.POST if request.method == "POST" else None, categorie=categorie) if categorie else None
    if form is not None and form.is_valid():
        actie = request.POST.get("actie")
        naam = form.cleaned_data["naam"]
        doel = form.cleaned_data["doel"]
        try:
            with transaction.atomic():
                bron = get_object_or_404(ProjectCategorie.objects.select_for_update(), pk=pk)
                voor = momentopname(bron)
                if actie == "hernoemen" and naam:
                    bron.naam, bron.sleutel = naam, naam.casefold()
                    bron.save(update_fields=["naam", "sleutel"])
                    registreer(request, bron, "Bewerkt", voor)
                elif actie == "samenvoegen" and doel:
                    doel = get_object_or_404(ProjectCategorie.objects.select_for_update(), pk=doel.pk)
                    for project in bron.projecten.defer("origineel", "stl_origineel", "preview").iterator():
                        project_voor = momentopname(project)
                        project.categorieen.add(doel)
                        project.categorieen.remove(bron)
                        registreer(request, project, "Bewerkt", project_voor)
                    registreer(request, bron, "Verwijderd", voor)
                    bron.delete()
                elif actie == "verwijderen" and not bron.projecten.exists():
                    registreer(request, bron, "Verwijderd", voor)
                    bron.delete()
                else:
                    raise forms.ValidationError("Vul een naam in of kies een doelcategorie. Alleen lege categorieën kunnen worden verwijderd.")
        except IntegrityError:
            form.add_error("naam", "Deze categorienaam bestaat al. Gebruik Samenvoegen.")
        except forms.ValidationError as fout:
            form.add_error(None, fout)
        else:
            return redirect("projectcategorieen")
    return render(request, "projectcategoriebeheer.html", {
        "categorieen": ProjectCategorie.objects.all(), "categorie": categorie, "form": form,
    })


@login_required
@require_http_methods(["GET", "POST"])
def project_verwijderen(request, pk):
    projecten = Berekening3MF.objects.defer("origineel", "stl_origineel", "preview")
    if request.method == "POST":
        with transaction.atomic():
            project = get_object_or_404(projecten.select_for_update(), pk=pk)
            registreer(request, project, "Verwijderd", momentopname(project))
            project.delete()
        return redirect("projecten3mf")

    project = get_object_or_404(projecten, pk=pk)
    return render(request, "verwijderen.html", {
        "soort": "3MF-project",
        "naam": project.naam,
        "gekoppelde_orders": _gekoppelde_orders(pk),
        "uitleg": (
            "Het originele 3MF-bestand, de voorbeeldafbeelding, de berekeningen en een eventueel "
            "gekoppeld STL-bestand worden verwijderd. Gekoppelde opdrachten blijven bestaan "
            "en worden losgekoppeld van dit project."
        ),
        "annuleren": reverse("project3mf", args=[pk]),
    })


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def project_stl(request, pk):
    project = get_object_or_404(_projecten().select_for_update(), pk=pk)
    data = request.POST if request.method == "POST" else None
    form = STLForm(data, request.FILES if data is not None else None, initial=project.stl_raming)
    form.fields.pop("filament")
    form.fields["stl"].required = not bool(project.stl_bestandsnaam)
    form.fields["aantal"].help_text = "Hoe vaak moet het hele STL-model worden geprint?"
    if form.is_valid():
        invoer = form.cleaned_data
        upload = invoer["stl"]
        bestand = upload if upload else BytesIO(project.stl_origineel)
        try:
            volume, gram = materiaalraming(bestand, invoer["dichtheid"], invoer["vulling"], invoer["aantal"])
        except ValueError as fout:
            form.add_error("stl", str(fout))
        else:
            voor = momentopname(project)
            velden = ["stl_raming", "bijgewerkt"]
            if upload:
                upload.seek(0)
                project.stl_bestandsnaam = upload.name
                project.stl_origineel = upload.read()
                velden.extend(["stl_bestandsnaam", "stl_origineel"])
            project.stl_raming = {
                "volume": str(volume), "gram": gram, "aantal": invoer["aantal"],
                "dichtheid": str(invoer["dichtheid"]), "vulling": str(invoer["vulling"]),
            }
            project.save(update_fields=velden)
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
