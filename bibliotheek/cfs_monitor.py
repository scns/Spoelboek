from datetime import datetime, timezone

from django.db import transaction

from .creality import cfs_koppelingen, filamentmeting
from .models import CFSMonitor, CFSPrintmeting, Printer


ACTIEF = {"printing", "paused"}
AFGESLOTEN = {"complete", "completed", "cancelled", "error"}


def _nieuwe_print(meting):
    return {
        "vorige": meting, "job": meting["job"], "hoogste": meting["mm"], "onverdeeld": meting["mm"],
        "rollen": {}, "resultaat": "",
    }


def verwerk_meting(log, meting, interval):
    """Geef het actuele meetresultaat en eventueel een zojuist afgesloten print terug."""
    if log and not log["resultaat"] and meting and meting["staat"] == "standby" and not meting["job"]:
        log["resultaat"] = "Onvolledig"
        return log, log
    if not meting or not meting["job"]:
        if log and not log["resultaat"]:
            log["vorige"]["rol"] = None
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
        if staat == "standby" or vorige["job"] != meting["job"]:
            log["resultaat"] = "Onvolledig"
            return log, log
        return log, None

    verschil = max(0, meting["mm"] - log["hoogste"])
    rol = meting["rol"]
    tijd = meting["tijd"] - vorige["tijd"]
    aaneengesloten = 0 < tijd <= interval * 2 + 1 and vorige["mm"] == log["hoogste"]
    zelfde_rol = rol and rol == vorige["rol"]
    if verschil and aaneengesloten and zelfde_rol and vorige["staat"] == staat == "printing":
        sleutel = f'{rol["sleuf"]}:{rol["rol"]}'
        regel = log["rollen"].setdefault(sleutel, {**rol, "mm": 0, "gram": 0, "onbekend_gewicht": False})
        regel["mm"] += verschil
        if rol["gram_per_mm"] is None:
            regel["onbekend_gewicht"] = True
        else:
            regel["gram"] += verschil * rol["gram_per_mm"]
    else:
        log["onverdeeld"] += verschil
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
