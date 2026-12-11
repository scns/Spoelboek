from datetime import date
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Aankoop, Filament, Leverancier, Opdracht, Rol


class WerkplaatsInkoopTests(TestCase):
    def test_tellers_onderscheiden_tekort_bijbestellen_en_bestellingen_onderweg(self):
        self.client.force_login(get_user_model().objects.create_user("tester"))
        leverancier = Leverancier.objects.create(naam="Leverancier")
        datum = date(2026, 12, 9)
        aankoop = Aankoop.objects.create(leverancier=leverancier, datum=datum)
        for kleur, besteld in (("Groen", True), ("Blauw", True), ("Rood", False)):
            filament = Filament.objects.create(merk="Merk", kleur=kleur, materiaal="PLA")
            Opdracht.objects.create(
                naam=kleur, datum=datum, filament=filament, materiaal_gram=100, status=Opdracht.Status.GEPLAND,
            )
            if besteld:
                regel = aankoop.regels.create(filament=filament, aantal=1, gewicht_gram=1000, binnen=False)
                Rol.objects.create(filament=filament, aankoopregel=regel, restgewicht_gram=1000)

        pagina = self.client.get(reverse("dashboard"))
        for doel, aantal, label in (
            ("orders-wachten-op-filament", 3, "Orders wachten op filament"),
            ("inkoopvoorstellen", 1, "Inkoopvoorstellen"),
            ("verwachte-leveringen", 1, "Verwachte leveringen"),
        ):
            self.assertContains(pagina, f'<a href="#{doel}"><strong>{aantal}</strong><span>{label}</span></a>', html=True)
            self.assertContains(pagina, f'id="{doel}"')

    def test_voorraadweetjes_tellen_alleen_beschikbare_rollen(self):
        self.client.force_login(get_user_model().objects.create_user("tester"))
        rood = Filament.objects.create(merk="Merk", kleur="Rood", materiaal="PLA")
        blauw = Filament.objects.create(merk="Merk", kleur="Blauw", materiaal="PLA")
        groen = Filament.objects.create(merk="Merk", kleur="Groen", materiaal="PLA")
        beschikbare_rol = Rol.objects.create(filament=rood, restgewicht_gram=1025)
        Rol.objects.create(filament=rood, restgewicht_gram=500)
        Rol.objects.create(filament=blauw)
        Rol.objects.create(filament=groen, restgewicht_gram=0)
        Rol.objects.create(filament=groen, restgewicht_gram=100, op=True)
        Rol.objects.create(filament=groen, restgewicht_gram=100, gearchiveerd=True)
        leverancier = Leverancier.objects.create(naam="Leverancier")
        aankoop = Aankoop.objects.create(leverancier=leverancier, datum=date.today())
        regel = aankoop.regels.create(filament=groen, aantal=1, binnen=False)
        Rol.objects.create(filament=groen, aankoopregel=regel, restgewicht_gram=1000)

        self.client.post(reverse("verbruik_boeken", args=[beschikbare_rol.pk]), {"gram": 25, "boekingscode": uuid4()})

        pagina = self.client.get(reverse("dashboard"))
        voorraad = pagina.context["voorraad"]
        self.assertEqual((voorraad["gram"], voorraad["rollen"], voorraad["kleuren"], voorraad["zonder_gewicht"]),
                         (1500, 3, 2, 1))
        self.assertContains(pagina, "1,500 kg")
        self.assertContains(pagina, "0,025 kg")
        self.assertContains(pagina, "1 rol zonder geregistreerd gewicht")
