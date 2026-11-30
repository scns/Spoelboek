from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4

from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.timezone import localdate
from django.views.decorators.http import require_http_methods

from .logboek import momentopname, registreer
from .models import Opdracht, Rol, Verbruik
from .stl import materiaalraming


class OpdrachtForm(forms.ModelForm):
    datum = forms.DateField(initial=localdate, widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))

    class Meta:
        model = Opdracht
        fields = "__all__"
        widgets = {"leverdatum": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})}
        help_texts = {
            "materiaal_gram": "Totaal voor deze opdracht. Gebruik bij voorkeur de grammen uit je slicer.",
            "overige_kosten": "Bijvoorbeeld arbeid, verpakking, stroom of verzending voor deze opdracht.",
            "verkoopprijs": "Afgesproken totaalprijs in de gekozen valuta. Gebruik dezelfde btw-grondslag als bij de kosten.",
        }


class VerbruikForm(forms.Form):
    gram = forms.IntegerField(min_value=1, max_value=2147483647, label="Gebruikt filament (g)")
    opdracht = forms.ModelChoiceField(queryset=Opdracht.objects.all(), required=False, empty_label="Geen opdracht")
    projectnaam = forms.CharField(max_length=160, required=False, label="Projectnotitie")
    boekingscode = forms.UUIDField(initial=uuid4, widget=forms.HiddenInput)


class STLForm(forms.Form):
    stl = forms.FileField(label="STL-bestand", widget=forms.ClearableFileInput(attrs={"accept": ".stl"}))
    dichtheid = forms.DecimalField(min_value=Decimal("0.01"), max_value=25, initial=Decimal("1.24"),
                                   max_digits=5, decimal_places=2, label="Materiaaldichtheid (g/cm³)")
    vulling = forms.DecimalField(min_value=Decimal("0.01"), max_value=100, initial=100,
                                 max_digits=5, decimal_places=2, label="Effectief gevuld volume (%)",
                                 help_text="Inclusief wanden. Gebruik 100% voor een massieve raming.")
    aantal = forms.IntegerField(min_value=1, max_value=10000, initial=1, label="Aantal exemplaren")

    def clean_stl(self):
        bestand = self.cleaned_data["stl"]
        if bestand.size > 5_000_000 or not bestand.name.lower().endswith(".stl"):
            raise forms.ValidationError("Kies een STL-bestand van maximaal 5 MB.")
        return bestand


@login_required
def orderboek(request):
    status = request.GET.get("status", "")
    opdrachten = Opdracht.objects.all()
    if status in Opdracht.Status.values:
        opdrachten = opdrachten.filter(status=status)
    return render(request, "orderboek.html", {"opdrachten": opdrachten, "status": status, "statussen": Opdracht.Status.choices})


@login_required
def opdracht_detail(request, pk):
    opdracht = get_object_or_404(Opdracht.objects.select_related("filament"), pk=pk)
    voorraad = None
    tekort = None
    if opdracht.filament_id:
        voorraad = opdracht.filament.rollen.filter(op=False).aggregate(
            gram=Sum("restgewicht_gram", default=0),
            onbekend=Count("pk", filter=Q(restgewicht_gram__isnull=True)),
        )
        if opdracht.materiaal_gram is not None:
            tekort = max(0, opdracht.materiaal_gram - voorraad["gram"])
    aankopen = opdracht.aankopen.select_related("leverancier").prefetch_related("regels")
    verbruik = list(opdracht.verbruik.all())
    volledig = bool(verbruik) and all(boeking.kosten is not None and boeking.valuta == opdracht.valuta for boeking in verbruik)
    materiaal = sum(boeking.kosten for boeking in verbruik) if volledig else None
    geboekte_kostprijs = materiaal + opdracht.bijkomende_kosten if materiaal is not None else None
    marge = None
    if opdracht.verkoopprijs is not None and opdracht.geraamde_kostprijs is not None:
        marge = opdracht.verkoopprijs - opdracht.geraamde_kostprijs
    geboekte_marge = None
    if opdracht.verkoopprijs is not None and geboekte_kostprijs is not None:
        geboekte_marge = opdracht.verkoopprijs - geboekte_kostprijs
    return render(request, "opdracht.html", {
        "opdracht": opdracht, "verbruik": verbruik, "gram": sum(boeking.gram for boeking in verbruik),
        "materiaal": materiaal, "geboekte_kostprijs": geboekte_kostprijs,
        "marge": marge, "geboekte_marge": geboekte_marge, "voorraad": voorraad, "tekort": tekort,
        "aankopen": aankopen,
    })


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def opdracht_form(request, pk=None):
    opdracht = get_object_or_404(Opdracht.objects.select_for_update(), pk=pk) if pk else None
    data = request.POST if request.method == "POST" else None
    voor = momentopname(opdracht) if opdracht and data is not None else None
    initial = {}
    gram = request.GET.get("gram", "")
    if gram.isascii() and gram.isdecimal() and len(gram) <= 10 and int(gram) <= 2147483647:
        initial["materiaal_gram"] = int(gram)
    form = OpdrachtForm(data, instance=opdracht, initial=initial)
    if form.is_valid():
        opdracht = form.save()
        registreer(request, opdracht, "Bewerkt" if pk else "Toegevoegd", voor)
        return redirect("opdracht_detail", pk=opdracht.pk)
    calculator = reverse("stl_calculator") + (f"?opdracht={pk}" if pk else "")
    return render(request, "opdracht_form.html", {"form": form, "opdracht": opdracht, "calculator": calculator})


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def verbruik_boeken(request, pk):
    rollen = Rol.objects.select_related("filament", "aankoopregel__aankoop")
    if request.method == "POST":
        rollen = rollen.select_for_update(of=("self",))
    rol = get_object_or_404(rollen, pk=pk)
    data = request.POST if request.method == "POST" else None
    form = VerbruikForm(data, initial={"opdracht": request.GET.get("opdracht")})
    if form.is_valid():
        invoer = form.cleaned_data
        bestaand = rol.verbruik.filter(boekingscode=invoer["boekingscode"]).first()
        if bestaand:
            return redirect("verbruik_boeken", pk=rol.pk)
        gram = invoer["gram"]
        rest = rol.restgewicht_gram
        if rol.op:
            form.add_error("gram", "Deze rol staat op Op. Corrigeer eerst de rolstatus als er nog filament op zit.")
        elif rest is not None and gram > rest:
            form.add_error("gram", "Het verbruik is hoger dan het geregistreerde restgewicht.")
        elif Verbruik.objects.filter(boekingscode=invoer["boekingscode"]).exists():
            form.add_error(None, "Deze boekingscode is al gebruikt. Open het formulier opnieuw.")
        else:
            regel = rol.aankoopregel
            kosten, valuta = None, ""
            if regel and regel.gewicht_gram and regel.prijs_per_rol is not None:
                kosten = (regel.prijs_per_rol * gram / regel.gewicht_gram).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP,
                )
                valuta = regel.aankoop.valuta

            boeking = Verbruik.objects.create(
                rol=rol, rolnummer=rol.pk, filamentnaam=str(rol.filament), opdracht=invoer["opdracht"],
                projectnaam=invoer["projectnaam"], gram=gram, restgewicht_voor=rest,
                restgewicht_na=None if rest is None else rest - gram,
                kosten=kosten, valuta=valuta, boekingscode=invoer["boekingscode"],
            )
            if rest is not None:
                rol.restgewicht_gram = boeking.restgewicht_na
                rol.op = rol.restgewicht_gram == 0
                rol.save(update_fields=["restgewicht_gram", "op"])
            registreer(request, boeking, "Toegevoegd")
            return redirect("verbruik_boeken", pk=rol.pk)

    return render(request, "verbruik.html", {
        "form": form, "rol": rol, "boekingen": rol.verbruik.select_related("opdracht")[:25],
    })


@login_required
@require_http_methods(["GET", "POST"])
def stl_calculator(request):
    data = request.POST if request.method == "POST" else None
    form = STLForm(data, request.FILES if data is not None else None)
    opdracht_pk = request.GET.get("opdracht", "")
    opdracht = None
    if opdracht_pk.isascii() and opdracht_pk.isdecimal() and len(opdracht_pk) <= 18:
        opdracht = get_object_or_404(Opdracht, pk=int(opdracht_pk))
    resultaat = None
    if form.is_valid():
        invoer = form.cleaned_data
        try:
            volume, gram = materiaalraming(invoer["stl"], invoer["dichtheid"], invoer["vulling"], invoer["aantal"])
        except ValueError as fout:
            form.add_error("stl", str(fout))
        else:
            url = reverse("opdracht_bewerken", args=[opdracht.pk]) if opdracht else reverse("opdracht_nieuw")
            resultaat = {"volume": volume, "gram": gram, "url": f"{url}?gram={gram}"}
    return render(request, "stl.html", {"form": form, "resultaat": resultaat})
