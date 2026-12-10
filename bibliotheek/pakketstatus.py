from hashlib import sha256
from http.client import HTTPSConnection, HTTPException
import json
import re

from django.utils.dateparse import parse_datetime
from django.utils.timezone import now

from .tracktrace import CARRIER_CODES, landcode_voor


STATUSSEN = {
    "NotFound": "Nog geen trackinginformatie",
    "InfoReceived": "Aangemeld",
    "InTransit": "Onderweg",
    "Expired": "Tracking verlopen",
    "AvailableForPickup": "Klaar om af te halen",
    "OutForDelivery": "Onderweg voor bezorging",
    "DeliveryFailure": "Bezorgpoging mislukt",
    "Delivered": "Bezorgd",
    "Exception": "Afwijking bij bezorging",
}


def pakketgegevens(vervoerder, code, postcode, land):
    carrier = CARRIER_CODES.get(vervoerder.strip().casefold())
    if not carrier or not code.strip():
        return {}
    gegevens = {"number": code.strip(), "carrier": carrier}
    postcode = re.sub(r"\s+", "", postcode).upper()
    if carrier in {14041, 100384} and postcode:
        gegevens["destination_postal_code"] = postcode
    landcode = landcode_voor(land)
    if carrier == 14041 and landcode:
        gegevens["destination_country"] = landcode
    return gegevens


def identificatie(gegevens):
    return sha256(json.dumps(gegevens, sort_keys=True).encode()).hexdigest()


def zichtbare_pakketstatus(zending):
    gegevens = zending.pakketgegevens
    if gegevens and identificatie(gegevens) == zending.pakketstatus.get("sleutel"):
        return {**zending.pakketstatus, "opgehaald": parse_datetime(zending.pakketstatus["opgehaald"])}
    return {}


class TrackingFout(Exception):
    pass


def _vraag(endpoint, gegevens, token):
    verbinding = HTTPSConnection("api.17track.net", timeout=8)
    try:
        verbinding.request("POST", f"/track/v2.4/{endpoint}", json.dumps([gegevens]),
                           {"17token": token, "Content-Type": "application/json"})
        antwoord = verbinding.getresponse()
        inhoud = antwoord.read(1024 * 1024 + 1)
        if antwoord.status != 200 or len(inhoud) > 1024 * 1024:
            raise TrackingFout(f"17TRACK gaf HTTP {antwoord.status} of een te groot antwoord.")
        resultaat = json.loads(inhoud)
        if resultaat["code"] != 0:
            raise TrackingFout("17TRACK heeft de aanvraag geweigerd. Controleer de sleutel en het tegoed.")
        data = resultaat["data"]
        if data["accepted"]:
            return data["accepted"][0], None
        return None, data["rejected"][0]["error"]["code"]
    except (OSError, HTTPException, ValueError, TypeError, KeyError, IndexError) as fout:
        raise TrackingFout("17TRACK is tijdelijk onbereikbaar of gaf een onverwacht antwoord.") from fout
    finally:
        verbinding.close()


def haal_pakketstatus(gegevens, token):
    referentie = {sleutel: gegevens[sleutel] for sleutel in ("number", "carrier")}
    antwoord, fout = _vraag("gettrackinfo", referentie, token)
    if fout == -18019902:
        _, fout = _vraag("register", gegevens, token)
        if fout in {None, -18019901}:
            return {"label": "Wacht op de eerste pakketstatus"}
    if fout in {-18010018, -18010019}:
        return {"label": "Controleer de postcode en het land van het afleveradres"}
    if fout is not None:
        return {"label": "Pakketstatus is niet beschikbaar. Controleer de verzendcode."}
    tracking = antwoord.get("track_info") or {}
    status = (tracking.get("latest_status") or {}).get("status")
    gebeurtenis = (tracking.get("latest_event") or {}).get("description")
    return {"label": STATUSSEN.get(status, "Nog geen trackinginformatie"), "bezorgd": status == "Delivered",
            "details": gebeurtenis[:240] if isinstance(gebeurtenis, str) else ""}


def werk_pakketstatus_bij(zending, gegevens, token):
    resultaat = haal_pakketstatus(gegevens, token)
    zending.pakketstatus = {**resultaat, "sleutel": identificatie(gegevens), "opgehaald": now().isoformat()}
    zending.save(update_fields=["pakketstatus"])
