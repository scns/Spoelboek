from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .logboek import momentopname, registreer
from .models import AlgemeneInstellingen


class InstellingenForm(forms.ModelForm):
    def clean(self):
        waarden = super().clean()
        if waarden.get("standaard_labelformaat") == "eigen":
            for veld in ("label_breedte_mm", "label_hoogte_mm"):
                if veld in waarden and waarden[veld] is None:
                    self.add_error(veld, "Vul deze maat in voor het eigen labelformaat.")
        return waarden

    class Meta:
        model = AlgemeneInstellingen
        fields = ["valuta", "standaard_printer", "overige_kosten", "opslag", "rolvoorkeur", "cfs_refresh_seconden",
                  "standaard_labelformaat", "label_breedte_mm", "label_hoogte_mm"]
        help_texts = {
            "standaard_labelformaat": "Wordt gebruikt voor losse rol- en vaklabels en bulkafdrukken.",
            "label_breedte_mm": "Vul in als je Eigen afmetingen kiest.",
            "label_hoogte_mm": "Vul in als je Eigen afmetingen kiest.",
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


@login_required
def handleiding(request):
    return render(request, "handleiding.html")
