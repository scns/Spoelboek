from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import permission_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from .models import Logboekregel

WERKPLAATS = "Werkplaats"
WERKPLAATS_ROUTES = {
    "login", "logout", "vormgeving", "collectie", "detail", "foto", "proefprintfoto", "proefprintoverzicht", "handleiding",
    "rollen", "rol_bewerken", "rol_label", "rol_label_indeling", "rol_qr", "rolgeschiedenis", "rolscanner",
    "rol_drogen", "droogbeurt_bewerken", "droogbeurt_verwijderen",
    "verbruik_boeken", "verbruik_verplaatsen", "verbruik_verwijderen",
    "opslag", "opslag_detail", "opslag_plek", "rol_plek_kiezen", "opslag_verplaatsen", "opslag_plek_scan",
    "opslag_plek_label", "opslag_plek_qr", "vak_label_indeling", "opslag_labels", "voorraadcontrole",
    "voorraadfilter_opslaan", "voorraadfilter_openen", "voorraadfilter_verwijderen", "voorraadfilter_bewerken",
}


class WerkplaatsToegang:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        gebruiker = request.user
        route = request.resolver_match.url_name
        request.werkplaats_gebruiker = (
            gebruiker.is_authenticated and not gebruiker.is_superuser
            and gebruiker.groups.filter(name=WERKPLAATS).exists()
        )
        if not request.werkplaats_gebruiker:
            return None
        if route in {"startpagina", "dashboard"}:
            return redirect("rollen")
        if route not in WERKPLAATS_ROUTES:
            raise PermissionDenied
        if route == "rollen" and request.GET.get("export") == "verbruik":
            raise PermissionDenied
        if route == "detail" and request.GET.get("tab") in {"aankopen", "orders"}:
            raise PermissionDenied
        return None


@permission_required("auth.change_user", raise_exception=True)
@never_cache
@require_http_methods(["GET", "POST"])
def gebruikers(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    form = UserCreationForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        with transaction.atomic():
            account = form.save()
            groep, _ = Group.objects.get_or_create(name=WERKPLAATS)
            account.groups.add(groep)
            Logboekregel.objects.create(gebruiker=request.user.get_username(), actie="Toegevoegd",
                record=f"Gebruiker {account.get_username()}", wijzigingen=[{"veld": "Rol", "voor": "", "na": WERKPLAATS}])
        return redirect("gebruikers")
    accounts = get_user_model().objects.filter(is_superuser=False, is_staff=False).prefetch_related("groups").order_by("username")
    return render(request, "gebruikers.html", {"form": form, "accounts": [
        (account, any(groep.name == WERKPLAATS for groep in account.groups.all())) for account in accounts
    ]})


class RolForm(forms.Form):
    rol = forms.ChoiceField(choices=[("werkplaats", "Werkplaats"), ("volledig", "Volledige app-toegang")])


@permission_required("auth.change_user", raise_exception=True)
@require_POST
@transaction.atomic
def rol_wijzigen(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied
    account = get_object_or_404(get_user_model().objects.select_for_update(), pk=pk, is_superuser=False, is_staff=False)
    form = RolForm(request.POST)
    if not form.is_valid():
        raise PermissionDenied
    groep, _ = Group.objects.get_or_create(name=WERKPLAATS)
    beperkt = account.groups.filter(pk=groep.pk).exists()
    werkplaats = form.cleaned_data["rol"] == "werkplaats"
    if werkplaats != beperkt:
        if werkplaats:
            account.groups.add(groep)
        else:
            account.groups.remove(groep)
        Logboekregel.objects.create(gebruiker=request.user.get_username(), actie="Bewerkt",
            record=f"Gebruiker {account.get_username()}", wijzigingen=[
                {"veld": "Rol", "voor": WERKPLAATS if beperkt else "Volledige app-toegang",
                 "na": WERKPLAATS if werkplaats else "Volledige app-toegang"},
            ])
    return redirect("gebruikers")


@permission_required("auth.change_user", raise_exception=True)
@require_POST
@transaction.atomic
def actief_wijzigen(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied
    account = get_object_or_404(get_user_model().objects.select_for_update(), pk=pk, is_superuser=False, is_staff=False)
    waarde = request.POST.get("actief")
    if waarde not in {"0", "1"}:
        raise PermissionDenied
    actief = waarde == "1"
    if account.is_active != actief:
        account.is_active = actief
        account.save(update_fields=["is_active"])
        Logboekregel.objects.create(
            gebruiker=request.user.get_username(), actie="Bewerkt", record=f"Gebruiker {account.get_username()}",
            wijzigingen=[{"veld": "Actief", "voor": "Nee" if actief else "Ja", "na": "Ja" if actief else "Nee"}],
        )
    return redirect("gebruikers")
