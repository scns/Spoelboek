import base64
import binascii
import json
from http.client import HTTPConnection, HTTPException

from django.contrib.auth.decorators import login_required
from django.core.exceptions import RequestDataTooBig, ValidationError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .creality import lan_adres
from .models import Printer

MAX_SDP = 32_768
MAX_ANTWOORD = 65_536


def _video_sdp(sdp):
    if not isinstance(sdp, str) or not sdp.startswith("v=0"):
        return False
    media = [regel for regel in sdp.splitlines() if regel.startswith("m=")]
    return len(media) == 1 and media[0].startswith("m=video ")


def _antwoord(adres, sdp):
    payload = base64.b64encode(json.dumps({"type": "offer", "sdp": sdp}).encode("utf-8"))
    bestemming = f"http://{adres}:8000"
    verbinding = HTTPConnection(adres, 8000, timeout=4)
    try:
        verbinding.request("POST", "/call/webrtc_local", payload, {
            "Content-Type": "plain/text",
            "Origin": bestemming,
            "Referer": f"{bestemming}/",
        })
        antwoord = verbinding.getresponse()
        if antwoord.status != 200:
            return None
        inhoud = antwoord.read(MAX_ANTWOORD + 1)
        if len(inhoud) > MAX_ANTWOORD:
            return None
        tekst = inhoud.decode("utf-8").strip()
        if not tekst.startswith("v=0"):
            gegevens = json.loads(base64.b64decode(tekst, validate=True))
            tekst = gegevens.get("sdp") if isinstance(gegevens, dict) else None
        return tekst if _video_sdp(tekst) else None
    except (HTTPException, OSError, ValueError, binascii.Error):
        return None
    finally:
        verbinding.close()


@login_required
@require_POST
@never_cache
def verbinden(request, pk):
    printer = get_object_or_404(Printer, pk=pk)
    try:
        adres = lan_adres(printer.creality_ip)
    except ValidationError:
        return JsonResponse({"fout": "Stel eerst het lokale Creality-adres in."}, status=400)
    try:
        lengte = int(request.META.get("CONTENT_LENGTH") or "0")
        if not 0 < lengte <= MAX_SDP:
            raise ValueError
        inhoud = request.body
        if len(inhoud) > MAX_SDP:
            raise ValueError
        sdp = inhoud.decode("utf-8")
        if not _video_sdp(sdp) or "a=recvonly" not in sdp.splitlines():
            raise ValueError
    except (ValueError, RequestDataTooBig):
        return JsonResponse({"fout": "Ongeldige aanvraag voor camerabeeld."}, status=400)
    antwoord = _antwoord(adres, sdp)
    if antwoord is None:
        return JsonResponse({"fout": "De printer gaf geen WebRTC-antwoord. Controleer of de camera beschikbaar is."}, status=502)
    return JsonResponse({"type": "answer", "sdp": antwoord})
