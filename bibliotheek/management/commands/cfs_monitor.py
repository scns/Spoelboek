from concurrent.futures import ThreadPoolExecutor
from signal import SIGTERM, signal
from threading import Event
from time import monotonic

from django.core.management.base import BaseCommand
from django.db import OperationalError, close_old_connections

from ...cfs_monitor import bewaar_telemetrie
from ...creality import lees_telemetrie
from ...models import AlgemeneInstellingen, Printer


class Command(BaseCommand):
    help = "Meet CFS-verbruik voor geconfigureerde Creality-printers."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Voer één meetronde uit en sluit af.")

    def handle(self, *args, **options):
        stoppen = Event()
        eerdere_handler = signal(SIGTERM, lambda *_: stoppen.set())
        try:
            with ThreadPoolExecutor(max_workers=4) as netwerk:
                while not stoppen.is_set():
                    start = monotonic()
                    close_old_connections()
                    interval = AlgemeneInstellingen.huidig().cfs_refresh_seconden
                    printers = Printer.objects.filter(creality_ip__isnull=False).values_list("pk", "creality_ip")
                    taken = [(pk, adres, netwerk.submit(lees_telemetrie, adres)) for pk, adres in printers]
                    for pk, adres, taak in taken:
                        try:
                            bewaar_telemetrie(pk, adres, taak.result(), interval)
                        except OperationalError as fout:
                            if "locked" not in str(fout).lower() or options["once"]:
                                raise
                            self.stderr.write(f"CFS-meting voor printer {pk} uitgesteld: database bezet.")
                    if options["once"]:
                        break
                    stoppen.wait(max(0, interval - (monotonic() - start)))
        except KeyboardInterrupt:
            pass
        finally:
            signal(SIGTERM, eerdere_handler)
