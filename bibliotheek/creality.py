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

from .models import AlgemeneInstellingen, CFSMonitor, CFSPrintmeting, Opdracht, Printer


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
    eigenschappen = {}
    dozen = None
    box_tijd = None
    velden = {"boxTemp", "targetBoxTemp", "nozzleTemp", "targetNozzleTemp", "bedTemp0", "targetBedTemp0",
              "printProgress", "dProgress", "printLeftTime", "printFileName"}
    try:
        with connect(f"ws://{adres}:9999", subprotocols=["wsslicer"], proxy=None,
                     open_timeout=2, close_timeout=0.2, max_size=262144) as verbinding:
            verbinding.send(json.dumps({"method": "get", "params": {"ReqPrinterPara": 1}}))
            verbinding.send(json.dumps({"method": "get", "params": {"boxsInfo": 1}}))
            einde = monotonic() + 2
            while monotonic() < einde:
                bericht = json.loads(verbinding.recv(timeout=max(0, einde - monotonic())))
                if not isinstance(bericht, dict):
                    continue
                eigenschappen.update({veld: bericht[veld] for veld in velden if veld in bericht})
                if isinstance(bericht.get("boxsInfo"), dict):
                    dozen = bericht["boxsInfo"]
                    if box_tijd is None:
                        einde = min(einde, monotonic() + 0.2)
                    box_tijd = monotonic()
                if dozen is not None and eigenschappen:
                    break
    except (OSError, WebSocketException, ValueError):
        pass
    if dozen is None and not eigenschappen:
        raise ValidationError("De Creality-printer gaf geen bruikbare CFS-status terug.")
    klimaat = {}
    materiaalboxen = (dozen or {}).get("materialBoxs")
    for doos in materiaalboxen if isinstance(materiaalboxen, list) else []:
        if isinstance(doos, dict) and _nummer(doos.get("type", 0), 255) == 0:
            nummer = _nummer(doos.get("id"), 255)
            if nummer is not None:
                klimaat[str(nummer)] = {"temperatuur": _decimaal(doos.get("temp"), 120),
                                        "luchtvochtigheid": _decimaal(doos.get("humidity"), 100)}
    return _lees_sleuven(dozen or {}), eigenschappen, klimaat, box_tijd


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


def _decimaal(waarde, bovengrens):
    try:
        getal = float(waarde) if type(waarde) in (str, int, float) else None
    except (ValueError, OverflowError):
        return None
    return getal if getal is not None and 0 <= getal <= bovengrens else None


def _temperaturen(objecten, creality):
    temperaturen = []
    for label, veld, gemeten, doel in (
        ("Nozzle", "extruder", "nozzleTemp", "targetNozzleTemp"),
        ("Printbed", "heater_bed", "bedTemp0", "targetBedTemp0"),
        ("Printkamer", "heater_generic chamber_heater", "boxTemp", "targetBoxTemp"),
    ):
        sensor = objecten.get(veld)
        sensor = sensor if isinstance(sensor, dict) else {}
        temperatuur = _decimaal(sensor.get("temperature"), 500)
        streefwaarde = _decimaal(sensor.get("target"), 500)
        if temperatuur is None:
            temperatuur = _decimaal(creality.get(gemeten), 500)
        if streefwaarde is None:
            streefwaarde = _decimaal(creality.get(doel), 500)
        if temperatuur is not None or streefwaarde is not None:
            temperaturen.append({"label": label, "gemeten": temperatuur, "doel": streefwaarde})
    return temperaturen


def _duurtekst(seconden):
    if seconden is None:
        return ""
    minuten = int(seconden) // 60
    return f"{minuten // 60} u {minuten % 60:02d} min" if minuten >= 60 else f"{minuten} min"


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


def printstatus(adres, creality=None):
    creality = creality or {}
    try:
        adres = lan_adres(adres)
    except ValidationError:
        return None
    verbinding = HTTPConnection(adres, 7125, timeout=1.5)
    try:
        verbinding.request("GET", "/printer/objects/query?print_stats&extruder&heater_bed&display_status")
        antwoord = verbinding.getresponse()
        if antwoord.status in {400, 404}:
            verbinding.close()
            verbinding.request("GET", "/printer/objects/query?print_stats")
            antwoord = verbinding.getresponse()
        if antwoord.status != 200:
            return None
        inhoud = antwoord.read(65537)
        if len(inhoud) > 65536:
            return None
        objecten = json.loads(inhoud)["result"]["status"]
        status = objecten["print_stats"]
        labels = {"printing": "Aan het printen", "paused": "Gepauzeerd", "complete": "Afgerond",
                  "completed": "Afgerond", "standby": "Stand-by", "cancelled": "Geannuleerd", "error": "Printfout"}
        info = status.get("info") or {}
        huidig, totaal = info.get("current_layer"), info.get("total_layer")
        voortgang = None
        if type(huidig) is int and type(totaal) is int and 0 <= huidig <= totaal and totaal > 0:
            voortgang = huidig * 100 // totaal
        laagvoortgang = voortgang
        factor = _decimaal((objecten.get("display_status") or {}).get("progress"), 1)
        if factor is not None:
            voortgang = round(factor * 100)
        verstreken = _getal(status.get("total_duration"))
        actief = status.get("state") in {"printing", "paused"}
        bestand_ws = creality.get("printFileName")
        bestand_mr = status.get("filename")
        zelfde_bestand = isinstance(bestand_ws, str) and isinstance(bestand_mr, str) and (
            PurePosixPath(bestand_ws).name == PurePosixPath(bestand_mr).name and bool(bestand_ws)
        )
        ws_voortgang = None
        if zelfde_bestand and factor is None and actief:
            ws_voortgang = _decimaal(creality.get("printProgress"), 100)
            if ws_voortgang is None:
                ws_voortgang = _decimaal(creality.get("dProgress"), 100)
            if ws_voortgang is not None:
                voortgang = round(ws_voortgang)
        resterend = _decimaal(creality.get("printLeftTime"), 604800) if actief and zelfde_bestand else None
        bestand = status.get("filename")
        return {"label": labels.get(status.get("state"), "Status onbekend"),
                "bestand": PurePosixPath(bestand).name[:150] if isinstance(bestand, str) else "",
                "voortgang": voortgang, "laagvoortgang": factor is None and ws_voortgang is None and laagvoortgang is not None,
                "laag": huidig, "lagen": totaal, "actief": actief, "verstreken": _duurtekst(verstreken),
                "resterend": _duurtekst(resterend) if resterend else "",
                "temperaturen": _temperaturen(objecten, creality),
                "staat": status.get("state"), "job": bestand[:512] if isinstance(bestand, str) else "",
                "duur": verstreken, "mm": _getal(status.get("filament_used"))}
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        return None
    finally:
        verbinding.close()


def lees_telemetrie(adres):
    sleuven = []
    fout = ""
    ws, klimaat, cfs_tijd = {}, {}, None
    if adres:
        try:
            sleuven, ws, klimaat, cfs_tijd = cfs_status(adres)
        except ValidationError as probleem:
            fout = probleem.messages[0]
    else:
        fout = "Vul eerst het Creality-IP-adres in bij deze printer."
    printinfo = printstatus(adres, ws) if adres else None
    return {"sleuven": sleuven, "printinfo": printinfo, "fout": fout, "tijd": time(),
            "synchroon": cfs_tijd is not None and monotonic() - cfs_tijd <= 1,
            "klimaat": klimaat}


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
    if not telemetrie["synchroon"]:
        diagnose = "CFS en teller niet synchroon"
    elif len(actief) != 1:
        diagnose = "Geen eenduidige actieve CFS-sleuf"
    elif not rol:
        diagnose = "Actieve CFS-sleuf zonder gekoppelde rol"
    else:
        diagnose = ""
    return {"mm": printinfo["mm"], "job": printinfo["job"], "duur": printinfo["duur"],
            "staat": printinfo["staat"], "tijd": telemetrie["tijd"], "rol": rol, "diagnose": diagnose}


def _opdracht_bij_print(printer, printinfo):
    if not printinfo or not printinfo["actief"]:
        return None
    nummers = set(re.findall(r"(?<![A-Z0-9])ORD-[0-9]{6}-[0-9]{4}(?![A-Z0-9])",
                            printinfo["bestand"].upper()))
    if len(nummers) != 1:
        return None
    opdrachten = list(Opdracht.objects.filter(printer=printer, ordernummer__iexact=nummers.pop())[:2])
    return opdrachten[0] if len(opdrachten) == 1 else None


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
    gemelde_sleuven = {(sleuf["box"], sleuf["sleuf"]): sleuf for sleuf in status}
    box_ids = set(printer.cfs_boxen()) if printer.aantal_cfs is not None else {
        box for box, _ in koppelingen.keys() | gemelde_sleuven.keys()
    }
    for box in sorted(box_ids):
        for nummer in range(1, 5):
            data = gemelde_sleuven.get((box, nummer), {})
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
        "printer": printer, "fout": fout, "automatisch": automatisch,
        "printinfo": printinfo, "printopdracht": _opdracht_bij_print(printer, printinfo),
        "boxweergave": [(box, sleuven, telemetrie.get("klimaat", {}).get(str(box), {}))
                        for box, sleuven in per_box.items()],
        "actieve_sleuven": actieves, "box_filter": box_filter,
        "onbekende_boxen": sorted({box for box, _ in gemelde_sleuven} - box_ids),
        "meting": monitor.meting if monitor else {}, "interval": interval,
        "actief_monitor": actief_monitor, "bijgewerkt": monitor.bijgewerkt if monitor else None,
        "eerdere_metingen": CFSPrintmeting.objects.filter(printer=printer)[:10],
    })
