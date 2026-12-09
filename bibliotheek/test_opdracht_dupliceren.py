from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import TestCase
from django.urls import reverse
from django.utils.timezone import localdate

from .models import Filament, Opdracht, OpdrachtFilament
from .ordernummers import geef_ordernummer


class OpdrachtDuplicerenTests(TestCase):
    def test_order_en_offerte_krijgen_een_nieuw_offertenummer(self):
        self.client.force_login(get_user_model().objects.create_user(username="tester"))
        with transaction.atomic():
            bron = Opdracht(
                naam="Voorbeeld", datum=localdate(), status=Opdracht.Status.GELEVERD,
                trackingcode="oud", werkelijke_printuren=2, printuren=3,
            )
            geef_ordernummer(bron)
            bron.save()
        filament = Filament.objects.create(kleur="Zwart", merk="Merk", materiaal="PLA")
        OpdrachtFilament.objects.create(opdracht=bron, filament=filament, gram=10)

        url = reverse("opdracht_dupliceren", args=[bron.pk])
        self.assertContains(self.client.get(reverse("opdracht_detail", args=[bron.pk])), "Dupliceren als offerte")
        self.assertEqual(self.client.get(url).status_code, 405)

        origineel = bron
        nummers = {bron.ordernummer[4:]}
        for _ in range(2):
            reactie = self.client.post(reverse("opdracht_dupliceren", args=[origineel.pk]))
            kopie = Opdracht.objects.latest("pk")
            self.assertRedirects(reactie, reverse("opdracht_detail", args=[kopie.pk]))
            self.assertEqual(kopie.status, Opdracht.Status.OFFERTE)
            self.assertTrue(kopie.ordernummer.startswith("OFF-"))
            self.assertNotIn(kopie.ordernummer[4:], nummers)
            nummers.add(kopie.ordernummer[4:])
            self.assertEqual(kopie.printuren, 3)
            self.assertIsNone(kopie.werkelijke_printuren)
            self.assertEqual(kopie.trackingcode, "")
            self.assertEqual(kopie.extra_filamenten.get(filament=filament).gram, 10)
            origineel = kopie

        bron.refresh_from_db()
        self.assertEqual(bron.status, Opdracht.Status.GELEVERD)
        self.assertEqual(bron.trackingcode, "oud")
