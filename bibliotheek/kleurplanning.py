from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from .models import Filament, Rol


def rolkosten(rol, gram):
    regel = rol.aankoopregel
    if regel and regel.gewicht_gram and regel.prijs_per_rol is not None:
        prijs = regel.inkoopprijs_inclusief_per_rol
        if prijs is None:
            prijs = regel.prijs_per_rol
        kosten = (prijs * gram / regel.gewicht_gram).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP,
        )
        return kosten, regel.aankoop.valuta
    return None, ""


def voorraadplan(kleurplan):
    ids = [regel["filament"] for regel in kleurplan]
    varianten = Filament.objects.in_bulk(ids)
    per_variant = defaultdict(list)
    voorraad = Rol.objects.op_voorraad().filter(filament_id__in=ids).select_related(
        "aankoopregel__aankoop",
    ).order_by("restgewicht_gram", "pk")
    for rol in voorraad:
        per_variant[rol.filament_id].append(rol)

    planning = []
    for regel in kleurplan:
        variant = varianten.get(regel["filament"])
        rollen = per_variant[regel["filament"]]
        bekend = sum(rol.restgewicht_gram or 0 for rol in rollen)
        onbekend = sum(rol.restgewicht_gram is None for rol in rollen)
        resterend = regel["gram"]
        voorstel = []
        for rol in rollen:
            gram = min(resterend, rol.restgewicht_gram or 0)
            if gram:
                kosten, valuta = rolkosten(rol, gram)
                voorstel.append({"rol": rol, "gram": gram, "kosten": kosten, "valuta": valuta})
                resterend -= gram
            if not resterend:
                break
        planning.append({
            **regel, "variant": variant, "bekend": bekend, "onbekend": onbekend,
            "tekort": resterend, "rollen": voorstel,
        })
    return planning
