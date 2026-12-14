from collections import defaultdict
from datetime import date
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, render

from .models import Aankoopregel, AlgemeneInstellingen, Filament, Opdracht, Rol


ACTIEVE_STATUSSEN = (Opdracht.Status.GEPLAND, Opdracht.Status.KLAAR_OM_TE_PRINTEN, Opdracht.Status.PRINTEN)


@transaction.atomic
def voorraadplanning(verbruik=None):
    """Verdeel bekend restgewicht in volgorde van leverdatum en opdracht."""
    kleuren = defaultdict(lambda: {"fysiek": 0, "gereserveerd": 0, "vrij": 0, "tekort": 0,
                                    "onderweg": 0, "onbekend": 0, "onderweg_onbekend": 0, "vast_tekort": 0})
    voorraadrollen = defaultdict(list)
    picklijsten = defaultdict(list)
    opdrachten = defaultdict(list)
    rollen_op_id = {}
    aanvragen = []
    for rol in Rol.objects.select_related("filament", "aankoopregel", "opslagplek__locatie", "printerpositie__printer").order_by("pk"):
        if rol.gearchiveerd:
            continue
        kleur = kleuren[rol.filament_id]
        restgewicht = rol.restgewicht_gram
        if verbruik and rol.pk == verbruik["rol"] and restgewicht is not None:
            restgewicht = max(0, restgewicht - verbruik["gram"])
        if rol.besteld:
            gewicht = rol.restgewicht_gram
            if gewicht is None:
                gewicht = rol.aankoopregel.gewicht_gram
            if gewicht is None:
                kleur["onderweg_onbekend"] += 1
            else:
                kleur["onderweg"] += gewicht
        elif not rol.op:
            if restgewicht is None:
                kleur["onbekend"] += 1
            elif restgewicht > 0:
                kleur["fysiek"] += restgewicht
                gewicht = [rol, restgewicht]
                voorraadrollen[rol.filament_id].append(gewicht)
                rollen_op_id[rol.pk] = gewicht

    open_orders = Opdracht.objects.filter(status__in=ACTIEVE_STATUSSEN).select_related("filament").prefetch_related(
        "extra_filamenten__filament", "verbruik__rol", "vaste_rollen__rol",
    )
    for order in sorted(open_orders, key=lambda order: (order.leverdatum is None, order.leverdatum or order.datum, order.datum, order.pk)):
        regels = [(regel.filament, regel.gram) for regel in order.extra_filamenten.all()]
        if order.filament_id:
            regels.insert(0, (order.filament, order.materiaal_gram))
        gebruikt = defaultdict(int)
        for boeking in order.verbruik.all():
            filament_id = boeking.filament_id or (boeking.rol.filament_id if boeking.rol_id else None)
            if not boeking.mislukte_print:
                gebruikt[filament_id] += boeking.gram
        if verbruik and order.pk == verbruik["opdracht"] and not verbruik["mislukt"]:
            gebruikt[verbruik["filament"]] += verbruik["gram"]
        per_kleur = defaultdict(list)
        for filament, gram in regels:
            per_kleur[filament].append(gram)
        vaste_rollen = {vast.filament_id: vast for vast in order.vaste_rollen.all()}
        for filament, gewichten in per_kleur.items():
            vraag = max(0, sum(gram or 0 for gram in gewichten) - gebruikt[filament.pk])
            aanvragen.append((order.pk, filament, vraag, None in gewichten, vaste_rollen.get(filament.pk)))

    # De sortering houdt de levervolgorde binnen de vaste en automatische aanvragen gelijk.
    voorkeur = AlgemeneInstellingen.huidig().rolvoorkeur
    for order_pk, filament, vraag, onbekend, vast in sorted(aanvragen, key=lambda aanvraag: aanvraag[4] is None):
        kleur = kleuren[filament.pk]
        ontbreekt = vraag
        if vast:
            gewicht = rollen_op_id.get(vast.rol_id)
            if gewicht and gewicht[0].filament_id == filament.pk:
                rol, vrij = gewicht
                gereserveerd = min(vraag, vrij)
                if gereserveerd:
                    picklijsten[order_pk].append((rol, gereserveerd))
                    gewicht[1] -= gereserveerd
                    ontbreekt -= gereserveerd
        else:
            rollen = [gewicht for gewicht in voorraadrollen[filament.pk] if gewicht[1]]
            if voorkeur == AlgemeneInstellingen.Rolvoorkeur.OUDSTE:
                rollen.sort(key=lambda gewicht: (gewicht[0].geopend_op or date.max, gewicht[0].pk))
            elif voorkeur == AlgemeneInstellingen.Rolvoorkeur.KLEINSTE:
                rollen.sort(key=lambda gewicht: (gewicht[1], gewicht[0].pk))
            passende_rol = next((gewicht for gewicht in rollen if gewicht[1] >= vraag), None)
            for gewicht in [passende_rol] if passende_rol else rollen:
                if not ontbreekt:
                    break
                rol, vrij = gewicht
                toewijzing = min(ontbreekt, vrij)
                picklijsten[order_pk].append((rol, toewijzing))
                gewicht[1] -= toewijzing
                ontbreekt -= toewijzing
        kleur["gereserveerd"] += vraag - ontbreekt
        kleur["tekort"] += ontbreekt
        if vast:
            kleur["vast_tekort"] += ontbreekt
        opdrachten[order_pk].append({
            "filament": filament, "vraag": vraag, "gereserveerd": vraag - ontbreekt,
            "tekort": ontbreekt, "onbekend": onbekend, "vast": vast,
        })

    minima = dict(Filament.objects.filter(minimumvoorraad_gram__gt=0).values_list("pk", "minimumvoorraad_gram"))
    for pk in minima:
        kleuren[pk]
    for pk, kleur in kleuren.items():
        kleur["vrij"] = kleur["fysiek"] - kleur["gereserveerd"]
        kleur["minimum"] = minima.get(pk, 0)
        kleur["onder_minimum"] = max(0, kleur["minimum"] - kleur["vrij"])
    return kleuren, opdrachten, picklijsten


def reserveringstekorten():
    _, reserveringen, _ = voorraadplanning()
    return {(pk, regel["filament"].pk): regel["tekort"] for pk, regels in reserveringen.items() for regel in regels}


def geraakte_opdrachten(rol, boeking):
    if rol.restgewicht_gram is None:
        return []
    opdracht = boeking["opdracht"]
    opdracht_id = opdracht.pk if opdracht else None
    _, oorspronkelijk, _ = voorraadplanning()
    _, bijgewerkt, _ = voorraadplanning(verbruik={
        "rol": rol.pk, "filament": rol.filament_id, "gram": boeking["gram"],
        "opdracht": opdracht_id, "mislukt": boeking["mislukte_print"],
    })
    def tekort(regels):
        return sum(regel["tekort"] for regel in regels if regel["filament"].pk == rol.filament_id)

    verschillen = {
        pk: tekort(regels) - tekort(oorspronkelijk[pk])
        for pk, regels in bijgewerkt.items() if pk != opdracht_id
    }
    return [(order, verschillen[order.pk]) for order in Opdracht.objects.filter(
        pk__in=[pk for pk, verschil in verschillen.items() if verschil > 0],
    ).order_by("pk")]


def inkoopvoorstel(kleuren):
    tekorten = {pk for pk, kleur in kleuren.items() if kleur["tekort"] or kleur["onder_minimum"]}
    laatste_aankopen = {}
    for regel in Aankoopregel.objects.filter(filament_id__in=tekorten).select_related(
        "aankoop__leverancier",
    ).order_by("-aankoop__datum", "-aankoop_id", "-pk"):
        laatste_aankopen.setdefault(regel.filament_id, regel)

    voorstellen = []
    for filament in Filament.objects.filter(pk__in=tekorten):
        kleur = kleuren[filament.pk]
        bijbestellen = max(0, kleur["tekort"] - kleur["vast_tekort"] + kleur["onder_minimum"] - kleur["onderweg"])
        aankoopregel = laatste_aankopen.get(filament.pk)
        gewicht = aankoopregel.gewicht_gram if aankoopregel else None
        voorstellen.append({
            "filament": filament, **kleur, "bijbestellen": bijbestellen,
            "leverancier": aankoopregel.aankoop.leverancier if aankoopregel else None,
            "gewicht": gewicht, "hele_rollen": (bijbestellen + gewicht - 1) // gewicht if gewicht else None,
            "prijs": aankoopregel.prijs_per_rol if aankoopregel else None,
            "valuta": aankoopregel.aankoop.valuta if aankoopregel else "",
        })
    return voorstellen


@login_required
def overzicht(request):
    kleuren, _, _ = voorraadplanning()
    voorraad = [(filament, kleuren[filament.pk]) for filament in Filament.objects.filter(pk__in=kleuren.keys())]
    per_leverancier = defaultdict(list)
    for voorstel in inkoopvoorstel(kleuren):
        per_leverancier[voorstel["leverancier"]].append(voorstel)
    groepen = sorted(per_leverancier.items(), key=lambda item: (item[0] is None, item[0].naam.casefold() if item[0] else ""))
    return render(request, "voorraadplanning.html", {"voorraad": voorraad, "inkoopgroepen": groepen})


@login_required
def picklijst(request, pk):
    opdracht = get_object_or_404(Opdracht, pk=pk)
    _, _, picklijsten = voorraadplanning()
    return render(request, "opdracht_picklijst.html", {"opdracht": opdracht, "picklijst": picklijsten.get(pk, [])})
