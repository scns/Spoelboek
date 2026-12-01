from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .logboek import momentopname, registreer
from .models import Spoeltype


class SpoeltypeForm(forms.ModelForm):
    class Meta:
        model = Spoeltype
        fields = ["naam", "leeggewicht_gram"]


@login_required
@require_http_methods(["GET", "POST"])
def beheren(request, pk=None):
    type_spoel = get_object_or_404(Spoeltype, pk=pk) if pk else None
    voor = momentopname(type_spoel) if type_spoel else None
    form = SpoeltypeForm(request.POST if request.method == "POST" else None, instance=type_spoel)
    if form.is_valid():
        try:
            with transaction.atomic():
                record = form.save()
                registreer(request, record, "Bewerkt" if pk else "Toegevoegd", voor)
            return redirect("spoeltypes")
        except IntegrityError:
            form.add_error("naam", "Er bestaat al een spoeltype met deze naam.")
    return render(request, "spoeltypes.html", {"form": form, "spoeltypes": Spoeltype.objects.all(), "bewerken": pk})
