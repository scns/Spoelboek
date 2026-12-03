import json
from unittest.mock import patch

from django.test import SimpleTestCase

from .creality import cfs_status, printstatus


ADRES = "192.168.99.9"


class MoonrakerAntwoord:
    def __init__(self, status, objecten=None):
        self.status = status
        self.inhoud = json.dumps({"result": {"status": objecten}}).encode()

    def read(self, limiet):
        return self.inhoud[:limiet]


class PrintertelemetrieTests(SimpleTestCase):
    @patch("bibliotheek.creality.HTTPConnection")
    def test_onbekend_object_verbergt_aanwezige_sensoren_niet(self, http):
        http.return_value.getresponse.side_effect = [
            MoonrakerAntwoord(404),
            MoonrakerAntwoord(200, {"print_stats": {"state": "printing", "filename": "test.gcode",
                                                   "print_duration": 600, "filament_used": 14077.2}}),
            MoonrakerAntwoord(200, {"extruder": {"temperature": 210, "target": 215}}),
            MoonrakerAntwoord(200, {"heater_bed": {"temperature": 59, "target": 60}}),
            MoonrakerAntwoord(404),
            MoonrakerAntwoord(200, {"virtual_sdcard": {"progress": 0.25}}),
            MoonrakerAntwoord(200, {"temperature_fan chamber_fan": {"temperature": 30, "target": 35}}),
        ]
        info = printstatus(ADRES)
        self.assertEqual(info["voortgang"], 25)
        self.assertEqual(info["verstreken"], "10 min")
        self.assertEqual(info["resterend"], "30 min")
        self.assertTrue(info["resterend_geschat"])
        self.assertEqual(info["mm"], 14077.2)
        self.assertEqual([item["gemeten"] for item in info["temperaturen"]], [210, 59, 30])

    @patch("bibliotheek.creality.HTTPConnection")
    def test_ws_nul_overschrijft_geen_printervoortgang_van_andere_print(self, http):
        antwoord = MoonrakerAntwoord(200, {
            "print_stats": {"state": "printing", "filename": "map/test.gcode"},
            "virtual_sdcard": {"progress": 0.25}, "extruder": {}, "heater_bed": {}, "display_status": {},
        })
        http.return_value.getresponse.return_value = antwoord
        ws = {"printFileName": r"andere\test.gcode", "printProgress": 0, "dProgress": 100,
              "boxTemp": 28, "targetBoxTemp": 35, "printLeftTime": 0, "printJobTime": 120}
        info = printstatus(ADRES, ws)
        self.assertEqual(info["voortgang"], 0)
        self.assertEqual(info["resterend"], "0 min")
        self.assertEqual(info["verstreken"], "2 min")
        ander = printstatus(ADRES, {**ws, "printFileName": "vorige.gcode"})
        self.assertEqual(ander["voortgang"], 25)
        self.assertEqual(ander["resterend"], "")

    @patch("bibliotheek.creality.HTTPConnection")
    def test_creality_voortgang_heeft_voorrang_voor_actief_bestand(self, http):
        http.return_value.getresponse.return_value = MoonrakerAntwoord(200, {
            "print_stats": {"state": "printing", "filename": "map/test.gcode"},
            "display_status": {"progress": 0.28}, "virtual_sdcard": {"progress": 0.27},
        })
        ws = {"printFileName": "/prints/test.gcode", "printProgress": 99,
              "boxTemp": 28, "targetBoxTemp": 35}
        info = printstatus(ADRES, ws)
        self.assertEqual(info["voortgang"], 99)
        self.assertEqual(info["voortgangsbron"], "Creality")
        ander = printstatus(ADRES, {**ws, "printFileName": "vorige.gcode"})
        self.assertEqual(ander["voortgang"], 28)
        self.assertEqual(ander["voortgangsbron"], "Moonraker")

    @patch("bibliotheek.creality.connect")
    def test_ws_verzamelt_meerdere_frames_na_cfs_frame(self, connect):
        ws = connect.return_value.__enter__.return_value
        ws.recv.side_effect = [
            json.dumps({"boxsInfo": {"materialBoxs": []}, "nozzleTemp": 210}),
            json.dumps({"ModeCode": "heart_beat"}),
            json.dumps({"bedTemp0": 60, "printFileName": "test.gcode", "printLeftTime": 60}),
            json.dumps({"printProgress": 99}),
        ]
        _, eigenschappen, _, _ = cfs_status(ADRES)
        self.assertEqual(eigenschappen["printProgress"], 99)
        self.assertEqual(eigenschappen["bedTemp0"], 60)
        self.assertEqual(eigenschappen["nozzleTemp"], 210)
        ws.send.assert_any_call("ok")
