from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils.timezone import localdate

from .models import Opdracht


class WerkplaatsAfhandelingTests(TestCase):
    def test_verzenden_en_afhalen_hebben_eigen_wachtrijen(self):
        self.client.force_login(get_user_model().objects.create_user(username="tester"))
        werkplaats = reverse("dashboard")
        for tussenstatus, eindstatus in (
            (Opdracht.Status.TE_VERZENDEN, Opdracht.Status.VERZONDEN),
            (Opdracht.Status.AF_TE_HALEN, Opdracht.Status.AFGEHAALD),
        ):
            with self.subTest(status=tussenstatus):
                opdracht = Opdracht.objects.create(
                    naam=tussenstatus.label, datum=localdate(), status=Opdracht.Status.GEREED,
                )
                status_url = reverse("opdracht_status", args=[opdracht.pk]) + "?werkplaats=1"
                response = self.client.post(status_url, {"status": tussenstatus})
                self.assertRedirects(response, werkplaats)
                pagina = self.client.get(werkplaats)
                self.assertIn(opdracht, pagina.context[tussenstatus.value])
                self.assertNotIn(opdracht, pagina.context["gereed"])
                self.assertContains(pagina, tussenstatus.label)
                bord = self.client.get(reverse("orderboek"), {"weergave": "bord"})
                self.assertIn(opdracht, bord.context["kolommen"][tussenstatus.label])
                if eindstatus == Opdracht.Status.VERZONDEN:
                    url = reverse("opdracht_verzending", args=[opdracht.pk]) + "?werkplaats=1"
                    self.assertContains(self.client.get(url), "Markeer als verzonden")
                    response = self.client.post(url, {"actie": "verzonden", "trackingcode": "TEST"})
                else:
                    response = self.client.post(status_url, {"status": eindstatus})
                self.assertRedirects(response, werkplaats)
                opdracht.refresh_from_db()
                self.assertEqual(opdracht.status, eindstatus)
                self.assertNotIn(opdracht, self.client.get(werkplaats).context[tussenstatus.value])
