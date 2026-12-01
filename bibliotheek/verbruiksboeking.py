from django.utils.timezone import localdate

from .kleurplanning import rolkosten
from .logboek import registreer
from .models import Verbruik


def boek_verbruik(request, rol, *, gram, opdracht, mislukte_print, projectnaam, boekingscode):
    rest = rol.restgewicht_gram
    kosten, valuta = rolkosten(rol, gram)
    boeking = Verbruik.objects.create(
        rol=rol, rolnummer=rol.pk, filament=rol.filament, filamentnaam=str(rol.filament),
        opdracht=opdracht, mislukte_print=mislukte_print, projectnaam=projectnaam,
        gram=gram, restgewicht_voor=rest, restgewicht_na=None if rest is None else rest - gram,
        kosten=kosten, valuta=valuta, boekingscode=boekingscode,
    )
    velden = []
    if not rol.geopend_op or rol.verzegeld:
        rol.geopend_op = rol.geopend_op or localdate()
        rol.verzegeld = False
        velden.extend(["geopend_op", "verzegeld"])
    if rest is not None:
        rol.restgewicht_gram = boeking.restgewicht_na
        rol.op = rol.restgewicht_gram == 0
        velden.extend(["restgewicht_gram", "op"])
    if velden:
        rol.save(update_fields=velden)
    registreer(request, boeking, "Toegevoegd")
