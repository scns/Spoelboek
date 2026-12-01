from itertools import islice

from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from .models import Logboekregel, Rol


def handmatige_gewichten(rol):
    regels = Logboekregel.objects.filter(
        record__startswith=f"Rol #{rol.pk} · ", actie__in=["Toegevoegd", "Bewerkt", "Verbruik gecorrigeerd"],
    ).iterator()
    for regel in regels:
        for wijziging in regel.wijzigingen:
            if wijziging["veld"] == "Restgewicht gram":
                waarde = wijziging["na"]
                bron = "Verbruik gecorrigeerd" if regel.actie == "Verbruik gecorrigeerd" else "Handmatig vastgelegd"
                yield regel.tijdstip, int(waarde) if waarde else None, bron


@login_required
def geschiedenis(request, pk):
    rol = get_object_or_404(Rol.objects.select_related("filament"), pk=pk)
    metingen = list(islice(handmatige_gewichten(rol), 100))
    metingen.extend(
        (boeking.tijdstip, boeking.restgewicht_na, "Berekend na verbruik")
        for boeking in rol.verbruik.filter(verplaatst_op__isnull=True)[:100]
    )
    metingen.sort(key=lambda meting: meting[0], reverse=True)
    metingen = metingen[:100]
    maximum = max((gewicht for _, gewicht, _ in metingen if gewicht is not None), default=0)
    return render(request, "rolgeschiedenis.html", {"rol": rol, "metingen": metingen, "maximum": max(1, maximum)})
