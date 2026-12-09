from datetime import date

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
