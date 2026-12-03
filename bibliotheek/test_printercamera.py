import base64
import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Printer
from .printercamera import _antwoord

AANBOD = "v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\na=recvonly\r\n"
ANTWOORD = "v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\na=sendonly\r\n"


class PrintercameraTests(TestCase):
    def setUp(self):
        printer = Printer.objects.create(naam="K2", kostprijs_per_uur=1, creality_ip="192.168.99.9")
        self.url = reverse("printer_camera", args=[printer.pk])

    @patch("bibliotheek.printercamera._antwoord", return_value=ANTWOORD)
    def test_alleen_ingelogde_kijkers_kunnen_een_videoaanbod_sturen(self, antwoord):
        self.assertEqual(self.client.post(self.url, AANBOD, content_type="application/sdp").status_code, 302)
        antwoord.assert_not_called()
        self.client.force_login(get_user_model().objects.create_user("test"))
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertEqual(self.client.post(self.url, "geen SDP", content_type="application/sdp").status_code, 400)
        antwoord.assert_not_called()

        resultaat = self.client.post(self.url, AANBOD, content_type="application/sdp")
        self.assertEqual(resultaat.json(), {"type": "answer", "sdp": ANTWOORD})
        self.assertIn("no-store", resultaat.headers["Cache-Control"])
        antwoord.assert_called_once_with("192.168.99.9", AANBOD)

    @patch("bibliotheek.printercamera.HTTPConnection")
    def test_creality_signaleert_met_base64_json(self, http):
        printer = http.return_value
        printer.getresponse.return_value.status = 200
        printer.getresponse.return_value.read.return_value = base64.b64encode(
            json.dumps({"type": "answer", "sdp": ANTWOORD}).encode()
        )
        self.assertEqual(_antwoord("192.168.99.9", AANBOD), ANTWOORD)
        methode, pad, gegevens, _ = printer.request.call_args.args
        self.assertEqual((methode, pad), ("POST", "/call/webrtc_local"))
        self.assertEqual(json.loads(base64.b64decode(gegevens)), {"type": "offer", "sdp": AANBOD})
        printer.close.assert_called_once()

    @override_settings(GO2RTC_URL="http://127.0.0.1:1984")
    @patch("bibliotheek.printercamera.HTTPConnection")
    def test_serverbeeld_is_alleen_voor_ingelogde_kijkers(self, http):
        printer = Printer.objects.get()
        url = reverse("printer_camera_beeld", args=[printer.pk])
        self.assertEqual(self.client.get(url).status_code, 302)
        http.assert_not_called()
        self.client.force_login(get_user_model().objects.create_user("test"))
        upstream = http.return_value.getresponse.return_value
        upstream.status = 200
        upstream.getheader.return_value = "image/jpeg"
        upstream.read.return_value = b"\xff\xd8test\xff\xd9"
        antwoord = self.client.get(url, {"src": "negeer"})
        self.assertEqual(antwoord.status_code, 200)
        self.assertEqual(antwoord.headers["Content-Type"], "image/jpeg")
        self.assertIn("no-store", antwoord.headers["Cache-Control"])
        http.return_value.request.assert_called_once_with("GET", "/api/frame.jpeg?src=creality_k2_192_168_99_9")
        upstream.read.return_value = b"geen jpeg"
        self.assertEqual(self.client.get(url).status_code, 502)
