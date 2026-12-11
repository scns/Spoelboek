from decimal import Decimal

from .models import Aankoop, AlgemeneInstellingen, Berekening3MF, Droogbeurt, Factuur, Filament, Klant, Logboekregel, Opdracht, Opslaglocatie, Printer, Printerpositie, Printpoging, ProjectCategorie, Proefprint, Rol, Spoeltype, VasteRolreservering, Verbruik


def momentopname(record):
    waarden = {}
    for veld in record._meta.fields:
        if veld.primary_key or veld.name in {"boekingscode", "origineel", "stl_origineel", "preview", "toegevoegd", "bijgewerkt", "sleuven", "nummer_automatisch", "offerte_bij_akkoord"}:
            continue
        waarde = getattr(record, veld.attname)
        if veld.is_relation and veld.name in {"filament", "leverancier", "klant", "printer", "standaard_printer"} and waarde is not None:
            waarde = f"#{waarde} · {getattr(record, veld.name)}"
        elif isinstance(waarde, Decimal):
            waarde = f"{waarde:.{veld.decimal_places}f}"
        elif isinstance(waarde, bool):
            waarde = "Ja" if waarde else "Nee"
        waarden[str(veld.verbose_name).replace("_", " ").capitalize()] = (
            "" if waarde is None else str(waarde)
        )

    if isinstance(record, Proefprint):
        waarden["Foto’s"] = ", ".join(str(pk) for pk in record.fotos.values_list("pk", flat=True))

    if isinstance(record, Rol):
        waarden["Opslagplek"] = str(record.opslagplek) if hasattr(record, "opslagplek") else ""

    if isinstance(record, Aankoop):
        regels = record.regels.select_related("filament").prefetch_related("rol_set").order_by("pk")
        for regel in regels:
            rollen = ", ".join(str(rol.pk) for rol in sorted(regel.rol_set.all(), key=lambda rol: rol.pk))
            prijs = f"{regel.prijs_per_rol} {record.valuta}" if regel.prijs_per_rol is not None else "onbekend"
            gewicht = f"{regel.gewicht_gram} g per rol" if regel.gewicht_gram is not None else "gewicht onbekend"
            ontvangst = "Binnen" if regel.binnen else "Besteld"
            waarden[f"Aankoopregel #{regel.pk}"] = (
                f"#{regel.filament_id} · {regel.filament} · {regel.aantal} × {prijs} "
                f"· {gewicht} · {ontvangst} · Rollen: {rollen or 'geen'}"
            )

    if isinstance(record, Berekening3MF):
        waarden["Categorieën"] = ", ".join(categorie.naam for categorie in record.categorieen.all())
    if isinstance(record, Opdracht):
        for regel in record.extra_filamenten.select_related("filament"):
            gram = f"{regel.gram} g" if regel.gram is not None else "gewicht onbekend"
            prijs = f"{regel.prijs_per_kg} {record.valuta}/kg" if regel.prijs_per_kg is not None else "prijs onbekend"
            waarden[f"Filamentregel #{regel.pk}"] = f"{regel.filament} · {gram} · {prijs}"
    return waarden


def registreer(request, record, actie, voor=None):
    voor = voor or {}
    na = {} if actie == "Verwijderd" else momentopname(record)
    wijzigingen = [
        {"veld": sleutel, "voor": voor.get(sleutel, ""), "na": na.get(sleutel, "")}
        for sleutel in dict.fromkeys([*voor, *na])
        if voor.get(sleutel, "") != na.get(sleutel, "")
    ]
    if actie == "Bewerkt" and not wijzigingen:
        return

    if isinstance(record, Aankoop):
        naam = f"Aankoop #{record.pk} · {record.leverancier}"
    elif isinstance(record, Rol):
        naam = f"Rol #{record.pk} · {record.filament}"
    elif isinstance(record, AlgemeneInstellingen):
        naam = "Algemene instellingen"
    elif isinstance(record, Berekening3MF):
        naam = f"3MF-project #{record.pk} · {record.naam}"
    elif isinstance(record, (Klant, Opslaglocatie, Printer, Printerpositie, Spoeltype, VasteRolreservering, ProjectCategorie, Printpoging, Droogbeurt)):
        naam = f"{record._meta.verbose_name.capitalize()} #{record.pk} · {record}"
    elif isinstance(record, Opdracht):
        naam = f"Opdracht · {record.weergavenaam}"
    elif isinstance(record, Factuur):
        naam = f"Factuur {record.nummer}"
    elif isinstance(record, Verbruik):
        naam = f"Verbruik #{record.pk} · {record}"
    elif isinstance(record, Proefprint):
        naam = f"Proefprint #{record.pk} · {record.code}"
    else:
        soort = "Kleur" if isinstance(record, Filament) else "Leverancier"
        naam = f"{soort} #{record.pk} · {record}"

    Logboekregel.objects.create(
        gebruiker=request.user.get_username(), actie=actie, record=naam, wijzigingen=wijzigingen,
    )
