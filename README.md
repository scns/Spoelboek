# Spoelboek

Spoelboek is een zelf te hosten webapp voor je 3D-printwerkplaats. Je houdt bij
welke filamentkleuren en rollen je hebt, hoeveel materiaal er nog op zit en
wat je ervoor hebt betaald. Koppel proefprints aan kleuren, boek verbruik en
volg printopdrachten van offerte tot levering.

De app draait met **Python, Django en SQLite** en is afgeschermd met een
gebruikersnaam en wachtwoord. Je collectie, foto's, klanten en projectbestanden
staan in je eigen installatie.

- [Installeren, bijwerken en back-ups maken](install.md)
- [Linux-productie via Cloudflare Tunnel](install.md#productie-op-linux-met-cloudflare-tunnel)
- [Uitgebreide gebruikershandleiding](docs/gebruik.md)
- [Wijzigingen per versie](CHANGELOG.md)
- [Downloads op GitHub](https://github.com/scns/Spoelboek/releases)

## Wat je ermee kunt

| Onderdeel | Functies |
| --- | --- |
| Voorraad | Kleurenkaarten, proefprints, rollen wegen, kastvakken, QR-labels en voorraadreserveringen |
| Inkoop | Bestellingen, deelontvangst, leveranciers, inkoopvoorstellen en vergelijking met SpoolmanDB |
| Verkoop | Offerte- en ordernummers, orderbord, klanten, werkbonnen en nacalculatie |
| Printers | Printerprofielen en geladen rollen, live status via Moonraker, Creality CFS-boxen, verbruiksmetingen op de achtergrond en boekingsvoorstellen uit [Moonraker of OctoPrint](integrations/printersoftware/README.md) |
| Bestanden | STL-ramingen en opgeslagen Creality Print-3MF-projecten met preview, kleurplanning en meerdere categorieën |
| Financiën | Uitgaven- en verkoopoverzichten per valuta met filters, grafieken voor inkoop en inzicht in ontbrekende prijzen |

## Wegwijs in Spoelboek

Start in **Werkplaats** voor orders die klaar zijn om te printen, tekorten
en verwachte leveringen. Onder **Voorraad** vind je kleuren, rollen en
opslag. Onder **Printen** staan printers en 3MF-projecten bij elkaar.
Gebruik **Verkoop → Orderboek** voor offertes en orders. Op een klein scherm
open je deze onderdelen met **Menu** bovenaan.

## Printer toevoegen

1. Ga naar **Printen → Printers → Printer toevoegen**. Vul de naam, het type,
   de valuta en de kostprijs per uur in. Daarna kun je de printer aan opdrachten koppelen.
2. Gebruik je een Creality-printer met de ondersteunde lokale WebSocket en
   Moonraker, zoals een K2? Vul dan het lokale **Creality-IP-adres** in.
   Stel voor CFS het aantal boxen in van **0 tot 4**. Spoelboek maakt vier
   vaste sleuven per box aan. Gebruik het eerste box-ID dat jouw printer meldt.
3. Open **Geladen rollen** en koppel je fysieke rollen aan de juiste sleuven.
   De boxen verschijnen ook onder **Voorraad → Kasten en rekken**. Via
   **Live printerstatus** zie je onder meer printvoortgang, temperaturen
   en de actieve CFS-sleuf.

Laat je Spoelboek-server de printer bereiken op de lokale Creality WebSocket
(poort 9999) en Moonraker (poort 7125). Met de aparte Linux-service kun je ook
meten als geen browser openstaat. In het CFS-overzicht kun je een opgeslagen
schatting controleren en daarna het verbruik bevestigen en boeken.
[Live printerstatus gebruiken](docs/gebruik.md#live-printerstatus) · [CFS-monitor op Linux instellen](install.md#cfs-monitor-op-de-achtergrond)

## Screenshots

De screenshots gebruiken demonstratiegegevens. De drie printer- en CFS-schermen zijn gemaakt met Spoelboek v0.0.35 en gesimuleerde printergegevens.

### Printer toevoegen

![Printerformulier met type, uurtarief, lokaal Creality-IP en twee ingestelde CFS-boxen](docs/screenshots/printer-toevoegen.webp)

### Live printerstatus

![Actieve print met gekoppeld ordernummer, voortgang, temperatuur en actieve CFS-sleuf](docs/screenshots/live-printerstatus.webp)

### CFS-boxen bij Kasten en rekken

![Het opslagoverzicht met een werkbankrek en twee CFS-boxen met hun bezetting](docs/screenshots/cfs-kasten.webp)

### Mijn kleuren

![Kleurkaarten met HEX-kleuren, voorraadstatus en gekoppelde opdrachten](docs/screenshots/kleuren.webp)

### Inloggen

![Spoelboek-inlogscherm met het logo en een foto van filamentrollen](docs/screenshots/inloggen.webp)

### Orderboek

![Orderboek met de status, klant, printer en verkoopprijs per opdracht](docs/screenshots/orderboek.webp)

Meer voorbeelden van [inkoop, financiën en 3MF-projecten](docs/gebruik.md) staan in de gebruikershandleiding.

## Bijwerken

Volg de stappen voor je [bestaande Spoelboek-installatie](install.md#bijwerken).
Maak eerst een back-up van de datamap.

## Licentie

Spoelboek is beschikbaar onder de [MIT-licentie](LICENSE).
Ondersteunde gegevensbronnen zijn de [SpoolmanDB-filamentcatalogus](https://github.com/Donkie/SpoolmanDB)
en de [PDOK Locatieserver](https://www.pdok.nl/pdok-locatieserver) voor Nederlandse adresgegevens.

## Home Assistant

Lees voorraad, restgewicht en vrije opslagplekken uit met de ingebouwde REST-integratie. Zie de [Home Assistant-handleiding](integrations/home-assistant/README.md).

Externe apps kunnen ook [live voorraadupdates via Server-Sent Events](integrations/home-assistant/README.md#live-updates-voor-externe-apps) ontvangen.
