import re

from django.db.models import Case, CharField, F, Q, Value, When
from django.db.models.functions import Cast, Concat, Coalesce, NullIf

from .models import Opslagplek


def _tweecijferig(veld):
    tekst = Cast(veld, CharField())
    return Case(When(**{f"{veld}__lt": 10}, then=Concat(Value("0"), tekst)), default=tekst)


def zoek_vakken(zoekterm):
    volledig = re.fullmatch(r"([A-Z0-9]+)-R([0-9]{1,2})-P([0-9]{1,2})", zoekterm, re.IGNORECASE)
    vakcode = f"{volledig[1]}-R{int(volledig[2]):02d}-P{int(volledig[3]):02d}" if volledig else zoekterm
    return Opslagplek.objects.alias(
        zoekcode=Concat(
            Coalesce(NullIf(F("locatie__locatiecode"), Value("")), Concat(Value("K"), _tweecijferig("locatie_id"))),
            Value("-R"), _tweecijferig("rij"), Value("-P"), _tweecijferig("plaats"),
        ),
    ).filter(Q(zoekcode__icontains=vakcode) | Q(locatie__naam__icontains=zoekterm))
