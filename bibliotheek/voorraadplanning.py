from collections import defaultdict, deque
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, render

from .models import Aankoopregel, Filament, Opdracht, Rol


ACTIEVE_STATUSSEN = (Opdracht.Status.GEPLAND, Opdracht.Status.BEZIG)


@transaction.atomic
def voorraadplanning():
    """Verdeel bekend restgewicht in volgorde van leverdatum en opdracht."""
    kleuren = defaultdict(lambda: {"fysiek": 0, "gereserveerd": 0, "vrij": 0, "tekort": 0,
                                    "onderweg": 0, "onbekend": 0, "onderweg_onbekend": 0})
    voorraadrollen = defaultdict(deque)
    picklijsten = defaultdict(list)
    opdrachten = defaultdict(list)
    for rol in Rol.objects.select_related("filament", "aankoopregel", "opslagplek__locatie", "printerpositie__printer").order_by("pk"):
        kleur = kleuren[rol.filament_id]
        if rol.besteld:
            gewicht = rol.restgewicht_gram
            if gewicht is None:
                gewicht = rol.aankoopregel.gewicht_gram
            if gewicht is None:
                kleur["onderweg_onbekend"] += 1
            else:
                kleur["onderweg"] += gewicht
        elif not rol.op:
            if rol.restgewicht_gram is None:
                kleur["onbekend"] += 1
            elif rol.restgewicht_gram > 0:
                kleur["fysiek"] += rol.restgewicht_gram
                voorraadrollen[rol.filament_id].append([rol, rol.restgewicht_gram])

    open_orders = Opdracht.objects.filter(status__in=ACTIEVE_STATUSSEN).select_related("filament").prefetch_related(
        "extra_filamenten__filament", "verbruik__rol",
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
        per_kleur = defaultdict(list)
        for filament, gram in regels:
            per_kleur[filament].append(gram)
        for filament, gewichten in per_kleur.items():
            kleur = kleuren[filament.pk]
            bekend = all(gram is not None for gram in gewichten)
            vraag = max(0, sum(gram or 0 for gram in gewichten) - gebruikt[filament.pk])
            ontbreekt = vraag
            rollen = voorraadrollen[filament.pk]
            while ontbreekt and rollen:
                rol, vrij = rollen[0]
                toewijzing = min(ontbreekt, vrij)
                picklijsten[order.pk].append((rol, toewijzing))
                ontbreekt -= toewijzing
                if toewijzing == vrij:
                    rollen.popleft()
                else:
                    rollen[0][1] -= toewijzing
            kleur["gereserveerd"] += vraag - ontbreekt
            kleur["tekort"] += ontbreekt
            opdrachten[order.pk].append({
                "filament": filament, "vraag": vraag, "gereserveerd": vraag - ontbreekt,
                "tekort": ontbreekt, "onbekend": not bekend,
            })

    for kleur in kleuren.values():
        kleur["vrij"] = kleur["fysiek"] - kleur["gereserveerd"]
    return kleuren, opdrachten, picklijsten


def inkoopvoorstel(kleuren):
    tekorten = {pk for pk, kleur in kleuren.items() if kleur["tekort"]}
    leveranciers = {}
    for regel in Aankoopregel.objects.filter(filament_id__in=tekorten).select_related(
        "aankoop__leverancier",
    ).order_by("-aankoop__datum", "-pk"):
        leveranciers.setdefault(regel.filament_id, regel.aankoop.leverancier)
    return [
        {"filament": filament, **kleuren[filament.pk], "leverancier": leveranciers.get(filament.pk),
         "bijbestellen": max(0, kleuren[filament.pk]["tekort"] - kleuren[filament.pk]["onderweg"])}
        for filament in Filament.objects.filter(pk__in=tekorten)
    ]


@login_required
def overzicht(request):
    kleuren, _, _ = voorraadplanning()
    voorraad = [(filament, kleuren[filament.pk]) for filament in Filament.objects.filter(pk__in=kleuren.keys())]
    return render(request, "voorraadplanning.html", {"voorraad": voorraad, "voorstel": inkoopvoorstel(kleuren)})


@login_required
def picklijst(request, pk):
    opdracht = get_object_or_404(Opdracht, pk=pk)
    _, _, picklijsten = voorraadplanning()
    return render(request, "opdracht_picklijst.html", {"opdracht": opdracht, "picklijst": picklijsten.get(pk, [])})
