# Moonraker en OctoPrint koppelen

Voeg de printer toe in Spoelboek. Het ID staat in de URL van de printerpagina
bij **Geladen rollen**. Stel vervolgens op de Spoelboek-server
`SPOELBOEK_PRINTERIMPORT` in als JSON-object met dat printer-ID als sleutel.
Gebruik bij systemd bijvoorbeeld deze regel in `/etc/spoelboek.env` en herstart
Spoelboek. Vervang adressen, ID’s en sleutels door je eigen gegevens.

```dotenv
SPOELBOEK_PRINTERIMPORT='{"1":{"type":"moonraker","url":"http://192.168.1.10:7125"},"2":{"type":"octoprint","url":"http://192.168.1.11","api_key":"VUL-HIER-JE-API-SLEUTEL-IN"}}'
```

Gebruik zo nodig ook `api_key` voor Moonraker. Spoelboek moet het printeradres
kunnen bereiken. Gebruik HTTPS als verkeer over een onbeveiligd netwerk gaat.

Open **Printers → Printverbruik ophalen**, kies een printvoorstel en selecteer
de gebruikte rol. Vul het werkelijke gewicht in of reken lengte naar gewicht
om via de dichtheid en de diameter van het geselecteerde filament. Je kunt
optioneel een opdracht aan de boeking koppelen.

- **Moonraker** leest de laatste twintig historie-items via de
  `history`-component. Voltooide, afgebroken en mislukte prints met gemeten
  filamentlengte kunnen worden geboekt. Een historie-ID kan eenmaal worden geboekt
  zolang de bijbehorende boeking aanwezig is. Bij afgebroken prints staat
  **Mislukte print** vooraf aangevinkt.
- **OctoPrint** leest de G-code-raming van de momenteel geselecteerde job.
  Corrigeer deze raming vóór bevestiging als je het werkelijke verbruik kent.
  OctoPrint geeft voor deze route geen uniek print-ID. Controleer bij het
  opnieuw ophalen of de job al in het verbruikslog staat.
- Gebruik dit voorstel voor prints waarvan je het verbruik aan één rol kunt
  toewijzen. Gebruik voor Creality/CFS-meerkleurenprints het bestaande
  CFS-overzicht. Boek dezelfde print via één workflow.
