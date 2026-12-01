from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .logboek import momentopname, registreer
from .models import Opslagplek, Printer, Printerpositie, Rol
from .opslag import RolKeuze


class PositieForm(forms.ModelForm):
    rol = RolKeuze(queryset=Rol.objects.none(), required=False, empty_label="Leeg")

    class Meta:
        model = Printerpositie
        fields = ["naam"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        huidig = self.instance.rol_id
        self.fields["rol"].queryset = Rol.objects.filter(
            Q(pk=huidig) | (Q(op=False) & ~Q(aankoopregel__binnen=False)),
        ).select_related(
            "filament", "opslagplek__locatie", "printerpositie__printer",
        ).order_by("filament__kleur", "pk")


@login_required
@require_http_methods(["GET", "POST"])
def posities(request, pk, positie_pk=None):
    printer = get_object_or_404(Printer, pk=pk)
    positie = get_object_or_404(printer.posities, pk=positie_pk) if positie_pk else Printerpositie(printer=printer)
    form = PositieForm(request.POST if request.method == "POST" else None, instance=positie)
    if form.is_valid():
        try:
            with transaction.atomic():
                oud = printer.posities.select_for_update().filter(pk=positie_pk).first() if positie_pk else None
                if positie_pk and oud is None:
                    raise forms.ValidationError("Deze printerpositie bestaat niet meer.")
                rol = form.cleaned_data["rol"]
                if rol:
                    rol = get_object_or_404(Rol.objects.select_for_update(), pk=rol.pk)
                    if rol.pk != getattr(oud, "rol_id", None) and (rol.op or rol.besteld):
                        raise forms.ValidationError("Deze rol is niet meer beschikbaar.")
                    Opslagplek.objects.filter(rol=rol).update(rol=None)
                    Printerpositie.objects.filter(rol=rol).exclude(pk=positie_pk).update(rol=None)
                positie.rol = rol
                positie = form.save()
                registreer(request, positie, "Bewerkt" if oud else "Toegevoegd", momentopname(oud) if oud else None)
            return redirect("printer_posities", pk=pk)
        except forms.ValidationError as fout:
            form.add_error(None, fout)
        except IntegrityError:
            form.add_error(None, "Deze naam of rol is ondertussen in gebruik. Controleer de huidige posities.")
        except OperationalError as fout:
            if "locked" not in str(fout).lower():
                raise
            form.add_error(None, "De voorraad wordt tegelijk bijgewerkt. Probeer het opnieuw.")
    return render(request, "printerposities.html", {
        "printer": printer, "posities": printer.posities.select_related("rol__filament"),
        "form": form, "bewerken": positie_pk is not None,
    })
