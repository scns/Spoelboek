from contextlib import closing
from io import BytesIO
from threading import Lock
from xml.sax.saxutils import escape

import qrcode
from django.http import HttpResponse
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import KeepInFrame, Paragraph


_pdfium_slot = Lock()


def _teken_label(pdf, request, label, vak, qr_maat, qr_positie, lettergrootte):
    x, y, breedte, hoogte = vak
    marge = 2 * mm
    tekst_x = x + marge
    tekst_breedte = breedte - 2 * marge
    tekst_hoogte = hoogte - 2 * marge
    if qr_maat:
        buffer = BytesIO()
        qrcode.make(request.build_absolute_uri(label["qr_doel"]), box_size=5, border=4).save(buffer, format="PNG")
        qr_x = tekst_x if qr_positie == "links" else x + breedte - marge - qr_maat
        pdf.drawImage(ImageReader(buffer), qr_x, y + (hoogte - qr_maat) / 2, qr_maat, qr_maat)
        tekst_breedte -= qr_maat + mm
        if qr_positie == "links":
            tekst_x += qr_maat + mm

    stijl = ParagraphStyle("Label", fontName="Helvetica", fontSize=lettergrootte, leading=lettergrootte * 1.15)
    regels = []
    kleuren = []
    for code, waarde in label["regels"]:
        if code == "kleur":
            kleuren = label["kleuren"]
        elif waarde:
            tekst = escape(str(waarde))
            regels.append(Paragraph(f"<b>{tekst}</b>" if code == "code" else tekst, stijl))

    if kleuren:
        strookhoogte = min(3 * mm, tekst_hoogte / 4)
        balkbreedte = tekst_breedte / len(kleuren)
        for index, kleur in enumerate(kleuren):
            pdf.setFillColor(HexColor(kleur))
            pdf.rect(tekst_x + index * balkbreedte, y + marge, balkbreedte, strookhoogte, stroke=0, fill=1)
        pdf.setFillColorRGB(0, 0, 0)
        marge += strookhoogte + mm
        tekst_hoogte -= strookhoogte + mm
    if regels:
        frame = KeepInFrame(tekst_breedte, tekst_hoogte, regels, mode="shrink")
        frame.wrapOn(pdf, tekst_breedte, tekst_hoogte)
        frame.drawOn(pdf, tekst_x, y + marge)


def maak_labelpdf(request, bladen, preset, breedte, hoogte, qr_maat, qr_positie, lettergrootte):
    a4 = preset == "a4"
    breedte, hoogte, qr_maat = breedte * mm, hoogte * mm, qr_maat * mm
    uitvoer = BytesIO()
    pdf = Canvas(uitvoer, pagesize=A4 if a4 else (breedte, hoogte))
    pdf.setTitle("Spoelboek-etiketten")
    for blad in bladen:
        for index, label in enumerate(blad):
            x = 10 * mm + index % 3 * breedte if a4 else 0
            y = A4[1] - 10 * mm - (index // 3 + 1) * hoogte if a4 else 0
            _teken_label(pdf, request, label, (x, y, breedte, hoogte), qr_maat, qr_positie, lettergrootte)
            if not a4:
                pdf.showPage()
        if a4:
            pdf.showPage()
    pdf.save()
    return uitvoer.getvalue()


def afdruk_pdf(*args):
    return HttpResponse(maak_labelpdf(*args), content_type="application/pdf", headers={
        "Content-Disposition": 'inline; filename="spoelboek-etiketten.pdf"',
        "Cache-Control": "private, no-store",
    })


def dymo_afbeelding(request, label, breedte, hoogte, qr_maat, qr_positie, lettergrootte):
    from pypdfium2 import PdfDocument

    pdf = maak_labelpdf(request, [[label]], "etiket", breedte, hoogte, qr_maat, qr_positie, lettergrootte)
    buffer = BytesIO()
    # PDFium-aanroepen mogen binnen één proces niet gelijktijdig draaien.
    with _pdfium_slot, PdfDocument(pdf) as document:
        with closing(document[0]) as pagina, closing(pagina.render(scale=300 / 72)) as bitmap:
            bitmap.to_pil().save(buffer, format="PNG", dpi=(300, 300))
    return HttpResponse(buffer.getvalue(), content_type="image/png", headers={
        "Content-Disposition": 'inline; filename="spoelboek-dymo-label.png"',
        "Cache-Control": "private, no-store",
    })
