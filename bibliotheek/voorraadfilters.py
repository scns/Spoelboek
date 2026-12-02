import re
from urllib.parse import urlencode

from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from .models import Voorraadfilter


STATUSSEN = ("voorraad", "besteld", "op", "archief")
PLEKKEN = (("zonder", "Zonder opgeslagen plek"), ("kast", "In kast of rek"), ("printer", "Geladen op printer"))


class VoorraadfilterForm(forms.Form):
    naam = forms.CharField(max_length=60, label="Naam filter")
    q = forms.CharField(max_length=200, required=False, widget=forms.HiddenInput)
    status = forms.ChoiceField(choices=[(code, code) for code in STATUSSEN], required=False, widget=forms.HiddenInput)
    plek = forms.ChoiceField(choices=PLEKKEN, required=False, widget=forms.HiddenInput)


@login_required
@require_http_methods(["GET", "POST"])
def opslaan(request):
    form = VoorraadfilterForm(request.POST if request.method == "POST" else None, initial={
        sleutel: request.GET.get(sleutel, "") for sleutel in ("q", "status", "plek")
    })
    if form.is_valid():
        gegevens = form.cleaned_data
        parameters = {naam: gegevens[naam] for naam in ("q", "status", "plek") if gegevens[naam]}
        Voorraadfilter.objects.update_or_create(
            gebruiker=request.user, naam=gegevens["naam"], defaults={"parameters": parameters},
        )
        return redirect(f"{reverse('rollen')}?{urlencode(parameters)}")
    return render(request, "formulier.html", {"title": "Voorraadfilter opslaan", "form": form})


@login_required
def openen(request, pk):
    filter_keuze = get_object_or_404(Voorraadfilter, gebruiker=request.user, pk=pk)
    parameters = dict(filter_keuze.parameters)
    opdracht = request.GET.get("opdracht", "")
    if re.fullmatch(r"[0-9]{1,18}", opdracht):
        parameters["opdracht"] = opdracht
    return redirect(f"{reverse('rollen')}?{urlencode(parameters)}")


@login_required
@require_POST
def verwijderen(request, pk):
    get_object_or_404(Voorraadfilter, gebruiker=request.user, pk=pk).delete()
    return redirect("rollen")


@login_required
@require_http_methods(["GET", "POST"])
def bewerken(request, pk):
    filter_keuze = get_object_or_404(Voorraadfilter, gebruiker=request.user, pk=pk)
    form = VoorraadfilterForm(request.POST if request.method == "POST" else None, initial={
        **filter_keuze.parameters, "naam": filter_keuze.naam,
    })
    form.fields["q"].widget = forms.TextInput()
    form.fields["status"].widget = forms.Select(choices=[("", "Alle statussen"), *zip(
        STATUSSEN, ("Op voorraad", "Besteld", "Leeg", "Gearchiveerd"),
    )])
    form.fields["plek"].widget = forms.Select(choices=[("", "Alle plekken"), *PLEKKEN])
    if form.is_valid():
        gegevens = form.cleaned_data
        try:
            with transaction.atomic():
                filter_keuze.naam = gegevens["naam"]
                filter_keuze.parameters = {sleutel: gegevens[sleutel] for sleutel in ("q", "status", "plek") if gegevens[sleutel]}
                filter_keuze.save(update_fields=["naam", "parameters"])
        except IntegrityError:
            form.add_error("naam", "Je hebt al een filter met deze naam.")
        else:
            return redirect("rollen")
    return render(request, "formulier.html", {"title": "Voorraadfilter bewerken", "form": form})
