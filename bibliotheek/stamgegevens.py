from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from .adreszoeker import zoek_nederlands_adres
from .creality import lan_adres, maak_cfs_posities
from .logboek import momentopname, registreer
from .models import Klant, Printer
from .printerimport import configuratie


class KlantForm(forms.ModelForm):
    def clean(self):
        gegevens = super().clean()
        if gegevens.get("factuur_gelijk"):
            for veld in self.fields:
                if veld.startswith("factuur") and veld != "factuur_gelijk":
                    gegevens[veld] = getattr(self.instance, veld)
        return gegevens

    class Meta:
        model = Klant
        fields = [
            "naam", "contactpersoon", "email", "telefoon",
            "verzendpostcode", "verzendhuisnummer", "verzendadres", "verzendplaats", "verzendland",
            "factuur_gelijk", "factuurpostcode", "factuurhuisnummer", "factuuradres",
            "factuurplaats", "factuurland", "notities",
        ]
        widgets = {veld: forms.Textarea(attrs={"rows": 2}) for veld in ("verzendadres", "factuuradres")}


class PrinterForm(forms.ModelForm):
    eerste_cfs_box = forms.IntegerField(
        label="Eerste CFS-box-ID", min_value=0, max_value=252, required=False, initial=1,
        help_text="Meestal 1. Gebruik het eerste box-ID dat je printer meldt.",
    )

    def clean_eerste_cfs_box(self):
        nummer = self.cleaned_data["eerste_cfs_box"]
        return nummer if nummer is not None else self.instance.eerste_cfs_box

    def clean_creality_ip(self):
        adres = self.cleaned_data["creality_ip"]
        return lan_adres(adres) if adres else None

    def clean(self):
        gegevens = super().clean()
        aantal = gegevens.get("aantal_cfs")
        eerste = gegevens.get("eerste_cfs_box")
        if aantal is not None and eerste is not None and self.instance.pk:
            buiten = self.instance.posities.filter(cfs_box__isnull=False).exclude(cfs_box__in=range(eerste, eerste + aantal))
            if buiten.filter(rol__isnull=False).exists():
                self.add_error("aantal_cfs", "Maak de CFS-sleuven die wegvallen eerst leeg.")
        return gegevens

    class Meta:
        model = Printer
        fields = ["naam", "type_printer", "kostprijs_per_uur", "valuta", "creality_ip", "aantal_cfs", "eerste_cfs_box", "notities"]


STAMGEGEVENS = {
    "klant": (Klant, KlantForm, "klanten", "Klanten"),
    "printer": (Printer, PrinterForm, "printers", "Printers"),
}


@login_required
def overzicht(request, soort):
    model, _, _, titel = STAMGEGEVENS[soort]
    records = model.objects.annotate(aantal=Count("opdrachten"))
    if soort == "printer":
        for printer in records:
            printer.printimport = bool(configuratie(printer.pk))
    return render(request, "stamgegevens.html", {"records": records, "soort": soort, "titel": titel})


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def bewerken(request, soort, pk=None):
    model, form_class, overzicht_url, _ = STAMGEGEVENS[soort]
    record = get_object_or_404(model.objects.select_for_update(), pk=pk) if pk else None
    data = request.POST if request.method == "POST" else None
    voor = momentopname(record) if record is not None and data is not None else None
    form = form_class(data, instance=record)
    if form.is_valid():
        opgeslagen = form.save()
        if soort == "printer" and opgeslagen.aantal_cfs is not None:
            maak_cfs_posities(opgeslagen)
        registreer(request, opgeslagen, "Bewerkt" if record else "Toegevoegd", voor)
        return redirect(overzicht_url)
    return render(request, "klant_form.html" if soort == "klant" else "formulier.html", {
        "form": form, "title": f"{soort.capitalize()} {'bewerken' if pk else 'toevoegen'}",
    })


@login_required
def verzendlabel(request, pk):
    klant = get_object_or_404(Klant, pk=pk)
    return render(request, "verzendlabel.html", {"klant": klant})


@login_required
@require_GET
def adres_zoeken(request):
    try:
        adres = zoek_nederlands_adres(request.GET.get("postcode", ""), request.GET.get("huisnummer", ""))
    except OSError:
        return JsonResponse({"adres": None}, status=503)
    antwoord = JsonResponse({"adres": adres})
    antwoord["Cache-Control"] = "private, no-store"
    return antwoord
