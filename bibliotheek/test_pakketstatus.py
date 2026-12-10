from datetime import date
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Aankoop, Filament, Klant, Leverancier, Opdracht


@override_settings(TRACKING_17TRACK_TOKEN="test")
class PakketstatusTests(TestCase):
    @patch("bibliotheek.pakketstatus._vraag")
    def test_levering_registreren_ophalen_en_code_wijzigen(self, vraag):
        self.client.force_login(get_user_model().objects.create_user("test"))
        leverancier = Leverancier.objects.create(naam="Leverancier")
        filament = Filament.objects.create(merk="Merk", kleur="Rood", materiaal="PLA")
        aankoop = Aankoop.objects.create(
            leverancier=leverancier, datum=date.today(), vervoerder="PostNL",
            trackingcode="3STEST", trackingpostcode="1234 AB",
        )
        aankoop.regels.create(filament=filament, aantal=1, binnen=False)
        vraag.side_effect = [(None, -18019902), ({}, None)]
        call_command("werk_pakketstatus_bij", stdout=StringIO())
        vraag.assert_called_with("register", {
            "carrier": 14041, "number": "3STEST", "destination_postal_code": "1234AB", "destination_country": "NL",
        }, "test")

        vraag.side_effect = None
        vraag.return_value = ({"track_info": {"latest_status": {"status": "OutForDelivery"},
                                             "latest_event": {"description": "In de bestelwagen"}}}, None)
        call_command("werk_pakketstatus_bij", stdout=StringIO())
        self.assertContains(self.client.get(reverse("dashboard")), "Onderweg voor bezorging")
        aankoop.trackingcode = "3SNIEUW"
        aankoop.save(update_fields=["trackingcode"])
        self.assertNotContains(self.client.get(reverse("dashboard")), "In de bestelwagen")

    @patch("bibliotheek.pakketstatus._vraag")
    def test_bezorgde_uitgaande_zending_houdt_orderstatus_en_stopt_met_ophalen(self, vraag):
        klant = Klant.objects.create(naam="Klant", verzendpostcode="1234 AB")
        order = Opdracht.objects.create(
            datum=date.today(), naam="Order", vervoerder="GLS", trackingcode="TEST",
            status=Opdracht.Status.VERZONDEN, klant=klant,
        )
        vraag.return_value = ({"track_info": {"latest_status": {"status": "Delivered"}}}, None)
        call_command("werk_pakketstatus_bij", stdout=StringIO())
        order.refresh_from_db()
        self.assertEqual(order.actuele_pakketstatus["label"], "Bezorgd")
        self.assertEqual(order.status, Opdracht.Status.VERZONDEN)
        call_command("werk_pakketstatus_bij", stdout=StringIO())
        vraag.assert_called_once_with("gettrackinfo", {"number": "TEST", "carrier": 100384}, "test")
