from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from uuid import NAMESPACE_URL, uuid5

from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, OperationalError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.timezone import now
from django.views.decorators.http import require_http_methods

from .models import CFSPrintmeting, Opdracht, Rol
from .opslag import RolKeuze
from .verbruiksboeking import boek_verbruik
from .voorraadplanning import voorraadplanning


class BoekingForm(forms.Form):
    opdracht = forms.ModelChoiceField(queryset=Opdracht.objects.none(), required=False)
    mislukt = forms.BooleanField(required=False, label="Mislukte of geannuleerde print")
    tekort_akkoord = forms.BooleanField(required=False, label="Boek ook als hierdoor andere opdrachten tekortkomen",
        help_text="Vink alleen aan als je de extra tekorten bij gereserveerde opdrachten accepteert.")

    def __init__(self, *args, meting, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["opdracht"].queryset = Opdracht.objects.filter(printer=meting.printer)
        rollen = Rol.objects.op_voorraad().select_related("filament", "opslagplek__locatie", "printerpositie__printer")
        schattingen = defaultdict(float)
        for regel in meting.gegevens.get("rollen", {}).values():
            schattingen[int(regel["rol"])] += regel["gram"]
        geldig = rollen.in_bulk(schattingen)
        self.ontbrekende_rollen = sorted(set(schattingen) - set(geldig))
        presets = [(pk, gram) for pk, gram in schattingen.items() if pk in geldig]
        self.regels = []
        for i, (pk, gram) in enumerate([*presets, (None, 0), (None, 0), (None, 0), (None, 0)]):
            rolveld, gramveld = f"rol_{i}", f"gram_{i}"
            self.fields[rolveld] = RolKeuze(queryset=rollen, required=False, label="Rol", initial=pk)
            self.fields[gramveld] = forms.IntegerField(
                min_value=1, max_value=2147483647, required=False, label="Te boeken gewicht (g)",
                initial=int(Decimal(str(gram)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) or None,
            )
            self.regels.append((self[rolveld], self[gramveld]))

    def clean(self):
        data = super().clean()
        self.gewichten = defaultdict(int)
        for rolveld, gramveld in self.regels:
            rol, gram = data.get(rolveld.name), data.get(gramveld.name)
            if gram is not None and not rol:
                self.add_error(rolveld.name, "Kies een rol voor dit gewicht.")
            elif rol and gram:
                self.gewichten[rol.pk] += gram
        if not self.gewichten and not self.errors:
            raise forms.ValidationError("Vul bij minstens één rol het te boeken gewicht in.")
        return data


def _tekorten():
    _, reserveringen, _ = voorraadplanning()
    return {(pk, regel["filament"].pk): regel["tekort"] for pk, regels in reserveringen.items() for regel in regels}


@login_required
@require_http_methods(["GET", "POST"])
def bevestigen(request, pk):
    meting = get_object_or_404(CFSPrintmeting.objects.select_related("printer"), pk=pk)
    order = Opdracht.objects.filter(printer=meting.printer).exclude(ordernummer="").order_by("pk")
    kandidaten = [opdracht for opdracht in order if opdracht.ordernummer in meting.gegevens.get("job", "")]
    form = BoekingForm(
        request.POST if request.method == "POST" else None, meting=meting,
        initial={"mislukt": meting.gegevens.get("resultaat") in {"Geannuleerd", "Printfout"},
                 "opdracht": kandidaten[0].pk if len(kandidaten) == 1 else None},
    )
    geraakt = []
    if not meting.geboekt_op and form.is_valid():
        try:
            with transaction.atomic():
                actueel = get_object_or_404(CFSPrintmeting.objects.select_for_update(), pk=pk)
                if actueel.geboekt_op:
                    return redirect("cfs_boeking", pk=pk)
                rollen = Rol.objects.select_for_update().select_related("filament", "aankoopregel__aankoop").in_bulk(form.gewichten)
                opdracht = form.cleaned_data["opdracht"]
                voor = _tekorten()
                for rol_pk, gram in form.gewichten.items():
                    rol = rollen.get(rol_pk)
                    if not rol or rol.besteld or rol.op or rol.gearchiveerd or (rol.restgewicht_gram is not None and gram > rol.restgewicht_gram):
                        raise forms.ValidationError(f"Rol {rol_pk} heeft geen toereikende voorraad meer.")
                    boek_verbruik(
                        request, rol, gram=gram, opdracht=opdracht, mislukte_print=form.cleaned_data["mislukt"],
                        projectnaam=f"CFS-print {pk} · {actueel.gegevens.get('job', '')}"[:160],
                        boekingscode=uuid5(NAMESPACE_URL, f"spoelboek:cfs-print:{pk}:rol:{rol_pk}"),
                    )
                geraakt = sorted({order_pk for (order_pk, kleur), gram in _tekorten().items()
                                 if order_pk != getattr(opdracht, "pk", None) and gram > voor.get((order_pk, kleur), 0)})
                if geraakt and not form.cleaned_data["tekort_akkoord"]:
                    raise forms.ValidationError("Deze boeking veroorzaakt extra materiaaltekort. Controleer de opdrachten hieronder.")
                actueel.geboekt_op = now()
                actueel.save(update_fields=["geboekt_op"])
            return redirect("cfs_boeking", pk=pk)
        except forms.ValidationError as fout:
            form.add_error(None, fout)
        except (IntegrityError, OperationalError):
            form.add_error(None, "De boeking kon niet worden opgeslagen. Controleer of ze al is geboekt en probeer opnieuw.")
    return render(request, "cfs_boeking.html", {
        "meting": meting, "form": form, "geraakt": Opdracht.objects.filter(pk__in=geraakt),
    })
