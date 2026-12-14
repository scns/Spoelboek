from collections import defaultdict
from colorsys import rgb_to_hls
import re
from io import BytesIO
from urllib.parse import urlencode
from PIL import Image, ImageOps
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import OperationalError, transaction
from django.db.models.deletion import ProtectedError
from django.db.models import Count, F, Q, Prefetch, Case, When, Value, Exists, OuterRef, Sum, Subquery
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_safe
from . import catalogus as bron
from . import csvexport
from .forms import AankoopForm, FilamentForm, FinancieelfilterForm, LeverancierForm, ProefprintForm, ProefprintKleurForm, Regels, RolForm, RollenBewerkenForm
from .financien import overzicht, verkoopoverzicht
from .logboek import momentopname, registreer
from .verbruikscorrectie import recente_boekingen
from .models import Aankoop, Aankoopregel, Filament, Klant, Leverancier, Logboekregel, Opdracht, Printer, Proefprint, Proefprintfoto, ProefprintNummerReeks, Rol, Verbruik, Voorraadfilter, CFSPrintmeting, Printerpositie, Spoeltype
from .opslagzoeken import zoek_vakken
from .voorraadfilters import PLEKKEN
from .prijsgrafiek import prijsgrafieken
from .tracktrace import VERVOERDERS


def _met_banner(kleuren):
    fotos = Proefprintfoto.objects.filter(proefprint__filament_id=OuterRef("pk")).order_by("-proefprint_id", "pk")
    return kleuren.annotate(automatische_bannerfoto=Subquery(fotos.values("pk")[:1]))


def _tintvolgorde(filament):
    eerste = filament.hexkleur.partition(",")[0].strip()
    hexkleur = bron.geldige_hexkleur(eerste)
    if not hexkleur:
        return (2, 0, 0)

    rood, groen, blauw = (int(hexkleur[index:index + 2], 16) / 255 for index in (1, 3, 5))
    tint, lichtheid, verzadiging = rgb_to_hls(rood, groen, blauw)
    if verzadiging == 0:
        return (1, 0, lichtheid)
    return (0, (tint + 1 / 24) % 1, lichtheid)


def _met_restgewicht(kleuren):
    actieve_rollen = Rol.objects.op_voorraad().filter(filament_id=OuterRef("pk")).order_by().values("filament_id")
    wachtende_regels = Aankoopregel.objects.filter(filament_id=OuterRef("pk"), binnen=False).order_by().values("filament_id")
    besteld = wachtende_regels.annotate(totaal=Sum("aantal")).values("totaal")
    binnen = Q(rollen__aankoopregel__binnen=True) | Q(rollen__aankoopregel__isnull=True)
    gewicht = actieve_rollen.annotate(totaal=Sum("restgewicht_gram")).values("totaal")
    return kleuren.annotate(
        bekende_voorraad=Subquery(gewicht),
        onbekend_gewicht=Count("rollen", filter=binnen & Q(rollen__op=False, rollen__restgewicht_gram__isnull=True), distinct=True),
        besteld=Subquery(besteld),
    )


def _opdrachten_bij_kleuren(kleuren, alleen_open=False):
    ids = {kleur.pk for kleur in kleuren}
    gevonden = defaultdict(list)
    if ids:
        opdrachten = Opdracht.objects.filter(
            Q(filament_id__in=ids) | Q(extra_filamenten__filament_id__in=ids) | ~Q(kleurplan=[]),
        ).only("naam", "ordernummer", "filament", "kleurplan", "datum").prefetch_related("extra_filamenten").distinct()
        if alleen_open:
            opdrachten = opdrachten.filter(status__in=[
                Opdracht.Status.OFFERTE, Opdracht.Status.OPENSTAAND, Opdracht.Status.GEPLAND,
                Opdracht.Status.KLAAR_OM_TE_PRINTEN, Opdracht.Status.PRINTEN, Opdracht.Status.NABEWERKING,
            ])
        for opdracht in opdrachten:
            varianten = {opdracht.filament_id}
            varianten.update(regel.filament_id for regel in opdracht.extra_filamenten.all())
            varianten.update(rij["filament"] for rij in opdracht.kleurplan)
            for pk in ids & varianten:
                gevonden[pk].append(opdracht)
    for kleur in kleuren:
        kleur.opdrachten_bij_kleur = gevonden[kleur.pk]


@login_required
def collectie(request):
    binnen = Q(rollen__aankoopregel__binnen=True) | Q(rollen__aankoopregel__isnull=True)
    kleuren = _met_restgewicht(Filament.objects.annotate(
        voorraad=Count("rollen", filter=binnen & Q(rollen__op=False), distinct=True),
        totaal_rollen=Count("rollen", filter=binnen, distinct=True),
    ))
    weergave = request.GET.get("weergave")
    if weergave in {"kaarten", "compact"}:
        request.session["kleuren_weergave"] = weergave
    else:
        weergave = request.session.get("kleuren_weergave", "kaarten")
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    materiaal = request.GET.get("materiaal", "")
    sortering = "tint" if request.GET.get("sortering") == "tint" else "naam"
    if q:
        zoektermen = (Q(kleur__icontains=q) | Q(merk__icontains=q) |
                      Q(productlijn__icontains=q) | Q(sku__icontains=q) | Q(proefprints__code__icontains=q) | Q(barcode__iexact=q))
        rolnummer = re.fullmatch(r"rol[ -]+([0-9]{1,19})", q, flags=re.IGNORECASE)
        if rolnummer:
            zoektermen |= Q(Exists(Rol.objects.filter(pk=int(rolnummer[1]), filament_id=OuterRef("pk"))))
        kleuren = kleuren.filter(zoektermen).distinct()
    if materiaal:
        kleuren = kleuren.filter(materiaal=materiaal)
    if status == "voorraad":
        kleuren = kleuren.filter(voorraad__gt=0)
    elif status == "op":
        kleuren = kleuren.filter(voorraad=0, totaal_rollen__gt=0)
    elif status == "proefprint":
        kleuren = kleuren.filter(proefprints__isnull=True)
    elif status == "besteld":
        kleuren = kleuren.filter(besteld__gt=0)
    kleuren = _met_banner(kleuren).prefetch_related("proefprints")
    kleuren = list(kleuren.order_by("kleur", "merk", "pk"))
    if sortering == "tint":
        kleuren.sort(key=_tintvolgorde)
    if not request.werkplaats_gebruiker:
        _opdrachten_bij_kleuren(kleuren, alleen_open=True)
    return render(request, "collectie.html", {
        "kleuren": kleuren, "q": q, "status": status, "materiaal": materiaal, "sortering": sortering,
        "weergave": weergave, "weergavelinks": urlencode({"q": q, "status": status, "materiaal": materiaal, "sortering": sortering}),
        "materialen": Filament.objects.order_by("materiaal").values_list("materiaal", flat=True).distinct(),
    })


@login_required
def detail(request, pk):
    kleur = get_object_or_404(_met_banner(_met_restgewicht(Filament.objects.all())), pk=pk)
    tabs = {"rollen": "Rollen", "proefprints": "Proefprints", "aankopen": "Aankopen", "orders": "Orders"}
    if request.werkplaats_gebruiker:
        tabs = {"rollen": "Rollen", "proefprints": "Proefprints"}
    tab = request.GET.get("tab", "rollen")
    if tab not in tabs:
        tab = "rollen"
    context = {"kleur": kleur, "tab": tab, "tabs": tabs}
    context["eigen_velden"] = tuple(kleur.eigen_velden.items())
    if tab == "rollen":
        context["rollen"] = kleur.rollen.select_related("aankoopregel", "opslagplek__locatie", "printerpositie__printer")
    elif tab == "proefprints":
        context["proeven"] = kleur.proefprints.prefetch_related(Prefetch("fotos", queryset=Proefprintfoto.objects.defer("afbeelding")))
    elif tab == "aankopen":
        regels = kleur.aankoopregels.select_related("aankoop__leverancier").prefetch_related("aankoop__regels").order_by("-aankoop__datum", "-pk")
        context.update(regels=regels, grafieken=prijsgrafieken(regels))
    else:
        _opdrachten_bij_kleuren([kleur])
    return render(request, "detail.html", context)


@login_required
def filament_form(request, pk=None):
    kleur = get_object_or_404(_met_banner(Filament.objects.all()), pk=pk) if pk else None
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
    voor = momentopname(kleur) if kleur and request.method == "POST" else None
    form = FilamentForm(request.POST or None, instance=kleur, initial=initial)
    if form.is_valid():
        gegevens = form.cleaned_data
        if kleur is None:
            sleutel = {f"{veld}__iexact": gegevens[veld] for veld in ("merk", "kleur", "productlijn", "materiaal")}
            bestaand = Filament.objects.filter(**sleutel, diameter=gegevens["diameter"]).first()
            if bestaand:
                return redirect("detail", bestaand.pk)
        with transaction.atomic():
            opgeslagen = form.save()
            registreer(request, opgeslagen, "Bewerkt" if pk else "Toegevoegd", voor)
        return redirect("detail", opgeslagen.pk)
    return render(request, "filament_form.html", {
        "form": form, "title": "Kleur bewerken" if pk else "Filament toevoegen",
        "label": "Kleur opslaan", "kleur": kleur, "importfout": importfout,
        "importeren": bool(import_id and not importfout),
        "banner_urls": {foto.pk: reverse("proefprintfoto", args=[foto.pk]) for foto in form.bannerfotos},
        "automatische_banner": (reverse("proefprintfoto", args=[kleur.automatische_bannerfoto])
                                if kleur and kleur.automatische_bannerfoto else ""),
    })


@login_required
@require_safe
def proefprintoverzicht(request):
    zoekterm = request.GET.get("q", "").strip()
    materiaal = request.GET.get("materiaal", "")
    eerste_foto = Proefprintfoto.objects.filter(proefprint_id=OuterRef("pk")).order_by("pk")
    proeven = Proefprint.objects.select_related("filament").annotate(
        eerste_foto=Subquery(eerste_foto.values("pk")[:1]), aantal_fotos=Count("fotos"),
    )
    if zoekterm:
        proeven = proeven.filter(
            Q(code__icontains=zoekterm) | Q(filament__kleur__icontains=zoekterm)
            | Q(filament__merk__icontains=zoekterm) | Q(bewaarplek__icontains=zoekterm),
        )
    if materiaal:
        proeven = proeven.filter(filament__materiaal=materiaal)
    return render(request, "proefprintoverzicht.html", {
        "pagina": Paginator(proeven.order_by("-pk"), 24).get_page(request.GET.get("pagina")),
        "q": zoekterm, "materiaal": materiaal,
        "materialen": Filament.objects.filter(proefprints__isnull=False).order_by("materiaal").values_list("materiaal", flat=True).distinct(),
        "filters": urlencode({"q": zoekterm, "materiaal": materiaal}),
    })


@login_required
@require_http_methods(["GET", "POST"])
def proefprint_kleur_kiezen(request):
    form = ProefprintKleurForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        return redirect("proefprint", pk=form.cleaned_data["kleur"].pk)
    return render(request, "formulier.html", {"form": form, "title": "Proefprint toevoegen", "label": "Verder"})


@login_required
@require_http_methods(["GET", "POST"])
def proefprint(request, pk, proef_pk=None):
    kleur = get_object_or_404(Filament, pk=pk)
    instantie = get_object_or_404(kleur.proefprints, pk=proef_pk) if proef_pk else None
    data = request.POST if request.method == "POST" else None
    form = ProefprintForm(data, request.FILES if data is not None else None, instance=instantie)
    if form.is_valid():
        fotos = []
        try:
            for upload in form.cleaned_data["afbeelding"]:
                with Image.open(upload) as origineel:
                    afbeelding = ImageOps.exif_transpose(origineel).convert("RGB")
                    afbeelding.thumbnail((1800, 1800))
                    buffer = BytesIO()
                    afbeelding.save(buffer, format="WEBP", quality=84, method=4)
                    inhoud = buffer.getvalue()
                    fotos.append(Proefprintfoto(
                        afbeelding=inhoud, breedte=afbeelding.width, hoogte=afbeelding.height,
                        bestandsgrootte=len(inhoud), webp=True,
                    ))
        except (ValueError, OSError, Image.DecompressionBombError):
            form.add_error("afbeelding", "Een afbeelding kon niet worden verwerkt.")
        if not form.errors:
            try:
                with transaction.atomic():
                    voor = None
                    proef = form.save(commit=False)
                    proef.filament = kleur
                    if instantie:
                        actueel = get_object_or_404(kleur.proefprints.select_for_update(), pk=proef_pk)
                        proef.code = actueel.code
                        voor = momentopname(actueel)
                    else:
                        reeks = ProefprintNummerReeks.objects.filter(pk=1)
                        reeks.update(laatst=F("laatst") + 1)
                        proef.code = f"{reeks.get().laatst:04d}"
                    proef.save()
                    te_verwijderen = form.cleaned_data.get("verwijder_fotos")
                    if te_verwijderen is not None:
                        te_verwijderen.filter(proefprint=proef).delete()
                    for afbeelding in fotos:
                        afbeelding.proefprint = proef
                    Proefprintfoto.objects.bulk_create(fotos)
                    registreer(request, proef, "Bewerkt" if instantie else "Toegevoegd", voor)
                return redirect(f"{reverse('detail', args=[kleur.pk])}?tab=proefprints")
            except OperationalError as fout:
                if "locked" not in str(fout).lower():
                    raise
                form.add_error(None, "Een andere wijziging wordt opgeslagen. Probeer het opnieuw.")
    titel = f"Proefprint {instantie.code} bewerken" if instantie else "Proefprint toevoegen"
    return render(request, "proefprint_form.html", {"form": form, "title": titel, "kleur": kleur})


@login_required
@require_safe
def foto(request, pk):
    eerste = Proefprintfoto.objects.filter(proefprint_id=pk).values_list("pk", flat=True).first()
    if eerste is None:
        raise Http404
    return redirect("proefprintfoto", pk=eerste)


@login_required
@require_safe
def proefprintfoto(request, pk):
    afbeelding = get_object_or_404(Proefprintfoto, pk=pk)
    return HttpResponse(bytes(afbeelding.afbeelding), content_type="image/webp" if afbeelding.webp else "image/jpeg",
                        headers={"Cache-Control": "private, no-store"})


def _rol_form(request, kleur, instantie=None):
    voor = momentopname(instantie) if instantie and request.method == "POST" else None
    form = RolForm(request.POST or None, instance=instantie)
    if form.is_valid():
        rol = form.save(commit=False)
        rol.filament = kleur
        with transaction.atomic():
            rol.save()
            registreer(request, rol, "Bewerkt" if instantie else "Toegevoegd", voor)
        return redirect("detail", kleur.pk)
    return render(request, "formulier.html", {
        "form": form, "title": "Rol bewerken" if instantie else "Losse rol toevoegen", "kleur": kleur,
        "rol": instantie, "toon_rolverbruik": bool(instantie), "rolboekingen": recente_boekingen(instantie) if instantie else None,
    })


@login_required
def rol(request, pk):
    return _rol_form(request, get_object_or_404(Filament, pk=pk))


@login_required
def rol_bewerken(request, pk):
    instantie = get_object_or_404(Rol.objects.select_related("filament"), pk=pk)
    return _rol_form(request, instantie.filament, instantie)


ROLKOLOMMEN = {
    "voorraad": "Voorraad", "gebruik": "Gebruik", "gewicht": "Restgewicht",
    "batch": "Batch", "opslag": "Opslagplek", "acties": "Acties",
}
ROLGROEPEN = {
    "": ("Geen groepering", ""), "materiaal": ("Materiaal", "filament__materiaal"),
    "merk": ("Merk", "filament__merk"), "batch": ("Batch", "batch"),
    "locatie": ("Opslaglocatie", ""),
}


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def rollen(request):
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    lijst = Rol.objects.select_related("filament", "aankoopregel", "opslagplek__locatie", "printerpositie__printer").order_by("-pk")
    if status in {"voorraad", "op"}:
        lijst = lijst.binnen().filter(op=status == "op", gearchiveerd=False)
    elif status == "archief":
        lijst = lijst.filter(gearchiveerd=True)
    elif status == "besteld":
        lijst = lijst.filter(aankoopregel__binnen=False)
    else:
        status = ""
    plek = request.GET.get("plek", "")
    if plek == "kast":
        lijst = lijst.filter(opslagplek__isnull=False)
    elif plek == "printer":
        lijst = lijst.filter(printerpositie__isnull=False)
    elif plek == "zonder":
        lijst = lijst.filter(opslagplek__isnull=True, printerpositie__isnull=True)
    else:
        plek = ""
    if q:
        zoektermen = (Q(filament__kleur__icontains=q) | Q(filament__merk__icontains=q) |
                      Q(filament__materiaal__icontains=q) | Q(batch__icontains=q) | Q(filament__barcode__iexact=q) | Q(filament__sku__icontains=q) |
                      Q(opslagplek__in=zoek_vakken(q)))
        rolnummer = re.fullmatch(r"(?:rol[ -]+)?([0-9]{1,19})", q, flags=re.IGNORECASE)
        if rolnummer:
            zoektermen |= Q(pk=int(rolnummer[1]))
        lijst = lijst.filter(zoektermen)

    opdracht = request.GET.get("opdracht", "")
    if not re.fullmatch(r"[0-9]{1,18}", opdracht):
        opdracht = ""
    filters = {"q": q, "status": status, "plek": plek, "opdracht": opdracht}
    if request.method == "GET" and request.GET.get("export") == "rollen":
        return csvexport.rollen(lijst)
    if request.method == "GET" and request.GET.get("export") == "verbruik":
        boekingen = Verbruik.objects.all()
        if q or status or plek:
            boekingen = boekingen.filter(rol__in=lijst)
        if opdracht:
            boekingen = boekingen.filter(opdracht_id=int(opdracht))
        return csvexport.verbruik(boekingen)
    voorkeur = f"rollen_weergave_{request.user.pk}"
    weergave = request.session.get(voorkeur, {})
    if request.method == "GET" and request.GET.get("weergave") == "1":
        groep = request.GET.get("groep", "")
        weergave = {"groep": groep if groep in ROLGROEPEN else "",
                    "kolommen": [code for code in ROLKOLOMMEN if code in request.GET.getlist("kolom")]}
        request.session[voorkeur] = weergave
    groep = weergave.get("groep", "")
    kolommen = weergave.get("kolommen", list(ROLKOLOMMEN))
    if groep == "locatie":
        from django.db.models.functions import Concat

        lijst = lijst.annotate(rolgroep=Case(
            When(opslagplek__isnull=False, then=Concat(Value("Opslag: "), "opslagplek__locatie__naam")),
            When(printerpositie__isnull=False, then=Concat(Value("Printer: "), "printerpositie__printer__naam")),
            default=Value("Geen locatie"),
        )).order_by("rolgroep", "-pk")
    elif groep:
        from django.db.models import F

        lijst = lijst.annotate(rolgroep=F(ROLGROEPEN[groep][1])).order_by("rolgroep", "-pk")
    pagina = Paginator(lijst, 50).get_page(request.GET.get("pagina"))
    form = RollenBewerkenForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        wijzigingen = form.wijzigingen()
        bijgewerkt = 0
        for rol in form.cleaned_data["rollen"]:
            aangepast = {veld: waarde for veld, waarde in wijzigingen.items() if getattr(rol, veld) != waarde}
            if aangepast:
                voor = momentopname(rol)
                for veld, waarde in aangepast.items():
                    setattr(rol, veld, waarde)
                rol.save(update_fields=aangepast)
                registreer(request, rol, "Bewerkt", voor)
                bijgewerkt += 1
        parameters = urlencode({**filters, "pagina": pagina.number, "bijgewerkt": bijgewerkt})
        return redirect(f"{reverse('rollen')}?{parameters}")

    bijgewerkt = request.GET.get("bijgewerkt", "")
    geselecteerde_rol = request.GET.get("rol", "")
    detailrol = None
    if re.fullmatch(r"[0-9]{1,18}", geselecteerde_rol):
        detailrol = lijst.filter(pk=int(geselecteerde_rol)).first()
    return render(request, "rollen.html", {
        **filters, "filters": urlencode(filters), "pagina": pagina, "form": form,
        "geselecteerd": request.POST.getlist("rollen"), "detailrol": detailrol,
        "rolboekingen": recente_boekingen(detailrol) if detailrol else None,
        "groep": groep, "groepen": [(code, titel) for code, (titel, veld) in ROLGROEPEN.items()],
        "kolomopties": ROLKOLOMMEN, "kolommen": kolommen, "kolomtotaal": 3 + len(kolommen),
        "plekken": PLEKKEN, "opgeslagen_filters": Voorraadfilter.objects.filter(gebruiker=request.user),
        "bijgewerkt": bijgewerkt if re.fullmatch(r"[0-9]{1,2}", bijgewerkt) else "",
    })


@login_required
def rol_qr(request, pk):
    import qrcode

    rol = get_object_or_404(Rol, pk=pk)
    url = request.build_absolute_uri(reverse("verbruik_boeken", args=[rol.pk]))
    uitvoer = BytesIO()
    qrcode.make(url, box_size=5, border=4).save(uitvoer, format="PNG")
    return HttpResponse(uitvoer.getvalue(), content_type="image/png", headers={"Cache-Control": "private, no-store"})


@login_required
def catalogus(request):
    kleur_keuze = request.GET.get("kleur", "")
    vergelijken = None
    if re.fullmatch(r"[0-9]{1,18}", kleur_keuze):
        vergelijken = get_object_or_404(Filament, pk=int(kleur_keuze))
    q = request.GET.get("q", vergelijken.kleur if vergelijken else "").strip()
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
        "gezocht": gezocht, "vergelijken": vergelijken, "aantal": len(resultaten), "fout": fout,
        "resultaten": [dict(record, kleurstalen=bron.kleurstalen(record)) for record in resultaten[:60]],
    })


@login_required
def aankopen(request):
    leverancier = request.GET.get("leverancier", "")
    kleur = request.GET.get("kleur", "")
    periode = request.GET.get("jaar", "")
    lijst = Aankoop.objects.select_related("leverancier", "opdracht").prefetch_related("regels__filament")
    if leverancier.isdecimal():
        lijst = lijst.filter(leverancier_id=int(leverancier))
    if kleur.isdecimal():
        lijst = lijst.filter(regels__filament_id=int(kleur)).distinct()
    if periode.isdecimal() and 1 <= int(periode) <= 9999:
        lijst = lijst.filter(datum__year=int(periode))
    if request.GET.get("export") == "csv":
        return csvexport.aankopen(lijst, int(kleur) if kleur.isdecimal() else None)
    return render(request, "aankopen.html", {"aankopen": lijst, "leveranciers": Leverancier.objects.all(),
                  "kleuren": Filament.objects.all(), "leverancier": leverancier, "kleur_id": kleur, "jaar": periode,
                  "exportfilters": urlencode({"leverancier": leverancier, "kleur": kleur, "jaar": periode})})


@login_required
def financien(request):
    form = FinancieelfilterForm(request.GET)
    bedragen, onvolledig, gericht = [], [], False
    if form.is_valid():
        keuze = form.cleaned_data
        aankopen = Aankoop.objects.select_related("leverancier").prefetch_related("regels__filament")
        if keuze["jaar"]:
            aankopen = aankopen.filter(datum__year=int(keuze["jaar"]))
        if keuze["leverancier"]:
            aankopen = aankopen.filter(leverancier=keuze["leverancier"])
        gericht = bool(keuze["variant"] or keuze["materiaal"] or keuze["kleur"])
        bedragen, onvolledig = overzicht(
            aankopen, variant=keuze["variant"], materiaal=keuze["materiaal"], kleur=keuze["kleur"],
        )
    return render(request, "financien.html", {
        "form": form, "bedragen": bedragen, "onvolledig": onvolledig, "gericht": gericht,
    })


@login_required
def financien_opdrachten(request):
    opdrachten = Opdracht.objects.select_related("klant", "printer").prefetch_related("verbruik", "extra_filamenten")
    jaren = list(Opdracht.objects.dates("datum", "year", order="DESC"))
    jaar = request.GET.get("jaar", "")
    status = request.GET.get("status", "")
    klant = request.GET.get("klant", "")
    printer = request.GET.get("printer", "")
    if jaar in {str(datum.year) for datum in jaren}:
        opdrachten = opdrachten.filter(datum__year=int(jaar))
    if status in Opdracht.Status.values:
        opdrachten = opdrachten.filter(status=status)
    if re.fullmatch(r"[0-9]{1,18}", klant):
        opdrachten = opdrachten.filter(klant_id=int(klant))
    if re.fullmatch(r"[0-9]{1,18}", printer):
        opdrachten = opdrachten.filter(printer_id=int(printer))
    bedragen, regels = verkoopoverzicht(opdrachten)
    return render(request, "financien_opdrachten.html", {
        "bedragen": bedragen, "regels": regels, "jaren": jaren, "jaar": jaar,
        "statussen": Opdracht.Status.choices, "status": status, "klanten": Klant.objects.all(),
        "klant": klant, "printers": Printer.objects.all(), "printer": printer,
    })


def _ontkoppel_aankooprollen(rollen):
    rollen.filter(aankoopregel__binnen=False).delete()
    rollen.binnen().update(aankoopregel=None)


def _bewaar_aankoopregels(regels, vorige_regels):
    gewijzigde_regels = regels.save(commit=False)
    for regel in regels.deleted_objects:
        _ontkoppel_aankooprollen(Rol.objects.filter(aankoopregel=regel))
        regel.delete()

    for regel in gewijzigde_regels:
        vorig_aantal, was_binnen = vorige_regels.get(regel.pk, (0, False))
        regel.save()
        rollen = Rol.objects.filter(aankoopregel=regel)
        if regel.aantal < vorig_aantal:
            behouden = rollen.order_by("pk").values_list("pk", flat=True)[:regel.aantal]
            overtollig = rollen.exclude(pk__in=list(behouden))
            if was_binnen:
                overtollig.update(aankoopregel=None)
            else:
                overtollig.delete()
        rollen.exclude(filament=regel.filament).update(filament=regel.filament)
        Rol.objects.bulk_create([
            Rol(filament=regel.filament, aankoopregel=regel, restgewicht_gram=regel.gewicht_gram)
            for _ in range(regel.aantal - vorig_aantal)
        ])


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def aankoop_form(request, pk=None, bron_pk=None):
    aankoop = get_object_or_404(Aankoop.objects.select_for_update(), pk=pk) if pk else None
    origineel = get_object_or_404(Aankoop, pk=bron_pk) if bron_pk else None
    data = request.POST if request.method == "POST" else None
    voor = momentopname(aankoop) if aankoop and data is not None else None

    beginwaarden = None
    beginregels = None
    if origineel and data is None:
        beginwaarden = {
            "leverancier": origineel.leverancier_id,
            "valuta": origineel.valuta,
            "verzending": origineel.verzending,
            "korting": origineel.korting,
            "kortingspercentage": origineel.kortingspercentage,
        }
        beginregels = list(origineel.regels.order_by("pk").values(
            "filament", "aantal", "gewicht_gram", "prijs_per_rol",
        ))
        for regel in beginregels:
            regel["binnen"] = False
    elif aankoop is None and origineel is None:
        beginwaarden = {"leverancier": request.GET.get("leverancier"), "opdracht": request.GET.get("opdracht")}
        beginregels = [{"filament": request.GET.get("kleur")}]

    form = AankoopForm(data, instance=aankoop, initial=beginwaarden)
    regels = Regels(data, instance=form.instance, initial=beginregels)
    if origineel:
        bronregels = origineel.regels.count() if data is not None else len(beginregels)
        regels.max_num = max(regels.max_num, bronregels)
        regels.absolute_max = max(regels.absolute_max, bronregels)
        if data is None:
            regels.extra = max(0, bronregels - regels.min_num)
    vorige_regels = {
        regel_pk: (aantal, binnen) for regel_pk, aantal, binnen in aankoop.regels.values_list("pk", "aantal", "binnen")
    } if aankoop and data is not None else {}
    if form.is_valid() and regels.is_valid():
        aankoop = form.save(commit=False)
        naam = form.cleaned_data["nieuwe_leverancier"]
        if naam:
            aankoop.leverancier, nieuw = Leverancier.objects.get_or_create(
                naam=naam, defaults={"webshop": form.cleaned_data["webshop"]},
            )
            if nieuw:
                registreer(request, aankoop.leverancier, "Toegevoegd")
        aankoop.save()
        for regel in regels.forms:
            data = regel.cleaned_data
            if data.get("nieuwe_barcode") and not data.get("DELETE"):
                kleur = Filament.objects.select_for_update().get(pk=data["filament"].pk)
                if kleur.barcode != data["nieuwe_barcode"]:
                    voor_kleur = momentopname(kleur)
                    kleur.barcode = data["nieuwe_barcode"]
                    kleur.save(update_fields=["barcode"])
                    registreer(request, kleur, "Bewerkt", voor_kleur)
        _bewaar_aankoopregels(regels, vorige_regels)
        registreer(request, aankoop, "Bewerkt" if pk else "Toegevoegd", voor)
        return redirect(f"{reverse('aankopen')}#aankoop-{aankoop.pk}")
    return render(request, "aankoop_form.html", {
        "form": form, "regels": regels, "bewerken": bool(pk), "origineel": origineel, "vervoerders": VERVOERDERS,
        "barcodes": {code.upper(): kleur for code, kleur in
                     Filament.objects.exclude(barcode__isnull=True).values_list("barcode", "pk")},
    })


@login_required
def leveranciers(request):
    lijst = Leverancier.objects.annotate(aantal=Count("aankoop"))
    return render(request, "leveranciers.html", {"leveranciers": lijst})


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def leverancier_nieuw(request, pk=None):
    leverancier = get_object_or_404(Leverancier.objects.select_for_update(), pk=pk) if pk else None
    voor = momentopname(leverancier) if leverancier and request.method == "POST" else None
    form = LeverancierForm(request.POST if request.method == "POST" else None, instance=leverancier)
    if form.is_valid():
        registreer(request, form.save(), "Bewerkt" if pk else "Toegevoegd", voor)
        return redirect("leveranciers")
    return render(request, "formulier.html", {"form": form, "title": "Leverancier bewerken" if pk else "Leverancier toevoegen"})


VERWIJDERBARE_RECORDS = {
    "kleur": (Filament, "collectie", "Verwijder eerst de gekoppelde rollen, proefprints, aankopen en extra filamentregels op opdrachten."),
    "rol": (Rol, "detail", ""),
    "proefprint": (Proefprint, "detail", ""),
    "aankoop": (Aankoop, "aankopen", ""),
    "opdracht": (Opdracht, "orderboek", ""),
    "klant": (Klant, "klanten", "Deze klant is gekoppeld aan opdrachten en kan daarom niet worden verwijderd."),
    "printer": (Printer, "printers", ""),
    "printerpositie": (Printerpositie, "printer_posities", ""),
    "spoeltype": (Spoeltype, "spoeltypes", ""),
    "leverancier": (Leverancier, "leveranciers", "Verwijder eerst de gekoppelde aankopen."),
}


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def record_verwijderen(request, soort, pk):
    model, overzicht, blokkade = VERWIJDERBARE_RECORDS[soort]
    records = model.objects.select_for_update() if request.method == "POST" else model.objects.all()
    record = get_object_or_404(records, pk=pk)
    terug_args = {
        Rol: lambda: [record.filament_id],
        Proefprint: lambda: [record.filament_id],
        Printerpositie: lambda: [record.printer_id],
    }
    terug = reverse(overzicht, args=terug_args[model]() if model in terug_args else [])
    if model is Proefprint:
        terug += "?tab=proefprints"
    uitleg = ""
    if model is Filament:
        naam = str(record)
        geblokkeerd = record.rollen.exists() or record.proefprints.exists() or record.aankoopregels.exists() or record.opdrachtregels.exists()
        annuleren = reverse("detail", args=[record.pk])
    elif model is Leverancier:
        naam = str(record)
        geblokkeerd = record.aankoop_set.exists()
        annuleren = terug
    elif model is Klant:
        naam = str(record)
        geblokkeerd = record.opdrachten.exists()
        annuleren = terug
    elif model is Printer:
        naam = str(record)
        annuleren = terug
        if record.opdrachten.exists():
            blokkade = "Deze printer is gekoppeld aan opdrachten."
        elif record.posities.filter(rol__isnull=False).exists():
            blokkade = "Maak eerst de printerposities vrij."
        elif CFSPrintmeting.objects.filter(printer=record).exists():
            blokkade = "Deze printer heeft opgeslagen CFS-printmetingen."
        geblokkeerd = bool(blokkade)
        uitleg = "De printer en de bijbehorende lege printerposities worden verwijderd."
    elif model is Printerpositie:
        naam = str(record)
        annuleren = terug
        if record.rol_id:
            blokkade = "Haal eerst de rol uit deze positie."
        elif record.cfs_box is not None and record.printer.aantal_cfs is not None:
            blokkade = "Deze CFS-positie wordt beheerd via het aantal CFS-boxen bij de printer."
        geblokkeerd = bool(blokkade)
    elif model is Spoeltype:
        naam = str(record)
        annuleren = terug
        geblokkeerd = False
        uitleg = "De leeggewichten die al op rollen zijn opgeslagen, blijven beschikbaar."
    else:
        geblokkeerd = False
        annuleren = terug
        if model is Aankoop:
            naam = f"{record.leverancier} · {record.datum:%d-%m-%Y}"
            if record.bestelnummer:
                naam += f" · {record.bestelnummer}"
            uitleg = "De aankoop en aankoopregels worden verwijderd. Ontvangen rollen blijven als losse rollen in je collectie. Openstaande rollen worden verwijderd."
            annuleren = f"{terug}#aankoop-{record.pk}"
        elif model is Opdracht:
            naam = str(record)
            uitleg = "De gekoppelde inkoop en het geboekte verbruik blijven bewaard."
            annuleren = reverse("opdracht_detail", args=[record.pk])
        elif model is Proefprint:
            naam = record.code
            uitleg = "De foto’s en vastgelegde printinstellingen van deze proefprint worden ook verwijderd."
        else:
            naam = f"Rol {record.pk} · {record.filament}"
            if record.besteld:
                geblokkeerd = True
                blokkade = "Pas de aankoopregel aan om een bestelde rol te verwijderen."
            elif record.aankoopregel_id:
                uitleg = "De rol verdwijnt uit je collectie. Het oorspronkelijk gekochte aantal blijft in de aankoophistorie staan."

    if request.method == "POST" and not geblokkeerd:
        try:
            with transaction.atomic():
                registreer(request, record, "Verwijderd", momentopname(record))
                if model is Aankoop:
                    _ontkoppel_aankooprollen(Rol.objects.filter(aankoopregel__aankoop=record))
                    record.regels.all().delete()
                elif model is Opdracht:
                    record.verbruik.filter(projectnaam="").update(projectnaam=record.naam)
                    record.verbruik.update(opdracht=None)
                record.delete()
        except ProtectedError:
            geblokkeerd = True
            blokkade = blokkade or "Dit record is inmiddels gekoppeld aan andere gegevens."
        else:
            return redirect(terug)

    return render(request, "verwijderen.html", {
        "soort": soort, "naam": naam, "uitleg": uitleg,
        "blokkade": blokkade if geblokkeerd else "", "annuleren": annuleren,
    }, status=409 if geblokkeerd and request.method == "POST" else 200)


@login_required
def logboek(request):
    pagina = Paginator(Logboekregel.objects.all(), 25).get_page(request.GET.get("pagina"))
    return render(request, "logboek.html", {"pagina": pagina})
