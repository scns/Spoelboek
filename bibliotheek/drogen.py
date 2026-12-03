from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.timezone import localdate
from django.views.decorators.http import require_http_methods

from .logboek import momentopname, registreer
from .models import Droogbeurt, Rol


class DroogbeurtForm(forms.ModelForm):
    class Meta:
        model = Droogbeurt
        fields = ["gedroogd_op", "temperatuur", "duur_minuten", "notities"]
        widgets = {"gedroogd_op": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def clean_gedroogd_op(self):
        datum = self.cleaned_data["gedroogd_op"]
        if datum > localdate():
            raise forms.ValidationError("De droogdatum mag niet in de toekomst liggen.")
        return datum


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def beheren(request, pk, beurt_pk=None):
    rol = get_object_or_404(Rol.objects.select_related("filament"), pk=pk)
    beurt = get_object_or_404(rol.droogbeurten.select_for_update(), pk=beurt_pk) if beurt_pk else None
    voor = momentopname(beurt) if beurt and request.method == "POST" else None
    form = DroogbeurtForm(request.POST if request.method == "POST" else None, instance=beurt,
                          initial={"gedroogd_op": localdate()} if beurt is None else None)
    if form.is_valid():
        beurt = form.save(commit=False)
        beurt.rol = rol
        beurt.save()
        registreer(request, beurt, "Bewerkt" if beurt_pk else "Toegevoegd", voor)
        return redirect("rol_drogen", pk=pk)
    return render(request, "drogen.html", {"rol": rol, "form": form, "bewerken": bool(beurt_pk)})


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def verwijderen(request, pk, beurt_pk):
    beurt = get_object_or_404(Droogbeurt.objects.select_for_update(), rol_id=pk, pk=beurt_pk)
    if request.method == "POST":
        registreer(request, beurt, "Verwijderd", momentopname(beurt))
        beurt.delete()
        return redirect("rol_drogen", pk=pk)
    return render(request, "verwijderen.html", {"soort": "droogbeurt", "naam": str(beurt),
                  "annuleren": reverse("rol_drogen", args=[pk])})
