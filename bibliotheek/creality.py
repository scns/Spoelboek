import json
from math import isfinite, pi
from http.client import HTTPConnection, HTTPException
from pathlib import PurePosixPath
import re
from ipaddress import ip_address, ip_network
from time import monotonic, time
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Q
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
    externe_sleuven = []
    for doos in dozen:
        if not isinstance(doos, dict):
            continue
        boxtype = _nummer(doos.get("type", 0), 255)
        box = _nummer(doos.get("id"), 255)
        materialen = doos.get("materials")
        if boxtype not in {0, 1} or box is None or not isinstance(materialen, list):
            continue
        for vak in materialen:
            if not isinstance(vak, dict):
                continue
            sleuf = _nummer(vak.get("id"), 3)
            if sleuf is None:
                continue
            data = {
                "box": box, "sleuf": sleuf + 1,
                "actief": vak.get("selected") is True or _nummer(vak.get("selected"), 1) == 1,
                "materiaal": _tekst(vak.get("type")), "kleur": _tekst(vak.get("color")),
                "naam": _tekst(vak.get("name")), "percentage": _nummer(vak.get("percent"), 100),
            }
            if boxtype == 1:
                externe_sleuven.append({**data, "box": None, "sleuf": None})
            else:
                per_box.setdefault(box, {})[sleuf] = data
    sleuven = [per_box[box][sleuf] for box in sorted(per_box)[:MAX_CFS] for sleuf in sorted(per_box[box])]
    actief_extern = [sleuf for sleuf in externe_sleuven if sleuf["actief"]]
    if len(externe_sleuven) == 1 or len(actief_extern) == 1:
        sleuven.append((actief_extern or externe_sleuven)[0])
    elif externe_sleuven:
        sleuven.append({"box": None, "sleuf": None, "actief": False, "meerdere_actief": bool(actief_extern)})
    return sleuven


def cfs_status(adres):
    adres = lan_adres(adres)
    eigenschappen = {}
    dozen = None
    box_tijd = None
    velden = {"boxTemp", "targetBoxTemp", "nozzleTemp", "targetNozzleTemp", "bedTemp0", "targetBedTemp0",
              "printProgress", "dProgress", "printLeftTime", "printJobTime", "printFileName"}
    try:
        with connect(f"ws://{adres}:9999", subprotocols=["wsslicer"], proxy=None,
                     open_timeout=2, close_timeout=0.2, max_size=262144) as verbinding:
            verbinding.send(json.dumps({"method": "get", "params": {"ReqPrinterPara": 1}}))
            verbinding.send(json.dumps({"method": "get", "params": {"boxsInfo": 1}}))
            einde = monotonic() + 2
            while monotonic() < einde:
                try:
                    bericht = json.loads(verbinding.recv(timeout=max(0, einde - monotonic())))
                except ValueError:
                    continue
                if not isinstance(bericht, dict):
                    continue
                if bericht.get("ModeCode") == "heart_beat":
                    verbinding.send("ok")
                    continue
                eigenschappen.update({veld: bericht[veld] for veld in velden if bericht.get(veld) is not None})
                if isinstance(bericht.get("boxsInfo"), dict):
                    dozen = bericht["boxsInfo"]
                    if box_tijd is None:
                        einde = min(einde, monotonic() + 0.65)
                    box_tijd = monotonic()
                if dozen is not None and {"nozzleTemp", "bedTemp0", "printFileName", "printLeftTime", "printProgress"} <= eigenschappen.keys():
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
        if not sensor and label == "Printkamer":
            sensor = objecten.get("temperature_fan chamber_fan")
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


def cfs_kleuren(waarde):
    # Creality kan vóór de zes RGB-tekens één opvulteken meesturen.
    return [
        f"#{code[-6:].upper()}"
        for deel in re.split(r"[,;]", waarde)
        if re.fullmatch(r"#?[0-9a-fA-F]{6,7}", code := deel.strip())
    ]


def gram_per_mm(filament):
    dichtheid = re.fullmatch(r"([0-9]+(?:[.,][0-9]+)?)\s*(?:g/cm[³3])?", filament.dichtheid.strip(), re.IGNORECASE)
    if dichtheid:
        soortelijk = float(dichtheid[1].replace(",", "."))
        if soortelijk > 0:
            return pi * (float(filament.diameter) / 2) ** 2 * soortelijk / 1000
    return None


def _kleurverschil(data, positie):
    printerkleuren = cfs_kleuren(data.get("kleur", ""))
    if not printerkleuren or not positie or not positie.rol_id:
        return False
    kleuren = positie.rol.filament.hexkleuren
    return bool(kleuren and set(printerkleuren).isdisjoint(code.upper() for code in kleuren))


def _rolmeting(sleuf, positie):
    if not positie or not positie.rol_id:
        return None
    filament = positie.rol.filament
    return {
        "sleuf": sleuf, "rol": str(positie.rol_id), "filament": str(filament),
        "gram_per_mm": gram_per_mm(filament),
    }


def _moonraker_objecten(verbinding, *namen):
    parameters = "&".join(quote(naam) for naam in namen)
    verbinding.request("GET", f"/printer/objects/query?{parameters}")
    antwoord = verbinding.getresponse()
    inhoud = antwoord.read(65537)
    if len(inhoud) > 65536:
        verbinding.close()
        return {}
    if antwoord.status != 200:
        return {}
    objecten = json.loads(inhoud)["result"]["status"]
    return objecten if isinstance(objecten, dict) else {}


def _object_getal(objecten, naam, veld, bovengrens):
    sensor = objecten.get(naam)
    return _decimaal(sensor.get(veld), bovengrens) if isinstance(sensor, dict) else None


def _verzamel_moonraker(adres, creality):
    verbinding = HTTPConnection(adres, 7125, timeout=1.5)
    basismeting_tijd = None
    try:
        # Sommige K2-firmwares beantwoorden een query met een onbekend object als 404.
        basis = ("print_stats", "extruder", "heater_bed", "display_status")
        objecten = _moonraker_objecten(verbinding, *basis)
        if not isinstance(objecten.get("print_stats"), dict):
            objecten.update(_moonraker_objecten(verbinding, "print_stats"))
        if not isinstance(objecten.get("print_stats"), dict):
            return {}, None
        basismeting_tijd = monotonic()
        extra = [naam for naam in basis[1:] if naam not in objecten]
        if _object_getal(objecten, "display_status", "progress", 1) is None:
            extra.append("virtual_sdcard")
        if _decimaal(creality.get("boxTemp"), 500) is None or _decimaal(creality.get("targetBoxTemp"), 500) is None:
            extra.append("temperature_fan chamber_fan")
        for naam in extra:
            if monotonic() - basismeting_tijd >= 1.5:
                break
            try:
                objecten.update(_moonraker_objecten(verbinding, naam))
            except (OSError, HTTPException, ValueError, KeyError, TypeError):
                verbinding.close()
        return objecten, basismeting_tijd
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        return {}, None
    finally:
        verbinding.close()


def _bestandsnaam(naam):
    return PurePosixPath(naam.replace("\\", "/")).name if isinstance(naam, str) else ""


def _printinfo(objecten, creality):
    status = objecten["print_stats"]
    labels = {"printing": "Aan het printen", "paused": "Gepauzeerd", "complete": "Afgerond",
              "completed": "Afgerond", "standby": "Stand-by", "cancelled": "Geannuleerd", "error": "Printfout"}
    info = status.get("info")
    info = info if isinstance(info, dict) else {}
    huidig, totaal = info.get("current_layer"), info.get("total_layer")
    laagfactor = (
        huidig / totaal if type(huidig) is int and type(totaal) is int and 0 <= huidig <= totaal and totaal > 0 else None
    )
    actief = status.get("state") in {"printing", "paused"}
    bestand = status.get("filename")
    naam = _bestandsnaam(bestand)
    zelfde_bestand = bool(naam and naam == _bestandsnaam(creality.get("printFileName")))
    factor = None
    if actief and zelfde_bestand:
        for veld in ("printProgress", "dProgress"):
            percentage = _decimaal(creality.get(veld), 100)
            if percentage is not None:
                factor = percentage / 100
                break
    voortgangsbron = "Creality" if factor is not None else "Moonraker"
    if factor is None:
        factor = _object_getal(objecten, "display_status", "progress", 1)
    if factor is None:
        factor = _object_getal(objecten, "virtual_sdcard", "progress", 1)
    laagvoortgang = factor is None and laagfactor is not None
    if laagvoortgang:
        factor = laagfactor

    verstreken = _decimaal(status.get("total_duration"), 10**12)
    printduur = _decimaal(status.get("print_duration"), 10**12)
    if verstreken is None:
        verstreken = printduur
    if verstreken is None and actief and zelfde_bestand:
        verstreken = _decimaal(creality.get("printJobTime"), 604800)
    resterend = _decimaal(creality.get("printLeftTime"), 604800) if actief and zelfde_bestand else None
    geschat = False
    if resterend is None and actief and factor is not None and 0.01 <= factor < 1:
        basisduur = printduur if printduur is not None else verstreken
        if basisduur is not None and basisduur >= 60:
            resterend = basisduur * (1 - factor) / factor
            geschat = True
    return {"label": labels.get(status.get("state"), "Status onbekend"),
            "bestand": naam[:150],
            "voortgang": round(factor * 100) if factor is not None else None, "laagvoortgang": laagvoortgang,
            "voortgangsbron": voortgangsbron if factor is not None and not laagvoortgang else "",
            "laag": huidig, "lagen": totaal, "actief": actief, "verstreken": _duurtekst(verstreken),
            "resterend": _duurtekst(resterend), "resterend_geschat": geschat,
            "temperaturen": _temperaturen(objecten, creality),
            "staat": status.get("state"), "job": bestand[:512] if isinstance(bestand, str) else "",
            "duur": verstreken, "mm": _getal(status.get("filament_used"))}


def printstatus(adres, creality=None):
    creality = creality or {}
    try:
        adres = lan_adres(adres)
    except ValidationError:
        return None
    objecten, meting_tijd = _verzamel_moonraker(adres, creality)
    if not objecten:
        return None
    return {**_printinfo(objecten, creality), "_meting_tijd": meting_tijd}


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
    print_tijd = printinfo.pop("_meting_tijd", None) if printinfo else None
    return {"sleuven": sleuven, "printinfo": printinfo, "fout": fout, "tijd": time(),
            "synchroon": cfs_tijd is not None and print_tijd is not None and abs(print_tijd - cfs_tijd) <= 1,
            "klimaat": klimaat}


def cfs_koppelingen(printer):
    return {
        (positie.cfs_box, positie.cfs_sleuf): positie
        for positie in printer.actieve_posities().filter(
            Q(cfs_box__isnull=False) | Q(externe_spoel=True),
        ).select_related("rol__filament")
    }


def filamentmeting(telemetrie, koppelingen):
    printinfo = telemetrie["printinfo"]
    if not printinfo:
        return None
    if printinfo["staat"] == "standby" and not printinfo["job"]:
        return {"staat": "standby", "job": ""}
    if printinfo["mm"] is None:
        return None
    actieve_sleuven = [sleuf for sleuf in telemetrie["sleuven"] if sleuf["actief"]]
    rol = sleufdata = None
    diagnose = ""
    if not telemetrie["synchroon"]:
        diagnose = "CFS en teller niet synchroon"
    elif len(actieve_sleuven) != 1 or any(sleuf.get("meerdere_actief") for sleuf in telemetrie["sleuven"]):
        diagnose = "Geen eenduidige actieve filamentbron"
    else:
        data = actieve_sleuven[0]
        box, sleuf = data["box"], data["sleuf"]
        code = "Externe spoel" if box is None else f"CFS{box:02d}-S{sleuf:02d}"
        sleufdata = {"code": code, "naam": data.get("naam", ""), "materiaal": data.get("materiaal", ""),
                     "kleur": ", ".join(cfs_kleuren(data.get("kleur", "")))}
        positie = koppelingen.get((box, sleuf))
        if _kleurverschil(data, positie):
            diagnose = "Printerkleur wijkt af van gekoppelde rol"
        else:
            rol = _rolmeting(code, positie)
            if not rol:
                diagnose = "Actieve filamentbron zonder gekoppelde rol"
    return {"mm": printinfo["mm"], "job": printinfo["job"], "duur": printinfo["duur"],
            "staat": printinfo["staat"], "tijd": telemetrie["tijd"], "rol": rol, "sleuf": sleufdata,
            "diagnose": diagnose}


def _opdracht_bij_print(printer, printinfo):
    if not printinfo or not printinfo["actief"]:
        return None
    nummers = set(re.findall(r"(?<![A-Z0-9])ORD-[0-9]{6}-[0-9]{4}(?![A-Z0-9])",
                            printinfo["bestand"].upper()))
    if len(nummers) != 1:
        return None
    opdrachten = list(Opdracht.objects.filter(printer=printer, ordernummer__iexact=nummers.pop())[:2])
    return opdrachten[0] if len(opdrachten) == 1 else None


def _sleufkaart(data, positie):
    kleuren = cfs_kleuren(data.get("kleur", ""))
    naam, materiaal = data.get("naam", ""), data.get("materiaal", "")
    if materiaal and naam.casefold().split()[-1:] == [materiaal.casefold()]:
        materiaal = ""
    return {**data, "kleuren": kleuren, "materiaal": materiaal, "positie": positie,
            "kleurverschil": _kleurverschil(data, positie)}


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
        box for box, _ in koppelingen.keys() | gemelde_sleuven.keys() if box is not None
    }
    for box in sorted(box_ids):
        for nummer in range(1, 5):
            data = gemelde_sleuven.get((box, nummer), {})
            positie = koppelingen.get((box, nummer))
            sleuf = {**_sleufkaart(data, positie), "sleuf": nummer}
            per_box.setdefault(box, []).append(sleuf)
            if data.get("actief"):
                actieves.append(f"CFS{box:02d}-S{nummer:02d}")
    extern = _sleufkaart(gemelde_sleuven.get((None, None), {}), koppelingen.get((None, None)))
    if extern.get("actief"):
        actieves.append("Externe spoel")
    box_filter = request.GET.get("box", "")
    if box_filter.isascii() and box_filter.isdecimal() and len(box_filter) <= 3:
        per_box = {box: sleuven for box, sleuven in per_box.items() if box == int(box_filter)}
    else:
        box_filter = ""
    automatisch = request.GET.get("live") == "1"
    sjabloon = "creality_cfs_status.html" if request.GET.get("fragment") == "1" else "creality_cfs.html"
    return render(request, sjabloon, {
        "printer": printer, "servercamera": bool(settings.GO2RTC_URL), "fout": fout, "automatisch": automatisch,
        "printinfo": printinfo, "printopdracht": _opdracht_bij_print(printer, printinfo),
        "boxweergave": [(box, sleuven, telemetrie.get("klimaat", {}).get(str(box), {}))
                        for box, sleuven in per_box.items()],
        "actieve_sleuven": actieves, "box_filter": box_filter, "extern": extern,
        "onbekende_boxen": sorted({box for box, _ in gemelde_sleuven if box is not None} - box_ids),
        "meting": monitor.meting if monitor else {}, "interval": interval,
        "actief_monitor": actief_monitor, "bijgewerkt": monitor.bijgewerkt if monitor else None,
        "eerdere_metingen": CFSPrintmeting.objects.filter(printer=printer)[:10],
    })
