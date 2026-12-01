from urllib.parse import urlsplit

from django import forms
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.shortcuts import redirect, render
from django.urls import Resolver404, resolve, reverse
from django.views.decorators.http import require_http_methods

from .models import Opslagplek, Rol


def label_pk(request, waarde, route):
    try:
        url = urlsplit(waarde)
        if url.netloc and (url.scheme not in {"https", "http"} or url.netloc.lower() != request.get_host().lower()):
            return None
        match = resolve(url.path)
    except (ValueError, Resolver404):
        return None
    pk = match.kwargs.get("pk")
    return pk if match.url_name == route and isinstance(pk, int) and 0 < pk < 2**63 else None


class ScanForm(forms.Form):
    rollabel = forms.CharField(label="QR-link van de rol", max_length=500)
    vaklabel = forms.CharField(label="QR-link van het vak", max_length=500)


@login_required
@require_http_methods(["GET", "POST"])
def scannen(request):
    form = ScanForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        rol_pk = label_pk(request, form.cleaned_data["rollabel"], "verbruik_boeken")
        plek_pk = label_pk(request, form.cleaned_data["vaklabel"], "opslag_plek")
        rol = Rol.objects.filter(pk=rol_pk).first() if rol_pk else None
        plek = Opslagplek.objects.filter(pk=plek_pk).first() if plek_pk else None
        if not rol:
            form.add_error("rollabel", "Dit is geen rollabel van deze Spoelboek-installatie.")
        if not plek:
            form.add_error("vaklabel", "Dit is geen vaklabel van deze Spoelboek-installatie.")
        elif plek.rol_id is not None:
            form.add_error("vaklabel", "Dit vak is bezet. Scan een vrij vak.")
        if not form.errors:
            request.session["opslag_scanplek"] = signing.dumps(plek.pk, salt="opslag-scanplek")
            return redirect(f"{reverse('opslag_plek', args=[plek.pk])}?rol={rol.pk}")
    return render(request, "rolscanner.html", {"form": form})
