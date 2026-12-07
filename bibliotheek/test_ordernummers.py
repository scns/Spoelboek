from datetime import date

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .models import Opdracht
from .ordernummers import geef_ordernummer


class OpdrachtnummersTests(TestCase):
    def maak(self, status):
        with transaction.atomic():
            opdracht = Opdracht(naam="Proef", datum=date(2026, 12, 1), status=status)
            geef_ordernummer(opdracht)
            opdracht.save()
        return opdracht

    def test_een_reeks_en_alleen_prefix_wijzigt(self):
        offerte = self.maak("offerte")
        tweede = self.maak("gepland")
        self.assertEqual(offerte.ordernummer, "OFF-202612-0001")
        self.assertEqual(tweede.ordernummer, "ORD-202612-0002")
        offerte.datum = date(2027, 1, 1)
        offerte.save(update_fields=["datum"])
        self.client.force_login(get_user_model().objects.create_user("test"))
        url = reverse("opdracht_status", args=[offerte.pk])
        self.assertEqual(self.client.post(url, {"status": "gepland"}).status_code, 302)
        offerte.refresh_from_db()
        self.assertEqual(offerte.ordernummer, "ORD-202612-0001")
        self.assertEqual(offerte.offerte_bij_akkoord["nummer"], "OFF-202612-0001")
        self.assertEqual(self.client.post(url, {"status": "offerte"}).status_code, 302)
        offerte.refresh_from_db()
        self.assertEqual(offerte.ordernummer, "OFF-202612-0001")
        tweede.delete()
        self.assertEqual(self.maak("offerte").ordernummer, "OFF-202612-0003")

    def test_database_verhindert_dubbel_nummer_met_andere_prefix(self):
        opdracht = self.maak("offerte")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Opdracht.objects.create(
                naam="Dubbel", datum=opdracht.datum, ordernummer="ORD-202612-0001",
            )
