import asyncio
import json
from functools import wraps
from secrets import compare_digest

from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.handlers.asgi import ASGIRequest
from django.core.paginator import Paginator
from django.db import close_old_connections
from django.db.models import Count, Q, Sum
from django.http import JsonResponse, StreamingHttpResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from .models import Opslaglocatie, Rol


def _tokenfout(request):
    token = settings.VOORRAAD_API_TOKEN
    if not token:
        return JsonResponse({"fout": "Voorraad-API is uitgeschakeld."}, status=404)
    schema, _, waarde = request.headers.get("Authorization", "").partition(" ")
    if schema.lower() != "bearer" or not compare_digest(waarde.encode(), token.encode()):
        return JsonResponse(
            {"fout": "Geldig API-token vereist."}, status=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
    return None


def voorraad_token(view):
    @wraps(view)
    @never_cache
    @require_safe
    def beveiligd(request):
        fout = _tokenfout(request)
        return fout if fout is not None else view(request)
    return beveiligd


def _voorraadgegevens():
    rollen = Rol.objects.filter(gearchiveerd=False)
    beschikbaar = rollen.op_voorraad()
    cijfers = beschikbaar.aggregate(
        rollen_op_voorraad=Count("pk"),
        bekend_gewicht=Sum("restgewicht_gram", default=0),
        rollen_onbekend_gewicht=Count("pk", filter=Q(restgewicht_gram__isnull=True)),
    )
    cijfers["restgewicht_gram"] = cijfers.pop("bekend_gewicht")
    cijfers["rollen_besteld"] = rollen.filter(aankoopregel__binnen=False).count()
    cijfers["rollen_leeg"] = rollen.binnen().filter(op=True).count()
    cijfers["vrije_opslagplekken"] = 0
    locaties = []
    for locatie in Opslaglocatie.objects.annotate(
        plekken_totaal=Count("plekken"), bezet=Count("plekken", filter=Q(plekken__rol__isnull=False)),
    ):
        vrij = locatie.plekken_totaal - locatie.bezet
        cijfers["vrije_opslagplekken"] += vrij
        locaties.append({"id": locatie.pk, "naam": locatie.naam, "totaal": locatie.plekken_totaal,
                         "bezet": locatie.bezet, "vrij": vrij})
    return {**cijfers, "opslaglocaties": locaties}


@voorraad_token
def voorraad(request):
    return JsonResponse(_voorraadgegevens())


def _momentopname():
    close_old_connections()
    try:
        # Vergelijk ook individuele rollen: een ruil van twee rollen kan de totalen gelijk houden.
        rollen = list(Rol.objects.filter(gearchiveerd=False).order_by("pk").values_list(
            "pk", "restgewicht_gram", "op", "aankoopregel__binnen", "opslagplek__pk", "printerpositie__pk",
            "opslagplek__locatie__naam", "opslagplek__locatie__locatiecode", "opslagplek__rij", "opslagplek__plaats",
            "printerpositie__naam", "printerpositie__printer__naam",
            "filament__kleur", "filament__materiaal", "filament__merk", "filament__hexkleur",
        ))
        return _voorraadgegevens(), rollen
    finally:
        close_old_connections()


async def _gebeurtenissen():
    vorig = None
    for _ in range(12):
        gegevens, rollen = await sync_to_async(_momentopname)()
        momentopname = gegevens, rollen
        if momentopname == vorig:
            yield ": heartbeat\n\n"
        else:
            yield f"event: voorraad\ndata: {json.dumps(gegevens)}\n\n"
            vorig = momentopname
        await asyncio.sleep(5)


@never_cache
@require_safe
async def voorraad_live(request):
    fout = _tokenfout(request)
    if fout is not None:
        return fout
    if not isinstance(request, ASGIRequest):
        return JsonResponse({"fout": "Live voorraad vereist een ASGI-server."}, status=503)
    return StreamingHttpResponse(
        _gebeurtenissen(), content_type="text/event-stream",
        headers={"X-Accel-Buffering": "no"},
    )


@voorraad_token
def rollen(request):
    lijst = Rol.objects.filter(gearchiveerd=False).select_related(
        "filament", "aankoopregel", "opslagplek__locatie", "printerpositie__printer",
    ).order_by("pk")
    pagina = Paginator(lijst, 100).get_page(request.GET.get("pagina"))
    resultaten = []
    for rol in pagina:
        plek = getattr(rol, "opslagplek", None)
        positie = getattr(rol, "printerpositie", None)
        if rol.besteld:
            status = "besteld"
        elif rol.op:
            status = "leeg"
        else:
            status = "op_voorraad"
        resultaten.append({
            "id": rol.pk, "kleur": rol.filament.kleur, "hexkleuren": rol.filament.hexkleuren,
            "materiaal": rol.filament.materiaal, "merk": rol.filament.merk,
            "status": status, "restgewicht_gram": rol.restgewicht_gram,
            "locatie": plek.locatie.naam if plek else None,
            "vak": plek.vaknummer if plek else None,
            "printerpositie": str(positie) if positie else None,
        })
    return JsonResponse({
        "rollen": resultaten, "pagina": pagina.number, "totaal": pagina.paginator.count,
        "volgende_pagina": pagina.next_page_number() if pagina.has_next() else None,
    })
