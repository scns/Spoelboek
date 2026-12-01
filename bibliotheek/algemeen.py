from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .logboek import momentopname, registreer
from .models import AlgemeneInstellingen


class InstellingenForm(forms.ModelForm):
    class Meta:
        model = AlgemeneInstellingen
        fields = ["valuta", "standaard_printer", "overige_kosten", "opslag", "rolvoorkeur", "cfs_refresh_seconden"]
        help_texts = {
            "valuta": "Drie hoofdletters, bijvoorbeeld EUR. Het tarief van de printer wordt overgenomen als de valuta overeenkomt.",
            "overige_kosten": "Bedrag per opdracht, in de standaardvaluta.",
            "opslag": "Bij een kostprijs van 20 en 25% opslag wordt de adviesprijs 25.",
        }


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def instellingen(request):
    data = request.POST if request.method == "POST" else None
    record = AlgemeneInstellingen.objects.select_for_update().filter(pk=1).first()
    instelling = record if record is not None else AlgemeneInstellingen(pk=1)
    voor = momentopname(instelling) if data is not None else None
    form = InstellingenForm(data, instance=instelling)
    if form.is_valid():
        opgeslagen = form.save()
        registreer(request, opgeslagen, "Bewerkt", voor)
        return redirect(f"{reverse('algemene_instellingen')}?opgeslagen=1")
    return render(request, "algemene_instellingen.html", {
        "form": form, "opgeslagen": request.GET.get("opgeslagen") == "1" and data is None,
    })
