from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import urlencode
from uuid import uuid4

from django import forms
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.paginator import Paginator
from django.db import OperationalError, transaction
from django.db.models import Count, F, Q, Sum, Window
from django.db.models.functions import RowNumber
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.timezone import localdate, now
from django.views.decorators.http import require_http_methods, require_POST

from .kleurplanning import voorraadplan
from .verbruiksboeking import boek_verbruik
from .logboek import momentopname, registreer
from .models import Aankoopregel, AlgemeneInstellingen, Berekening3MF, Filament, Opdracht, OpdrachtFilament, Printer, Rol, Verbruik
from .opslag import scanplek
from .ordernummers import geef_ordernummer
from .stl import materiaalraming
from .tracktrace import VERVOERDERS, controleer_link
from .voorraadplanning import ACTIEVE_STATUSSEN, geraakte_opdrachten, voorraadplanning


def _laatste_prijsregels():
    return Aankoopregel.objects.filter(prijs_per_rol__isnull=False).order_by(
        "-aankoop__datum", "-aankoop_id", "-pk",
    ).select_related("aankoop__leverancier").prefetch_related("aankoop__regels")


def _inkoopprijs_per_kg(regel):
    prijs = regel.inkoopprijs_inclusief_per_kilo if regel else None
    if prijs is None and regel:
        prijs = regel.prijs_per_kilo
    if prijs is None or prijs > Decimal("9999999.99"):
        return None
    return prijs.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _filamentprijzen():
    regels = _laatste_prijsregels().annotate(
        rang=Window(
            expression=RowNumber(),
            partition_by=[F("filament_id"), F("aankoop__valuta")],
            order_by=[F("aankoop__datum").desc(), F("aankoop_id").desc(), F("pk").desc()],
        ),
    ).filter(rang=1)
    prijzen = {}
    for regel in regels:
        prijs = _inkoopprijs_per_kg(regel)
        prijzen.setdefault(str(regel.filament_id), {})[regel.aankoop.valuta] = {
            "prijs": str(prijs) if prijs is not None else None,
            "datum": regel.aankoop.datum.strftime("%d-%m-%Y"),
            "leverancier": regel.aankoop.leverancier.naam,
        }
    return prijzen


class OpdrachtForm(forms.ModelForm):
    project_3mf = forms.ModelChoiceField(
        queryset=Berekening3MF.objects.only("naam"), required=False, label="3MF-project",
    )
    machine_uurtarief = forms.DecimalField(
        label="Machine-uurtarief", min_value=0, decimal_places=2, max_digits=9, required=False,
        help_text="Laat leeg om het tarief van de gekozen printer te gebruiken.",
    )
    prijs_overgenomen = forms.BooleanField(required=False, widget=forms.HiddenInput)
    plan_token = forms.CharField(required=False, widget=forms.HiddenInput, max_length=4096)
    kleurplan_wissen = forms.BooleanField(required=False, label="Opgeslagen STL-kleurplanning wissen")
    datum = forms.DateField(initial=localdate, widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))

    def clean(self):
        gegevens = super().clean()
        printer = gegevens.get("printer")
        if "machine_uurtarief" in gegevens and gegevens["machine_uurtarief"] is None:
            if printer and printer.valuta != gegevens.get("valuta"):
                self.add_error("machine_uurtarief", "Vul een uurtarief in de valuta van de opdracht in.")
            else:
                gegevens["machine_uurtarief"] = printer.kostprijs_per_uur if printer else Decimal("0")
        nieuwe_keuze = not self.instance.pk or bool({"filament", "valuta"} & set(self.changed_data))
        filament, valuta = gegevens.get("filament"), gegevens.get("valuta")
        if filament and valuta and "prijs_per_kg" in gegevens:
            if gegevens.get("prijs_overgenomen") or (nieuwe_keuze and gegevens["prijs_per_kg"] is None):
                regel = _laatste_prijsregels().filter(filament=filament, aankoop__valuta=valuta).first()
                gegevens["prijs_per_kg"] = _inkoopprijs_per_kg(regel)
        return gegevens

    class Meta:
        model = Opdracht
        fields = "__all__"
        widgets = {"leverdatum": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})}
        help_texts = {
            "materiaal_gram": "Totaal voor deze opdracht. Gebruik bij voorkeur de grammen uit je slicer.",
            "prijs_per_kg": "Gebaseerd op de laatste geregistreerde prijs per rol vóór verzending en bestelkorting. Je kunt dit bedrag aanpassen.",
            "overige_kosten": "Bijvoorbeeld arbeid, verpakking, stroom of verzending voor deze opdracht.",
            "verkoopprijs": "Afgesproken totaalprijs in de gekozen valuta. Gebruik dezelfde btw-grondslag als bij de kosten.",
        }


class OpdrachtFilamentForm(forms.ModelForm):
    prijs_overgenomen = forms.BooleanField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = OpdrachtFilament
        fields = ["filament", "gram", "prijs_per_kg"]


class ExtraFilamentFormSet(forms.BaseInlineFormSet):
    def __init__(self, *args, opdracht_form, **kwargs):
        self.opdracht_form = opdracht_form
        super().__init__(*args, **kwargs)

    def clean(self):
        super().clean()
        if self.instance.pk:
            opgeslagen_ids = set(self.get_queryset().values_list("pk", flat=True))
            ingediende_ids = [form.instance.pk for form in self.initial_forms]
            if len(ingediende_ids) != len(opgeslagen_ids) or set(ingediende_ids) != opgeslagen_ids:
                raise forms.ValidationError("De filamentregels zijn gewijzigd. Open de opdracht opnieuw.")
        if any(self.errors):
            return
        gegevens = self.opdracht_form.cleaned_data
        hoofd = gegevens.get("filament")
        gekozen = {hoofd.pk} if hoofd else set()
        valuta = gegevens.get("valuta")
        for form in self.forms:
            rij = form.cleaned_data
            if not rij or rij.get("DELETE"):
                continue
            filament = rij["filament"]
            if filament.pk in gekozen:
                form.add_error("filament", "Dit filament staat al op deze opdracht.")
                continue
            gekozen.add(filament.pk)
            nieuwe_keuze = not form.instance.pk or "filament" in form.changed_data or "valuta" in self.opdracht_form.changed_data
            if valuta and (rij.get("prijs_overgenomen") or (rij["prijs_per_kg"] is None and nieuwe_keuze)):
                regel = _laatste_prijsregels().filter(filament=filament, aankoop__valuta=valuta).first()
                prijs = _inkoopprijs_per_kg(regel)
                rij["prijs_per_kg"] = form.instance.prijs_per_kg = prijs


ExtraFilamenten = forms.inlineformset_factory(
    Opdracht, OpdrachtFilament, form=OpdrachtFilamentForm, formset=ExtraFilamentFormSet,
    extra=0, max_num=24, validate_max=True, absolute_max=48, can_delete=True,
)


class VerbruikForm(forms.Form):
    gram = forms.IntegerField(min_value=1, max_value=2147483647, label="Gebruikt filament (g)",
                              help_text="Vul de af te schrijven grammen filament in, zonder het gewicht van de spoel.")
    opdracht = forms.ModelChoiceField(
        queryset=Opdracht.objects.filter(status__in=(
            *ACTIEVE_STATUSSEN, Opdracht.Status.NABEWERKING,
        )),
        required=False, empty_label="Geen opdracht",
    )
    mislukte_print = forms.BooleanField(required=False, label="Mislukte print",
                                       help_text="Schrijft het verbruik af en telt het apart mee als mislukt bij de opdracht.")
    projectnaam = forms.CharField(max_length=160, required=False, label="Projectnotitie")
    reservering_bevestiging = forms.CharField(required=False, widget=forms.HiddenInput, max_length=8192)
    boekingscode = forms.UUIDField(initial=uuid4, widget=forms.HiddenInput)


class STLForm(forms.Form):
    filament = forms.ModelChoiceField(
        queryset=Filament.objects.all(), required=False, label="Filament uit je collectie",
        empty_label="Geen kleur toewijzen",
    )
    stl = forms.FileField(label="STL-bestand", widget=forms.ClearableFileInput(attrs={"accept": ".stl"}))
    dichtheid = forms.DecimalField(min_value=Decimal("0.01"), max_value=25, initial=Decimal("1.24"),
                                   max_digits=5, decimal_places=2, label="Materiaaldichtheid (g/cm³)")
    vulling = forms.DecimalField(min_value=Decimal("0.01"), max_value=100, initial=100,
                                 max_digits=5, decimal_places=2, label="Effectief gevuld volume (%)",
                                 help_text="Inclusief wanden. Gebruik 100% voor een massieve raming.")
    aantal = forms.IntegerField(min_value=1, max_value=10000, initial=1, label="Aantal exemplaren")

    def clean_stl(self):
        bestand = self.cleaned_data["stl"]
        if bestand is None:
            return None
        if bestand.size > 5_000_000 or not bestand.name.lower().endswith(".stl"):
            raise forms.ValidationError("Kies een STL-bestand van maximaal 5 MB.")
        return bestand


STLOnderdelen = forms.formset_factory(
    STLForm, extra=0, min_num=1, validate_min=True, max_num=12, validate_max=True,
    absolute_max=24, can_delete=True,
)
PLAN_SALT = "spoelboek.stl-kleurplan"


@login_required
def orderboek(request):
    status = request.GET.get("status", "")
    klant = request.GET.get("klant", "")
    zoekterm = request.GET.get("q", "").strip()
    opdrachten = Opdracht.objects.select_related("klant", "printer")
    if klant.isascii() and klant.isdecimal() and len(klant) <= 18:
        opdrachten = opdrachten.filter(klant_id=int(klant))
    if status in Opdracht.Status.values:
        opdrachten = opdrachten.filter(status=status)
    if zoekterm:
        opdrachten = opdrachten.filter(Q(naam__icontains=zoekterm) | Q(ordernummer__icontains=zoekterm))
    bord = request.GET.get("weergave") == "bord"
    kolommen = {}
    if bord:
        _, reserveringen, _ = voorraadplanning()
        kolommen = {naam: [] for naam in (
            "Offerte", "Wacht op filament", "Planning aanvullen", "Gepland", "Klaar om te printen", "Nabewerking",
            "Gereed", "Te verzenden", "Af te halen", "Verzonden", "Geleverd", "Afgehaald", "Geannuleerd",
        )}
        vaste_fases = {
            Opdracht.Status.KLAAR_OM_TE_PRINTEN: "Klaar om te printen",
            Opdracht.Status.NABEWERKING: "Nabewerking",
            Opdracht.Status.OFFERTE: "Offerte", Opdracht.Status.GEREED: "Gereed",
            Opdracht.Status.TE_VERZENDEN: "Te verzenden", Opdracht.Status.AF_TE_HALEN: "Af te halen",
            Opdracht.Status.VERZONDEN: "Verzonden", Opdracht.Status.AFGEHAALD: "Afgehaald",
            Opdracht.Status.GELEVERD: "Geleverd", Opdracht.Status.GEANNULEERD: "Geannuleerd",
        }
        for order in opdrachten.order_by(F("leverdatum").asc(nulls_last=True), "datum", "pk"):
            regels = reserveringen.get(order.pk, [])
            fase = vaste_fases.get(order.status)
            if fase is None:
                if any(regel["tekort"] for regel in regels):
                    fase = "Wacht op filament"
                elif not order.printer_id or not regels or any(regel["onbekend"] for regel in regels):
                    fase = "Planning aanvullen"
                else:
                    fase = "Gepland"
            kolommen[fase].append(order)
    return render(request, "orderboek.html", {
        "opdrachten": opdrachten, "status": status, "statussen": Opdracht.Status.choices,
        "klant": klant, "zoekterm": zoekterm, "bord": bord, "kolommen": kolommen,
        "filters": urlencode({"q": zoekterm, "status": status, "klant": klant}),
    })


def _materiaalvergelijking(opdracht, verbruik):
    regels = {}

    def regel(sleutel, naam):
        return regels.setdefault(sleutel, {"naam": naam, "gepland": None, "onbekend": False,
                                          "geboekt": 0, "mislukt": 0})

    plan = [(opdracht.filament, opdracht.materiaal_gram)] if opdracht.filament_id else []
    plan.extend((extra.filament, extra.gram) for extra in opdracht.extra_filamenten.all())
    for filament, gram in plan:
        rij = regel(filament.pk, str(filament))
        if gram is None:
            rij["onbekend"] = True
        else:
            rij["gepland"] = (rij["gepland"] or 0) + gram
    for boeking in verbruik:
        rij = regel(boeking.filament_id or ("historisch", boeking.filamentnaam), boeking.filamentnaam)
        rij["geboekt"] += boeking.gram
        if boeking.mislukte_print:
            rij["mislukt"] += boeking.gram
    for rij in regels.values():
        gepland = rij["gepland"]
        rij["verschil"] = rij["geboekt"] - gepland if gepland is not None and not rij["onbekend"] else None
    return regels.values()


@login_required
@require_POST
def opdracht_dupliceren(request, pk):
    try:
        with transaction.atomic():
            bron = get_object_or_404(Opdracht.objects.select_for_update(), pk=pk)
            kopie = Opdracht(
                naam=bron.naam,
                datum=localdate(),
                status=Opdracht.Status.OFFERTE,
                klant_id=bron.klant_id,
                project_3mf_id=bron.project_3mf_id,
                printer_id=bron.printer_id,
                valuta=bron.valuta,
                filament_id=bron.filament_id,
                materiaalposities=bron.materiaalposities,
                kleurplan=bron.kleurplan,
                materiaal_gram=bron.materiaal_gram,
                prijs_per_kg=bron.prijs_per_kg,
                printuren=bron.printuren,
                machine_uurtarief=bron.machine_uurtarief,
                overige_kosten=bron.overige_kosten,
                opslag=bron.opslag,
                verkoopprijs=bron.verkoopprijs,
                notities=bron.notities,
            )
            geef_ordernummer(kopie)
            kopie.save()
            OpdrachtFilament.objects.bulk_create(
                OpdrachtFilament(opdracht=kopie, filament_id=regel.filament_id,
                                 gram=regel.gram, prijs_per_kg=regel.prijs_per_kg)
                for regel in bron.extra_filamenten.all()
            )
            registreer(request, kopie, "Toegevoegd")
    except forms.ValidationError as fout:
        return HttpResponse(" ".join(fout.messages), status=409, content_type="text/plain")
    except OperationalError as fout:
        if "locked" not in str(fout).lower():
            raise
        return HttpResponse("Probeer de opdracht opnieuw te dupliceren.", status=409, content_type="text/plain")
    return redirect("opdracht_detail", pk=kopie.pk)


@login_required
def opdracht_detail(request, pk):
    opdracht = get_object_or_404(Opdracht.objects.select_related("filament", "klant", "printer").prefetch_related("verbruik", "extra_filamenten__filament"), pk=pk)
    voorraad = None
    tekort = None
    if opdracht.filament_id:
        voorraad = opdracht.filament.rollen.op_voorraad().aggregate(
            gram=Sum("restgewicht_gram", default=0),
            onbekend=Count("pk", filter=Q(restgewicht_gram__isnull=True)),
        )
        if opdracht.materiaal_gram is not None:
            tekort = max(0, opdracht.materiaal_gram - voorraad["gram"])
    aankopen = opdracht.aankopen.select_related("leverancier").prefetch_related("regels")
    verbruik = list(opdracht.verbruik.all())
    materiaal = opdracht.geboekte_materiaalkosten
    werkelijke_kostprijs = None
    if materiaal is not None and opdracht.werkelijke_printuren is not None:
        overige = opdracht.werkelijke_overige_kosten
        if overige is None:
            overige = opdracht.overige_kosten
        werkelijke_kostprijs = (materiaal + opdracht.werkelijke_printuren * opdracht.machine_uurtarief + overige).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP,
        )
    _, reserveringen, picklijsten = voorraadplanning() if opdracht.status in ACTIEVE_STATUSSEN else ({}, {}, {})
    marge = None
    if opdracht.verkoopprijs is not None and opdracht.geraamde_kostprijs is not None:
        marge = opdracht.verkoopprijs - opdracht.geraamde_kostprijs
    geboekte_marge = None
    if opdracht.verkoopprijs is not None and werkelijke_kostprijs is not None:
        geboekte_marge = opdracht.verkoopprijs - werkelijke_kostprijs
    offerte = opdracht.offerte_bij_akkoord
    vergelijkingsprijs = opdracht.geraamde_kostprijs
    if offerte:
        vergelijkingsprijs = Decimal(offerte["kostprijs"]) if offerte["kostprijs"] is not None and offerte["valuta"] == opdracht.valuta else None
    return render(request, "opdracht.html", {
        "opdracht": opdracht, "verbruik": verbruik, "gram": sum(boeking.gram for boeking in verbruik),
        "materiaal": materiaal, "geboekte_kostprijs": werkelijke_kostprijs,
        "materiaalvergelijking": _materiaalvergelijking(opdracht, verbruik),
        "mislukt_gram": sum(boeking.gram for boeking in verbruik if boeking.mislukte_print),
        "reserveringen": reserveringen.get(pk, []), "picklijst": picklijsten.get(pk, []),
        "reserveert": opdracht.status in ACTIEVE_STATUSSEN,
        "verschil_kostprijs": werkelijke_kostprijs - vergelijkingsprijs
        if werkelijke_kostprijs is not None and vergelijkingsprijs is not None else None,
        "marge": marge, "geboekte_marge": geboekte_marge, "voorraad": voorraad, "tekort": tekort,
        "aankopen": aankopen, "planning": voorraadplan(opdracht.kleurplan),
        "statussen": Opdracht.Status.choices,
    })


def _offerte_momentopname(opdracht):
    def bedrag(waarde):
        return str(waarde) if waarde is not None else None

    regels = [
        {"filament": str(regel.filament), "gram": regel.gram, "prijs_per_kg": bedrag(regel.prijs_per_kg)}
        for regel in opdracht.extra_filamenten.select_related("filament")
    ]
    if opdracht.filament_id:
        regels.insert(0, {"filament": str(opdracht.filament), "gram": opdracht.materiaal_gram,
                          "prijs_per_kg": bedrag(opdracht.prijs_per_kg)})
    return {
        "vastgelegd": now().isoformat(), "nummer": opdracht.ordernummer, "valuta": opdracht.valuta,
        "printuren": bedrag(opdracht.printuren), "uurtarief": bedrag(opdracht.machine_uurtarief),
        "overige_kosten": bedrag(opdracht.overige_kosten), "materiaal": bedrag(opdracht.geraamde_materiaalkosten),
        "kostprijs": bedrag(opdracht.geraamde_kostprijs), "verkoopprijs": bedrag(opdracht.verkoopprijs),
        "regels": regels,
    }


class OpdrachtStatusForm(forms.Form):
    status = forms.ChoiceField(choices=Opdracht.Status.choices)


@login_required
@require_POST
def opdracht_status(request, pk):
    form = OpdrachtStatusForm(request.POST)
    if form.is_valid():
        try:
            with transaction.atomic():
                opdracht = get_object_or_404(Opdracht.objects.select_for_update(), pk=pk)
                status = form.cleaned_data["status"]
                if request.GET.get("werkplaats") == "1" and (opdracht.status, status) not in {
                    (Opdracht.Status.GEREED, Opdracht.Status.TE_VERZENDEN),
                    (Opdracht.Status.GEREED, Opdracht.Status.AF_TE_HALEN),
                    (Opdracht.Status.AF_TE_HALEN, Opdracht.Status.AFGEHAALD),
                    (Opdracht.Status.GEREED, Opdracht.Status.AFGEHAALD),
                    (Opdracht.Status.GEREED, Opdracht.Status.GELEVERD),
                    (Opdracht.Status.VERZONDEN, Opdracht.Status.GELEVERD),
                }:
                    raise forms.ValidationError("De orderstatus is gewijzigd. Open de Werkplaats opnieuw.")
                if opdracht.status != status:
                    voor = momentopname(opdracht)
                    if (opdracht.status == Opdracht.Status.OFFERTE and not opdracht.offerte_bij_akkoord
                            and status != Opdracht.Status.GEANNULEERD):
                        opdracht.offerte_bij_akkoord = _offerte_momentopname(opdracht)
                    opdracht.status = status
                    geef_ordernummer(opdracht)
                    opdracht.save(update_fields=["status", "offerte_bij_akkoord", "ordernummer", "nummer_automatisch"])
                    registreer(request, opdracht, "Bewerkt", voor)
        except forms.ValidationError as fout:
            form.add_error(None, fout)
        except OperationalError as fout:
            if "locked" not in str(fout).lower():
                raise
            form.add_error(None, "Een andere wijziging wordt opgeslagen. Probeer het opnieuw.")
        else:
            if request.GET.get("werkplaats") == "1":
                return redirect("dashboard")
            if request.GET.get("overzicht") == "1":
                filters = {veld: request.GET[veld] for veld in ("q", "status", "klant", "weergave") if veld in request.GET}
                return redirect(f"{reverse('orderboek')}?{urlencode(filters)}")
            return redirect("opdracht_detail", pk=pk)
    return render(request, "formulier.html", {"form": form, "title": "Orderstatus wijzigen"})


class VerzendingForm(forms.ModelForm):
    class Meta:
        model = Opdracht
        fields = ["vervoerder", "trackingcode", "trackinglink"]

        widgets = {"vervoerder": forms.TextInput(attrs={"list": "tracktrace-vervoerders"})}
        help_texts = {
            "trackingcode": "Voor PostNL gebruikt Spoelboek de verzendpostcode van de klant.",
            "trackinglink": "Optioneel. Een eigen link krijgt voorrang.",
        }

    def clean_trackinglink(self):
        return controleer_link(self.cleaned_data["trackinglink"])


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def opdracht_verzending(request, pk):
    opdrachten = Opdracht.objects.select_for_update() if request.method == "POST" else Opdracht.objects.all()
    opdracht = get_object_or_404(opdrachten, pk=pk)
    vanaf_werkplaats = request.GET.get("werkplaats") == "1"
    terug = reverse("dashboard") if vanaf_werkplaats else reverse("opdracht_detail", args=[pk])
    voor = momentopname(opdracht) if request.method == "POST" else None
    form = VerzendingForm(request.POST if request.method == "POST" else None, instance=opdracht)
    if form.is_valid():
        markeren = request.POST.get("actie") == "verzonden"
        if markeren and opdracht.status not in {Opdracht.Status.GEREED, Opdracht.Status.TE_VERZENDEN}:
            form.add_error(None, "Alleen een order met status Gereed of Te verzenden kan als verzonden worden gemarkeerd.")
        else:
            opdracht = form.save(commit=False)
            velden = ["vervoerder", "trackingcode", "trackinglink"]
            if markeren:
                opdracht.status = Opdracht.Status.VERZONDEN
                velden.append("status")
            opdracht.save(update_fields=velden)
            registreer(request, opdracht, "Bewerkt", voor)
            return redirect(terug)
    return render(request, "opdracht_verzending.html", {
        "opdracht": opdracht, "form": form, "terug": terug, "vervoerders": VERVOERDERS,
    })


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def opdracht_form(request, pk=None):
    opdracht = get_object_or_404(Opdracht.objects.select_for_update(), pk=pk) if pk else None
    data = request.POST if request.method == "POST" else None
    voor = momentopname(opdracht) if opdracht and data is not None else None
    oude_configuratie = (opdracht.project_3mf_id, opdracht.printer_id) if opdracht else (None, None)
    offerte_bij_akkoord = (
        _offerte_momentopname(opdracht)
        if opdracht and data is not None and opdracht.status == Opdracht.Status.OFFERTE
        and not opdracht.offerte_bij_akkoord else None
    )
    initial = {}
    if opdracht is None:
        standaard = AlgemeneInstellingen.huidig()
        initial = {
            "klant": request.GET.get("klant"),
            "project_3mf": request.GET.get("project"),
            "printer": request.GET.get("printer") or standaard.standaard_printer_id,
            "machine_uurtarief": None,
            "valuta": standaard.valuta,
            "overige_kosten": standaard.overige_kosten,
            "opslag": standaard.opslag,
        }
    gram = request.GET.get("gram", "")
    if gram.isascii() and gram.isdecimal() and len(gram) <= 10 and int(gram) <= 2147483647:
        initial["materiaal_gram"] = int(gram)
    token = data.get("plan_token", "") if data is not None else request.GET.get("plan", "")
    nieuw_plan = []
    planfout = False
    if token:
        try:
            gegevens = signing.loads(token, salt=PLAN_SALT, max_age=86400)
            if gegevens["gebruiker"] != request.user.pk or gegevens["opdracht"] != pk:
                raise signing.BadSignature
        except signing.BadSignature:
            planfout = True
        else:
            regels = gegevens["kleurplan"]
            varianten = Filament.objects.in_bulk(regel["filament"] for regel in regels)
            if len(varianten) != len(regels):
                planfout = True
            else:
                nieuw_plan = [dict(regel, naam=str(varianten[regel["filament"]])) for regel in regels]
                totaal = gegevens.get("materiaal_gram", sum(regel["gram"] for regel in nieuw_plan))
                initial.update(plan_token=token, materiaal_gram=totaal)
                initial["filament"] = nieuw_plan[0]["filament"] if len(nieuw_plan) == 1 else None

    form = OpdrachtForm(data, instance=opdracht, initial=initial)
    if not opdracht or not opdracht.kleurplan:
        form.fields.pop("kleurplan_wissen")
    geldig = form.is_valid()
    heeft_extra_post = data is not None and "kleuren-TOTAL_FORMS" in data
    extra = ExtraFilamenten(
        data if heeft_extra_post else None, prefix="kleuren", instance=form.instance, opdracht_form=form,
    )
    if planfout:
        if data is not None:
            form.add_error("plan_token", "De STL-raming is niet meer beschikbaar. Bereken de raming opnieuw.")
    elif geldig and (not heeft_extra_post or extra.is_valid()):
        opdracht = form.save(commit=False)
        if form.cleaned_data.get("kleurplan_wissen"):
            opdracht.kleurplan = []
        elif nieuw_plan:
            opdracht.kleurplan = nieuw_plan
        vorig_nummer = opdracht.ordernummer
        try:
            with transaction.atomic():
                if offerte_bij_akkoord and opdracht.status not in {Opdracht.Status.OFFERTE, Opdracht.Status.GEANNULEERD}:
                    opdracht.offerte_bij_akkoord = offerte_bij_akkoord
                if oude_configuratie != (opdracht.project_3mf_id, opdracht.printer_id):
                    opdracht.materiaalposities = {}
                geef_ordernummer(opdracht)
                opdracht.save()
                if heeft_extra_post:
                    extra.save()
                kleuren = list(opdracht.extra_filamenten.values_list("filament_id", flat=True))
                if opdracht.filament_id:
                    kleuren.append(opdracht.filament_id)
                opdracht.vaste_rollen.exclude(filament_id__in=kleuren).delete()
                registreer(request, opdracht, "Bewerkt" if pk else "Toegevoegd", voor)
        except forms.ValidationError as fout:
            form.add_error(None, fout)
        except OperationalError as fout:
            if "locked" not in str(fout).lower():
                raise
            form.add_error(None, "Een andere wijziging wordt opgeslagen. Probeer het opnieuw.")
        else:
            return redirect("opdracht_detail", pk=opdracht.pk)
        opdracht.pk = pk
        opdracht.ordernummer = vorig_nummer
    calculator = reverse("stl_calculator") + (f"?opdracht={pk}" if pk else "")
    return render(request, "opdracht_form.html", {
        "form": form, "opdracht": opdracht, "calculator": calculator,
        "nieuw_plan": nieuw_plan, "planfout": planfout, "extra": extra,
        "filamentprijzen": _filamentprijzen(),
        "printertarieven": {str(printer.pk): {"tarief": str(printer.kostprijs_per_uur), "valuta": printer.valuta}
                           for printer in Printer.objects.all()},
    })


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def verbruik_boeken(request, pk):
    rollen = Rol.objects.select_related("filament", "aankoopregel__aankoop")
    if request.method == "POST":
        rollen = rollen.select_for_update(of=("self",))
    rol = get_object_or_404(rollen, pk=pk)
    data = request.POST if request.method == "POST" else None
    form = VerbruikForm(data, initial={"opdracht": request.GET.get("opdracht")})
    geraakt = []
    bevestiging = ""
    if form.is_valid():
        invoer = form.cleaned_data
        bestaand = rol.verbruik.filter(boekingscode=invoer["boekingscode"]).first()
        if bestaand:
            return redirect("verbruik_boeken", pk=rol.pk)
        gram = invoer["gram"]
        rest = rol.restgewicht_gram
        if rol.besteld:
            form.add_error("gram", "Deze rol is nog niet binnen. Registreer eerst de ontvangst bij de aankoopregel.")
        elif rol.op or rol.gearchiveerd:
            form.add_error("gram", "Deze rol is leeg of gearchiveerd. Pas de rolstatus aan als de rol weer beschikbaar is.")
        elif rest is not None and gram > rest:
            form.add_error("gram", "Het verbruik is hoger dan het geregistreerde restgewicht.")
        elif Verbruik.objects.filter(boekingscode=invoer["boekingscode"]).exists():
            form.add_error(None, "Deze boekingscode is al gebruikt. Open het formulier opnieuw.")
        else:
            geraakt = geraakte_opdrachten(rol, invoer)
            controle = [request.user.pk, rol.pk, str(invoer["boekingscode"]), gram,
                        invoer["opdracht"].pk if invoer["opdracht"] else None, invoer["mislukte_print"],
                        [[order.pk, tekort] for order, tekort in geraakt]]
            try:
                bevestigd = signing.loads(invoer["reservering_bevestiging"], salt="voorraadwaarschuwing", max_age=900)
            except signing.BadSignature:
                bevestigd = None
            if geraakt and bevestigd != controle:
                bevestiging = signing.dumps(controle, salt="voorraadwaarschuwing", compress=True)
            else:
                boek_verbruik(request, rol, gram=gram, opdracht=invoer["opdracht"],
                               mislukte_print=invoer["mislukte_print"], projectnaam=invoer["projectnaam"],
                               boekingscode=invoer["boekingscode"])
                return redirect("verbruik_boeken", pk=rol.pk)

    return render(request, "verbruik.html", {
        "form": form, "rol": rol,
        "boekingen": Paginator(rol.verbruik.select_related("opdracht"), 25).get_page(request.GET.get("boekingen")),
        "scanplek": scanplek(request), "geraakt": geraakt, "bevestiging": bevestiging,
    })


@login_required
@require_http_methods(["GET", "POST"])
def stl_calculator(request):
    data = request.POST if request.method == "POST" else None
    onderdelen = STLOnderdelen(data, request.FILES if data is not None else None)
    opdracht_pk = request.GET.get("opdracht", "")
    opdracht = None
    if opdracht_pk.isascii() and opdracht_pk.isdecimal() and len(opdracht_pk) <= 18:
        opdracht = get_object_or_404(Opdracht, pk=int(opdracht_pk))
    resultaat = None
    if onderdelen.is_valid():
        actief = [form for form in onderdelen.forms if not form.cleaned_data.get("DELETE") and form.cleaned_data]
        ramingen = []
        per_kleur = {}
        for form in actief:
            invoer = form.cleaned_data
            variant = invoer["filament"]
            if len(actief) > 1 and not variant:
                form.add_error("filament", "Kies voor elk onderdeel een filament.")
                continue
            bestand = invoer["stl"]
            try:
                volume, gram = materiaalraming(bestand, invoer["dichtheid"], invoer["vulling"], invoer["aantal"])
            except ValueError as fout:
                form.add_error("stl", str(fout))
                continue
            ramingen.append({"naam": bestand.name, "volume": volume, "gram": gram, "variant": variant})
            if variant:
                rij = per_kleur.setdefault(variant.pk, {"filament": variant.pk, "naam": str(variant), "gram": 0})
                rij["gram"] += gram
        if len(ramingen) == len(actief):
            gram = sum(raming["gram"] for raming in ramingen)
            if gram > 2147483647:
                actief[0].add_error(None, "Het totale gewicht valt buiten het bereik van een opdracht.")
            else:
                url = reverse("opdracht_bewerken", args=[opdracht.pk]) if opdracht else reverse("opdracht_nieuw")
                kleurplan = list(per_kleur.values())
                parameters = {"gram": gram}
                if kleurplan:
                    parameters["plan"] = signing.dumps({
                        "gebruiker": request.user.pk, "opdracht": opdracht.pk if opdracht else None,
                        "kleurplan": [{"filament": rij["filament"], "gram": rij["gram"]} for rij in kleurplan],
                    }, salt=PLAN_SALT, compress=True)
                resultaat = {
                    "ramingen": ramingen, "gram": gram, "url": f"{url}?{urlencode(parameters)}",
                    "planning": voorraadplan(kleurplan),
                }
    return render(request, "stl.html", {"onderdelen": onderdelen, "resultaat": resultaat, "opdracht": opdracht})
