from contextlib import closing
from datetime import datetime
import os
import re
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from django import forms
from django.conf import settings
from django.contrib.auth.decorators import permission_required
from django.http import FileResponse
from django.shortcuts import render
from django.utils.timezone import localdate, now
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

DATABASE = "filament.sqlite3"
MAX_GROOTTE = 4 * 1024**3


def backupmap():
    return Path(os.environ.get("SPOELBOEK_BACKUP_MAP") or settings.DATA / "backups")


def geplande_backups():
    map_pad = backupmap()
    if not map_pad.exists():
        return []
    return sorted(
        (pad for pad in map_pad.iterdir()
         if re.fullmatch(r"spoelboek-automatisch-\d{8}-\d{6}-\d{6}\.zip", pad.name)
         and not pad.is_symlink() and pad.is_file()),
        reverse=True,
    )


def databasepad():
    return Path(settings.DATABASES["default"]["NAME"])


def sqlite_open(pad, modus="ro"):
    return sqlite3.connect(f"{pad.resolve().as_uri()}?mode={modus}", uri=True)


def maak_backup(uitvoer):
    with TemporaryDirectory() as mapnaam, ZipFile(uitvoer, "w", ZIP_DEFLATED) as zipbestand:
        kopie = Path(mapnaam) / DATABASE
        with closing(sqlite_open(databasepad())) as bron, closing(sqlite3.connect(kopie)) as doel:
            bron.backup(doel)
        zipbestand.write(kopie, DATABASE)


def lees_backup(bestand, doel):
    try:
        with ZipFile(bestand) as zipbestand:
            leden = zipbestand.infolist()
            if len(leden) != 1 or leden[0].filename != DATABASE or not 0 < leden[0].file_size <= MAX_GROOTTE:
                raise ValueError("Kies een Spoelboek-back-up met één database van maximaal 4 GiB.")
            with zipbestand.open(leden[0]) as bron, doel.open("wb") as uitvoer:
                while blok := bron.read(1024 * 1024):
                    uitvoer.write(blok)
        with closing(sqlite_open(doel)) as db:
            db.execute("PRAGMA trusted_schema = OFF")
            # Validate SQLite pages without evaluating CHECK expressions from the archive.
            db.execute("PRAGMA ignore_check_constraints = ON")
            if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise ValueError("De databasecontrole is mislukt.")
            if not db.execute("SELECT 1 FROM django_migrations WHERE app='bibliotheek' AND name='0001_initial'").fetchone():
                raise ValueError("Deze database komt niet uit Spoelboek.")
            return {
                "Kleuren": db.execute("SELECT count(*) FROM bibliotheek_filament").fetchone()[0],
                "Rollen": db.execute("SELECT count(*) FROM bibliotheek_rol").fetchone()[0],
                "Orders": db.execute("SELECT count(*) FROM bibliotheek_opdracht").fetchone()[0],
                "Projecten": db.execute("SELECT count(*) FROM bibliotheek_berekening3mf").fetchone()[0],
            }
    except (BadZipFile, sqlite3.Error, RuntimeError, NotImplementedError) as fout:
        raise ValueError("Deze back-up kon niet worden gelezen.") from fout


class BackupForm(forms.Form):
    bestand = forms.FileField(label="Spoelboek-back-up (.zip)")


@permission_required("auth.change_user", raise_exception=True)
@never_cache
@require_http_methods(["GET", "POST"])
def overzicht(request):
    form = BackupForm(request.POST, request.FILES) if request.method == "POST" else BackupForm()
    inhoud = None
    if form.is_valid():
        try:
            with TemporaryDirectory() as mapnaam:
                inhoud = lees_backup(form.cleaned_data["bestand"], Path(mapnaam) / DATABASE)
        except (ValueError, OSError) as fout:
            form.add_error("bestand", str(fout))
    try:
        backups = geplande_backups()
        laatst = datetime.fromtimestamp(backups[0].stat().st_mtime, tz=now().tzinfo) if backups else None
        statusfout = False
    except OSError:
        laatst = None
        statusfout = True
    return render(request, "backups.html", {"form": form, "inhoud": inhoud,
                  "laatste_geplande_backup": laatst, "backup_statusfout": statusfout})


@permission_required("auth.change_user", raise_exception=True)
@never_cache
@require_POST
def downloaden(request):
    uitvoer = TemporaryFile()
    try:
        maak_backup(uitvoer)
        uitvoer.seek(0)
    except Exception:
        uitvoer.close()
        raise
    return FileResponse(uitvoer, as_attachment=True, filename=f"spoelboek-{localdate()}.zip")
