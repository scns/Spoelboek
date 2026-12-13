from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from .labelpdf import afdruk_pdf, dymo_afbeelding
from .labelformaten import PRESETS, STANDAARD
from .models import Aankoop, AlgemeneInstellingen, Opslaglocatie, Opslagplek, Rol


ROLVELDEN = {"code": "Rolnummer", "naam": "Kleurnaam", "merk": "Merk", "productlijn": "Productlijn", "materiaal": "Materiaal",
             "sku": "SKU", "diameter": "Diameter", "batch": "Batch", "kleur": "Kleurvlak", "qr": "QR-code"}
VAKVELDEN = {"code": "Vakcode", "naam": "Locatie", "rol": "Gekoppelde rol", "materiaal": "Materiaal",
             "kleur": "Kleurvlak", "qr": "QR-code"}


def _rol_label(rol):
    f = rol.filament
    return {"code": f"Rol {rol.pk}", "naam": f.kleur, "merk": f.merk, "productlijn": f.productlijn, "materiaal": f.materiaal,
            "sku": f"SKU {f.sku}" if f.sku else "",
            "diameter": f"{f.diameter:g} mm", "batch": f"Batch {rol.batch}" if rol.batch else "", "kleuren": f.hexkleuren,
            "qr": reverse("rol_qr", args=[rol.pk]), "qr_doel": reverse("verbruik_boeken", args=[rol.pk])}


def _vak_label(plek):
    rol = plek.rol
    return {"code": plek.vaknummer, "naam": plek.locatie.naam,
            "rol": f"Rol {rol.pk} · {rol.filament.kleur}" if rol else "",
            "materiaal": rol.filament.materiaal if rol else "", "kleuren": rol.filament.hexkleuren if rol else [],
            "qr": reverse("opslag_plek_qr", args=[plek.pk]), "qr_doel": reverse("opslag_plek", args=[plek.pk])}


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
        terug = reverse("detail", args=[rol.filament_id])
        titel = f"Rollabel · {pk}"
    elif soort == "vak":
        plek = get_object_or_404(vakken, pk=pk)
        labels = [_vak_label(plek)]
        terug = reverse("opslag_plek", args=[pk])
        titel = f"Vaklabel · {plek.vaknummer}"
    else:
        locatie = get_object_or_404(Opslaglocatie, pk=pk)
        labels = [_vak_label(plek) for plek in vakken.filter(locatie=locatie)]
        terug = reverse("opslag_detail", args=[pk])
        titel = f"Vaklabels · {locatie}"
    instellingen = AlgemeneInstellingen.huidig()
    presets = dict(PRESETS)
    if instellingen.label_breedte_mm and instellingen.label_hoogte_mm:
        breedte, hoogte = instellingen.label_breedte_mm, instellingen.label_hoogte_mm
        presets["eigen"] = (breedte, hoogte, f"Eigen afmetingen · {breedte} × {hoogte} mm")
    standaardformaat = instellingen.standaard_labelformaat
    if standaardformaat not in presets:
        standaardformaat = STANDAARD
    basis = [standaardformaat, instellingen.label_breedte_mm, instellingen.label_hoogte_mm]
    preset = request.GET.get("preset")
    if preset in presets:
        request.session["etiketformaat"] = preset
        request.session["etiketformaat_basis"] = basis
    elif request.session.get("etiketformaat_basis") == basis:
        preset = request.session.get("etiketformaat")
    if preset not in presets:
        preset = standaardformaat
    beschikbare = ROLVELDEN if roltype else VAKVELDEN
    sleutel = "rollabel_velden" if roltype else "vaklabel_velden"
    standaard = ["code", "naam", "qr", "merk", "materiaal", "sku"] if roltype else ["code", "naam", "qr"]
    if soort == "rol":
        standaard = [*standaard, "productlijn", "diameter", "batch"]
    velden = request.session.get(sleutel, standaard)
    lettergrootte = request.session.get("etiket_lettergrootte", "8")
    qr_positie = request.session.get("etiket_qr_positie", "rechts")
    opties = [*velden, *(code for code in beschikbare if code not in velden)]
    if request.GET.get("indeling") == "1":
        selectie = set(request.GET.getlist("veld"))
        velden = [veld for veld in opties if veld in selectie]
        def rang(veld):
            waarde = request.GET.get(f"rang_{veld}", "")
            return int(waarde) if waarde in {str(n) for n in range(1, len(beschikbare) + 1)} else len(beschikbare) + 1

        velden = sorted(velden, key=rang) or standaard
        request.session[sleutel] = velden
        if request.GET.get("lettergrootte") in {"6", "7", "8", "9", "10", "11", "12"}:
            lettergrootte = request.session["etiket_lettergrootte"] = request.GET["lettergrootte"]
        if request.GET.get("qr_positie") in {"links", "rechts"}:
            qr_positie = request.session["etiket_qr_positie"] = request.GET["qr_positie"]
    opties = [*velden, *(code for code in beschikbare if code not in velden)]
    for label in labels:
        label["regels"] = [(code, label.get(code)) for code in velden if code != "qr"]
    breedte, hoogte, _ = presets[preset]
    qr_maat = min(17, hoogte - 4, max(10, breedte * 35 // 100))
    bladen = [labels[i:i + 24] for i in range(0, len(labels), 24)] if preset == "a4" else [labels]
    if request.GET.get("uitvoer") == "dymo" and len(labels) == 1:
        return dymo_afbeelding(request, labels[0], breedte, hoogte, qr_maat if "qr" in velden else 0,
                               qr_positie, int(lettergrootte))
    if request.GET.get("uitvoer") == "pdf" and labels:
        return afdruk_pdf(request, bladen, preset, breedte, hoogte, qr_maat if "qr" in velden else 0,
                          qr_positie, int(lettergrootte))
    return render(request, "bulklabels.html", {
        "titel": titel, "terug": terug, "bladen": bladen, "labels": labels,
        "presets": presets, "preset": preset, "breedte": breedte, "hoogte": hoogte, "qr_maat": qr_maat,
        "veldopties": [(code, beschikbare[code]) for code in opties], "velden": velden,
        "lettergroottes": ["6", "7", "8", "9", "10", "11", "12"], "lettergrootte": lettergrootte,
        "qr_positie": qr_positie,
    })
