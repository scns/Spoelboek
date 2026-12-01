from collections import defaultdict
from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from .models import Opdracht, Rol


def _gram(waarde):
    try:
        gram = Decimal(str(waarde))
    except InvalidOperation:
        return None
    return gram if gram.is_finite() and gram >= 0 else None


@login_required
def overzicht(request, pk):
    opdracht = get_object_or_404(Opdracht.objects.select_related("printer"), pk=pk)
    project = opdracht.project_3mf
    posities = {}
    if opdracht.printer_id:
        posities = opdracht.printer.actieve_posities().select_related("rol__filament", "rol__aankoopregel").in_bulk()
    koppelingen = opdracht.materiaalposities if project else {}
    gewenste_rollen = Rol.objects.select_related("filament").in_bulk(rij["rol"] for rij in koppelingen.values())
    invoer = {item["nummer"]: item for item in project.berekening.get("invoer", [])} if project else {}
    gewicht_per_kleur = defaultdict(Decimal)
    regels = []
    for sleuf in project.sleuven if project else []:
        nummer = sleuf["nummer"]
        gekoppeld = koppelingen.get(str(nummer), {})
        positie = posities.get(gekoppeld.get("positie"))
        gewenst = gewenste_rollen.get(gekoppeld.get("rol"))
        geladen = positie.rol if positie else None
        raming = invoer.get(nummer, {})
        gram = _gram(raming.get("gram", sleuf.get("gram")))
        kleur = raming.get("filament") or (gewenst.filament_id if gewenst else None)
        if kleur and gram is not None:
            gewicht_per_kleur[kleur] += gram
        fouten = []
        if not positie or not gewenst:
            fouten.append("Rol of printerpositie ontbreekt in de planning.")
        if positie and not geladen:
            fouten.append("Deze positie heeft geen gekoppelde rol.")
        if geladen:
            if gewenst and geladen.pk != gewenst.pk:
                fouten.append("Er is een andere rol gekoppeld.")
            if kleur and geladen.filament_id != kleur:
                fouten.append("Andere filamentkleur dan gepland.")
            if geladen.op or geladen.besteld:
                fouten.append("De geladen rol is niet beschikbaar.")
            if gram is None or geladen.restgewicht_gram is None:
                fouten.append("Benodigd gewicht of restgewicht onbekend.")
            elif geladen.restgewicht_gram < gram:
                fouten.append("Te weinig restgewicht.")
        regels.append((nummer, positie, gewenst, geladen, gram, fouten))
    ordergewichten = defaultdict(Decimal)
    if opdracht.filament_id and opdracht.materiaal_gram is not None:
        ordergewichten[opdracht.filament_id] += opdracht.materiaal_gram
    elif opdracht.materiaal_gram is not None and opdracht.materiaal_gram > sum(gewicht_per_kleur.values()):
        ordergewichten[None] = opdracht.materiaal_gram
    for extra in opdracht.extra_filamenten.all():
        if extra.gram is not None:
            ordergewichten[extra.filament_id] += extra.gram
    afwijkend = any(gewicht > gewicht_per_kleur[kleur] for kleur, gewicht in ordergewichten.items())
    return render(request, "printvoorcontrole.html", {
        "opdracht": opdracht, "regels": regels, "klaar": bool(regels) and not afwijkend and not any(regel[-1] for regel in regels),
        "afwijkend": afwijkend,
    })
