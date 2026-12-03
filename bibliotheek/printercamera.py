import base64
import binascii
import json
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from urllib.parse import urlencode, urlsplit

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import RequestDataTooBig, ValidationError
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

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


@login_required
@require_GET
@never_cache
def beeld(request, pk):
    printer = get_object_or_404(Printer, pk=pk)
    if not settings.GO2RTC_URL:
        return JsonResponse({"fout": "Servercamera is niet ingesteld."}, status=404)
    try:
        adres = lan_adres(printer.creality_ip)
        url = urlsplit(settings.GO2RTC_URL)
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username
                or url.password or url.query or url.fragment):
            raise ValueError
        verbindingstype = HTTPSConnection if url.scheme == "https" else HTTPConnection
        verbinding = verbindingstype(url.hostname, url.port, timeout=4)
        try:
            bron = "creality_k2_" + adres.replace(".", "_")
            verbinding.request("GET", f"{url.path.rstrip('/')}/api/frame.jpeg?{urlencode({'src': bron})}")
            antwoord = verbinding.getresponse()
            inhoudstype = antwoord.getheader("Content-Type", "").split(";")[0].strip().lower()
            if antwoord.status == 200 and inhoudstype == "image/jpeg":
                maximum = 2 * 1024 * 1024
                jpeg = antwoord.read(maximum + 1)
                if len(jpeg) <= maximum and jpeg.startswith(b"\xff\xd8") and jpeg.endswith(b"\xff\xd9"):
                    return HttpResponse(jpeg, content_type="image/jpeg")
        finally:
            verbinding.close()
    except (HTTPException, OSError, ValidationError, ValueError):
        pass
    return JsonResponse({"fout": "Geen camerabeeld via go2rtc. Controleer de streamnaam en JPEG-ondersteuning."}, status=502)
