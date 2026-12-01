import json
from ipaddress import ip_address, ip_network
from time import monotonic

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe
from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

from .models import Printer


MAX_CFS = 4
LAN_NETWERKEN = tuple(map(ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def lan_adres(waarde):
    try:
        adres = ip_address(waarde)
        if any(adres in netwerk for netwerk in LAN_NETWERKEN):
            return str(adres)
    except ValueError:
        pass
    raise ValidationError("Vul het lokale IPv4-adres van de Creality-printer in.")


def _nummer(waarde, maximum):
    if type(waarde) is int:
        return waarde if 0 <= waarde <= maximum else None
    if isinstance(waarde, str) and waarde.isascii() and waarde.isdecimal() and len(waarde) <= 3:
        return _nummer(int(waarde), maximum)
    return None


def _tekst(waarde):
    return waarde[:80] if isinstance(waarde, str) else ""


def _lees_sleuven(gegevens):
    dozen = gegevens.get("materialBoxs")
    if not isinstance(dozen, list):
        return []
    per_box = {}
    for doos in dozen:
        if not isinstance(doos, dict) or _nummer(doos.get("type", 0), 255) != 0:
            continue
        box = _nummer(doos.get("id"), 255)
        materialen = doos.get("materials")
        if box is None or not isinstance(materialen, list):
            continue
        sleuven = per_box.setdefault(box, {})
        for vak in materialen:
            if not isinstance(vak, dict):
                continue
            sleuf = _nummer(vak.get("id"), 3)
            if sleuf is None:
                continue
            sleuven[sleuf] = {
                "box": box, "sleuf": sleuf + 1,
                "actief": vak.get("selected") is True or _nummer(vak.get("selected"), 1) == 1,
                "materiaal": _tekst(vak.get("type")), "kleur": _tekst(vak.get("color")),
                "naam": _tekst(vak.get("name")), "percentage": _nummer(vak.get("percent"), 100),
            }
    return [per_box[box][sleuf] for box in sorted(per_box)[:MAX_CFS] for sleuf in sorted(per_box[box])]


def cfs_status(adres):
    adres = lan_adres(adres)
    try:
        with connect(f"ws://{adres}:9999", subprotocols=["wsslicer"], proxy=None,
                     open_timeout=2, close_timeout=0.2, max_size=262144) as verbinding:
            verbinding.send(json.dumps({"method": "get", "params": {"boxsInfo": 1}}))
            einde = monotonic() + 2
            while monotonic() < einde:
                bericht = json.loads(verbinding.recv(timeout=max(0, einde - monotonic())))
                if isinstance(bericht, dict) and isinstance(bericht.get("boxsInfo"), dict):
                    return _lees_sleuven(bericht["boxsInfo"])
    except (OSError, WebSocketException, ValueError):
        pass
    raise ValidationError("De Creality-printer gaf geen bruikbare CFS-status terug.")


@login_required
@require_safe
def overzicht(request, pk):
    printer = get_object_or_404(Printer, pk=pk)
    status = []
    fout = ""
    if printer.creality_ip:
        try:
            status = cfs_status(printer.creality_ip)
        except ValidationError as probleem:
            fout = probleem.messages[0]
    else:
        fout = "Vul eerst het Creality-IP-adres in bij deze printer."
    koppelingen = {
        (positie.cfs_box, positie.cfs_sleuf): positie
        for positie in printer.posities.filter(cfs_box__isnull=False).select_related("rol__filament")
    }
    for sleuf in status:
        sleuf["positie"] = koppelingen.get((sleuf["box"], sleuf["sleuf"]))
    automatisch = request.GET.get("live") == "1"
    return render(request, "creality_cfs.html", {
        "printer": printer, "sleuven": status, "fout": fout, "automatisch": automatisch,
    })
