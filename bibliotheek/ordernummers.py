import re

from django.core.exceptions import ValidationError
from django.db.models import F

from .models import Opdracht, OpdrachtNummerReeks


def geef_ordernummer(opdracht):
    """Ken een nummer toe binnen dezelfde transactie als het opslaan van de opdracht."""
    prefix = "OFF" if opdracht.status == Opdracht.Status.OFFERTE else "ORD"
    if opdracht.ordernummer:
        match = re.fullmatch(r"(?:OFF|ORD)-([0-9]{6}-[0-9]{4})", opdracht.ordernummer, flags=re.IGNORECASE)
        if match and opdracht.status != Opdracht.Status.GEANNULEERD:
            opdracht.ordernummer = f"{prefix}-{match[1]}"
        return

    reeks = opdracht.datum.strftime("%Y%m")
    teller, _ = OpdrachtNummerReeks.objects.get_or_create(reeks=reeks)
    if not OpdrachtNummerReeks.objects.filter(pk=reeks, laatst__lt=9999).update(laatst=F("laatst") + 1):
        raise ValidationError(f"Alle nummers voor {reeks} zijn al uitgegeven.")
    teller.refresh_from_db(fields=["laatst"])
    opdracht.ordernummer = f"{prefix}-{reeks}-{teller.laatst:04d}"
    opdracht.nummer_automatisch = True
