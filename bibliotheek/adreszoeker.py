import json
import re
from urllib.parse import urlencode
from urllib.request import urlopen

PDOK = "https://api.pdok.nl/bzk/locatieserver/search/v3_1/free"


def _normaliseer_nummer(waarde):
    return re.sub(r"[\s\-/]", "", str(waarde)).upper()


def zoek_nederlands_adres(postcode, huisnummer):
    postcode = re.sub(r"\s", "", postcode).upper()
    nummer = re.fullmatch(r"([1-9][0-9]{0,4})(?:[ /-]?[A-Z0-9]{1,8})?", huisnummer.strip().upper())
    if not re.fullmatch(r"[1-9][0-9]{3}[A-Z]{2}", postcode) or not nummer:
        return None

    parameters = [
        ("q", "*:*"), ("fq", "type:adres"),
        ("fq", f"postcode:{postcode}"), ("fq", f"huisnummer:{nummer[1]}"),
        ("fl", "straatnaam,woonplaatsnaam,postcode,huis_nlt,huisnummer"),
        ("rows", "100"),
    ]
    try:
        with urlopen(f"{PDOK}?{urlencode(parameters)}", timeout=4) as antwoord:
            documenten = json.loads(antwoord.read(200_000))["response"]["docs"]
        passend = [
            rij for rij in documenten
            if rij.get("postcode") == postcode
            and _normaliseer_nummer(rij.get("huis_nlt", rij.get("huisnummer", ""))) == _normaliseer_nummer(huisnummer)
            and rij.get("straatnaam") and rij.get("woonplaatsnaam")
        ]
    except (ValueError, TypeError, KeyError, AttributeError) as fout:
        raise OSError("Onleesbaar antwoord van de adresdienst.") from fout
    if len(passend) != 1:
        return None
    adres = passend[0]
    return {"straat": adres["straatnaam"], "plaats": adres["woonplaatsnaam"], "land": "Nederland"}
