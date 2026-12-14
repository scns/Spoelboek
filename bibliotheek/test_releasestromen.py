from datetime import date
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Aankoop, Filament, Leverancier, Opdracht, Rol, Verbruik


class Releasestromen(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user("test"))
        self.kleur = Filament.objects.create(merk="Testmerk", kleur="Rood", materiaal="PLA")

    def test_aankoop_maakt_ontvangen_rollen(self):
        leverancier = Leverancier.objects.create(naam="Leverancier")
        antwoord = self.client.post(reverse("aankoop_nieuw"), {
            "leverancier": leverancier.pk, "datum": "2026-01-01", "valuta": "EUR",
            "regels-TOTAL_FORMS": 1, "regels-INITIAL_FORMS": 0, "regels-MIN_NUM_FORMS": 1,
            "regels-0-filament": self.kleur.pk, "regels-0-aantal": 2, "regels-0-gewicht_gram": 1000,
            "regels-0-prijs_per_rol": "20.00", "regels-0-binnen": "True",
        })
        self.assertEqual(antwoord.status_code, 302)
        regel = Aankoop.objects.get().regels.get()
        rollen = Rol.objects.op_voorraad().filter(aankoopregel=regel)
        self.assertEqual(list(rollen.values_list("restgewicht_gram", flat=True)), [1000, 1000])

    def test_handmatige_boeking_toont_alleen_productieorders(self):
        rol = Rol.objects.create(filament=self.kleur, restgewicht_gram=1000)
        url = reverse("verbruik_boeken", args=[rol.pk])
        productie = {Opdracht.Status.GEPLAND, Opdracht.Status.KLAAR_OM_TE_PRINTEN, Opdracht.Status.PRINTEN, Opdracht.Status.NABEWERKING}
        opdrachten = {
            status: Opdracht.objects.create(
                naam=status.label, datum=date.today(), status=status, ordernummer=f"TEST-{index}",
            )
            for index, status in enumerate(Opdracht.Status)
        }
        reactie = self.client.get(url)
        self.assertEqual(set(reactie.context["form"].fields["opdracht"].queryset),
                         {opdrachten[status] for status in productie})
        reactie = self.client.post(url, {
            "gram": 20, "opdracht": opdrachten[Opdracht.Status.TE_VERZENDEN].pk, "boekingscode": uuid4(),
        })
        self.assertIn("opdracht", reactie.context["form"].errors)
        self.assertFalse(rol.verbruik.exists())

    def test_verbruik_boeken_verplaatsen_en_verwijderen(self):
        bron = Rol.objects.create(filament=self.kleur, restgewicht_gram=100)
        doel = Rol.objects.create(filament=self.kleur, restgewicht_gram=200)
        boeken = reverse("verbruik_boeken", args=[bron.pk])
        self.assertEqual(self.client.post(boeken, {"gram": 20, "boekingscode": uuid4()}).status_code, 302)
        verbruik = Verbruik.objects.get()
        verplaatsen = reverse("verbruik_verplaatsen", args=[bron.pk, verbruik.pk])
        self.assertEqual(self.client.post(verplaatsen, {"doel": doel.pk}).status_code, 302)
        bron.refresh_from_db()
        doel.refresh_from_db()
        self.assertEqual((bron.restgewicht_gram, doel.restgewicht_gram), (100, 180))
        verwijderen = reverse("verbruik_verwijderen", args=[doel.pk, verbruik.pk])
        self.assertEqual(self.client.post(verwijderen).status_code, 302)
        doel.refresh_from_db()
        self.assertEqual(doel.restgewicht_gram, 200)
        self.assertFalse(Verbruik.objects.exists())

    def test_geleverde_order_blijft_alleen_in_kleurhistorie(self):
        order = Opdracht.objects.create(
            naam="Testorder", datum=date.today(), filament=self.kleur, ordernummer="ORD-TEST",
            status=Opdracht.Status.KLAAR_OM_TE_PRINTEN,
        )
        self.assertContains(self.client.get(reverse("collectie")), "ORD-TEST")
        status = reverse("opdracht_status", args=[order.pk])
        self.assertEqual(self.client.post(status, {"status": Opdracht.Status.GELEVERD}).status_code, 302)
        self.assertNotContains(self.client.get(reverse("collectie")), "ORD-TEST")
        self.assertContains(self.client.get(reverse("detail", args=[self.kleur.pk]), {"tab": "orders"}), "ORD-TEST")

    def test_openstaande_order_en_printen_in_orderbord_en_werkplaats(self):
        opdracht = Opdracht.objects.create(
            naam="Testorder", datum=date.today(), filament=self.kleur, materiaal_gram=100,
            status=Opdracht.Status.OPENSTAAND, ordernummer="ORD-TEST",
        )
        orderboek = reverse("orderboek")
        dashboard = reverse("dashboard")
        bord = self.client.get(orderboek, {"weergave": "bord"})
        self.assertIn(opdracht, bord.context["kolommen"]["Openstaande order"])
        self.assertContains(bord, '<optgroup label="Productie">')
        self.assertIn(opdracht, self.client.get(dashboard).context["openstaand"])
        self.assertEqual(self.client.post(reverse("opdracht_status", args=[opdracht.pk]), {
            "status": Opdracht.Status.PRINTEN,
        }).status_code, 302)
        bord = self.client.get(orderboek, {"weergave": "bord", "status": "printen"})
        self.assertIn(opdracht, bord.context["kolommen"]["Printen"])
        werkplaats = self.client.get(dashboard)
        self.assertIn(opdracht, werkplaats.context["printen"])
        self.assertIn(opdracht, werkplaats.context["tekort"])
        self.assertNotIn(opdracht, werkplaats.context["openstaand"])
