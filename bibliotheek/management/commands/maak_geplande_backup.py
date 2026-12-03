import os
import sqlite3
from datetime import timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

from django.core.management.base import BaseCommand, CommandError
from django.utils.timezone import now

from bibliotheek.backups import backupmap, geplande_backups, maak_backup


class Command(BaseCommand):
    help = "Maak een geplande back-up en verwijder eigen back-ups die buiten de bewaartermijn vallen."

    def add_arguments(self, parser):
        parser.add_argument("--bewaar-dagen", type=int, default=14)

    def handle(self, *args, **opties):
        dagen = opties["bewaar_dagen"]
        if not 1 <= dagen <= 3650:
            raise CommandError("Kies een bewaartermijn van 1 t/m 3650 dagen.")

        tijd = now()
        map_pad = backupmap()
        definitief = map_pad / f"spoelboek-automatisch-{tijd:%Y%m%d-%H%M%S-%f}.zip"
        tijdelijk = None
        try:
            map_pad.mkdir(mode=0o700, parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=map_pad, delete=False) as bestand:
                tijdelijk = Path(bestand.name)
                maak_backup(bestand)
                bestand.flush()
                os.fsync(bestand.fileno())
            os.replace(tijdelijk, definitief)
            grens = (tijd - timedelta(days=dagen)).timestamp()
            for pad in geplande_backups():
                try:
                    if pad != definitief and pad.stat().st_mtime < grens:
                        pad.unlink()
                except FileNotFoundError:
                    continue
        except (OSError, sqlite3.Error) as fout:
            raise CommandError(str(fout)) from fout
        finally:
            if tijdelijk:
                tijdelijk.unlink(missing_ok=True)
        self.stdout.write(f"Back-up gemaakt: {definitief}")
