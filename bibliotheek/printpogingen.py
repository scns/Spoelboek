from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.timezone import localdate
from django.views.decorators.http import require_http_methods

from .logboek import momentopname, registreer
from .models import Opdracht, Printpoging, Verbruik


class PrintpogingForm(forms.ModelForm):
    boekingen = forms.ModelMultipleChoiceField(
        queryset=Verbruik.objects.none(), required=False,
        help_text="Koppel bestaande verbruiksboekingen van deze order. Het filament is al afgeschreven.",
    )
    opnieuw_plannen = forms.BooleanField(required=False, label="Deze order opnieuw plannen")

    class Meta:
        model = Printpoging
        fields = ["datum", "printer", "printuren", "uurtarief", "uitkomst", "notities"]
        widgets = {"datum": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, opdracht, **kwargs):
        super().__init__(*args, **kwargs)
        boekingen = Verbruik.objects.filter(opdracht=opdracht)
        poging = self.instance
        vrij = Q(printpoging__isnull=True)
        if poging.pk:
            vrij |= Q(printpoging=poging)
            self.initial["boekingen"] = boekingen.filter(printpoging=poging).values_list("pk", flat=True)
        self.fields["boekingen"].queryset = boekingen.filter(vrij)
        self.fields["uurtarief"].help_text = f"Machinekosten per uur in {poging.valuta or opdracht.valuta}."
        self.opdracht = opdracht

    def clean_opnieuw_plannen(self):
        opnieuw = self.cleaned_data["opnieuw_plannen"]
        if opnieuw and self.opdracht.status not in {Opdracht.Status.GEPLAND, Opdracht.Status.KLAAR_OM_TE_PRINTEN, Opdracht.Status.PRINTEN, Opdracht.Status.NABEWERKING, Opdracht.Status.GEREED}:
            raise forms.ValidationError("Deze order kan vanuit de huidige status niet opnieuw worden gepland.")
        return opnieuw

    def clean(self):
        gegevens = super().clean()
        if gegevens.get("opnieuw_plannen") and gegevens.get("uitkomst") != Printpoging.Uitkomst.MISLUKT:
            self.add_error("opnieuw_plannen", "Kies Mislukt om de order opnieuw te plannen.")
        return gegevens


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def beheren(request, pk, poging_pk=None):
    orders = Opdracht.objects.select_for_update() if request.method == "POST" else Opdracht.objects.all()
    opdracht = get_object_or_404(orders, pk=pk)
    poging = get_object_or_404(opdracht.printpogingen, pk=poging_pk) if poging_pk else None
    voor = momentopname(poging) if poging else None
    form = PrintpogingForm(
        request.POST if request.method == "POST" else None, instance=poging, opdracht=opdracht,
        initial={"datum": localdate(), "printer": opdracht.printer_id, "uurtarief": opdracht.machine_uurtarief} if poging is None else None,
    )
    if form.is_valid():
        poging = form.save(commit=False)
        poging.opdracht = opdracht
        poging.valuta = poging.valuta or opdracht.valuta
        poging.save()
        geselecteerd = form.cleaned_data["boekingen"]
        for boeking in poging.boekingen.exclude(pk__in=geselecteerd):
            boeking_voor = momentopname(boeking)
            boeking.printpoging = None
            boeking.save(update_fields=["printpoging"])
            registreer(request, boeking, "Bewerkt", boeking_voor)
        for boeking in geselecteerd:
            boeking_voor = momentopname(boeking)
            boeking.printpoging = poging
            boeking.mislukte_print = poging.uitkomst == Printpoging.Uitkomst.MISLUKT
            boeking.save(update_fields=["printpoging", "mislukte_print"])
            registreer(request, boeking, "Bewerkt", boeking_voor)
        registreer(request, poging, "Bewerkt" if poging_pk else "Toegevoegd", voor)
        if form.cleaned_data["opnieuw_plannen"]:
            opdracht_voor = momentopname(opdracht)
            opdracht.status = Opdracht.Status.GEPLAND
            opdracht.save(update_fields=["status"])
            registreer(request, opdracht, "Bewerkt", opdracht_voor)
        return redirect("printpogingen", pk=pk)
    return render(request, "printpogingen.html", {
        "opdracht": opdracht, "pogingen": opdracht.printpogingen.select_related("printer").prefetch_related("boekingen"),
        "form": form, "bewerken": bool(poging_pk),
    })
