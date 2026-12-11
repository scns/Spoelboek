from django import forms
from django.contrib.auth.decorators import login_required
from django.db import OperationalError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .logboek import momentopname, registreer
from .models import Aankoop, Aankoopregel, Rol


@login_required
@require_http_methods(["GET", "POST"])
def ontvangen(request, pk):
    regel = get_object_or_404(Aankoopregel.objects.select_related("filament"), pk=pk)
    vanaf_kleur = request.GET.get("bron") == "kleur"
    terug = (reverse("detail", args=[regel.filament_id]) if vanaf_kleur
             else reverse("aankopen") + f"#aankoop-{regel.aankoop_id}")

    class OntvangstForm(forms.Form):
        aantal = forms.IntegerField(label="Aantal ontvangen rollen", min_value=1, max_value=regel.aantal)
        verwacht = forms.IntegerField(widget=forms.HiddenInput, min_value=1)

    form = OntvangstForm(request.POST if request.method == "POST" else None, initial={"verwacht": regel.aantal, "aantal": 1 if regel.aantal == 1 else None})
    if not regel.binnen and form.is_valid():
        try:
            with transaction.atomic():
                aankoop = get_object_or_404(Aankoop.objects.select_for_update(), pk=regel.aankoop_id)
                actueel = get_object_or_404(aankoop.regels.select_for_update(), pk=pk)
                if actueel.binnen or actueel.aantal != form.cleaned_data["verwacht"]:
                    raise forms.ValidationError("De aankoopregel is ondertussen gewijzigd. Open de pagina opnieuw.")
                aantal = form.cleaned_data["aantal"]
                voor = momentopname(aankoop)
                if aantal == actueel.aantal:
                    actueel.binnen = True
                    actueel.save(update_fields=["binnen"])
                else:
                    rollen = list(Rol.objects.filter(aankoopregel=actueel).order_by("pk").values_list("pk", flat=True))
                    if len(rollen) != actueel.aantal:
                        raise forms.ValidationError("Het aantal gekoppelde rollen wijkt af van het bestelde aantal.")
                    nieuw = aankoop.regels.create(
                        filament_id=actueel.filament_id, aantal=aantal, gewicht_gram=actueel.gewicht_gram,
                        prijs_per_rol=actueel.prijs_per_rol, binnen=True,
                    )
                    Rol.objects.filter(pk__in=rollen[:aantal]).update(aankoopregel=nieuw)
                    actueel.aantal -= aantal
                    actueel.save(update_fields=["aantal"])
                registreer(request, aankoop, "Bewerkt", voor)
            return redirect(terug)
        except forms.ValidationError as fout:
            form.add_error(None, fout)
        except OperationalError as fout:
            if "locked" not in str(fout).lower():
                raise
            form.add_error(None, "De aankoop wordt tegelijk bijgewerkt. Probeer het opnieuw.")
    return render(request, "deelontvangst.html", {"regel": regel, "form": form, "terug": terug, "vanaf_kleur": vanaf_kleur})
