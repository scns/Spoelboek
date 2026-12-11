from pathlib import Path

from django.http import FileResponse, Http404
from django.views.decorators.http import require_safe


BESTANDEN = {
    "spoelboek.css": "text/css; charset=utf-8",
    "beeldmerk.png": "image/png",
    "filament.webp": "image/webp",
    "klant.js": "text/javascript; charset=utf-8",
    "cfs-live.js": "text/javascript; charset=utf-8",
    "printer-camera.js": "text/javascript; charset=utf-8",
    "rolscanner.js": "text/javascript; charset=utf-8",
    "barcodescanner.js": "text/javascript; charset=utf-8",
    "banneruitsnede.js": "text/javascript; charset=utf-8",
    "zxing-browser-0.1.5.min.js": "text/javascript; charset=utf-8",
    "zxing-browser-LICENSE.txt": "text/plain; charset=utf-8",
    "zxing-library-LICENSE.txt": "text/plain; charset=utf-8",
}


@require_safe
def bestand(request, naam):
    if naam not in BESTANDEN:
        raise Http404
    pad = Path(__file__).with_suffix("") / naam
    return FileResponse(
        pad.open("rb"), content_type=BESTANDEN[naam],
        headers={"Cache-Control": "public, max-age=86400"},
    )
