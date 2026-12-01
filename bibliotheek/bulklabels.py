from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from .models import Aankoop, Opslaglocatie, Rol


PRESETS = {
    "60x30": (60, 30, "60 × 30 mm"),
    "50x25": (50, 25, "50 × 25 mm"),
    "a4": (63, 34, "A4 · 3 × 8 etiketten van 63 × 34 mm"),
}


@login_required
def afdrukken(request, pk, soort):
    if soort == "rollen":
        aankoop = get_object_or_404(Aankoop, pk=pk)
        rollen = Rol.objects.filter(aankoopregel__aankoop=aankoop).select_related("filament").order_by("pk")
        labels = [(f"Rol {rol.pk}", str(rol.filament), reverse("rol_qr", args=[rol.pk])) for rol in rollen]
        terug = reverse("aankopen") + f"#aankoop-{pk}"
        titel = f"Rollabels · aankoop {pk}"
    else:
        locatie = get_object_or_404(Opslaglocatie, pk=pk)
        labels = [(plek.vaknummer, locatie.naam, reverse("opslag_plek_qr", args=[plek.pk])) for plek in locatie.plekken.all()]
        terug = reverse("opslag_detail", args=[pk])
        titel = f"Vaklabels · {locatie}"
    preset = request.GET.get("preset") or request.session.get("etiketformaat", "60x30")
    if preset not in PRESETS:
        preset = "60x30"
    if request.GET.get("preset") in PRESETS:
        request.session["etiketformaat"] = preset
    breedte, hoogte, _ = PRESETS[preset]
    bladen = [labels[i:i + 24] for i in range(0, len(labels), 24)] if preset == "a4" else [labels]
    return render(request, "bulklabels.html", {
        "titel": titel, "terug": terug, "bladen": bladen, "labels": labels,
        "presets": PRESETS, "preset": preset, "breedte": breedte, "hoogte": hoogte,
    })
