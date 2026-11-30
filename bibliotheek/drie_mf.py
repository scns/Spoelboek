import json
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from io import BytesIO
from xml.etree.ElementTree import Element, ParseError
from zipfile import BadZipFile, ZipFile
from zlib import error as Decompressiefout

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from PIL import Image, UnidentifiedImageError

from .catalogus import geldige_hexkleur


def _lezen(archief, naam, maximum):
    try:
        info = archief.getinfo(naam)
    except KeyError:
        return b""
    if info.file_size > maximum:
        return b""
    with archief.open(info) as bestand:
        return bestand.read(maximum + 1)


def _xml(archief, naam):
    inhoud = _lezen(archief, naam, 1_000_000)
    return ElementTree.fromstring(inhoud) if inhoud else Element("config")


def _preview(archief):
    relaties = _xml(archief, "_rels/.rels")
    namen = [
        relatie.get("Target", "").lstrip("/") for relatie in relaties
        if relatie.get("Type", "").endswith("/metadata/thumbnail")
        and relatie.get("TargetMode", "Internal") == "Internal"
    ]
    for naam in dict.fromkeys([*namen, "Metadata/plate_1.png", "Metadata/thumbnail.png"]):
        inhoud = _lezen(archief, naam, 4_000_000)
        if not inhoud:
            continue
        try:
            with Image.open(BytesIO(inhoud)) as afbeelding:
                if afbeelding.width * afbeelding.height > 8_000_000:
                    continue
                afbeelding.thumbnail((840, 840))
                buffer = BytesIO()
                afbeelding.convert("RGBA").save(buffer, format="PNG")
                return buffer.getvalue()
        except (Image.DecompressionBombError, UnidentifiedImageError, OSError, ValueError):
            continue
    return b""


def analyseer(inhoud):
    try:
        with ZipFile(BytesIO(inhoud)) as archief:
            if not any(naam.startswith("3D/") and naam.endswith(".model") for naam in archief.namelist()):
                raise ValueError
            profiel = _lezen(archief, "Metadata/project_settings.config", 1_000_000)
            instellingen = json.loads(profiel) if profiel else {}
            if not isinstance(instellingen, dict):
                raise ValueError
            kleuren = instellingen.get("filament_colour") or instellingen.get("filament_color") or []
            materialen = instellingen.get("filament_type") or []
            kleuren = kleuren if isinstance(kleuren, list) else []
            materialen = materialen if isinstance(materialen, list) else []
            gewichten = defaultdict(Decimal)
            plak = _xml(archief, "Metadata/slice_info.config")
            for element in plak.iter("filament"):
                nummer, gram = element.get("id", ""), element.get("used_g", "")
                if re.fullmatch(r"[1-9][0-9]?", nummer) and re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1,8})?", gram):
                    gewichten[int(nummer)] += Decimal(gram)
            aantal = max(len(kleuren), len(materialen), max(gewichten, default=1))
            if aantal > 32 or any(gram > 9999999 for gram in gewichten.values()):
                raise ValueError
            sleuven = []
            for nummer in range(1, aantal + 1):
                i = nummer - 1
                kleur = geldige_hexkleur(kleuren[i]) if i < len(kleuren) else ""
                materiaal = materialen[i] if i < len(materialen) and isinstance(materialen[i], str) else ""
                sleuven.append({
                    "nummer": nummer, "kleur": kleur, "materiaal": materiaal[:40],
                    "gram": str(gewichten[nummer].quantize(Decimal("0.01"))) if nummer in gewichten else None,
                })
            return sleuven, _preview(archief)
    except (BadZipFile, Decompressiefout, DefusedXmlException, ParseError, InvalidOperation, RuntimeError, ValueError, NotImplementedError, OSError) as fout:
        raise ValueError("Dit 3MF-project kon niet worden gelezen.") from fout
