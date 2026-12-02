from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from xml.sax.saxutils import escape

from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.timezone import localdate
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from .logboek import momentopname, registreer
from .models import Factuur, Opdracht


class DocumentForm(forms.Form):
    afzender = forms.CharField(max_length=400, widget=forms.Textarea(attrs={"rows": 4}),
        help_text="Vul bedrijfsnaam, adres en eventueel KvK- en btw-nummer in.")
    btw = forms.DecimalField(label="Btw (%)", min_value=0, max_value=100, decimal_places=2, initial=21)
    betaalgegevens = forms.CharField(max_length=400, required=False, widget=forms.Textarea(attrs={"rows": 3}),
        help_text="Vul bijvoorbeeld IBAN en betaaltermijn in.")


def _gegevens(opdracht, invoer):
    bedrag = opdracht.verkoopprijs
    btw = (bedrag * invoer["btw"] / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    adres = opdracht.klant.factuurregels if opdracht.klant else []
    return {
        "afzender": invoer["afzender"], "betaalgegevens": invoer["betaalgegevens"],
        "klant": str(opdracht.klant) if opdracht.klant else "",
        "adres": list(adres), "ordernummer": opdracht.ordernummer, "omschrijving": opdracht.naam,
        "bedrag": str(bedrag), "btw": str(btw), "tarief": str(invoer["btw"]),
        "totaal": str(bedrag + btw), "valuta": opdracht.valuta,
    }


def _pdf(soort, nummer, datum, data):
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    bestand = BytesIO()
    stijl = getSampleStyleSheet()
    stijl["Normal"].alignment = TA_LEFT
    onderdelen = []

    def tekst(waarde, naam="Normal"):
        onderdelen.append(Paragraph(escape(str(waarde)).replace("\n", "<br/>"), stijl[naam]))

    tekst(f"{soort} {nummer}", "Title")
    tekst(datum.strftime("%d-%m-%Y"))
    onderdelen.append(Spacer(1, 16))
    tekst(data["afzender"])
    onderdelen.append(Spacer(1, 16))
    tekst("Aan", "Heading2")
    tekst("\n".join([data["klant"], *data["adres"]]))
    onderdelen.append(Spacer(1, 16))
    tekst(data["omschrijving"], "Heading2")
    if data["ordernummer"] and data["ordernummer"] != nummer:
        tekst(f"Order {data['ordernummer']}")
    tekst(f"Bedrag excl. btw: {data['valuta']} {data['bedrag']}")
    tekst(f"Btw ({data['tarief']}%): {data['valuta']} {data['btw']}")
    tekst(f"Totaal incl. btw: {data['valuta']} {data['totaal']}", "Heading2")
    if data["betaalgegevens"]:
        tekst(data["betaalgegevens"])
    SimpleDocTemplate(bestand, pagesize=A4, title=f"{soort} {nummer}").build(onderdelen)
    bestand.seek(0)
    return FileResponse(bestand, as_attachment=True, filename=f"{soort.lower()}-{nummer}.pdf", content_type="application/pdf")


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def document(request, pk, factuur=False):
    opdracht = get_object_or_404(Opdracht.objects.select_related("klant"), pk=pk)
    bestaand = Factuur.objects.filter(opdracht=opdracht).first() if factuur else None
    if bestaand:
        return _pdf("Factuur", bestaand.nummer, bestaand.uitgereikt_op, bestaand.gegevens)
    laatst = Factuur.objects.order_by("-pk").first()
    begin = {veld: laatst.gegevens[veld] for veld in ("afzender", "betaalgegevens", "tarief")} if laatst else {}
    if begin:
        begin["btw"] = begin.pop("tarief")
    form = DocumentForm(request.POST if request.method == "POST" else None, initial=begin)
    if form.is_valid():
        try:
            with transaction.atomic():
                opdracht = get_object_or_404(Opdracht.objects.select_for_update(), pk=pk)
                if opdracht.verkoopprijs is None:
                    raise ValidationError("Vul eerst de verkoopprijs van de opdracht in.")
                invoer = form.cleaned_data
                if factuur:
                    if opdracht.status in {Opdracht.Status.OFFERTE, Opdracht.Status.GEANNULEERD} or not opdracht.klant_id:
                        raise ValidationError("Factureren vereist een order met een klant.")
                    bestaand, gemaakt = Factuur.objects.get_or_create(
                        opdracht=opdracht, defaults={"uitgereikt_op": localdate(), "gegevens": _gegevens(opdracht, invoer)},
                    )
                    if gemaakt:
                        registreer(request, bestaand, "Toegevoegd")
                    return redirect("opdracht_factuur", pk=pk)
                return _pdf("Offerte", opdracht.ordernummer or str(pk), localdate(), _gegevens(opdracht, invoer))
        except ValidationError as fout:
            form.add_error(None, fout)
        except (IntegrityError, OperationalError):
            form.add_error(None, "Het document kon niet worden aangemaakt. Probeer het opnieuw.")
    return render(request, "verkoopdocument.html", {"opdracht": opdracht, "form": form, "factuur": factuur})


@login_required
@require_POST
@transaction.atomic
def betaalstatus(request, pk):
    factuur = get_object_or_404(Factuur.objects.select_for_update(), opdracht_id=pk)
    waarde = request.POST.get("betaald")
    if waarde in {"1", "0"}:
        voor = momentopname(factuur)
        factuur.betaald_op = (factuur.betaald_op or localdate()) if waarde == "1" else None
        factuur.save(update_fields=["betaald_op"])
        registreer(request, factuur, "Bewerkt", voor)
    return redirect("opdracht_detail", pk=pk)
