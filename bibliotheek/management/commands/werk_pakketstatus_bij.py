from itertools import chain

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ...models import Aankoop, Opdracht
from ...pakketstatus import TrackingFout, werk_pakketstatus_bij, zichtbare_pakketstatus


class Command(BaseCommand):
    help = "Haal pakketstatussen op voor openstaande aankopen en uitgaande zendingen."

    def handle(self, *args, **options):
        token = settings.TRACKING_17TRACK_TOKEN
        if not token:
            raise CommandError("Stel SPOELBOEK_17TRACK_TOKEN in.")
        aankopen = Aankoop.objects.filter(regels__binnen=False).exclude(trackingcode="").distinct()
        orders = Opdracht.objects.filter(
            status__in=(Opdracht.Status.TE_VERZENDEN, Opdracht.Status.VERZONDEN),
        ).exclude(trackingcode="").select_related("klant")
        aantal = 0
        for zending in chain(aankopen, orders):
            gegevens = zending.pakketgegevens
            if not gegevens or zichtbare_pakketstatus(zending).get("bezorgd"):
                continue
            try:
                werk_pakketstatus_bij(zending, gegevens, token)
            except TrackingFout as fout:
                raise CommandError(str(fout)) from fout
            aantal += 1
        self.stdout.write(f"Pakketstatus bijgewerkt voor {aantal} zending(en).")
