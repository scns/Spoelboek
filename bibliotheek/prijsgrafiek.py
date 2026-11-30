from collections import defaultdict
from decimal import Decimal


def prijsgrafieken(regels):
    per_valuta = defaultdict(list)
    for regel in regels:
        if regel.prijs_per_rol is not None:
            per_valuta[regel.aankoop.valuta].append(regel)

    grafieken = []
    for valuta, reeks in sorted(per_valuta.items()):
        if len({regel.aankoop_id for regel in reeks}) < 2:
            continue

        reeks.sort(key=lambda regel: (regel.aankoop.datum, regel.pk))
        begin = reeks[0].aankoop.datum
        einde = reeks[-1].aankoop.datum
        dagen = (einde - begin).days
        laag = min(regel.prijs_per_rol for regel in reeks)
        hoog = max(regel.prijs_per_rol for regel in reeks)
        if laag == hoog:
            laag = max(Decimal("0"), laag - Decimal("1"))
            hoog += Decimal("1")

        punten = []
        for regel in reeks:
            datum = regel.aankoop.datum
            x = 96 + round(300 * (datum - begin).days / dagen) if dagen else 246
            y = 140 - round(120 * (regel.prijs_per_rol - laag) / (hoog - laag))
            punten.append({"x": x, "y": y, "regel": regel})

        grafieken.append({
            "valuta": valuta, "punten": punten, "laag": laag, "hoog": hoog,
            "begin": begin, "einde": einde,
            "lijn": len({regel.aankoop.datum for regel in reeks}) == len(reeks),
        })
    return grafieken
