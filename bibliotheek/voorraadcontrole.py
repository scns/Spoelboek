from django import forms
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import IntegrityError, OperationalError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .logboek import momentopname, registreer
from .models import Opslaglocatie, Opslagplek, Printerpositie, Rol
from .rolscanner import label_pk

SALT = "voorraadcontrole.correctie"


class ControleForm(forms.Form):
    rollabel = forms.CharField(label="QR-link van de waargenomen rol", required=False, max_length=500)
    vaklabel = forms.CharField(label="QR-link van het vak", max_length=500)
    gewicht = forms.IntegerField(label="Gemeten netto restgewicht (g)", min_value=0, max_value=2147483647, required=False)


def _actuele_plek(rol):
    return rol.opslagplek.pk if rol and hasattr(rol, "opslagplek") else None


def _correctie(request, pk, waarnemingen):
    try:
        gebruiker, locatie, vak, verwacht, gezien, vorige_plek, vorige_gewicht, gewicht = signing.loads(
            request.POST.get("correctie", ""), salt=SALT, max_age=900,
        )
        if (gebruiker, locatie) != (request.user.pk, pk) or waarnemingen.get(str(vak)) != [gezien, gewicht]:
            raise signing.BadSignature
    except signing.BadSignature as fout:
        raise forms.ValidationError("De waarneming is gewijzigd of verlopen. Laad de controle opnieuw.") from fout

    with transaction.atomic():
        rollen = Rol.objects.select_for_update().filter(pk__in=[verwacht, gezien]).order_by("pk")
        per_id = {rol.pk: rol for rol in rollen}
        plek = Opslagplek.objects.select_for_update().filter(pk=vak, locatie_id=pk).first()
        rol = per_id.get(gezien)
        if (
            not plek or plek.rol_id != verwacht or (gezien is not None and rol is None)
            or _actuele_plek(rol) != vorige_plek or (rol and rol.restgewicht_gram != vorige_gewicht)
        ):
            raise forms.ValidationError("De voorraad is intussen gewijzigd. Controleer het vak opnieuw.")
        if rol and Printerpositie.objects.filter(rol=rol).exists():
            raise forms.ValidationError("Haal de rol eerst uit de geregistreerde printerpositie.")
        voor = {id: momentopname(item) for id, item in per_id.items()}
        if plek.rol_id != gezien:
            if rol and vorige_plek:
                Opslagplek.objects.filter(pk=vorige_plek, rol=rol).update(rol=None)
            plek.rol = rol
            plek.save(update_fields=["rol"])
        if rol and gewicht is not None:
            rol.restgewicht_gram = gewicht
            rol.op = gewicht == 0
            rol.save(update_fields=["restgewicht_gram", "op"])
        for bijgewerkt in Rol.objects.filter(pk__in=per_id):
            registreer(request, bijgewerkt, "Bewerkt", voor[bijgewerkt.pk])


@login_required
@require_http_methods(["GET", "POST"])
def controleren(request, pk):
    locatie = get_object_or_404(Opslaglocatie, pk=pk)
    sessie = request.session.get("voorraadcontrole", {})
    waarnemingen = {
        vak: waarde if isinstance(waarde, list) else [waarde, None]
        for vak, waarde in sessie.get("vakken", {}).items()
    } if sessie.get("locatie") == pk else {}
    actie = request.POST.get("actie")
    fout = ""
    if request.method == "POST" and actie == "wissen":
        request.session.pop("voorraadcontrole", None)
        return redirect("voorraadcontrole", pk=pk)
    if request.method == "POST" and actie == "corrigeren":
        try:
            _correctie(request, pk, waarnemingen)
            return redirect("voorraadcontrole", pk=pk)
        except forms.ValidationError as correctiefout:
            fout = correctiefout.messages[0]
        except (IntegrityError, OperationalError):
            fout = "De correctie kon niet worden opgeslagen. Controleer de actuele voorraad en probeer opnieuw."

    form = ControleForm(request.POST if request.method == "POST" and not actie else None)
    if form.is_valid():
        vak = label_pk(request, form.cleaned_data["vaklabel"], "opslag_plek")
        rollabel = form.cleaned_data["rollabel"]
        rol = label_pk(request, rollabel, "verbruik_boeken") if rollabel else None
        gewicht = form.cleaned_data["gewicht"]
        if not vak or not locatie.plekken.filter(pk=vak).exists():
            form.add_error("vaklabel", "Scan een vak uit deze kast of dit rek.")
        if rollabel and (not rol or not Rol.objects.filter(pk=rol).exists()):
            form.add_error("rollabel", "Dit rollabel is niet bekend in deze Spoelboek-installatie.")
        if gewicht is not None and not rol:
            form.add_error("gewicht", "Scan een rol als je het gewicht vastlegt.")
        if not form.errors:
            waarnemingen = {sleutel: waarde for sleutel, waarde in waarnemingen.items() if not rol or waarde[0] != rol}
            waarnemingen[str(vak)] = [rol, gewicht]
            request.session["voorraadcontrole"] = {"locatie": pk, "vakken": waarnemingen}
            return redirect("voorraadcontrole", pk=pk)
    plekken = list(locatie.plekken.select_related("rol__filament"))
    rollen = Rol.objects.select_related("filament", "opslagplek__locatie").in_bulk(
        gezien for gezien, _ in waarnemingen.values() if gezien is not None
    )
    regels = []
    for plek in plekken:
        gedaan = str(plek.pk) in waarnemingen
        gezien, gewicht = waarnemingen.get(str(plek.pk), [None, None])
        rol = rollen.get(gezien)
        afwijkend = gedaan and gezien != plek.rol_id
        gewichtsverschil = rol is not None and gewicht is not None and gewicht != rol.restgewicht_gram
        token = ""
        if (afwijkend or gewichtsverschil) and (gezien is None or rol is not None):
            token = signing.dumps([
                request.user.pk, pk, plek.pk, plek.rol_id, gezien, _actuele_plek(rol),
                rol.restgewicht_gram if rol else None, gewicht,
            ], salt=SALT)
        regels.append((plek, gedaan, gezien, rol, afwijkend, gewicht, gewichtsverschil, token))
    return render(request, "voorraadcontrole.html", {
        "locatie": locatie, "form": form, "regels": regels, "fout": fout,
        "gecontroleerd": sum(regel[1] for regel in regels), "afwijkingen": sum(regel[4] or regel[6] for regel in regels),
    })
