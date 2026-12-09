from datetime import datetime, timezone

from django.db import transaction

from .creality import cfs_koppelingen, filamentmeting
from .models import CFSMonitor, CFSPrintmeting, Printer


ACTIEF = {"printing", "paused"}
AFGESLOTEN = {"complete", "completed", "cancelled", "error"}


def _nieuwe_print(meting):
    return {
        "vorige": meting, "job": meting["job"], "hoogste": meting["mm"], "onverdeeld": meting["mm"],
        "rollen": {}, "resultaat": "", "oorzaken": {"Tellerstand bij start": meting["mm"]},
        "wissels": {}, "handmatige_sleuven": {},
    }


def verwerk_meting(log, meting, interval):
    """Geef het actuele meetresultaat en eventueel een zojuist afgesloten print terug."""
    if log and not log["resultaat"] and meting and meting["staat"] == "standby" and not meting["job"]:
        log["resultaat"] = "Onvolledig"
        return log, log
    if not meting or not meting["job"]:
        if log and not log["resultaat"]:
            log["vorige"]["rol"] = None
            log["vorige"]["sleuf"] = None
            log["vorige"]["diagnose"] = "Telemetrie tijdelijk onderbroken"
        return log, None

    staat = meting["staat"]
    actief = staat in ACTIEF
    if not log:
        return (_nieuwe_print(meting) if actief else {}), None
    vorige = log["vorige"]
    duur, vorige_duur = meting["duur"], vorige["duur"]
    herstart = duur is not None and vorige_duur is not None and duur + 1 < vorige_duur
    if actief and (log["resultaat"] or vorige["job"] != meting["job"] or herstart):
        archief = None
        if not log["resultaat"]:
            log["resultaat"] = "Onvolledig"
            archief = log
        return _nieuwe_print(meting), archief
    if log["resultaat"]:
        return log, None
    if vorige["job"] != meting["job"] or staat not in ACTIEF | AFGESLOTEN:
        log["vorige"]["rol"] = None
        log["vorige"]["sleuf"] = None
        if staat == "standby" or vorige["job"] != meting["job"]:
            log["resultaat"] = "Onvolledig"
            return log, log
        return log, None

    verschil = max(0, meting["mm"] - log["hoogste"])
    rol = meting["rol"]
    tijd = meting["tijd"] - vorige["tijd"]
    aaneengesloten = 0 < tijd <= interval * 2 + 1 and vorige["mm"] == log["hoogste"]
    zelfde_rol = rol and rol == vorige["rol"]
    sleuf, vorige_sleuf = meting.get("sleuf"), vorige.get("sleuf")
    zelfde_sleuf = sleuf and vorige_sleuf and sleuf["code"] == vorige_sleuf["code"]
    if verschil and aaneengesloten and zelfde_rol and vorige["staat"] == staat == "printing":
        sleutel = f'{rol["sleuf"]}:{rol["rol"]}'
        regel = log["rollen"].setdefault(sleutel, {**rol, "mm": 0, "gram": 0, "onbekend_gewicht": False})
        regel["mm"] += verschil
        if rol["gram_per_mm"] is None:
            regel["onbekend_gewicht"] = True
        else:
            regel["gram"] += verschil * rol["gram_per_mm"]
    elif (verschil and aaneengesloten and zelfde_sleuf and vorige["staat"] == staat == "printing"
          and (not rol or not vorige["rol"])):
        regel = log.setdefault("handmatige_sleuven", {}).setdefault(
            sleuf["code"], {**sleuf, "mm": 0, "gewijzigd": False, "diagnose": ""},
        )
        regel["mm"] += verschil
        regel["diagnose"] = meting.get("diagnose") or vorige.get("diagnose", "")
        for veld in ("naam", "materiaal", "kleur"):
            waarden = {sleuf[veld], vorige_sleuf[veld], regel[veld]} - {""}
            if len(waarden) > 1:
                regel["gewijzigd"] = True
            if not regel[veld]:
                regel[veld] = sleuf[veld] or vorige_sleuf[veld]
    elif verschil:
        log["onverdeeld"] += verschil
        oorzaak = ""
        if not aaneengesloten:
            oorzaak = "Meetgat of teruggelopen teller"
        elif not rol or not vorige["rol"]:
            oorzaak = meting.get("diagnose") or vorige.get("diagnose") or "Actieve rol onbekend"
        elif vorige["staat"] != "printing" or staat != "printing":
            oorzaak = "Pauze of laatste meting"
        else:
            oorzaak = "Rolwissel tussen twee metingen"
            rollen = sorted([vorige["rol"], rol], key=lambda item: (item["sleuf"], item["rol"]))
            links, rechts = rollen
            sleutel = f'{links["sleuf"]}:{links["rol"]}/{rechts["sleuf"]}:{rechts["rol"]}'
            wissel = log.setdefault("wissels", {}).setdefault(sleutel, {"mm": 0, "rollen": [
                {**item, "max_gram": None if item["gram_per_mm"] is None else 0} for item in rollen
            ]})
            wissel["mm"] += verschil
            for kandidaat, item in zip(wissel["rollen"], rollen):
                if kandidaat["max_gram"] is None or item["gram_per_mm"] is None:
                    kandidaat["max_gram"] = None
                else:
                    kandidaat["max_gram"] += verschil * item["gram_per_mm"]
        oorzaken = log.setdefault("oorzaken", {})
        oorzaken[oorzaak] = oorzaken.get(oorzaak, 0) + verschil
    log["hoogste"] = max(log["hoogste"], meting["mm"])
    log["vorige"] = meting
    if staat in AFGESLOTEN:
        log["resultaat"] = {"cancelled": "Geannuleerd", "error": "Printfout"}.get(staat, "Afgerond")
        return log, log
    return log, None


@transaction.atomic
def bewaar_telemetrie(printer_pk, adres, telemetrie, interval):
    printer = Printer.objects.select_for_update().filter(pk=printer_pk, creality_ip=adres).first()
    if not printer:
        return
    tijd = datetime.fromtimestamp(telemetrie["tijd"], tz=timezone.utc)
    monitor = CFSMonitor.objects.select_for_update().filter(printer=printer).first()
    if monitor and tijd <= monitor.bijgewerkt:
        return
    meting = filamentmeting(telemetrie, cfs_koppelingen(printer))
    vorig = monitor.meting if monitor else {}
    if vorig and monitor.status.get("adres") != adres:
        if not vorig["resultaat"]:
            vorig["resultaat"] = "Onvolledig"
            CFSPrintmeting.objects.create(printer=printer, gegevens=vorig)
        vorig = {}
    log, afgerond = verwerk_meting(vorig, meting, interval)
    if afgerond:
        CFSPrintmeting.objects.create(printer=printer, gegevens=afgerond)
    CFSMonitor.objects.update_or_create(printer=printer, defaults={
        "bijgewerkt": tijd, "status": {**telemetrie, "adres": adres}, "meting": log,
    })
