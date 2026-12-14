from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db.models import Count, F, Q, Sum
from django.shortcuts import render
from django.utils.timezone import localdate

from .models import Aankoop, Opdracht, Rol, Verbruik
from .voorraadplanning import ACTIEVE_STATUSSEN, inkoopvoorstel, voorraadplanning


@login_required
def dashboard(request):
    kleuren, reserveringen, _ = voorraadplanning()
    groep = {"tekort": [], "controleren": []}
    opdrachten = Opdracht.objects.select_related(
        "printer", "klant",
    ).order_by(F("leverdatum").asc(nulls_last=True), "datum", "pk")
    for opdracht in opdrachten.filter(status__in=ACTIEVE_STATUSSEN):
        regels = reserveringen.get(opdracht.pk, [])
        if any(regel["tekort"] for regel in regels):
            groep["tekort"].append(opdracht)
        elif not opdracht.printer_id or not regels or any(regel["onbekend"] for regel in regels):
            groep["controleren"].append(opdracht)
    vandaag = localdate()
    voorraad = Rol.objects.op_voorraad().filter(
        Q(restgewicht_gram__gt=0) | Q(restgewicht_gram__isnull=True),
    ).aggregate(
        gram=Sum("restgewicht_gram", default=0),
        rollen=Count("pk"),
        kleuren=Count("filament_id", distinct=True),
        zonder_gewicht=Count("pk", filter=Q(restgewicht_gram__isnull=True)),
    )
    voorraad["kg"] = Decimal(voorraad["gram"]) / 1000
    verbruik_maand = Verbruik.objects.filter(
        tijdstip__year=vandaag.year, tijdstip__month=vandaag.month,
    ).aggregate(gram=Sum("gram", default=0))["gram"]
    onderweg = list(Aankoop.objects.select_related("leverancier")
                    .annotate(rollen_onderweg=Sum("regels__aantal", filter=Q(regels__binnen=False)))
                    .filter(rollen_onderweg__gt=0)
                    .order_by(F("verwachte_leverdatum").asc(nulls_last=True), "pk"))
    leveringen_vandaag = sum(levering.verwachte_leverdatum == vandaag for levering in onderweg)
    leveringen_te_laat = sum(
        levering.verwachte_leverdatum is not None and levering.verwachte_leverdatum < vandaag
        for levering in onderweg
    )
    inkoop = [regel for regel in inkoopvoorstel(kleuren) if regel["bijbestellen"] > 0]
    return render(request, "werkplaats.html", {
        **groep,
        "voorraad": voorraad, "verbruik_maand_kg": Decimal(verbruik_maand) / 1000,
        "offertes": opdrachten.filter(status=Opdracht.Status.OFFERTE).order_by("-datum", "-pk"),
        "openstaand": opdrachten.filter(status=Opdracht.Status.OPENSTAAND),
        "gepland": opdrachten.filter(status=Opdracht.Status.GEPLAND),
        "geannuleerd": opdrachten.filter(status=Opdracht.Status.GEANNULEERD),
        "printen": opdrachten.filter(status=Opdracht.Status.PRINTEN),
        "klaar": opdrachten.filter(status=Opdracht.Status.KLAAR_OM_TE_PRINTEN),
        "nabewerking": opdrachten.filter(status=Opdracht.Status.NABEWERKING),
        "gereed": opdrachten.filter(status=Opdracht.Status.GEREED),
        "te_verzenden": opdrachten.filter(status=Opdracht.Status.TE_VERZENDEN),
        "af_te_halen": opdrachten.filter(status=Opdracht.Status.AF_TE_HALEN),
        "verzonden": opdrachten.filter(status=Opdracht.Status.VERZONDEN),
        "leveringen": onderweg, "leveringen_vandaag": leveringen_vandaag,
        "leveringen_te_laat": leveringen_te_laat, "vandaag": vandaag, "inkoop": inkoop,
    })
