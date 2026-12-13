from io import BytesIO

from django import forms
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.paginator import Paginator
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from .logboek import momentopname, registreer
from .models import Opslaglocatie, Opslagplek, Printer, Printerpositie, Rol
from .opslagzoeken import zoek_vakken


class LocatieForm(forms.ModelForm):
    class Meta:
        model = Opslaglocatie
        fields = ["naam", "locatiecode", "soort", "rijen", "plaatsen_per_rij"]
        labels = {"rijen": "Aantal rijen", "plaatsen_per_rij": "Plekken (per rij bij een kast of rek)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rijen"].required = False
        self.fields["rijen"].help_text = "Alleen voor een kast of rek. Losse opslag wordt als lijst getoond."

    def clean(self):
        data = super().clean()
        if data.get("soort") == "los":
            if "rijen" in self.errors:
                self.errors.pop("rijen")
            data["rijen"] = 1
        elif not data.get("rijen") and "rijen" not in self.errors:
            self.add_error("rijen", "Vul het aantal rijen in.")
        return data

    def clean_locatiecode(self):
        code = self.cleaned_data["locatiecode"]
        return code.upper() if code else None


class RolKeuze(forms.ModelChoiceField):
    def label_from_instance(self, rol):
        plek = f" · {rol.opslagplek}" if hasattr(rol, "opslagplek") else ""
        if hasattr(rol, "printerpositie"):
            plek = f" · {rol.printerpositie}"
        datum = getattr(rol, "laatst_gedroogd_op", None)
        drooginfo = f" · Gedroogd {datum:%d-%m-%Y}" if datum else ""
        return f"Rol {rol.pk} · {rol.filament}{plek}{drooginfo}"


class PlekForm(forms.Form):
    bezetting = forms.IntegerField(min_value=0, widget=forms.HiddenInput)
    rol = RolKeuze(
        queryset=Rol.objects.select_related("filament", "opslagplek__locatie", "printerpositie__printer").order_by("filament__kleur", "pk"),
        required=False, empty_label="Vrij", label="Rol",
    )


@login_required
def overzicht(request):
    locaties = Opslaglocatie.objects.annotate(
        bezet=Count("plekken", filter=Q(plekken__rol__isnull=False)),
        capaciteit=Count("plekken"),
    )
    zoekterm = request.GET.get("q", "").strip()
    pagina = None
    if zoekterm:
        vakken = zoek_vakken(zoekterm).select_related("locatie", "rol__filament").order_by("locatie__naam", "rij", "plaats")
        pagina = Paginator(vakken, 50).get_page(request.GET.get("pagina"))
    cfs_boxen = []
    printers = Printer.objects.filter(Q(aantal_cfs__gt=0) | Q(posities__cfs_box__isnull=False)).distinct().prefetch_related("posities")
    for printer in printers:
        posities = list(printer.posities.all())
        boxen = printer.cfs_boxen() if printer.aantal_cfs is not None else sorted({
            positie.cfs_box for positie in posities if positie.cfs_box is not None
        })
        for box in boxen:
            code = f"CFS{box:02d}"
            if zoekterm and zoekterm.casefold() not in f"{printer.naam} {code}".casefold():
                continue
            cfs_boxen.append((printer, box, code, sum(
                positie.cfs_box == box and positie.rol_id is not None for positie in posities
            )))
    return render(request, "opslag.html", {"locaties": locaties, "zoekterm": zoekterm, "vakpagina": pagina, "cfs_boxen": cfs_boxen})


@login_required
def detail(request, pk):
    locatie = get_object_or_404(Opslaglocatie, pk=pk)
    plekken = locatie.plekken.select_related("rol__filament")
    return render(request, "opslag.html", {"locatie": locatie, "plekken": plekken})


class VerplaatsForm(forms.Form):
    bron = forms.IntegerField(min_value=1)
    doel = forms.IntegerField(min_value=1)
    rol = forms.IntegerField(min_value=1)


@login_required
@require_POST
def verplaatsen(request, pk):
    locatie = get_object_or_404(Opslaglocatie, pk=pk)
    form = VerplaatsForm(request.POST)
    status = "gewijzigd"
    if form.is_valid():
        gegevens = form.cleaned_data
        try:
            with transaction.atomic():
                plekken = locatie.plekken.select_for_update().filter(pk__in=[gegevens["bron"], gegevens["doel"]])
                gevonden = {plek.pk: plek for plek in plekken.order_by("pk")}
                bron = gevonden.get(gegevens["bron"])
                doel = gevonden.get(gegevens["doel"])
                if bron and doel and bron.rol_id == gegevens["rol"] and doel.rol_id is None:
                    rol = bron.rol
                    voor = momentopname(rol)
                    bron.rol = None
                    bron.save(update_fields=["rol"])
                    doel.rol = rol
                    doel.save(update_fields=["rol"])
                    registreer(request, Rol.objects.get(pk=rol.pk), "Bewerkt", voor)
                    status = "verplaatst"
        except IntegrityError:
            status = "gewijzigd"
        except OperationalError as fout:
            if "locked" not in str(fout).lower():
                raise
            status = "gewijzigd"
    return redirect(f"{reverse('opslag_detail', args=[pk])}?verplaatsing={status}")


def herstel_vakken(locatie):
    buiten = locatie.plekken.filter(
        Q(rij__lt=1) | Q(plaats__lt=1) | Q(rij__gt=locatie.rijen) | Q(plaats__gt=locatie.plaatsen_per_rij)
    )
    if buiten.filter(rol__isnull=False).exists():
        raise forms.ValidationError("Maak de plekken die komen te vervallen eerst vrij.")
    verwijderd, _ = buiten.delete()
    bestaande = set(locatie.plekken.values_list("rij", "plaats"))
    nieuwe = Opslagplek.objects.bulk_create(
        Opslagplek(locatie=locatie, rij=rij, plaats=plaats)
        for rij in range(1, locatie.rijen + 1)
        for plaats in range(1, locatie.plaatsen_per_rij + 1)
        if (rij, plaats) not in bestaande
    )
    return len(nieuwe), verwijderd


@login_required
@require_POST
def locatie_hergenereren(request, pk):
    try:
        with transaction.atomic():
            locatie = get_object_or_404(Opslaglocatie.objects.select_for_update(), pk=pk)
            toegevoegd, verwijderd = herstel_vakken(locatie)
            if toegevoegd or verwijderd:
                registreer(request, locatie, "Vakken hersteld", momentopname(locatie))
        status = "hersteld" if toegevoegd or verwijderd else "actueel"
    except forms.ValidationError:
        status = "bezet"
    except OperationalError as fout:
        if "locked" not in str(fout).lower():
            raise
        status = "opnieuw"
    return redirect(f"{reverse('opslag_detail', args=[pk])}?vakken={status}")


@login_required
@require_http_methods(["GET", "POST"])
def locatie_verwijderen(request, pk):
    with transaction.atomic():
        locaties = Opslaglocatie.objects.select_for_update() if request.method == "POST" else Opslaglocatie.objects.all()
        locatie = get_object_or_404(locaties, pk=pk)
        bezet = locatie.plekken.filter(rol__isnull=False).exists()
        if request.method == "POST" and not bezet:
            registreer(request, locatie, "Verwijderd", momentopname(locatie))
            locatie.delete()
            return redirect("opslag")
    return render(request, "verwijderen.html", {
        "soort": "opslaglocatie",
        "naam": locatie.naam,
        "uitleg": "De locatie en alle lege vakken worden verwijderd.",
        "blokkade": "Verplaats de rollen of maak de vakken vrij voordat je deze locatie verwijdert." if bezet else "",
        "annuleren": reverse("opslag_detail", args=[pk]),
    })


@login_required
@require_http_methods(["GET", "POST"])
def locatie_form(request, pk=None):
    locatie = get_object_or_404(Opslaglocatie, pk=pk) if pk is not None else None
    data = request.POST.copy() if request.method == "POST" else None
    if data is not None and "soort" not in data:
        data["soort"] = locatie.soort if locatie else "rooster"
    form = LocatieForm(data, instance=locatie)
    if form.is_valid():
        try:
            with transaction.atomic():
                bestaand = get_object_or_404(Opslaglocatie.objects.select_for_update(), pk=pk) if pk is not None else None
                voor = momentopname(bestaand) if bestaand else None
                locatie = form.save()
                if not locatie.locatiecode:
                    basiscode = f"K{locatie.pk:02d}"
                    code = basiscode
                    volgnummer = 1
                    while Opslaglocatie.objects.filter(locatiecode=code).exists():
                        code = f"{basiscode}X{volgnummer}"
                        volgnummer += 1
                    locatie.locatiecode = code
                    locatie.save(update_fields=["locatiecode"])
                herstel_vakken(locatie)
                registreer(request, locatie, "Bewerkt" if pk is not None else "Toegevoegd", voor)
            return redirect("opslag_detail", locatie.pk)
        except forms.ValidationError as fout:
            form.add_error(None, fout)
        except IntegrityError:
            form.add_error(None, "De locatie kon niet worden opgeslagen. Controleer of de naam of locatiecode al in gebruik is.")
        except OperationalError as fout:
            if "locked" not in str(fout).lower():
                raise
            form.add_error(None, "De voorraad wordt tegelijk bijgewerkt. Probeer het opnieuw.")
    return render(request, "formulier.html", {
        "title": "Opslaglocatie bewerken" if pk is not None else "Opslaglocatie toevoegen", "form": form,
    })


def scanplek(request):
    token = request.session.get("opslag_scanplek")
    if token:
        try:
            pk = signing.loads(token, salt="opslag-scanplek", max_age=900)
        except signing.BadSignature:
            return None
        return Opslagplek.objects.select_related("locatie").filter(pk=pk, rol__isnull=True).first()
    return None


@login_required
@require_POST
def plek_scan(request, pk):
    plek = get_object_or_404(Opslagplek, pk=pk, rol__isnull=True)
    request.session["opslag_scanplek"] = signing.dumps(plek.pk, salt="opslag-scanplek")
    return redirect("opslag_plek", pk=pk)


@login_required
def plek_qr(request, pk):
    import qrcode

    plek = get_object_or_404(Opslagplek, pk=pk)
    uitvoer = BytesIO()
    qrcode.make(request.build_absolute_uri(reverse("opslag_plek", args=[plek.pk])), box_size=5, border=4).save(
        uitvoer, format="PNG",
    )
    return HttpResponse(uitvoer.getvalue(), content_type="image/png", headers={"Cache-Control": "private, no-store"})


class RolOpslagplekForm(forms.Form):
    plek = forms.ModelChoiceField(
        queryset=Opslagplek.objects.filter(rol__isnull=True).select_related("locatie").order_by("locatie__naam", "rij", "plaats"),
        label="Vrije opslagplek", empty_label="Kies een plek",
    )


@login_required
@require_http_methods(["GET", "POST"])
def rol_plek_kiezen(request, pk):
    rol = get_object_or_404(Rol.objects.select_related("filament", "opslagplek__locatie"), pk=pk)
    form = RolOpslagplekForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        plek = form.cleaned_data["plek"]
        return redirect(f"{reverse('opslag_plek', args=[plek.pk])}?rol={rol.pk}")
    return render(request, "rol_plek_kiezen.html", {
        "form": form, "rol": rol, "title": f"Opslagplek kiezen · Rol {rol.pk}", "label": "Verder",
        "heeft_vrije_plekken": form.fields["plek"].queryset.exists(),
    })


@login_required
@require_http_methods(["GET", "POST"])
def plek_form(request, pk):
    plek = get_object_or_404(Opslagplek.objects.select_related("locatie"), pk=pk)
    gescand = scanplek(request)
    scan_actief = gescand is not None and gescand.pk == pk
    eerste_rol = plek.rol_id
    scan_rol = request.GET.get("rol", "")
    if not plek.rol_id and scan_rol.isascii() and scan_rol.isdecimal() and len(scan_rol) <= 18:
        eerste_rol = Rol.objects.filter(pk=int(scan_rol)).values_list("pk", flat=True).first()
    form = PlekForm(
        request.POST if request.method == "POST" else None,
        initial={"rol": eerste_rol, "bezetting": plek.rol_id or 0},
    )
    if plek.rol_id:
        form.fields["rol"].queryset = form.fields["rol"].queryset.filter(pk=plek.rol_id)
    if form.is_valid():
        rol = form.cleaned_data["rol"]
        try:
            with transaction.atomic():
                locatie = get_object_or_404(Opslaglocatie.objects.select_for_update(), pk=plek.locatie_id)
                actueel = get_object_or_404(locatie.plekken.select_for_update(), pk=pk)
                if (actueel.rol_id or 0) != form.cleaned_data["bezetting"]:
                    raise forms.ValidationError("Deze plek is ondertussen gewijzigd. Open de locatie opnieuw.")
                if rol:
                    rol = get_object_or_404(Rol.objects.select_for_update(), pk=rol.pk)
                if (rol.pk if rol else None) != actueel.rol_id:
                    vorige = Opslagplek.objects.select_related("locatie").filter(rol=rol).first() if rol else None
                    vorige_rol = actueel.rol
                    voor = momentopname(rol or vorige_rol)
                    if vorige:
                        vorige.rol = None
                        vorige.save(update_fields=["rol"])
                    if rol:
                        Printerpositie.objects.filter(rol=rol).update(rol=None)
                    actueel.rol = rol
                    actueel.save(update_fields=["rol"])
                    gewijzigde_rol = Rol.objects.get(pk=(rol or vorige_rol).pk)
                    registreer(request, gewijzigde_rol, "Bewerkt", voor)
            if scan_actief:
                request.session.pop("opslag_scanplek", None)
            return redirect("opslag_detail", plek.locatie_id)
        except forms.ValidationError as fout:
            form.add_error(None, fout)
        except IntegrityError:
            form.add_error(None, "De plaatsing kon niet worden opgeslagen. Open de locatie opnieuw.")
        except OperationalError as fout:
            if "locked" not in str(fout).lower():
                raise
            form.add_error(None, "De voorraad wordt tegelijk bijgewerkt. Probeer het opnieuw.")
    return render(request, "opslag_plek.html", {"plek": plek, "form": form, "title": str(plek), "scan_actief": scan_actief})
