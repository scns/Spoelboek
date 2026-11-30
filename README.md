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
| Voorraad | Kleurenkaarten of compacte lijst, proefprints, restgewichten, bulkbewerking, QR-rollabels en verbruiksboekingen |
| Inkoop | Bestellingen, ontvangst per aankoopregel, leveranciers, prijshistorie en import uit SpoolmanDB |
| Verkoop | Orderboek, klanten met verzend- en factuuradres, adreslabels, printers, materiaalkosten en verkoopmarge |
| Bestanden | STL-ramingen en opgeslagen Creality Print-3MF-projecten met preview, kleurplanning en meerdere categorieën |
| Financiën | Uitgaven- en verkoopoverzichten per valuta met filters, grafieken voor inkoop en inzicht in ontbrekende prijzen |

## Screenshots

Deze screenshots zijn gemaakt in Spoelboek v0.0.23 met fictieve gegevens.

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
