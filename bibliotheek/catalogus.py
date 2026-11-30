import json
import re
from urllib.request import urlopen
from django.conf import settings

URL = "https://donkie.github.io/SpoolmanDB/filaments.json"


def laden(ververs=False, alleen_cache=False):
    cache = settings.DATA / "catalogus.json"
    if alleen_cache:
        return json.loads(cache.read_bytes())
    if not cache.exists() or ververs:
        with urlopen(URL, timeout=8) as response:
            inhoud = response.read(20_000_001)
        records = json.loads(inhoud)
        if not isinstance(records, list) or not all(isinstance(record, dict) for record in records):
            raise ValueError("Onbekend catalogusformaat.")
        from tempfile import NamedTemporaryFile
        with NamedTemporaryFile(dir=settings.DATA, delete=False) as bestand:
            bestand.write(inhoud)
        from pathlib import Path
        Path(bestand.name).replace(cache)
        return records
    return json.loads(cache.read_bytes())


def geldige_hexkleur(waarde):
    if isinstance(waarde, str) and re.fullmatch(r"#?[0-9a-fA-F]{6}", waarde):
        return "#" + waarde.lstrip("#").upper()
    return ""


def kleurstalen(record):
    waarden = record.get("color_hexes")
    if isinstance(waarden, list):
        kleuren = [kleur for waarde in waarden if (kleur := geldige_hexkleur(waarde))]
        if kleuren:
            return kleuren
    kleur = geldige_hexkleur(record.get("color_hex"))
    return [kleur] if kleur else []


def velden(record):
    def temperatuur(naam):
        bereik = record.get(f"{naam}_range")
        if isinstance(bereik, list) and len(bereik) == 2:
            return f"{bereik[0]}–{bereik[1]} °C"
        waarde = record.get(naam)
        return f"{waarde} °C" if waarde is not None else ""

    return {
        "merk": record.get("manufacturer") or "",
        "kleur": record.get("name") or "",
        "materiaal": record.get("material") or "",
        "hexkleur": geldige_hexkleur(record.get("color_hex")),
        "diameter": record.get("diameter"),
        "dichtheid": record.get("density") or "",
        "nozzle": temperatuur("extruder_temp"),
        "bed": temperatuur("bed_temp"),
        "bron": URL,
    }
