from django import forms
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import OperationalError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.timezone import localdate, now
from django.views.decorators.http import require_http_methods

from .kleurplanning import rolkosten
from .logboek import momentopname, registreer
from .models import Opdracht, Rol, Verbruik
from .opslag import RolKeuze
from .voorraadplanning import reserveringstekorten


class ReserveringsbevestigingNodig(Exception):
    pass


def recente_boekingen(rol):
    return rol.verbruik.select_related("opdracht")[:25]


def _voorraad_corrigeren(request, boeking, bron, doel):
    if doel and (doel.besteld or doel.op or doel.gearchiveerd or (
        doel.restgewicht_gram is not None and doel.restgewicht_gram < boeking.gram
    )):
        raise forms.ValidationError("Kies een beschikbare rol met voldoende restgewicht.")
    if bron.restgewicht_gram is not None and boeking.restgewicht_na is not None:
        gewicht = bron.restgewicht_gram + boeking.gram
        if gewicht > 2147483647:
            raise forms.ValidationError("Het gecorrigeerde restgewicht is te hoog.")
        voor = momentopname(bron)
        bron.restgewicht_gram = gewicht
        bron.op = False
        bron.save(update_fields=["restgewicht_gram", "op"])
        registreer(request, bron, "Verbruik gecorrigeerd", voor)

    voor = momentopname(boeking)
    if doel is None:
        registreer(request, boeking, "Verwijderd", voor)
        boeking.delete()
        return

    voor_doel = momentopname(doel)
    rest = doel.restgewicht_gram
    boeking.verplaatst_op = now()
    boeking.rol = doel
    boeking.rolnummer = doel.pk
    boeking.filament = doel.filament
    boeking.filamentnaam = str(doel.filament)
    boeking.restgewicht_voor = rest
    boeking.restgewicht_na = None if rest is None else rest - boeking.gram
    boeking.kosten, boeking.valuta = rolkosten(doel, boeking.gram)
    boeking.save(update_fields=[
        "verplaatst_op", "rol", "rolnummer", "filament", "filamentnaam", "restgewicht_voor", "restgewicht_na", "kosten", "valuta",
    ])
    doel.geopend_op = doel.geopend_op or localdate()
    doel.verzegeld = False
    if rest is not None:
        doel.restgewicht_gram = boeking.restgewicht_na
        doel.op = doel.restgewicht_gram == 0
    doel.save(update_fields=["geopend_op", "verzegeld", "restgewicht_gram", "op"])
    registreer(request, doel, "Verbruik gecorrigeerd", voor_doel)
    registreer(request, boeking, "Bewerkt", voor)


@login_required
@require_http_methods(["GET", "POST"])
def corrigeren(request, pk, boeking_pk, verplaatsen=False):
    boeking = get_object_or_404(
        Verbruik.objects.select_related("rol__filament"), pk=boeking_pk, rol_id=pk,
    )
    form = forms.Form(request.POST if request.method == "POST" else None)
    if verplaatsen:
        kandidaten = Rol.objects.op_voorraad().exclude(pk=pk).filter(
            Q(restgewicht_gram__isnull=True) | Q(restgewicht_gram__gte=boeking.gram),
        ).select_related("filament", "opslagplek__locatie", "printerpositie__printer").order_by("filament__kleur", "pk")
        form.fields["doel"] = RolKeuze(queryset=kandidaten, label="Juiste rol")
    geraakt = []
    bevestiging = ""
    if form.is_valid():
        doel = form.cleaned_data.get("doel")
        try:
            with transaction.atomic():
                ids = [pk, doel.pk] if doel else [pk]
                rollen = Rol.objects.select_related("filament", "aankoopregel__aankoop").select_for_update(
                    of=("self",),
                ).filter(pk__in=ids).order_by("pk")
                per_id = {rol.pk: rol for rol in rollen}
                actueel = get_object_or_404(Verbruik.objects.select_for_update(), pk=boeking_pk, rol_id=pk)
                if doel and doel.pk not in per_id:
                    raise forms.ValidationError("De gekozen rol is intussen verwijderd.")
                voor = reserveringstekorten() if doel else {}
                _voorraad_corrigeren(request, actueel, per_id[pk], per_id[doel.pk] if doel else None)
                if doel:
                    extra_tekort = [
                        [order_pk, kleur, gram - voor.get((order_pk, kleur), 0)]
                        for (order_pk, kleur), gram in sorted(reserveringstekorten().items())
                        if order_pk != actueel.opdracht_id and gram > voor.get((order_pk, kleur), 0)
                    ]
                    if extra_tekort:
                        controle = [request.user.pk, pk, actueel.pk, doel.pk, extra_tekort]
                        try:
                            akkoord = signing.loads(request.POST.get("bevestiging", ""), salt="verbruik-verplaatsen", max_age=900)
                        except signing.BadSignature:
                            akkoord = None
                        if akkoord != controle:
                            geraakt = sorted({order_pk for order_pk, _, _ in extra_tekort})
                            bevestiging = signing.dumps(controle, salt="verbruik-verplaatsen", compress=True)
                            raise ReserveringsbevestigingNodig
            return redirect("verbruik_boeken", pk=doel.pk if doel else pk)
        except ReserveringsbevestigingNodig:
            pass
        except forms.ValidationError as fout:
            form.add_error(None, fout)
        except OperationalError as fout:
            if "locked" not in str(fout).lower():
                raise
            form.add_error(None, "De voorraad wordt tegelijk bijgewerkt. Probeer het opnieuw.")
    return render(request, "verbruik_correctie.html", {
        "boeking": boeking, "form": form, "verplaatsen": verplaatsen, "bevestiging": bevestiging,
        "geraakt": Opdracht.objects.filter(pk__in=geraakt),
    })
