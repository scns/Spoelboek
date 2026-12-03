from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP


def _bedragen(aankoop, regels, selectie):
    if len(selectie) == len(regels):
        return (aankoop.filamentbedrag, aankoop.verzending or 0,
                aankoop.kortingsbedrag or 0, aankoop.prijzen_ontbreken)

    filament = sum(regel.aantal * regel.prijs_per_rol for regel in selectie if regel.prijs_per_rol is not None)
    if aankoop.prijzen_ontbreken:
        return filament, 0, 0, True

    orderbedrag = aankoop.filamentbedrag
    aandeel = (
        filament / orderbedrag if orderbedrag
        else Decimal(sum(regel.aantal for regel in selectie)) / sum(regel.aantal for regel in regels)
    )
    cent = Decimal("0.01")
    verzending = ((aankoop.verzending or 0) * aandeel).quantize(cent, rounding=ROUND_HALF_UP)
    korting = ((aankoop.kortingsbedrag or 0) * aandeel).quantize(cent, rounding=ROUND_HALF_UP)
    return filament, verzending, korting, False


def _grafiek(waarden):
    links = min(0, *waarden.values())
    rechts = max(0, *waarden.values())
    bereik = rechts - links
    nul = round((-links / bereik) * 100) if bereik else 0
    return [
        {
            "label": label, "bedrag": bedrag, "negatief": bedrag < 0, "nul": nul,
            "breedte": round(abs(bedrag) / bereik * 100) if bereik else 0,
        }
        for label, bedrag in waarden.items()
    ]


def overzicht(aankopen, variant=None, materiaal="", kleur=""):
    bedragen = {}
    onvolledig = []
    gericht = bool(variant or materiaal or kleur)
    for aankoop in aankopen:
        regels = list(aankoop.regels.all())
        selectie = [
            regel for regel in regels
            if (not variant or regel.filament_id == variant.pk)
            and (not materiaal or regel.filament.materiaal == materiaal)
            and (not kleur or regel.filament.kleur == kleur)
        ]
        if gericht and not selectie:
            continue

        filament, verzending, korting, onvolledig_bedrag = _bedragen(aankoop, regels, selectie)
        netto = filament + verzending - korting
        totaal = bedragen.setdefault(aankoop.valuta, {
            "filament": 0, "verzending": 0, "korting": 0, "totaal": 0,
            "aantal": 0, "ontbrekend": 0, "maanden": defaultdict(int), "leveranciers": defaultdict(int),
        })
        totaal["filament"] += filament
        totaal["verzending"] += verzending
        totaal["korting"] += korting
        totaal["totaal"] += netto
        totaal["aantal"] += 1
        totaal["maanden"][aankoop.datum.replace(day=1)] += netto
        totaal["leveranciers"][aankoop.leverancier.naam] += netto
        if onvolledig_bedrag:
            totaal["ontbrekend"] += 1
            onvolledig.append(aankoop)

    for totaal in bedragen.values():
        totaal["maanden"] = _grafiek(dict(sorted(totaal["maanden"].items())))
        totaal["leveranciers"] = _grafiek(dict(sorted(
            totaal["leveranciers"].items(), key=lambda item: (-item[1], item[0].casefold()),
        )))
    return sorted(bedragen.items()), onvolledig



def verkoopoverzicht(opdrachten):
    bedragen = {}
    regels = []
    for opdracht in opdrachten:
        werkelijk = opdracht.geboekte_materiaalkosten
        kosten = werkelijk + opdracht.bijkomende_kosten if werkelijk is not None else opdracht.geraamde_kostprijs
        bron = "Geboekt" if werkelijk is not None else "Geraamd" if kosten is not None else ""
        prijs = opdracht.verkoopprijs
        marge = prijs - kosten if prijs is not None and kosten is not None else None
        regels.append({"opdracht": opdracht, "kosten": kosten, "bron": bron, "marge": marge})

        if opdracht.status == opdracht.Status.GEANNULEERD:
            continue
        totaal = bedragen.setdefault(opdracht.valuta, {
            "omzet": 0, "open": 0, "kosten": 0, "marge": 0,
            "zonder_verkoopprijs": 0, "zonder_marge": 0, "met_marge": 0, "geraamd": 0,
        })
        if opdracht.status not in {opdracht.Status.GELEVERD, opdracht.Status.AFGEHAALD}:
            totaal["open"] += prijs or 0
            continue
        if prijs is None:
            totaal["zonder_verkoopprijs"] += 1
        else:
            totaal["omzet"] += prijs
        if marge is None:
            totaal["zonder_marge"] += 1
        else:
            totaal["met_marge"] += 1
            totaal["kosten"] += kosten
            totaal["marge"] += marge
            totaal["geraamd"] += bron == "Geraamd"
    return sorted(bedragen.items()), regels
