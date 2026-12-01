import json
from math import isfinite, pi
from http.client import HTTPConnection, HTTPException
from pathlib import PurePosixPath
import re
from ipaddress import ip_address, ip_network
from time import monotonic, time

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.utils.timezone import now
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

from .models import AlgemeneInstellingen, CFSMonitor, CFSPrintmeting, Printer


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


def _getal(waarde):
    if type(waarde) in (float, int) and 0 <= waarde <= 10**12 and isfinite(waarde):
        return waarde
    return None


def _rolmeting(sleuf, positie):
    if not positie or not positie.rol_id:
        return None
    filament = positie.rol.filament
    dichtheid = re.fullmatch(r"([0-9]+(?:[.,][0-9]+)?)\s*(?:g/cm[³3])?", filament.dichtheid.strip(), re.IGNORECASE)
    gram_per_mm = None
    if dichtheid:
        soortelijk = float(dichtheid[1].replace(",", "."))
        if soortelijk > 0:
            gram_per_mm = pi * (float(filament.diameter) / 2) ** 2 * soortelijk / 1000
    return {
        "sleuf": sleuf, "rol": str(positie.rol_id), "filament": str(filament),
        "gram_per_mm": gram_per_mm,
    }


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
                "voortgang": voortgang, "actief": status.get("state") in {"printing", "paused"},
                "staat": status.get("state"), "job": bestand[:512] if isinstance(bestand, str) else "",
                "duur": _getal(status.get("total_duration")), "mm": _getal(status.get("filament_used"))}
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        return None
    finally:
        verbinding.close()


def lees_telemetrie(adres):
    sleuven = []
    fout = ""
    if adres:
        try:
            sleuven = cfs_status(adres)
        except ValidationError as probleem:
            fout = probleem.messages[0]
    else:
        fout = "Vul eerst het Creality-IP-adres in bij deze printer."
    cfs_tijd = monotonic()
    printinfo = printstatus(adres) if adres else None
    return {"sleuven": sleuven, "printinfo": printinfo, "fout": fout, "tijd": time(),
            "synchroon": monotonic() - cfs_tijd <= 1}


def cfs_koppelingen(printer):
    return {
        (positie.cfs_box, positie.cfs_sleuf): positie
        for positie in printer.actieve_posities().filter(cfs_box__isnull=False).select_related("rol__filament")
    }


def filamentmeting(telemetrie, koppelingen):
    printinfo = telemetrie["printinfo"]
    if not printinfo:
        return None
    if printinfo["staat"] == "standby" and not printinfo["job"]:
        return {"staat": "standby", "job": ""}
    if printinfo["mm"] is None:
        return None
    actief = [(sleuf["box"], sleuf["sleuf"]) for sleuf in telemetrie["sleuven"] if sleuf["actief"]]
    rol = None
    if len(actief) == 1 and telemetrie["synchroon"]:
        box, sleuf = actief[0]
        rol = _rolmeting(f"CFS{box:02d}-S{sleuf:02d}", koppelingen.get((box, sleuf)))
    return {"mm": printinfo["mm"], "job": printinfo["job"], "duur": printinfo["duur"],
            "staat": printinfo["staat"], "tijd": telemetrie["tijd"], "rol": rol}


@login_required
@require_safe
@never_cache
def overzicht(request, pk):
    printer = get_object_or_404(Printer, pk=pk)
    interval = AlgemeneInstellingen.huidig().cfs_refresh_seconden
    monitor = CFSMonitor.objects.filter(printer=printer).first()
    actief_monitor = bool(
        monitor and monitor.status.get("adres") == printer.creality_ip
        and (now() - monitor.bijgewerkt).total_seconds() <= interval * 2 + 5
    )
    telemetrie = monitor.status if actief_monitor else lees_telemetrie(printer.creality_ip)
    status, printinfo, fout = (telemetrie[veld] for veld in ("sleuven", "printinfo", "fout"))
    koppelingen = cfs_koppelingen(printer)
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
    sjabloon = "creality_cfs_status.html" if request.GET.get("fragment") == "1" else "creality_cfs.html"
    return render(request, sjabloon, {
        "printer": printer, "boxen": per_box, "fout": fout, "automatisch": automatisch,
        "printinfo": printinfo, "actieve_sleuven": actieves, "box_filter": box_filter,
        "onbekende_boxen": sorted({box for box, _ in telemetrie} - box_ids),
        "meting": monitor.meting if monitor else {}, "interval": interval,
        "actief_monitor": actief_monitor, "bijgewerkt": monitor.bijgewerkt if monitor else None,
        "eerdere_metingen": CFSPrintmeting.objects.filter(printer=printer)[:10],
    })
