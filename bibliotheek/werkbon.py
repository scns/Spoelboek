from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from .models import Opdracht, Printerpositie, Rol
from .voorraadplanning import ACTIEVE_STATUSSEN, voorraadplanning


@login_required
def afdrukken(request, pk):
    opdracht = get_object_or_404(Opdracht.objects.select_related("printer", "klant"), pk=pk)
    _, _, picklijsten = voorraadplanning() if opdracht.status in ACTIEVE_STATUSSEN else ({}, {}, {})
    koppelingen = opdracht.materiaalposities if opdracht.project_3mf_id else {}
    rollen = Rol.objects.select_related("filament").in_bulk(k["rol"] for k in koppelingen.values())
    posities = Printerpositie.objects.filter(printer_id=opdracht.printer_id).in_bulk(k["positie"] for k in koppelingen.values())
    materiaalposities = [(nummer, rollen.get(k["rol"]), posities.get(k["positie"])) for nummer, k in koppelingen.items()]
    return render(request, "werkbon.html", {
        "opdracht": opdracht, "picklijst": picklijsten.get(pk, []), "materiaalposities": materiaalposities,
    })
