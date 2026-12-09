from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from uuid import NAMESPACE_URL, uuid5

from django import forms
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, OperationalError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.timezone import now
from django.views.decorators.http import require_http_methods

from .creality import gram_per_mm
from .models import CFSPrintmeting, Opdracht, Rol
from .opslag import RolKeuze
from .verbruiksboeking import boek_verbruik
from .voorraadplanning import reserveringstekorten


class BoekingForm(forms.Form):
    opdracht = forms.ModelChoiceField(queryset=Opdracht.objects.none(), required=False)
    mislukt = forms.BooleanField(required=False, label="Mislukte of geannuleerde print")
    tekort_akkoord = forms.BooleanField(required=False, label="Boek ook als hierdoor andere opdrachten tekortkomen",
        help_text="Vink alleen aan als je de extra tekorten bij gereserveerde opdrachten accepteert.")

    def __init__(self, *args, meting, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["opdracht"].queryset = Opdracht.objects.filter(printer=meting.printer)
        rollen = Rol.objects.op_voorraad().select_related("filament", "opslagplek__locatie", "printerpositie__printer")
        metingen = list(meting.gegevens.get("rollen", {}).values())
        gemeten_rollen = {int(regel["rol"]) for regel in metingen}
        geldig = rollen.in_bulk(gemeten_rollen)
        self.ontbrekende_rollen = sorted(gemeten_rollen - set(geldig))
        handmatig = meting.gegevens.get("handmatige_sleuven", {})
        invoer = [
            (regel["sleuf"], geldig.get(int(regel["rol"])),
             None if regel.get("onbekend_gewicht") else regel["gram"], regel["mm"], {})
            for regel in metingen
        ]
        invoer.extend((code, None, None, regel["mm"], regel) for code, regel in sorted(handmatig.items()))
        invoer.extend(("Extra boekingsregel", None, None, None, {}) for _ in range(4))
        self.regels = []
        for i, (sleuf, rol, gram, mm, details) in enumerate(invoer):
            rolveld, gramveld = f"rol_{i}", f"gram_{i}"
            self.fields[rolveld] = RolKeuze(queryset=rollen, required=False, label="Rol", initial=rol.pk if rol else None)
            self.fields[gramveld] = forms.IntegerField(
                min_value=1, max_value=2147483647, required=False, label="Te boeken gewicht (g)",
                initial=self._afronden(gram) if rol and gram is not None else None,
            )
            zelf_berekenen = mm is not None and not details.get("gewijzigd") and (gram is None or rol is None)
            self.regels.append((sleuf, self[rolveld], self[gramveld], mm, details, zelf_berekenen))

    @staticmethod
    def _afronden(gram):
        return int(Decimal(str(gram)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) or None

    def clean(self):
        data = super().clean()
        self.gewichten = defaultdict(int)
        for _, rolveld, gramveld, mm, _, zelf_berekenen in self.regels:
            if rolveld.name in self.errors or gramveld.name in self.errors:
                continue
            rol, gram = data.get(rolveld.name), data.get(gramveld.name)
            if gram is not None and not rol:
                self.add_error(rolveld.name, "Kies een rol voor dit gewicht.")
            elif rol:
                if gram is None and zelf_berekenen:
                    factor = gram_per_mm(rol.filament)
                    if factor is not None and 0 < mm * factor < 2147483647.5:
                        gram = self._afronden(mm * factor)
                if gram is not None and 1 <= gram <= 2147483647:
                    self.gewichten[rol.pk] += gram
                else:
                    self.add_error(gramveld.name, "Vul het te boeken gewicht in.")
        if not self.gewichten and not self.errors:
            raise forms.ValidationError("Vul bij minstens één rol het te boeken gewicht in.")
        return data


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
                voor = reserveringstekorten()
                for rol_pk, gram in form.gewichten.items():
                    rol = rollen.get(rol_pk)
                    if not rol or rol.besteld or rol.op or rol.gearchiveerd or (rol.restgewicht_gram is not None and gram > rol.restgewicht_gram):
                        raise forms.ValidationError(f"Rol {rol_pk} heeft geen toereikende voorraad meer.")
                    boek_verbruik(
                        request, rol, gram=gram, opdracht=opdracht, mislukte_print=form.cleaned_data["mislukt"],
                        projectnaam=f"CFS-print {pk} · {actueel.gegevens.get('job', '')}"[:160],
                        boekingscode=uuid5(NAMESPACE_URL, f"spoelboek:cfs-print:{pk}:rol:{rol_pk}"),
                    )
                geraakt = sorted({order_pk for (order_pk, kleur), gram in reserveringstekorten().items()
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
