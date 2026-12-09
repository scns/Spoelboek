from django.contrib.auth.decorators import login_required
from django.db.models import F, Sum
from django.shortcuts import render

from .models import Aankoopregel, Opdracht
from .voorraadplanning import ACTIEVE_STATUSSEN, inkoopvoorstel, voorraadplanning


@login_required
def dashboard(request):
    kleuren, reserveringen, _ = voorraadplanning()
    groep = {"gepland": [], "tekort": [], "controleren": []}
    opdrachten = Opdracht.objects.select_related(
        "printer", "klant",
    ).order_by(F("leverdatum").asc(nulls_last=True), "datum", "pk")
    for opdracht in opdrachten.filter(status__in=ACTIEVE_STATUSSEN):
        regels = reserveringen.get(opdracht.pk, [])
        if any(regel["tekort"] for regel in regels):
            groep["tekort"].append(opdracht)
        elif not opdracht.printer_id or not regels or any(regel["onbekend"] for regel in regels):
            groep["controleren"].append(opdracht)
        elif opdracht.status == Opdracht.Status.GEPLAND:
            groep["gepland"].append(opdracht)
    onderweg = Aankoopregel.objects.filter(binnen=False).values(
        "aankoop_id", "aankoop__leverancier__naam", "aankoop__bestelnummer", "aankoop__verwachte_leverdatum",
    ).annotate(rollen=Sum("aantal")).order_by(F("aankoop__verwachte_leverdatum").asc(nulls_last=True), "aankoop_id")
    inkoop = [regel for regel in inkoopvoorstel(kleuren) if regel["bijbestellen"] > 0]
    return render(request, "werkplaats.html", {
        **groep,
        "offertes": opdrachten.filter(status=Opdracht.Status.OFFERTE).order_by("-datum", "-pk"),
        "klaar": opdrachten.filter(status=Opdracht.Status.KLAAR_OM_TE_PRINTEN),
        "nabewerking": opdrachten.filter(status=Opdracht.Status.NABEWERKING),
        "gereed": opdrachten.filter(status=Opdracht.Status.GEREED),
        "te_verzenden": opdrachten.filter(status=Opdracht.Status.TE_VERZENDEN),
        "af_te_halen": opdrachten.filter(status=Opdracht.Status.AF_TE_HALEN),
        "verzonden": opdrachten.filter(status=Opdracht.Status.VERZONDEN),
        "leveringen": onderweg, "inkoop": inkoop,
    })
