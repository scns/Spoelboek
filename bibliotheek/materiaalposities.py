from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .logboek import momentopname, registreer
from .models import Opdracht, Printerpositie, Rol
from .opslag import RolKeuze


class MateriaalForm(forms.Form):
    def __init__(self, *args, opdracht, **kwargs):
        super().__init__(*args, **kwargs)
        project = opdracht.project_3mf
        varianten = {regel["nummer"]: regel["filament"] for regel in project.berekening.get("invoer", [])}
        self.sleuven = project.sleuven
        self.rijen = []
        for sleuf in self.sleuven:
            nummer = str(sleuf["nummer"])
            huidig = opdracht.materiaalposities.get(nummer, {})
            rollen = Rol.objects.op_voorraad()
            if sleuf["nummer"] in varianten:
                rollen = rollen.filter(filament_id=varianten[sleuf["nummer"]])
            self.fields[f"rol_{nummer}"] = RolKeuze(
                label="Fysieke rol", queryset=rollen.select_related("filament", "opslagplek__locatie", "printerpositie__printer"),
                required=False, initial=huidig.get("rol"),
            )
            self.fields[f"positie_{nummer}"] = forms.ModelChoiceField(
                label="Printerpositie", queryset=(opdracht.printer.actieve_posities() if opdracht.printer_id else Printerpositie.objects.none()).select_related("printer"),
                required=False, initial=huidig.get("positie"),
            )
            self.rijen.append((sleuf, self[f"rol_{nummer}"], self[f"positie_{nummer}"]))

    def clean(self):
        waarden = super().clean()
        posities = set()
        rollen = set()
        self.koppelingen = {}
        for sleuf in self.sleuven:
            nr = str(sleuf["nummer"])
            rol, positie = waarden.get(f"rol_{nr}"), waarden.get(f"positie_{nr}")
            if not (rol or positie):
                continue
            if not rol or not positie:
                self.add_error(f"positie_{nr}", "Kies zowel een rol als een printerpositie.")
            elif positie.pk in posities or rol.pk in rollen:
                self.add_error(f"positie_{nr}", "Gebruik elke rol en printerpositie maar één keer.")
            else:
                rollen.add(rol.pk)
                posities.add(positie.pk)
                self.koppelingen[nr] = {"rol": rol.pk, "positie": positie.pk}
        return waarden


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def koppelen(request, pk):
    opdracht = get_object_or_404(Opdracht.objects.select_for_update(), pk=pk, project_3mf__isnull=False)
    form = MateriaalForm(request.POST if request.method == "POST" else None, opdracht=opdracht)
    if form.is_valid():
        voor = momentopname(opdracht)
        opdracht.materiaalposities = form.koppelingen
        opdracht.save(update_fields=["materiaalposities"])
        registreer(request, opdracht, "Bewerkt", voor)
        return redirect("opdracht_detail", pk=pk)
    return render(request, "materiaalposities.html", {"opdracht": opdracht, "form": form})
