from django import forms
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from . import catalogus
from .logboek import momentopname, registreer
from .models import Filament


VELDEN = ("merk", "kleur", "materiaal", "hexkleur", "diameter", "dichtheid", "nozzle", "bed", "bron")
SALT = "vergelijk-spoolmandb"


class KeuzeForm(forms.Form):
    voorstel = forms.CharField(widget=forms.HiddenInput, max_length=12000)


def _verschillen(kleur, voorstel):
    verschillen = {}
    for veld in VELDEN:
        modelveld = Filament._meta.get_field(veld)
        waarde = voorstel.get(veld)
        try:
            geldig = modelveld.clean(waarde, kleur) if waarde not in (None, "") else None
        except ValidationError:
            continue
        huidig = getattr(kleur, veld)
        if geldig is not None and geldig != huidig:
            verschillen[veld] = (str(modelveld.verbose_name).capitalize(), str(huidig), str(geldig))
    return verschillen


@login_required
@require_http_methods(["GET", "POST"])
def vergelijken(request, pk):
    kleur = get_object_or_404(Filament, pk=pk)
    voorstel = {}
    fout = ""
    if request.method == "POST":
        form = KeuzeForm(request.POST)
        if form.is_valid():
            try:
                pakket = signing.loads(form.cleaned_data["voorstel"], salt=SALT, max_age=1800)
                if pakket["kleur"] != pk or pakket["gebruiker"] != request.user.pk:
                    raise signing.BadSignature
                voorstel = pakket["velden"]
                selectie = set(request.POST.getlist("veld"))
                with transaction.atomic():
                    kleur = Filament.objects.select_for_update().get(pk=pk)
                    actueel = _verschillen(kleur, voorstel)
                    if not selectie or not selectie <= actueel.keys() or any(
                        actueel[veld][1] != pakket["huidig"][veld] for veld in selectie
                    ):
                        raise ValidationError("Kies minstens één beschikbaar veld. Bij gelijktijdige wijzigingen moet je opnieuw vergelijken.")
                    voor = momentopname(kleur)
                    for veld in selectie:
                        setattr(kleur, veld, Filament._meta.get_field(veld).clean(voorstel[veld], kleur))
                    kleur.save(update_fields=selectie)
                    registreer(request, kleur, "Bewerkt", voor)
                return redirect("detail", pk=pk)
            except (signing.BadSignature, KeyError):
                fout = "Dit voorstel is verlopen. Zoek het catalogusitem opnieuw op."
            except ValidationError as probleem:
                fout = probleem.messages[0]
    else:
        import_id = request.GET.get("import", "")
        try:
            record = next(record for record in catalogus.laden() if record.get("id") == import_id)
        except (OSError, ValueError, StopIteration):
            fout = "Dit catalogusitem is momenteel niet beschikbaar."
        else:
            voorstel = catalogus.velden(record)
            if voorstel["diameter"] is not None:
                voorstel["diameter"] = str(voorstel["diameter"])

    verschillen = _verschillen(kleur, voorstel)
    token = signing.dumps({
        "kleur": pk, "gebruiker": request.user.pk, "velden": voorstel,
        "huidig": {veld: verschil[1] for veld, verschil in verschillen.items()},
    }, salt=SALT, compress=True)
    return render(request, "catalogusvergelijking.html", {
        "kleur": kleur, "form": KeuzeForm(initial={"voorstel": token}), "verschillen": verschillen, "fout": fout,
    })
