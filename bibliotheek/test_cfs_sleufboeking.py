from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .cfs_monitor import verwerk_meting
from .creality import _lees_sleuven, cfs_koppelingen, filamentmeting
from .models import CFSPrintmeting, Filament, Printer, Rol, Verbruik


class CFSSleufboekingTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user("tester"))
        self.printer = Printer.objects.create(naam="K2", kostprijs_per_uur=0, creality_ip="192.168.99.9", aantal_cfs=1, eerste_cfs_box=1)
        filament = Filament.objects.create(merk="Merk", kleur="Rood", materiaal="PLA",
                                           hexkleur="#FF3311", dichtheid="1,24")
        self.rol = Rol.objects.create(filament=filament, restgewicht_gram=1000)

    def telemetrie(self, mm, tijd, sleuf=1, kleur="FF3311", synchroon=True):
        return {
            "sleuven": [{"box": 1, "sleuf": sleuf, "actief": True, "materiaal": "PLA",
                         "naam": "Hyper PLA", "kleur": kleur, "percentage": 70}],
            "printinfo": {"staat": "printing", "job": "test.gcode", "bestand": "test.gcode",
                          "duur": tijd, "mm": mm, "actief": True},
            "synchroon": synchroon, "tijd": tijd, "fout": "",
        }

    @patch("bibliotheek.creality.lees_telemetrie")
    def test_printerkleur_blijft_zichtbaar_bij_een_afwijkende_voorraadrol(self, uitlezen):
        positie = self.printer.posities.create(naam="CFS01-S01", cfs_box=1, cfs_sleuf=1, rol=self.rol)
        data = self.telemetrie(0, 0, kleur="0011AA")
        uitlezen.return_value = data
        pagina = self.client.get(reverse("creality_cfs", args=[self.printer.pk]))
        self.assertContains(pagina, "#0011AA")
        self.assertContains(pagina, "Koppeling wijzigen")
        self.assertContains(pagina, "De printerkleur wijkt af")
        meting = filamentmeting(data, {(1, 1): positie})
        self.assertIsNone(meting["rol"])
        self.assertEqual(meting["sleuf"]["code"], "CFS01-S01")
        positie.refresh_from_db()
        self.assertEqual(positie.rol, self.rol)

    @patch("bibliotheek.creality.lees_telemetrie")
    def test_toont_alle_ingestelde_creality_kleuren_zonder_opvulteken(self, uitlezen):
        positie = self.printer.posities.create(naam="CFS01-S01", cfs_box=1, cfs_sleuf=1, rol=self.rol)
        data = self.telemetrie(0, 0, kleur="#0ff3311; #0000000,#FFFFFF")
        data["sleuven"][0]["naam"] = "Generic PLA"
        uitlezen.return_value = data
        pagina = self.client.get(reverse("creality_cfs", args=[self.printer.pk]))
        for kleur in ("#FF3311", "#000000", "#FFFFFF"):
            self.assertContains(pagina, f"background-color:{kleur}")
        self.assertNotContains(pagina, "Generic PLA PLA")
        self.assertNotContains(pagina, "De printerkleur wijkt af")
        meting = filamentmeting(data, {(1, 1): positie})
        self.assertEqual(meting["sleuf"]["kleur"], "#FF3311, #000000, #FFFFFF")
        self.assertEqual(meting["rol"]["rol"], str(self.rol.pk))

    @patch("bibliotheek.creality.lees_telemetrie")
    def test_externe_spoel_koppelen_en_meten_zonder_cfs(self, uitlezen):
        self.printer.aantal_cfs = 0
        self.printer.save(update_fields=["aantal_cfs"])
        uitlezen.return_value = data = self.telemetrie(20, 1)
        dozen = {"materialBoxs": [
            {"type": 1, "id": 0, "materials": [
                {"id": 0, "selected": 1, "type": "PLA", "color": "#0ff3311"},
            ]},
        ]}
        data["sleuven"] = _lees_sleuven(dozen)
        dashboard = reverse("creality_cfs", args=[self.printer.pk])
        self.assertContains(self.client.get(dashboard), "Externe spoel koppelen")
        url = reverse("printer_posities", args=[self.printer.pk])
        self.assertRedirects(self.client.post(url + "?extern=1", {
            "naam": "Externe spoel", "externe_spoel": "on", "rol": self.rol.pk,
        }), url)
        self.assertContains(self.client.get(dashboard), "Externe spoel · Actief")
        koppelingen = cfs_koppelingen(self.printer)
        eerste = filamentmeting(data, koppelingen)
        tweede = filamentmeting({**data, "printinfo": {**data["printinfo"], "mm": 1020}, "tijd": 2}, koppelingen)
        log, _ = verwerk_meting({}, eerste, interval=1)
        log, _ = verwerk_meting(log, tweede, interval=1)
        regel = next(iter(log["rollen"].values()))
        self.assertEqual((regel["sleuf"], regel["rol"], regel["mm"]), ("Externe spoel", str(self.rol.pk), 1000))

        dozen["materialBoxs"].append({"type": 0, "id": 0, "materials": [{"id": 0, "selected": 1}]})
        data["sleuven"] = _lees_sleuven(dozen)
        self.assertEqual(len(data["sleuven"]), 2)
        self.assertIsNone(filamentmeting(data, koppelingen)["rol"])

    def test_ontbrekende_rol_per_sleuf_boeken_zonder_wissel_te_raden(self):
        log = {}
        for mm, tijd, sleuf, synchroon in (
            (20, 1, 1, True), (1020, 2, 1, True), (1120, 3, 2, True),
            (1620, 4, 2, True), (1720, 5, 2, False), (1820, 6, 2, True),
        ):
            meting = filamentmeting(self.telemetrie(mm, tijd, sleuf, synchroon=synchroon), {})
            log, _ = verwerk_meting(log, meting, interval=1)
        self.assertEqual(log["handmatige_sleuven"]["CFS01-S01"]["mm"], 1000)
        self.assertEqual(log["handmatige_sleuven"]["CFS01-S02"]["mm"], 500)
        self.assertEqual(log["onverdeeld"], 320)
        opgeslagen = CFSPrintmeting.objects.create(printer=self.printer, gegevens=log)
        url = reverse("cfs_boeking", args=[opgeslagen.pk])
        pagina = self.client.get(url)
        self.assertContains(pagina, "CFS01-S01")
        self.assertContains(pagina, "CFS01-S02")
        self.assertRedirects(self.client.post(url, {
            "rol_0": self.rol.pk, "rol_1": self.rol.pk, "gram_1": 2,
        }), url)
        self.assertEqual(Verbruik.objects.get(rol=self.rol).gram, 5)
        self.rol.refresh_from_db()
        self.assertEqual(self.rol.restgewicht_gram, 995)
        self.assertFalse(self.printer.posities.filter(rol=self.rol).exists())
