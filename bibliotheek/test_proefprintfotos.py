from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from .models import Filament, Printer, Proefprint, Rol


def afbeelding(naam, kleur):
    uitvoer = BytesIO()
    Image.new("RGB", (20, 10), kleur).save(uitvoer, "PNG")
    return SimpleUploadedFile(f"{naam}.png", uitvoer.getvalue(), content_type="image/png")


class ProefprintfotoTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user("test"))
        self.kleur = Filament.objects.create(merk="Merk", kleur="Rood", materiaal="PLA", hexkleur="#FF0000")

    def test_nummering_fotos_banner_en_hexvoorkeur_per_rol(self):
        nieuw = reverse("proefprint", args=[self.kleur.pk])
        resultaat = self.client.post(nieuw, {"afbeelding": [afbeelding("eerste", "red"), afbeelding("tweede", "blue")]})
        self.assertEqual(resultaat.status_code, 302)
        proef = Proefprint.objects.get()
        self.assertEqual(proef.code, "0001")
        eerste, tweede = proef.fotos.all()
        detail = reverse("detail", args=[self.kleur.pk])
        self.assertContains(self.client.get(detail + "?tab=proefprints"), reverse("proefprintfoto", args=[tweede.pk]))
        self.assertContains(self.client.get(reverse("collectie")), reverse("proefprintfoto", args=[eerste.pk]))

        bewerken = reverse("filament_bewerken", args=[self.kleur.pk])
        resultaat = self.client.post(bewerken, {
            "merk": "Merk", "kleur": "Rood", "materiaal": "PLA", "diameter": "1.75", "hexkleur": "#FF0000",
            "bannerfoto": tweede.pk, "banner_x": 25, "banner_y": 80, "banner_zoom": 150,
        })
        self.assertRedirects(resultaat, detail)
        self.assertContains(self.client.get(detail), "--banner-x:25%; --banner-y:80%; --banner-zoom:150")

        rol = Rol.objects.create(filament=self.kleur)
        rollen = reverse("rollen") + f"?rol={rol.pk}"
        tweede_url = reverse("proefprintfoto", args=[tweede.pk])
        self.assertContains(self.client.get(rollen), tweede_url)
        self.assertEqual(self.client.post(reverse("rol_bewerken", args=[rol.pk]), {
            "alleen_hexkleur": "on",
        }).status_code, 302)
        self.assertNotContains(self.client.get(rollen), tweede_url)

        proef_bewerken = reverse("proefprint_bewerken", args=[self.kleur.pk, proef.pk])
        self.assertEqual(self.client.post(proef_bewerken, {"verwijder_fotos": [tweede.pk]}).status_code, 302)
        self.assertEqual(self.client.get(tweede_url).status_code, 404)
        self.kleur.refresh_from_db()
        self.assertIsNone(self.kleur.bannerfoto_id)

        proef.delete()
        self.assertEqual(self.client.post(nieuw).status_code, 302)
        self.assertEqual(Proefprint.objects.get().code, "0002")

    def test_overzicht_filtert_op_code_en_materiaal_en_linkt_naar_proefprint(self):
        eerste = Proefprint.objects.create(filament=self.kleur, code="0001", bewaarplek="Lade A")
        blauw = Filament.objects.create(merk="Merk", kleur="Blauw", materiaal="PETG")
        Proefprint.objects.create(filament=blauw, code="0002")
        url = reverse("proefprintoverzicht")
        reactie = self.client.get(url, {"q": "Lade", "materiaal": "PLA"})
        self.assertContains(reactie, "0001 · Rood")
        self.assertContains(reactie, f"?tab=proefprints#proefprint-{eerste.pk}")
        self.assertNotContains(reactie, "0002 · Blauw")
        self.assertContains(self.client.get(url, {"q": "0002"}), "0002 · Blauw")

    def test_toevoegen_vanaf_overzicht_en_printer_kiezen(self):
        printer = Printer.objects.create(naam="Creality K2", kostprijs_per_uur=0)
        keuze = reverse("proefprint_kleur_kiezen")
        nieuw = reverse("proefprint", args=[self.kleur.pk])
        self.assertContains(self.client.get(reverse("proefprintoverzicht")), keuze)
        self.assertRedirects(self.client.post(keuze, {"kleur": self.kleur.pk}), nieuw)
        self.assertContains(self.client.get(nieuw), f'<option value="{printer.naam}">{printer.naam}</option>', html=True)
        self.assertEqual(self.client.post(nieuw, {"printer": printer.naam}).status_code, 302)
        proef = Proefprint.objects.get()
        self.assertEqual(proef.printer, printer.naam)

        proef.printer = "Eerdere printer"
        proef.save(update_fields=["printer"])
        bewerken = reverse("proefprint_bewerken", args=[self.kleur.pk, proef.pk])
        self.assertContains(self.client.get(bewerken), '<option value="Eerdere printer" selected>Eerdere printer</option>', html=True)


    def test_accepteert_iphone_heic_en_slaat_de_foto_op_als_webp(self):
        uitvoer = BytesIO()
        Image.new("RGB", (40, 20), "red").save(uitvoer, "HEIF")
        foto = SimpleUploadedFile("IMG_0001.HEIC", uitvoer.getvalue(), content_type="image/heic")
        url = reverse("proefprint", args=[self.kleur.pk])
        self.assertContains(self.client.get(url), 'accept="image/*,.heic,.heif"')
        self.assertEqual(self.client.post(url, {"afbeelding": [foto]}).status_code, 302)
        resultaat = Proefprint.objects.get().fotos.get()
        with Image.open(BytesIO(resultaat.afbeelding)) as opgeslagen:
            self.assertEqual(opgeslagen.format, "WEBP")
            self.assertEqual(opgeslagen.size, (40, 20))

        self.assertEqual((resultaat.breedte, resultaat.hoogte), (40, 20))
        self.assertEqual(resultaat.bestandsgrootte, len(resultaat.afbeelding))
        self.assertEqual(self.client.get(reverse("proefprintfoto", args=[resultaat.pk]))["Content-Type"], "image/webp")
        detail = reverse("detail", args=[self.kleur.pk]) + "?tab=proefprints"
        self.assertContains(self.client.get(detail), "40 × 20 px")
