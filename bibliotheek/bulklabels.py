from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from .models import Aankoop, Opslaglocatie, Opslagplek, Rol


PRESETS = {
    "60x30": (60, 30, "60 × 30 mm"),
    "50x25": (50, 25, "50 × 25 mm"),
    "a4": (63, 34, "A4 · 3 × 8 etiketten van 63 × 34 mm"),
}
ROLVELDEN = {"code": "Rolnummer", "naam": "Kleurnaam", "merk": "Merk", "materiaal": "Materiaal",
             "batch": "Batch", "kleur": "Kleurvlak", "qr": "QR-code"}
VAKVELDEN = {"code": "Vakcode", "naam": "Locatie", "rol": "Gekoppelde rol", "materiaal": "Materiaal",
             "kleur": "Kleurvlak", "qr": "QR-code"}


def _rol_label(rol):
    f = rol.filament
    return {"code": f"Rol {rol.pk}", "naam": f.kleur, "merk": f.merk, "materiaal": f.materiaal,
            "batch": f"Batch {rol.batch}" if rol.batch else "", "kleuren": f.hexkleuren,
            "qr": reverse("rol_qr", args=[rol.pk])}


def _vak_label(plek):
    rol = plek.rol
    return {"code": plek.vaknummer, "naam": plek.locatie.naam,
            "rol": f"Rol {rol.pk} · {rol.filament.kleur}" if rol else "",
            "materiaal": rol.filament.materiaal if rol else "", "kleuren": rol.filament.hexkleuren if rol else [],
            "qr": reverse("opslag_plek_qr", args=[plek.pk])}


@login_required
def afdrukken(request, pk, soort):
    rollen = Rol.objects.select_related("filament")
    vakken = Opslagplek.objects.select_related("locatie", "rol__filament")
    roltype = soort in {"rollen", "rol"}
    if soort == "rollen":
        aankoop = get_object_or_404(Aankoop, pk=pk)
        labels = [_rol_label(rol) for rol in rollen.filter(aankoopregel__aankoop=aankoop).order_by("pk")]
        terug = reverse("aankopen") + f"#aankoop-{pk}"
        titel = f"Rollabels · aankoop {pk}"
    elif soort == "rol":
        rol = get_object_or_404(rollen, pk=pk)
        labels = [_rol_label(rol)]
        terug = reverse("rol_label", args=[pk])
        titel = f"Rollabel · {pk}"
    elif soort == "vak":
        plek = get_object_or_404(vakken, pk=pk)
        labels = [_vak_label(plek)]
        terug = reverse("opslag_plek_label", args=[pk])
        titel = f"Vaklabel · {plek.vaknummer}"
    else:
        locatie = get_object_or_404(Opslaglocatie, pk=pk)
        labels = [_vak_label(plek) for plek in vakken.filter(locatie=locatie)]
        terug = reverse("opslag_detail", args=[pk])
        titel = f"Vaklabels · {locatie}"
    preset = request.GET.get("preset") or request.session.get("etiketformaat", "60x30")
    if preset not in PRESETS:
        preset = "60x30"
    if request.GET.get("preset") in PRESETS:
        request.session["etiketformaat"] = preset
    beschikbare = ROLVELDEN if roltype else VAKVELDEN
    sleutel = "rollabel_velden" if roltype else "vaklabel_velden"
    standaard = ["code", "naam", "qr", "merk", "materiaal"] if roltype else ["code", "naam", "qr"]
    velden = request.session.get(sleutel, standaard)
    if request.GET.get("indeling") == "1":
        selectie = set(request.GET.getlist("veld"))
        velden = [veld for veld in beschikbare if veld in selectie] or standaard
        request.session[sleutel] = velden
    breedte, hoogte, _ = PRESETS[preset]
    bladen = [labels[i:i + 24] for i in range(0, len(labels), 24)] if preset == "a4" else [labels]
    return render(request, "bulklabels.html", {
        "titel": titel, "terug": terug, "bladen": bladen, "labels": labels,
        "presets": PRESETS, "preset": preset, "breedte": breedte, "hoogte": hoogte,
        "beschikbare": beschikbare, "velden": velden,
    })
