import json
from http.client import HTTPConnection, HTTPException
from pathlib import PurePosixPath
import re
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


def maak_cfs_posities(printer):
    posities = list(printer.posities.all())
    namen = {positie.naam for positie in posities}
    sleutels = {(positie.cfs_box, positie.cfs_sleuf) for positie in posities}
    for box in printer.cfs_boxen():
        for sleuf in range(1, 5):
            if (box, sleuf) in sleutels:
                continue
            basis = f"CFS{box:02d}-S{sleuf:02d}"
            naam = basis
            volgnummer = 2
            while naam in namen:
                naam = f"{basis} ({volgnummer})"
                volgnummer += 1
            printer.posities.create(naam=naam, cfs_box=box, cfs_sleuf=sleuf)
            namen.add(naam)


def printstatus(adres):
    try:
        adres = lan_adres(adres)
    except ValidationError:
        return None
    verbinding = HTTPConnection(adres, 7125, timeout=1.5)
    try:
        verbinding.request("GET", "/printer/objects/query?print_stats")
        antwoord = verbinding.getresponse()
        if antwoord.status != 200:
            return None
        inhoud = antwoord.read(65537)
        if len(inhoud) > 65536:
            return None
        status = json.loads(inhoud)["result"]["status"]["print_stats"]
        labels = {"printing": "Aan het printen", "paused": "Gepauzeerd", "complete": "Afgerond",
                  "completed": "Afgerond", "standby": "Stand-by", "cancelled": "Geannuleerd", "error": "Printfout"}
        info = status.get("info") or {}
        huidig, totaal = info.get("current_layer"), info.get("total_layer")
        voortgang = None
        if type(huidig) is int and type(totaal) is int and 0 <= huidig <= totaal and totaal > 0:
            voortgang = huidig * 100 // totaal
        bestand = status.get("filename")
        return {"label": labels.get(status.get("state"), "Status onbekend"),
                "bestand": PurePosixPath(bestand).name[:150] if isinstance(bestand, str) else "",
                "voortgang": voortgang, "actief": status.get("state") in {"printing", "paused"}}
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        return None
    finally:
        verbinding.close()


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
    printinfo = printstatus(printer.creality_ip) if printer.creality_ip else None
    koppelingen = {
        (positie.cfs_box, positie.cfs_sleuf): positie
        for positie in printer.actieve_posities().filter(cfs_box__isnull=False).select_related("rol__filament")
    }
    per_box = {}
    actieves = []
    telemetrie = {(sleuf["box"], sleuf["sleuf"]): sleuf for sleuf in status}
    box_ids = set(printer.cfs_boxen()) if printer.aantal_cfs is not None else {
        box for box, _ in koppelingen.keys() | telemetrie.keys()
    }
    for box in sorted(box_ids):
        for nummer in range(1, 5):
            data = telemetrie.get((box, nummer), {})
            positie = koppelingen.get((box, nummer))
            kleur = data.get("kleur", "")
            kleur = f"#{kleur.lstrip('#')}" if re.fullmatch(r"#?[0-9a-fA-F]{6}", kleur) else ""
            if positie and positie.rol_id and positie.rol.filament.hexkleuren:
                kleur = positie.rol.filament.hexkleuren[0]
            sleuf = {**data, "kleur": kleur, "sleuf": nummer, "positie": positie}
            per_box.setdefault(box, []).append(sleuf)
            if data.get("actief"):
                actieves.append(f"CFS{box:02d}-S{nummer:02d}")
    box_filter = request.GET.get("box", "")
    if box_filter.isascii() and box_filter.isdecimal() and len(box_filter) <= 3:
        per_box = {box: sleuven for box, sleuven in per_box.items() if box == int(box_filter)}
    else:
        box_filter = ""
    automatisch = request.GET.get("live") == "1"
    return render(request, "creality_cfs.html", {
        "printer": printer, "boxen": per_box, "fout": fout, "automatisch": automatisch,
        "printinfo": printinfo, "actieve_sleuven": actieves, "box_filter": box_filter,
        "onbekende_boxen": sorted({box for box, _ in telemetrie} - box_ids),
    })
