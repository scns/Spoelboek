import csv

from django.http import HttpResponse
from django.utils.timezone import localtime


def _csv(naam, kop, rijen):
    bestand = HttpResponse("\ufeff", content_type="text/csv; charset=utf-8")
    bestand["Content-Disposition"] = f'attachment; filename="{naam}.csv"'
    schrijver = csv.writer(bestand, delimiter=";")
    schrijver.writerow(kop)
    for rij in rijen:
        schrijver.writerow(
            "'" + veld if isinstance(veld, str) and veld.lstrip().startswith(("=", "+", "-", "@")) else veld
            for veld in rij
        )
    return bestand


def rollen(lijst):
    return _csv("spoelboek-rollen", ["Rol", "Filament", "Barcode", "Batch", "Netto restgewicht (g)", "Status", "Gebruik", "Opslagplek"], (
        (rol.pk, str(rol.filament), rol.filament.barcode, rol.batch, rol.restgewicht_gram,
         "Besteld" if rol.besteld else "Op" if rol.op else "Op voorraad", rol.gebruiksstatus,
         str(getattr(rol, "opslagplek", None) or getattr(rol, "printerpositie", None) or ""))
        for rol in lijst.iterator()
    ))


def verbruik(lijst):
    return _csv("spoelboek-verbruik", ["Datum", "Rol", "Filament", "Opdracht", "Gram", "Kosten", "Valuta", "Mislukte print"], (
        (localtime(boeking.tijdstip).isoformat(), boeking.rolnummer, boeking.filamentnaam,
         (boeking.opdracht.ordernummer or boeking.opdracht.naam) if boeking.opdracht else "",
         boeking.gram, boeking.kosten, boeking.valuta, "Ja" if boeking.mislukte_print else "Nee")
        for boeking in lijst.select_related("opdracht").iterator()
    ))


def aankopen(lijst, kleur):
    return _csv("spoelboek-aankopen", ["Datum", "Leverancier", "Bestelnummer", "Filament", "Aantal", "Gram per rol", "Prijs per rol", "Valuta", "Binnen"], (
        (aankoop.datum.isoformat(), aankoop.leverancier.naam, aankoop.bestelnummer, str(regel.filament),
         regel.aantal, regel.gewicht_gram, regel.prijs_per_rol, aankoop.valuta, "Ja" if regel.binnen else "Nee")
        for aankoop in lijst.iterator(chunk_size=200) for regel in aankoop.regels.all()
        if kleur is None or regel.filament_id == kleur
    ))
