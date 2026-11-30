from io import BytesIO
from PIL import Image, ImageOps
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q, Prefetch, Case, When, Value, BooleanField
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from . import catalogus as bron
from .forms import AankoopForm, FilamentForm, LeverancierForm, ProefprintForm, Regels, RolForm
from .models import Aankoop, Aankoopregel, Filament, Leverancier, Proefprint, Rol


def _proefprints():
    return Proefprint.objects.defer("foto").annotate(
        heeft_foto=Case(When(foto=b"", then=Value(False)), default=Value(True), output_field=BooleanField()),
    )


@login_required
def collectie(request):
    kleuren = Filament.objects.annotate(
        voorraad=Count("rollen", filter=Q(rollen__op=False), distinct=True),
        totaal_rollen=Count("rollen", distinct=True),
    )
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    materiaal = request.GET.get("materiaal", "")
    if q:
        kleuren = kleuren.filter(Q(kleur__icontains=q) | Q(merk__icontains=q) |
                                 Q(productlijn__icontains=q) | Q(proefprints__code__icontains=q)).distinct()
    if materiaal:
        kleuren = kleuren.filter(materiaal=materiaal)
    if status == "voorraad":
        kleuren = kleuren.filter(voorraad__gt=0)
    elif status == "op":
        kleuren = kleuren.filter(voorraad=0, totaal_rollen__gt=0)
    elif status == "proefprint":
        kleuren = kleuren.filter(proefprints__isnull=True)
    kleuren = kleuren.prefetch_related(Prefetch("proefprints", queryset=_proefprints()))
    return render(request, "collectie.html", {
        "kleuren": kleuren, "q": q, "status": status, "materiaal": materiaal,
        "materialen": Filament.objects.order_by("materiaal").values_list("materiaal", flat=True).distinct(),
    })


@login_required
def detail(request, pk):
    kleur = get_object_or_404(Filament, pk=pk)
    regels = kleur.aankoopregels.select_related("aankoop__leverancier").order_by("-aankoop__datum", "-pk")
    return render(request, "detail.html", {"kleur": kleur, "regels": regels, "proeven": _proefprints().filter(filament=kleur)})


@login_required
def filament_form(request, pk=None):
    kleur = get_object_or_404(Filament, pk=pk) if pk else None
    initial = {}
    import_id = request.GET.get("import") if pk is None else None
    importfout = ""
    if import_id and request.method == "GET":
        try:
            record = next(r for r in bron.laden() if r.get("id") == import_id)
        except (ValueError, OSError, StopIteration):
            importfout = "Dit catalogusitem is niet beschikbaar. Zoek opnieuw of vul de velden handmatig in."
        else:
            initial = bron.velden(record)
    form = FilamentForm(request.POST or None, instance=kleur, initial=initial)
    if form.is_valid():
        gegevens = form.cleaned_data
        if kleur is None:
            sleutel = {f"{veld}__iexact": gegevens[veld] for veld in ("merk", "kleur", "productlijn", "materiaal")}
            bestaand = Filament.objects.filter(**sleutel, diameter=gegevens["diameter"]).first()
            if bestaand:
                return redirect("detail", bestaand.pk)
        return redirect("detail", form.save().pk)
    return render(request, "filament_form.html", {
        "form": form, "title": "Kleur bewerken" if pk else "Filament toevoegen",
        "label": "Kleur opslaan", "kleur": kleur, "importfout": importfout,
        "importeren": bool(import_id and not importfout),
    })


@login_required
def proefprint(request, pk):
    kleur = get_object_or_404(Filament, pk=pk)
    form = ProefprintForm(request.POST or None, request.FILES or None)
    if form.is_valid():
        proef = form.save(commit=False)
        proef.filament = kleur
        upload = form.cleaned_data["afbeelding"]
        if upload:
            try:
                with Image.open(upload) as origineel:
                    afbeelding = ImageOps.exif_transpose(origineel).convert("RGB")
                    afbeelding.thumbnail((1800, 1800))
                    buffer = BytesIO()
                    afbeelding.save(buffer, format="JPEG", quality=86)
                    proef.foto = buffer.getvalue()
            except (ValueError, OSError, Image.DecompressionBombError):
                form.add_error("afbeelding", "Deze afbeelding kon niet worden verwerkt.")
        if not form.errors:
            proef.save()
            return redirect("detail", kleur.pk)
    return render(request, "formulier.html", {"form": form, "title": "Proefprint toevoegen", "kleur": kleur})


@login_required
def foto(request, pk):
    proef = get_object_or_404(Proefprint, pk=pk)
    if not proef.foto:
        raise Http404
    return HttpResponse(bytes(proef.foto), content_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


def _rol_form(request, kleur, instantie=None):
    form = RolForm(request.POST or None, instance=instantie)
    if form.is_valid():
        rol = form.save(commit=False)
        rol.filament = kleur
        rol.save()
        return redirect("detail", kleur.pk)
    return render(request, "formulier.html", {
        "form": form, "title": "Rol bewerken" if instantie else "Losse rol toevoegen", "kleur": kleur,
    })


@login_required
def rol(request, pk):
    return _rol_form(request, get_object_or_404(Filament, pk=pk))


@login_required
def rol_bewerken(request, pk):
    instantie = get_object_or_404(Rol.objects.select_related("filament"), pk=pk)
    return _rol_form(request, instantie.filament, instantie)


@login_required
def catalogus(request):
    q = request.GET.get("q", "").strip()
    merk = request.GET.get("merk", "").strip()
    materiaal = request.GET.get("materiaal", "").strip()
    gezocht = bool(q or merk or materiaal)
    records, fout = [], ""
    try:
        records = bron.laden(ververs=request.method == "POST")
    except (OSError, ValueError):
        fout = "De catalogus kon niet worden opgehaald."
        if request.method == "POST":
            try:
                records = bron.laden(alleen_cache=True)
            except (OSError, ValueError):
                pass
            else:
                fout = "Verversen is mislukt. Je zoekt in de eerder opgeslagen catalogus."

    merken = sorted({item["manufacturer"] for item in records if item.get("manufacturer")}, key=str.casefold)
    materialen = sorted({item["material"] for item in records if item.get("material")}, key=str.casefold)
    termen = q.casefold().split()
    resultaten = []
    for record in records if gezocht else []:
        if merk and record.get("manufacturer") != merk:
            continue
        if materiaal and record.get("material") != materiaal:
            continue
        tekst = " ".join(str(record.get(v) or "") for v in ("manufacturer", "name", "material", "id")).casefold()
        if record.get("id") and all(term in tekst for term in termen):
            resultaten.append(record)
    return render(request, "catalogus.html", {
        "q": q, "merk": merk, "materiaal": materiaal, "merken": merken, "materialen": materialen,
        "gezocht": gezocht, "resultaten": resultaten[:60], "aantal": len(resultaten), "fout": fout,
    })


@login_required
def aankopen(request):
    leverancier = request.GET.get("leverancier", "")
    kleur = request.GET.get("kleur", "")
    periode = request.GET.get("jaar", "")
    lijst = Aankoop.objects.select_related("leverancier").prefetch_related("regels__filament")
    if leverancier.isdecimal():
        lijst = lijst.filter(leverancier_id=int(leverancier))
    if kleur.isdecimal():
        lijst = lijst.filter(regels__filament_id=int(kleur)).distinct()
    if periode.isdecimal() and 1 <= int(periode) <= 9999:
        lijst = lijst.filter(datum__year=int(periode))
    return render(request, "aankopen.html", {"aankopen": lijst, "leveranciers": Leverancier.objects.all(),
                  "kleuren": Filament.objects.all(), "leverancier": leverancier, "kleur_id": kleur, "jaar": periode})


@login_required
def aankoop_nieuw(request):
    form = AankoopForm(request.POST or None, initial={"leverancier": request.GET.get("leverancier")})
    regels = Regels(request.POST or None, initial=[{"filament": request.GET.get("kleur")}])
    if form.is_valid() and regels.is_valid():
        with transaction.atomic():
            aankoop = form.save(commit=False)
            naam = form.cleaned_data["nieuwe_leverancier"]
            if naam:
                aankoop.leverancier, _ = Leverancier.objects.get_or_create(
                    naam=naam, defaults={"webshop": form.cleaned_data["webshop"]},
                )
            aankoop.save()
            regels.instance = aankoop
            for regel in regels.save():
                Rol.objects.bulk_create([
                    Rol(filament=regel.filament, aankoopregel=regel) for _ in range(regel.aantal)
                ])
        return redirect("aankopen")
    return render(request, "aankoop_form.html", {"form": form, "regels": regels})


@login_required
def leveranciers(request):
    lijst = Leverancier.objects.annotate(aantal=Count("aankoop"))
    return render(request, "leveranciers.html", {"leveranciers": lijst})


@login_required
def leverancier_nieuw(request):
    form = LeverancierForm(request.POST or None)
    if form.is_valid():
        form.save()
        return redirect("leveranciers")
    return render(request, "formulier.html", {"form": form, "title": "Leverancier toevoegen"})
