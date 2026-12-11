from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils.timezone import localdate

from .models import Aankoop, Filament, Klant, Leverancier, Opdracht, Rol


class TracktraceTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user("test"))

    def test_aankoop_van_vandaag_met_openstaande_rollen_en_dhl_link(self):
        vandaag = localdate()
        leverancier = Leverancier.objects.create(naam="Leverancier")
        filament = Filament.objects.create(merk="Merk", kleur="Blauw", materiaal="PLA")
        resultaat = self.client.post(reverse("aankoop_nieuw"), {
            "leverancier": leverancier.pk, "datum": vandaag.isoformat(), "valuta": "EUR",
            "verwachte_leverdatum": vandaag.isoformat(), "vervoerder": "DHL",
            "trackingcode": "TEST&123", "trackingpostcode": "1234 ab",
            "regels-TOTAL_FORMS": 1, "regels-INITIAL_FORMS": 0, "regels-MIN_NUM_FORMS": 1,
            "regels-0-filament": filament.pk, "regels-0-aantal": 2, "regels-0-gewicht_gram": 1000,
            "regels-0-binnen": "False",
        })
        self.assertEqual(resultaat.status_code, 302)
        for datum, binnen in ((vandaag, True), (vandaag + timedelta(days=1), False)):
            aankoop = Aankoop.objects.create(leverancier=leverancier, datum=vandaag, verwachte_leverdatum=datum)
            aankoop.regels.create(filament=filament, aantal=1, binnen=binnen)

        dashboard = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard, "Vandaag verwacht je 1 levering.")
        self.assertContains(dashboard, "Vandaag verwacht</span>", count=1)
        self.assertContains(dashboard, "tc=TEST%26123&amp;pc=1234AB")
        self.assertContains(self.client.get(reverse("aankopen")), "tc=TEST%26123&amp;pc=1234AB")

    def test_te_late_levering_blijft_zichtbaar_tot_ontvangst_vanaf_kleur(self):
        vandaag = localdate()
        leverancier = Leverancier.objects.create(naam="Leverancier")
        filament = Filament.objects.create(merk="Merk", kleur="Goud", materiaal="PLA")
        aankoop = Aankoop.objects.create(
            leverancier=leverancier, datum=vandaag - timedelta(days=2),
            verwachte_leverdatum=vandaag - timedelta(days=1),
        )
        regel = aankoop.regels.create(filament=filament, aantal=1, gewicht_gram=1000, binnen=False)
        Rol.objects.create(filament=filament, aankoopregel=regel, restgewicht_gram=1000)
        dashboard = reverse("dashboard")
        detail = reverse("detail", args=[filament.pk])
        ontvangst = reverse("aankoopregel_ontvangen", args=[regel.pk]) + "?bron=kleur"
        self.assertContains(self.client.get(dashboard), "1 levering is te laat.")
        self.assertContains(self.client.get(dashboard), "Te laat</span>")
        kleurpagina = self.client.get(detail)
        self.assertIsNone(kleurpagina.context["kleur"].bekende_voorraad)
        self.assertContains(kleurpagina, ontvangst)

        self.assertRedirects(self.client.post(ontvangst, {"verwacht": 1, "aantal": 1}), detail)
        self.assertEqual(self.client.get(detail).context["kleur"].bekende_voorraad, 1000)
        self.assertNotContains(self.client.get(dashboard), "1 levering is te laat.")

    def test_te_verzenden_order_krijgt_postnl_link_en_kan_eigen_link_gebruiken(self):
        klant = Klant.objects.create(naam="Klant", verzendpostcode="1234 AB", verzendland="Nederland")
        opdracht = Opdracht.objects.create(
            naam="Order", datum=localdate(), klant=klant, status=Opdracht.Status.TE_VERZENDEN,
        )
        url = reverse("opdracht_verzending", args=[opdracht.pk])
        resultaat = self.client.post(url, {"vervoerder": "PostNL", "trackingcode": "3STEST", "actie": "opslaan"})
        self.assertEqual(resultaat.status_code, 302)
        dashboard_url = reverse("dashboard")
        dashboard = self.client.get(dashboard_url)
        self.assertContains(dashboard, "https://jouw.postnl.nl/track-and-trace/3STEST-NL-1234AB")
        resultaat = self.client.post(url, {"vervoerder": "GLS", "trackingcode": "123"})
        self.assertEqual(resultaat.status_code, 302)
        self.assertContains(self.client.get(dashboard_url), "https://gls-group.com/GROUP/en/parcel-tracking?match=123")

        resultaat = self.client.post(url, {
            "vervoerder": "GLS", "trackingcode": "123", "trackinglink": "https://example.com/volgen",
        })
        self.assertEqual(resultaat.status_code, 302)
        self.assertContains(self.client.get(dashboard_url), "https://example.com/volgen")
