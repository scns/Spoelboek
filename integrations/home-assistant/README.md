# Spoelboek in Home Assistant

Het pakket gebruikt de ingebouwde REST-integratie van Home Assistant. De
sensoren lezen elke minuut het aantal rollen, het bekende restgewicht en
de vrije kast- en rekplekken uit. De laatste sensor heeft ook het overzicht
per opslaglocatie als attribuut.

## Spoelboek instellen

1. Maak een afzonderlijk token aan met `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
2. Zet `SPOELBOEK_API_TOKEN=<jouw-token>` in de omgeving van Spoelboek. Bij de
   Linux-installatie met systemd is dat doorgaans `/etc/spoelboek.env`.
3. Herstart Spoelboek. Bij systemd kan dat met `sudo systemctl restart spoelboek`.
   Door het token te vervangen en de dienst te herstarten vervalt het oude token.

Gebruik een URL die Home Assistant kan bereiken, bijvoorbeeld de HTTPS-URL
van je Cloudflare Tunnel. Als Cloudflare Access om een aparte aanmelding
vraagt, gebruik dan een lokaal bereikbaar Spoelboek-adres of configureer
daarvoor een Cloudflare Access-serviceaccount.

## Home Assistant instellen

Kopieer [spoelboek.yaml](spoelboek.yaml) naar `packages/spoelboek.yaml` in je
Home Assistant-configuratiemap en voeg aan `secrets.yaml` toe:

```yaml
spoelboek_voorraad_url: "https://spoelboek.example.nl/api/v1/voorraad/"
spoelboek_authorization: "Bearer <jouw-token>"
```

Als je nog geen pakketten gebruikt, voeg dit toe aan de bestaande sectie
`homeassistant:` in `configuration.yaml`, of maak die sectie aan:

```yaml
homeassistant:
  packages: !include_dir_named packages
```

Controleer de configuratie en herstart Home Assistant. Zoek daarna bij
**Instellingen → Apparaten en diensten → Entiteiten** op **Spoelboek**.
Je kunt de entiteiten toevoegen aan een dashboard of gebruiken in automations.

## API

Gebruik de header `Authorization: Bearer <jouw-token>`.

- `GET /api/v1/voorraad/` geeft voorraadtellingen en bezetting per opslaglocatie.
  Het restgewicht telt alleen rollen op voorraad met een bekend netto gewicht.
- `GET /api/v1/rollen/?pagina=1` geeft maximaal 100 actieve rolrecords per pagina,
  inclusief kleur, gewicht, kastvak en eventuele printerpositie. Volg
  `volgende_pagina` totdat de waarde `null` is.

De API is alleen-lezen en staat standaard uit zolang er geen token is ingesteld.
