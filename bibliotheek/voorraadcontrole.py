from django import forms
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .models import Opslaglocatie, Rol
from .rolscanner import label_pk


class ControleForm(forms.Form):
    rollabel = forms.CharField(label="QR-link van de waargenomen rol", required=False, max_length=500)
    vaklabel = forms.CharField(label="QR-link van het vak", max_length=500)


@login_required
@require_http_methods(["GET", "POST"])
def controleren(request, pk):
    locatie = get_object_or_404(Opslaglocatie, pk=pk)
    sessie = request.session.get("voorraadcontrole", {})
    waarnemingen = sessie.get("vakken", {}) if sessie.get("locatie") == pk else {}
    if request.method == "POST" and request.POST.get("actie") == "wissen":
        request.session.pop("voorraadcontrole", None)
        return redirect("voorraadcontrole", pk=pk)
    form = ControleForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        vak = label_pk(request, form.cleaned_data["vaklabel"], "opslag_plek")
        rollabel = form.cleaned_data["rollabel"]
        rol = label_pk(request, rollabel, "verbruik_boeken") if rollabel else None
        if not vak or not locatie.plekken.filter(pk=vak).exists():
            form.add_error("vaklabel", "Scan een vak uit deze kast of dit rek.")
        if rollabel and (not rol or not Rol.objects.filter(pk=rol).exists()):
            form.add_error("rollabel", "Dit rollabel is niet bekend in deze Spoelboek-installatie.")
        if not form.errors:
            waarnemingen = {sleutel: waarde for sleutel, waarde in waarnemingen.items() if not rol or waarde != rol}
            waarnemingen[str(vak)] = rol
            request.session["voorraadcontrole"] = {"locatie": pk, "vakken": waarnemingen}
            return redirect("voorraadcontrole", pk=pk)
    plekken = list(locatie.plekken.select_related("rol__filament"))
    rollen = Rol.objects.select_related("filament").in_bulk(pk for pk in waarnemingen.values() if pk is not None)
    regels = []
    for plek in plekken:
        gecontroleerd = str(plek.pk) in waarnemingen
        gezien = waarnemingen.get(str(plek.pk))
        rol = rollen.get(gezien)
        regels.append((plek, gecontroleerd, gezien, rol, gecontroleerd and gezien != plek.rol_id))
    return render(request, "voorraadcontrole.html", {
        "locatie": locatie, "form": form, "regels": regels,
        "gecontroleerd": sum(regel[1] for regel in regels), "afwijkingen": sum(regel[4] for regel in regels),
    })
