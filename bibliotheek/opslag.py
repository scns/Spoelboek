from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .logboek import momentopname, registreer
from .models import Opslaglocatie, Opslagplek, Rol


class LocatieForm(forms.ModelForm):
    class Meta:
        model = Opslaglocatie
        fields = ["naam", "rijen", "plaatsen_per_rij"]
        labels = {"rijen": "Aantal rijen", "plaatsen_per_rij": "Plaatsen per rij"}


class RolKeuze(forms.ModelChoiceField):
    def label_from_instance(self, rol):
        plek = f" · {rol.opslagplek}" if hasattr(rol, "opslagplek") else ""
        return f"Rol {rol.pk} · {rol.filament}{plek}"


class PlekForm(forms.Form):
    bezetting = forms.IntegerField(min_value=0, widget=forms.HiddenInput)
    rol = RolKeuze(
        queryset=Rol.objects.select_related("filament", "opslagplek__locatie").order_by("filament__kleur", "pk"),
        required=False, empty_label="Vrij", label="Rol",
    )


@login_required
def overzicht(request):
    locaties = Opslaglocatie.objects.annotate(
        bezet=Count("plekken", filter=Q(plekken__rol__isnull=False)),
        capaciteit=Count("plekken"),
    )
    return render(request, "opslag.html", {"locaties": locaties})


@login_required
def detail(request, pk):
    locatie = get_object_or_404(Opslaglocatie, pk=pk)
    plekken = locatie.plekken.select_related("rol__filament")
    return render(request, "opslag.html", {"locatie": locatie, "plekken": plekken})


@login_required
@require_http_methods(["GET", "POST"])
def locatie_form(request, pk=None):
    locatie = get_object_or_404(Opslaglocatie, pk=pk) if pk is not None else None
    form = LocatieForm(request.POST if request.method == "POST" else None, instance=locatie)
    if form.is_valid():
        try:
            with transaction.atomic():
                bestaand = get_object_or_404(Opslaglocatie.objects.select_for_update(), pk=pk) if pk is not None else None
                voor = momentopname(bestaand) if bestaand else None
                locatie = form.save()
                buiten = locatie.plekken.filter(Q(rij__gt=locatie.rijen) | Q(plaats__gt=locatie.plaatsen_per_rij))
                if buiten.filter(rol__isnull=False).exists():
                    raise forms.ValidationError("Maak de plekken die komen te vervallen eerst vrij.")
                buiten.delete()
                bestaand = set(locatie.plekken.values_list("rij", "plaats"))
                Opslagplek.objects.bulk_create(
                    Opslagplek(locatie=locatie, rij=rij, plaats=plaats)
                    for rij in range(1, locatie.rijen + 1)
                    for plaats in range(1, locatie.plaatsen_per_rij + 1)
                    if (rij, plaats) not in bestaand
                )
                registreer(request, locatie, "Bewerkt" if pk is not None else "Toegevoegd", voor)
            return redirect("opslag_detail", locatie.pk)
        except forms.ValidationError as fout:
            form.add_error(None, fout)
        except IntegrityError:
            form.add_error(None, "De locatie kon niet worden opgeslagen. Controleer of de naam al in gebruik is.")
        except OperationalError as fout:
            if "locked" not in str(fout).lower():
                raise
            form.add_error(None, "De voorraad wordt tegelijk bijgewerkt. Probeer het opnieuw.")
    return render(request, "formulier.html", {
        "title": "Opslaglocatie bewerken" if pk is not None else "Opslaglocatie toevoegen", "form": form,
    })


@login_required
@require_http_methods(["GET", "POST"])
def plek_form(request, pk):
    plek = get_object_or_404(Opslagplek.objects.select_related("locatie"), pk=pk)
    form = PlekForm(request.POST if request.method == "POST" else None, initial={"rol": plek.rol_id, "bezetting": plek.rol_id or 0})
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
                    actueel.rol = rol
                    actueel.save(update_fields=["rol"])
                    gewijzigde_rol = Rol.objects.get(pk=(rol or vorige_rol).pk)
                    registreer(request, gewijzigde_rol, "Bewerkt", voor)
            return redirect("opslag_detail", plek.locatie_id)
        except forms.ValidationError as fout:
            form.add_error(None, fout)
        except IntegrityError:
            form.add_error(None, "De plaatsing kon niet worden opgeslagen. Open de locatie opnieuw.")
        except OperationalError as fout:
            if "locked" not in str(fout).lower():
                raise
            form.add_error(None, "De voorraad wordt tegelijk bijgewerkt. Probeer het opnieuw.")
    return render(request, "opslag_plek.html", {"plek": plek, "form": form, "title": str(plek)})
