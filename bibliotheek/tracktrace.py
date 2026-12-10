import re
from urllib.parse import quote, urlencode

from django import forms


VERVOERDERS = ("DHL", "GLS", "PostNL")
CARRIER_CODES = {"dhl": 100047, "dhl parcel": 100047, "dhl ecommerce": 100047, "gls": 100384, "postnl": 14041}


def controleer_link(link):
    if link and not link.lower().startswith(("https://", "http://")):
        raise forms.ValidationError("Gebruik een HTTP- of HTTPS-link.")
    return link


def landcode_voor(land):
    landen = {"": "NL", "nederland": "NL", "netherlands": "NL", "belgië": "BE",
              "belgie": "BE", "belgium": "BE", "duitsland": "DE", "germany": "DE"}
    land = land.strip()
    return land.upper() if re.fullmatch(r"[a-zA-Z]{2}", land) else landen.get(land.casefold())


def volgurl(vervoerder, code, handmatige_link, postcode="", land=""):
    if handmatige_link:
        return handmatige_link if handmatige_link.lower().startswith(("https://", "http://")) else ""
    if not code.strip():
        return ""
    code = code.strip()
    postcode = re.sub(r"\s+", "", postcode).upper()
    vervoerder = vervoerder.strip().casefold()
    if vervoerder in {"dhl", "dhl parcel", "dhl ecommerce"}:
        parameters = {"tc": code}
        if postcode:
            parameters["pc"] = postcode
        return "https://www.dhlecommerce.nl/nl/consument/track-en-trace?" + urlencode(parameters)
    if vervoerder == "gls":
        return "https://gls-group.com/GROUP/en/parcel-tracking?" + urlencode({"match": code})
    if vervoerder == "postnl":
        landcode = landcode_voor(land)
        if postcode and landcode:
            return f"https://jouw.postnl.nl/track-and-trace/{quote(code, safe='')}-{landcode}-{quote(postcode, safe='')}"
        return "https://www.postnl.nl/tracktrace/"
    return ""
