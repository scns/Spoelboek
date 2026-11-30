# Spoelboek

Privé-webapp voor filamentkleuren, rollen, proefprints, aankopen en leveranciers.

## Lokaal starten

Gebruik Python 3.11 of nieuwer. Voer de commando’s uit vanuit de map met `manage.py`.

### Windows Opdrachtprompt (cmd.exe)

```bat
py -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
for /f %i in ('python -c "import secrets; print(secrets.token_urlsafe(48))"') do set "FILAMENT_SECRET_KEY=%i"
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

Gebruik `%%i` op beide plekken als je de `for`-regel in een batchbestand zet.
Als `py` ontbreekt maar `python` werkt, gebruik dan `python -m venv .venv`.

### Startscript op Windows

Na het installeren van de afhankelijkheden kun je Spoelboek starten met
`start-spoelboek.bat`. Als er nog een databasemigratie openstaat geeft het
script dat aan. Maak een back-up van je datamap en voer dan
`start-spoelboek.bat migrate` uit. Start daarna opnieuw met
`start-spoelboek.bat`.

Het script gebruikt `FILAMENT_SECRET_KEY` uit je omgeving als die al is ingesteld.
Anders bewaart het een nieuw aangemaakte sleutel in de datamap. Bij de eerste
overstap naar die sleutel kunnen bestaande sessies verlopen.

### Windows PowerShell

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:FILAMENT_SECRET_KEY = (.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))")
.venv\Scripts\python.exe manage.py migrate
.venv\Scripts\python.exe manage.py createsuperuser
.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

### macOS en Linux (Bash of Zsh)

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
export FILAMENT_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

Open http://127.0.0.1:8000 en log in met het account dat je hebt aangemaakt.
Bewaar voor later gebruik dezelfde geheime sleutel in je privé-omgevingsconfiguratie.
Met een andere sleutel verlopen bestaande sessies.

## Versies

Op de [GitHub-releasepagina](https://github.com/scns/Spoelboek/releases) staat
per versie een download en een overzicht van wijzigingen. De app toont het
versienummer onderaan de pagina. Voor een volgende `0.0.x`-release werk je
eerst `VERSIE` bij in `bibliotheek/versie.py` en maak je daarna een Git-tag
met hetzelfde versienummer en het voorvoegsel `v`.

## Bijwerken

Stop Spoelboek met **Ctrl+C** en maak een kopie van je datamap
(standaard `data`). Daarin staan de database en de proefprintfoto’s.

- **Geïnstalleerd via Download ZIP:** open de [nieuwste release](https://github.com/scns/Spoelboek/releases/latest),
  download **Source code (zip)** en pak die uit in een tijdelijke map. Kopieer
  de **inhoud** van de uitgepakte projectmap naar je bestaande Spoelboek-map, waar `manage.py` staat.
  Laat Windows de bestaande bronbestanden vervangen. Bewaar je datamap,
  `.venv` en eventuele eigen configuratie.
- **Geïnstalleerd met Git:** voer `git pull --ff-only` uit in je bestaande projectmap.

Ga daarna in Windows Opdrachtprompt naar dezelfde projectmap en voer uit.

```bat
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Stel in een nieuw venster eerst `FILAMENT_SECRET_KEY` in zoals hierboven.
Je bestaande gebruikersaccount blijft in de database staan.

## Logboek

Onder **Logboek** staan wijzigingen die je in Spoelboek doet, met tijdstip,
gebruikersnaam en de oude en nieuwe waarden. De registratie start vanaf
v0.0.9. Het [versielogboek](CHANGELOG.md) bevat de wijzigingen aan de app zelf.

## Gebruik

Voor meerkleurig filament kun je meerdere HEX-codes bewaren. Typ bijvoorbeeld
`#FF6600, #0044CC` of voeg kleuren één voor één toe met de kleurkiezer en
**Kleur toevoegen**. De volgorde in het veld bepaalt de volgorde op de kaart.
Bij import neemt Spoelboek de beschikbare kleuren over uit SpoolmanDB.

- Kies bij **Mijn kleuren** tussen **Kaarten** en **Compact**. Spoelboek onthoudt je keuze tijdens je sessie.
- Kies bij **Mijn kleuren** tussen sorteren op kleurnaam en op tint. Bij meerkleurig filament bepaalt de eerste HEX-code de volgorde.
- Voeg een leverancier en een kleur toe. Bij **Filament toevoegen** kun je eerdere waarden kiezen of nieuwe invoeren. Via **Zoeken in SpoolmanDB** kun je filteren op merk en materiaal, een variant kiezen en de specificaties controleren voordat je opslaat.
- Leg een aankoop vast met één of meer regels. De app maakt per gekochte rol een voorraadrecord aan.
- Voeg op de kleurpagina een proefprint toe. Schrijf dezelfde code op de fysieke print om die via het zoekveld terug te vinden.
- Kies **Aankoop dupliceren** bij een bestaande bestelling om een nieuwe aankoop voor te bereiden met dezelfde regels. Controleer de bedragen en sla op om de aankoop en nieuwe rollen aan te maken.
- Kies **Aankoop bewerken** in het aankoopoverzicht om de bestelgegevens of aankoopregels te corrigeren. Bij een lager aantal of verwijderde regel blijven de overtollige rollen beschikbaar als losse rollen.
- Open een rol op de kleurpagina om de batch, het restgewicht of de status bij te werken.

Een bestelling kan een vast kortingsbedrag of een kortingspercentage hebben.
Een percentage geldt voor het filamentbedrag vóór verzending. Voorbeeld:
10% korting op €20 filament levert €2 korting op, ook als er verzendkosten zijn.

### Rollen in bulk bewerken

Open **Rollen** om alle rollen te zien en te filteren. Vink de gewenste rollen
aan en vul de voorraadstatus, het restgewicht of de batch in. Je kunt maximaal
50 rollen per keer bijwerken. Lege velden worden overgeslagen. Vul `0` in
om het restgewicht op nul gram te zetten.

### Verbruik en opdrachten

Open **Rollen** of een kleurpagina en kies **Verbruik boeken**. Vul de gebruikte
grammen in en kies eventueel een opdracht. Spoelboek trekt het verbruik af van een
bekend restgewicht en markeert een rol bij nul gram als op. Bij een onbekend
restgewicht bewaart Spoelboek de boeking. Via **Rol bewerken** kun je een gemeten
restgewicht invoeren. Op kleurkaarten en in de compacte lijst zie je het totaal van
de bekende restgewichten van actieve rollen en hoeveel rollen geen gewicht hebben.

Maak in **Orderboek** een opdracht aan en volg de status van offerte tot levering.
Voer voor de raming het filamentgewicht, de inkoopprijs per kilo, printuren,
machinetarief en eventuele overige kosten in. Met een opslag berekent Spoelboek
een adviesprijs. Met een afgesproken verkoopprijs berekent Spoelboek ook de marge.
Je kunt meerdere rollen aan dezelfde opdracht koppelen door verbruik per rol te
boeken. De geboekte materiaalkosten gebruiken de prijs per rol en het nettogewicht op
het moment van boeken, vóór eventuele bestelkorting en verzending. Verbruik met een
onbekende prijs of met een andere valuta blijft zichtbaar, met een onvolledige kostprijs.

Bij een gepland filament laat de opdracht zien hoeveel bekende voorraad beschikbaar is.
Via **Filamentinkoop registreren** maak je een gekoppelde aankoop aan. De inkoop van
hele rollen staat apart van het verbruik. Het orderboek is bedoeld voor interne
calculatie en opvolging van opdrachten.

Gebruik de **STL-calculator** om het gewicht van een gesloten ASCII- of binaire
STL van maximaal 5 MB te ramen. Spoelboek gaat uit van millimeters en rekent met
de opgegeven dichtheid, het effectieve gevulde volume inclusief wanden en het
aantal exemplaren. Het bestand wordt na de berekening niet opgeslagen. Gebruik
voor nauwkeuriger gewicht inclusief support en voor printtijd de waarden uit je
slicer. Neem de raming desgewenst over in een nieuwe of bestaande opdracht.

Voor meerdere kleuren exporteer je per onderdeel of kleur een afzonderlijke
STL. Voeg maximaal 12 onderdelen toe en wijs ieder onderdeel toe aan een
filamentvariant uit je collectie. De planner telt de grammen per variant op en
stelt rollen met bekend restgewicht voor. Voorraad met onbekend gewicht en een
eventueel tekort worden apart getoond. De planning reserveert geen rollen.
Bij opslaan in een opdracht wordt de beschikbaarheid daarna opnieuw berekend
op basis van de actuele voorraad.

Bij het kiezen van een gepland filament neemt Spoelboek de laatst bekende
aankoopprijs per kilo over in de valuta van de opdracht. Het rolgewicht van
die aankoopregel moet bekend zijn. Voeg extra filamentkleuren toe om hun
grammen en prijzen afzonderlijk mee te tellen. Kleurkaarten linken naar de
opdrachten waarin de kleur voorkomt.

Via **Opdracht verwijderen** kun je een opdracht na bevestiging wissen.
Gekoppelde inkopen en geboekt verbruik blijven behouden.

### Printers, klanten en ontvangst

Voeg via **Beheer → Printers** je machines, type en uurtarief toe. Kies bij een opdracht
een printer om het tarief in dezelfde valuta over te nemen. Je kunt het tarief
per opdracht aanpassen. Wijzigingen aan de printer wijzigen opgeslagen opdrachten niet.

Maak klanten aan via **Verkoop → Klanten** en kies dezelfde klant in meerdere
opdrachten. Vink **Factuuradres is gelijk aan verzendadres** aan als beide
adressen gelijk zijn. Spoelboek verbergt dan de factuurvelden, met behoud
van eerder ingevulde aparte gegevens. Voor Nederlandse adressen vult Spoelboek
straat en plaats aan via PDOK wanneer je postcode en huisnummer invoert.
Je kunt alle opgehaalde waarden wijzigen of het adres helemaal handmatig invullen. Via **Verzendlabel**
print je het adres vanuit de klantenlijst of de opdracht.
Bij het bijwerken worden bestaande klantnamen omgezet naar klantrecords.

Kies per aankoopregel **Besteld** of **Binnen**. Bestelde rollen staan op de
kleurkaart, maar tellen pas bij **Binnen** mee als voorraad. Bestaande
aankoopregels worden als binnen behandeld, zoals vóór deze uitbreiding.

Onder **Financiën → Opdrachten en verkoop** zie je omzet uit geleverde
opdrachten, open verkoopwaarde en marge per valuta. Bij de kostprijs staat
of die gebaseerd is op geboekt materiaal of op een raming.

### 3MF-projecten en berekeningen bewaren

Open **Orderboek → 3MF-projecten** en kies **Importeren en bewaren** om het
originele 3MF-bestand in je lokale database op te slaan. Spoelboek toont de
ingebouwde preview als die leesbaar is en leest filamentslots uit
Creality Print-projecten. Als het project gramgewichten per slot bevat, worden
die ingevuld. Vul ontbrekende gewichten aan vanuit de slicerpreview en kies
per slot een filament uit je collectie.

**Berekenen en opslaan** bewaart de invoer, het rolvoorstel, het tekort en de
bekende kosten zoals ze op dat moment waren. Je kunt een opgeslagen berekening
opnieuw openen, bijwerken of gebruiken in een nieuwe opdracht. Download in
het overzicht of op de detailpagina opnieuw het originele 3MF-bestand.
Via **STL toevoegen** kun je bij hetzelfde 3MF-project één STL van de hele
opdracht bewaren. De raming uit die STL blijft apart van de gramgewichten
per kleur. Je kunt het STL-totaal gebruiken als totaalraming in een nieuwe
opdracht en de opgeslagen kleurplanning erbij meenemen.
Geef je project een categorie tijdens het importeren of via **Categorie wijzigen**.
In het overzicht kun je op categorie filteren. Je kunt de STL-raming en
kleurberekening afzonderlijk wissen en opnieuw maken met behoud van de bestanden.
De databaseback-up bevat ook de originele bestanden en previews.

### Rollabels en financiën

Kies **Label printen** bij een rol op de kleurpagina. Het label is 60 mm breed
en kan via het afdrukvenster op papier of als pdf worden opgeslagen. Zoek in
**Mijn kleuren** op de code op het label, bijvoorbeeld `Rol 42`, om de kleur
bij die rol terug te vinden. Het QR-label opent **Verbruik boeken**. Print via
hetzelfde adres waarop je telefoon Spoelboek kan bereiken. Een QR-code met
`127.0.0.1` werkt alleen op de computer waarop Spoelboek draait. Voor lokaal
netwerkgebruik kun je op Windows bijvoorbeeld `FILAMENT_HOSTS` instellen op
`localhost,127.0.0.1,192.168.1.20` en de ontwikkelserver starten met
`python manage.py runserver 0.0.0.0:8000`. Vervang het voorbeeld-IP door dat van
je pc en open dat adres op beide apparaten via je eigen lokale netwerk.

In **Financiën** zie je de vastgelegde bedragen per valuta, inclusief
verzendkosten en korting. Filter op jaar, leverancier, materiaal, kleur en
filamentvariant en vergelijk de uitgaven per maand en leverancier in de grafieken. Aankopen waarvan een
regelprijs ontbreekt, staan onder het overzicht met een link om ze aan te vullen.

### Records verwijderen

Via de kleurpagina kun je kleuren, rollen en proefprints verwijderen. Op
**Aankopen** en **Leveranciers** vind je de verwijderknop bij elk record.
Spoelboek vraagt eerst om bevestiging. Bij het verwijderen van een aankoop
blijven de rollen als losse rollen in je collectie. Een kleur of leverancier
met gekoppelde gegevens kun je verwijderen zodra die koppelingen weg zijn.

## Opslag en back-up

De SQLite-database bevat de gegevens én de proefprintfoto’s. Maak een consistente
kopie met de back-upfunctie van SQLite, of stop de app voordat je
`data/filament.sqlite3` kopieert. Herstel door de database terug te plaatsen
terwijl de app uit staat. Met `FILAMENT_DATA` kun je een andere datamap instellen.
De cataloguscache wordt apart bewaard en is opnieuw op te halen.

Gebruik voor hosting een WSGI-server met `bibliotheek.wsgi:application`, een
persistente datamap, een vaste geheime sleutel en HTTPS. Stel `FILAMENT_HOSTS`
in op de toegestane hostnamen, gescheiden door komma’s, en zet
`FILAMENT_HTTPS=1` voor beveiligde sessie- en CSRF-cookies.
De Django-ontwikkelserver is bedoeld voor lokaal gebruik.

## Licentie

Spoelboek is beschikbaar onder de [MIT-licentie](LICENSE).
De import gebruikt de openbare [SpoolmanDB-catalogus](https://github.com/Donkie/SpoolmanDB).
