from django import forms
from django.contrib.auth.decorators import login_required
from django.db import OperationalError, transaction
from django.db.models import Max
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .logboek import momentopname, registreer
from .models import Filament, Opdracht, Rol, VasteRolreservering
from .opslag import RolKeuze


class VasteRolForm(forms.Form):
    rol = RolKeuze(queryset=Rol.objects.none(), required=False, empty_label="Automatisch verdelen")

    def __init__(self, *args, filament, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rol"].queryset = Rol.objects.op_voorraad().filter(
            filament=filament, restgewicht_gram__gt=0,
        ).select_related("filament", "opslagplek__locatie", "printerpositie__printer").annotate(
            laatst_gedroogd_op=Max("droogbeurten__gedroogd_op"),
        ).order_by("pk")


@login_required
@require_http_methods(["GET", "POST"])
def reserveren(request, pk, filament_pk):
    opdracht = get_object_or_404(Opdracht, pk=pk)
    filament = get_object_or_404(Filament, pk=filament_pk)
    if opdracht.filament_id != filament.pk and not opdracht.extra_filamenten.filter(filament=filament).exists():
        raise Http404
    huidig = opdracht.vaste_rollen.filter(filament=filament).first()
    form = VasteRolForm(
        request.POST if request.method == "POST" else None,
        filament=filament, initial={"rol": huidig.rol_id if huidig else None},
    )
    if form.is_valid():
        rol = form.cleaned_data["rol"]
        try:
            with transaction.atomic():
                opdracht = get_object_or_404(Opdracht.objects.select_for_update(), pk=pk)
                if opdracht.filament_id != filament.pk and not opdracht.extra_filamenten.filter(filament=filament).exists():
                    raise forms.ValidationError("Dit filament staat niet meer op de opdracht.")
                huidig = opdracht.vaste_rollen.filter(filament=filament).first()
                if rol:
                    geldig = Rol.objects.select_for_update().op_voorraad().filter(
                        pk=rol.pk, filament=filament, restgewicht_gram__gt=0,
                    ).exists()
                    if not geldig:
                        raise forms.ValidationError("Deze rol heeft geen beschikbare voorraad meer.")
                    voor = momentopname(huidig) if huidig else None
                    vast, gemaakt = VasteRolreservering.objects.update_or_create(
                        opdracht=opdracht, filament=filament, defaults={"rol": rol},
                    )
                    registreer(request, vast, "Toegevoegd" if gemaakt else "Bewerkt", voor)
                elif huidig:
                    registreer(request, huidig, "Verwijderd", momentopname(huidig))
                    huidig.delete()
            return redirect("opdracht_detail", pk=pk)
        except forms.ValidationError as fout:
            form.add_error(None, fout)
        except OperationalError as fout:
            if "locked" not in str(fout).lower():
                raise
            form.add_error(None, "De voorraad wordt tegelijk bijgewerkt. Probeer het opnieuw.")
    return render(request, "vaste_rolreservering.html", {
        "form": form, "title": f"Rol vastzetten · {filament}", "opdracht": opdracht,
        "terug": reverse("opdracht_detail", args=[pk]),
    })
