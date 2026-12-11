from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .creality import MAX_CFS
from .logboek import momentopname, registreer
from .models import Opslagplek, Printer, Printerpositie, Rol
from .opslag import RolKeuze


class PositieForm(forms.ModelForm):
    rol = RolKeuze(queryset=Rol.objects.none(), required=False, empty_label="Leeg")

    class Meta:
        model = Printerpositie
        fields = ["naam", "externe_spoel", "cfs_box", "cfs_sleuf"]
        help_texts = {"externe_spoel": "Gebruik dit voor de losse rol die rechtstreeks filament aan de printer levert."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.printer.creality_ip and not self.instance.externe_spoel:
            self.fields.pop("externe_spoel")
        if self.instance.printer.aantal_cfs is not None:
            self.fields["cfs_box"].disabled = True
            self.fields["cfs_sleuf"].disabled = True
            if self.instance.cfs_code:
                self.fields["cfs_box"].widget = forms.HiddenInput()
                self.fields["cfs_sleuf"].widget = forms.HiddenInput()
            else:
                self.fields.pop("cfs_box")
                self.fields.pop("cfs_sleuf")
        huidig = self.instance.rol_id
        self.initial.setdefault("rol", huidig)
        self.fields["rol"].queryset = Rol.objects.filter(
            Q(pk=huidig) | (Q(op=False) & ~Q(aankoopregel__binnen=False)),
        ).select_related(
            "filament", "opslagplek__locatie", "printerpositie__printer",
        ).order_by("filament__kleur", "pk")


    def clean(self):
        gegevens = super().clean()
        if {"cfs_box", "cfs_sleuf"} <= gegevens.keys():
            if (gegevens["cfs_box"] is None) != (gegevens["cfs_sleuf"] is None):
                self.add_error("cfs_sleuf", "Vul zowel het box-ID als het sleufnummer in.")
        if gegevens.get("externe_spoel") and (
                gegevens.get("cfs_box") is not None or gegevens.get("cfs_sleuf") is not None):
            self.add_error("externe_spoel", "Een externe spoelhouder heeft geen CFS-box of sleufnummer.")
        return gegevens


@login_required
@require_http_methods(["GET", "POST"])
def posities(request, pk, positie_pk=None):
    printer = get_object_or_404(Printer, pk=pk)
    positie = get_object_or_404(printer.actieve_posities(), pk=positie_pk) if positie_pk else Printerpositie(printer=printer)
    initieel = {}
    if printer.aantal_cfs is None and not positie_pk and request.method == "GET":
        box, sleuf = request.GET.get("cfs_box", ""), request.GET.get("cfs_sleuf", "")
        if box.isascii() and box.isdecimal() and len(box) <= 3 and sleuf in {"1", "2", "3", "4"}:
            initieel = {"cfs_box": box, "cfs_sleuf": sleuf, "naam": f"CFS {box} · sleuf {sleuf}"}
    if not positie_pk and request.method == "GET" and request.GET.get("extern") == "1" and printer.creality_ip:
        extern = printer.posities.filter(externe_spoel=True).first()
        if extern:
            return redirect("printer_positie_bewerken", pk=pk, positie_pk=extern.pk)
        initieel = {"externe_spoel": True, "naam": "Externe spoel"}
    form = PositieForm(request.POST if request.method == "POST" else None, instance=positie, initial=initieel)
    if form.is_valid():
        try:
            with transaction.atomic():
                printer = get_object_or_404(Printer.objects.select_for_update(), pk=pk)
                if positie_pk and not printer.actieve_posities().filter(pk=positie_pk).exists():
                    raise forms.ValidationError("Deze printerpositie is niet meer actief.")
                box = form.cleaned_data.get("cfs_box")
                gekoppeld = printer.posities.exclude(pk=positie_pk)
                boxen = set(gekoppeld.exclude(cfs_box=None).values_list("cfs_box", flat=True))
                if printer.aantal_cfs is None and box is not None and len(boxen | {box}) > MAX_CFS:
                    raise forms.ValidationError("Je kunt maximaal vier CFS-boxen per printer koppelen.")
                oud = printer.posities.select_for_update().filter(pk=positie_pk).first() if positie_pk else None
                if positie_pk and oud is None:
                    raise forms.ValidationError("Deze printerpositie bestaat niet meer.")
                rol = form.cleaned_data["rol"]
                if rol:
                    rol = get_object_or_404(Rol.objects.select_for_update(), pk=rol.pk)
                    if rol.pk != getattr(oud, "rol_id", None) and (rol.op or rol.besteld):
                        raise forms.ValidationError("Deze rol is niet meer beschikbaar.")
                    Opslagplek.objects.filter(rol=rol).update(rol=None)
                    Printerpositie.objects.filter(rol=rol).exclude(pk=positie_pk).update(rol=None)
                positie.rol = rol
                positie = form.save()
                registreer(request, positie, "Bewerkt" if oud else "Toegevoegd", momentopname(oud) if oud else None)
            return redirect("printer_posities", pk=pk)
        except forms.ValidationError as fout:
            form.add_error(None, fout)
        except IntegrityError:
            form.add_error(None, "Deze naam, CFS-sleuf, externe spoelhouder of rol is al in gebruik. Controleer de huidige posities.")
        except OperationalError as fout:
            if "locked" not in str(fout).lower():
                raise
            form.add_error(None, "De voorraad wordt tegelijk bijgewerkt. Probeer het opnieuw.")
    return render(request, "printerposities.html", {
        "printer": printer, "posities": printer.actieve_posities().select_related("rol__filament"),
        "form": form, "bewerken": positie_pk is not None,
    })
