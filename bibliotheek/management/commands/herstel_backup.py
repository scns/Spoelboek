import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management.base import BaseCommand, CommandError
from django.utils.timezone import now

from bibliotheek.backups import DATABASE, databasepad, lees_backup, maak_backup, sqlite_open


class Command(BaseCommand):
    help = "Controleer een Spoelboek-back-up en herstel deze eventueel terwijl Spoelboek gestopt is."

    def add_arguments(self, parser):
        parser.add_argument("bestand", type=Path)
        parser.add_argument("--herstellen", action="store_true")

    def handle(self, *args, **opties):
        try:
            with TemporaryDirectory() as mapnaam:
                database = Path(mapnaam) / DATABASE
                with opties["bestand"].open("rb") as bestand:
                    inhoud = lees_backup(bestand, database)
                for label, aantal in inhoud.items():
                    self.stdout.write(f"{label}: {aantal}")
                if not opties["herstellen"]:
                    return
                bestaand = databasepad()
                if bestaand.exists():
                    veiligheid = bestaand.with_name(f"voor-herstel-{now():%Y%m%d-%H%M%S-%f}.zip")
                    with open(veiligheid, "xb", opener=lambda pad, vlaggen: os.open(pad, vlaggen, 0o600)) as uitvoer:
                        maak_backup(uitvoer)
                    self.stdout.write(f"Veiligheidsback-up: {veiligheid}")
                with closing(sqlite_open(database, "rw")) as bron:
                    bron.execute("PRAGMA trusted_schema = OFF")
                    bron.execute("DELETE FROM django_session")
                    bron.commit()
                    with closing(sqlite_open(bestaand, "rwc")) as doel:
                        bron.backup(doel)
                self.stdout.write(self.style.SUCCESS("Hersteld. Voer migrate uit voordat je Spoelboek start."))
        except (ValueError, OSError, sqlite3.Error) as fout:
            raise CommandError(str(fout)) from fout
