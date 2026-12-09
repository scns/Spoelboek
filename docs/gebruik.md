# Spoelboek gebruiken

Deze handleiding beschrijft Spoelboek v0.0.35. De screenshots zijn gemaakt in
v0.0.23 met fictieve gegevens. Zie [install.md](../install.md) voor installatie, bijwerken en back-ups.

- [Beginnen](#beginnen)
- [Kleuren en proefprints](#kleuren-en-proefprints)
- [Rollen, labels en verbruik](#rollen-labels-en-verbruik)
- [Leveranciers en inkopen](#leveranciers-en-inkopen)
- [Klanten, printers en opdrachten](#klanten-printers-en-opdrachten)
- [3MF-projecten en STL-ramingen](#3mf-projecten-en-stl-ramingen)
- [Financiën](#financiën)
- [Logboek en verwijderen](#logboek-en-verwijderen)
- [Home Assistant](#home-assistant)

## Beginnen

1. Log in met je Spoelboek-account.
2. Voeg onder **Voorraad → Mijn kleuren** een filamentvariant toe of importeer
   deze uit SpoolmanDB.
3. Leg de aankoop vast onder **Inkoop → Aankopen**. Spoelboek maakt voor elke
   gekochte eenheid een rolrecord aan. Via de kleurpagina kun je ook een losse
   rol toevoegen als de aankoopgegevens onbekend zijn.
4. Voeg onder **Verkoop → Orderboek** een opdracht toe en boek tijdens het
   printen het materiaalverbruik per rol.

Een **filamentvariant** beschrijft het product, bijvoorbeeld DemoFilament Mat
PLA Terracotta. Een **rol** is één exemplaar van die variant. Een **aankoop**
kan meerdere varianten en meerdere rollen per variant bevatten. Een
**opdracht** is een print die je plant, uitvoert of levert.

### Navigatie en weergaven

- Open **Menu** op een klein scherm. De menuknop blijft bovenaan bereikbaar.
- Kies in **Mijn kleuren** tussen kaarten en de compacte tabel. In het
  **Orderboek** kies je tussen de tabel en het bord per fase.
- Onder **Printen** vind je printers, geladen rollen en 3MF-projecten.
- Open **Handleiding** onderaan het menu voor uitleg tijdens het werken.

## Kleuren en proefprints

- Open **Mijn kleuren** en kies **Kaarten** of **Compact**. Beide weergaven
  gebruiken dezelfde zoekopdracht, filters en sortering.
- Zoek op merk, kleur, productlijn, proefprintcode of rolnummer zoals `Rol 42`.
  Sorteer op kleurnaam of HEX-tint. Bij meerdere HEX-kleuren bepaalt de eerste
  code de volgorde.
- Gebruik **Filament toevoegen** voor handmatige invoer. Bij meerkleurig
  filament gebruik je de kleurkiezer of typ je codes met komma's ertussen,
  bijvoorbeeld `#FF6600, #0044CC`.
- Gebruik **Importeren** om in SpoolmanDB te zoeken op kleur, merk of
  materiaal. Controleer de specificaties die worden ingevuld voordat je
  opslaat. Je kunt ontbrekende velden zelf aanvullen.
- Open een kleur om de rollen, voorraad in grammen, opdrachten en
  aankoophistorie te zien. Als er minstens twee aankopen met een bekende
  prijs in dezelfde valuta zijn, verschijnt een grafiek van de prijs per
  rol vóór eventuele korting en verzending.

### Een fysieke proefprint koppelen

1. Open de kleur en kies **Proefprint toevoegen**.
2. Vul een code in, bijvoorbeeld `F-012`. Schrijf dezelfde code op je fysieke
   proefprint.
3. Voeg eventueel een foto, bewaarplek en gebruikte printer en instellingen toe.

![Compacte kleurenlijst met voorraad, proefprintcodes en opdrachtlinks](screenshots/kleuren-compact.webp)

## Rollen, labels en verbruik

- Op **Voorraad → Rollen** vind je alle rolrecords. Je kunt zoeken op rol,
  filament of batch en filteren op **Op voorraad**, **Besteld** en **Op**.
- Klik op een rolnummer om het gemeten restgewicht, de batch of de voorraadstatus
  bij te werken. Gebruik het netto filamentgewicht, exclusief de spoel.
- Voor bulkbewerking vink je maximaal 50 rollen aan en verdeel je één
  voorraadstatus, restgewicht of batch over die selectie. Lege velden houden
  hun oude waarde. Met `0` zet je het restgewicht op nul gram.
- **Label printen** opent het ingestelde formaat. Kies bij **Algemene
  instellingen → Labels en DYMO LabelWriter** een standaardformaat voor
  losse en gebundelde rol- en vaklabels. Beschikbare DYMO-formaten zijn
  54 × 25, 57 × 32 en 89 × 36 mm. Je kunt ook eigen maten invullen.
- Kies in het afdrukvenster van je browser de LabelWriter en dezelfde
  papiermaat als op de rol. Gebruik 100% schaal en schakel kop- en
  voetteksten uit. De QR-code van een rollabel opent **Verbruik boeken**.
  Gebruik voor het afdrukken het Spoelboek-adres dat ook op je telefoon
  bereikbaar is. [Netwerkinstellingen](../install.md#optionele-configuratie)

### Kasten en rekken

1. Ga naar **Voorraad → Kasten en rekken** en kies **Locatie toevoegen**.
2. Geef je kast of rek een naam en stel het aantal rijen en plaatsen per rij in.
   Rij 1 staat bovenaan. Plaatsen tellen van links naar rechts.
   Een vaknummer zoals `K03-R02-P04` betekent locatie 3, rij 2, plek 4.
   Je kunt de locatiecode zelf invullen of wijzigen, bijvoorbeeld naar `REK7`.
   Laat het veld leeg om automatisch een code te laten toekennen.
3. Open een vrije plek, kies een rol en klik op **Opslaan**. Als de rol al een
   plek had, komt die vanzelf vrij. Kies **Vrij** bij een bezette plek om de
   rol uit die plek te halen.

In **Rollen** en op de kleurkaart staat waar elke rol ligt. Klik in het overzicht bij de kast op **Bewerken** om de naam, het aantal rijen
of het aantal plaatsen per rij aan te passen. Maak plekken die vervallen
eerst leeg.

Open een locatie en kies **Vaknummers opnieuw genereren** om ontbrekende vakken
aan te maken volgens de opgeslagen indeling. Rollen in geldige vakken behouden
hun plek. Kies **Locatie verwijderen** om een lege kast of een leeg rek te
verwijderen.

### Live printerstatus

Open **Printers → Live printerstatus** bij een ingerichte Creality-printer.
Je ziet de actuele print, voortgang, verstreken tijd, temperaturen en actieve
CFS-sleuf. Resterende tijd en het klimaat per CFS-box worden getoond als de
printer die gegevens levert. Gebruik het Spoelboek-ordernummer in de
G-codebestandsnaam, bijvoorbeeld `ORD-202612-0004-deksel.gcode`, om vanuit de
status direct naar de opdracht van die printer te gaan.

### Live camera op de Creality K2

Open **Printen → Printers → Live printerstatus** en kies **Camera starten**.
Spoelboek helpt de browser de verbinding op te zetten. Het beeld loopt via
WebRTC rechtstreeks van de printer naar de browser. Verbind daarom vanaf
je lokale netwerk of via een VPN dat je toegang tot dat netwerk geeft.
Een Cloudflare Tunnel naar alleen de Spoelboek-webapp geeft de browser
nog geen verbinding met de camerastream. Gebruik **Camera stoppen** om
de stream af te sluiten.

### Voorraad reserveren en rollen pakken

- Zet een opdracht op **Gepland** of **Klaar om te printen** om het resterende
  filament per kleur te reserveren. Spoelboek verdeelt bekend restgewicht op
  volgorde van leverdatum. Opdrachten zonder leverdatum volgen daarna.
- Open vanuit de opdracht de **Picklijst** voor rolnummers, vakcodes en grammen.
  Klik op een rolnummer om verbruik voor die opdracht te boeken.
- In **Voorraad → Voorraadplanning** zie je fysieke, gereserveerde en vrije
  voorraad. Het inkoopvoorstel trekt bekend onderweg gewicht af van het tekort
  en toont de laatst geregistreerde leverancier per kleur.
- Open een vak en kies **Vaklabel printen**. Scan het vaklabel met je telefoon,
  kies bij een vrij vak **Rol toevoegen via rollabel** en scan het rollabel
  binnen 15 minuten in dezelfde browser. Kies **Plaatsen in …** op de rolpagina
  en sla de plaatsing op.

### Verbruik boeken

Kies **Verbruik boeken** bij een rol, voer het aantal grammen in en selecteer
eventueel een opdracht. Bij een bekend restgewicht trekt Spoelboek de grammen
af. Bij nul gaat de rol op **Op**. Voor een rol zonder bekend restgewicht wordt
de boeking wel bewaard. Bestelde rollen kunnen worden gebruikt zodra ze op
**Binnen** staan.

Als de aankoopprijs en het oorspronkelijke nettogewicht van de rol bekend
zijn, legt Spoelboek de materiaalkosten van de boeking vast. Die kosten
gebruiken de betaalde prijs per rol op dat moment, vóór bestelkorting en
verzending.

### Printverbruik ophalen uit Moonraker of OctoPrint

1. Open **Printers → Printverbruik ophalen** bij een
   [gekoppelde printer](../integrations/printersoftware/README.md).
2. Open een voorstel en kies de gebruikte rol. Koppel eventueel een opdracht.
3. Vul het werkelijke gewicht in of laat Spoelboek de lengte omrekenen met
   de diameter van het filament en de opgegeven dichtheid.
4. Controleer het voorstel en boek het verbruik. Bij een mislukte print
   blijft het materiaalverbruik meetellen en krijgt de boeking een markering.

Moonraker gebruikt de gemeten filamentlengte uit de printhistorie. OctoPrint
geeft de geplande lengte uit de geselecteerde G-code. Controleer bij
OctoPrint ook of de print al is geboekt. Gebruik deze import voor verbruik
dat je aan één rol kunt toewijzen. Gebruik voor meerdere CFS-kleuren de
Creality CFS-meting.

### Nacalculatie

Vul bij **Opdracht bewerken** de werkelijke printuren en eventueel de werkelijke
overige kosten in. Vink **Mislukte print** aan bij een bijbehorende
verbruiksboeking. Dat verbruik telt mee in de kosten. De materiaalbehoefte blijft
open voor de herdruk. De opdrachtpagina vergelijkt de geboekte kosten en de
marge met de raming. Voor de werkelijke kostprijs moeten de materiaalboekingen
een bekende kostprijs in de opdrachtvaluta hebben.

## Leveranciers en inkopen

1. Voeg een leverancier toe onder **Inkoop → Leveranciers** of in het
   aankoopformulier.
2. Kies **Aankoop toevoegen**. Vul de datum en eventuele bestelgegevens in.
3. Voeg per filament een regel toe met aantal rollen, nettogewicht,
   prijs per rol en ontvangststatus.
4. Gebruik **Besteld** als de rollen onderweg zijn. Op de kleurkaart zie je het
   openstaande aantal. Zet de regel bij ontvangst op **Binnen**, zodat de
   rollen meetellen als voorraad.
5. Kies eventueel een vast kortingsbedrag of een percentage. Het percentage
   geldt over het filamentbedrag vóór verzendkosten.

Klap in **Aankopen** een bestelling open om de regels te bekijken. Daar kun je
de aankoop ook bewerken of dupliceren. Dupliceren opent een nieuw formulier met
de datum van vandaag en de overgenomen regels. Het bestelnummer en de factuurlink
staan leeg. Controleer vóór het opslaan ook de ontvangststatus.

![Een uitgeklapte aankoop met filamentregels en verschillende ontvangststatussen](screenshots/aankopen.webp)

## Klanten, printers en opdrachten

- Onder **Verkoop → Klanten** beheer je contactgegevens, het verzendadres en het
  factuuradres. Met **Factuuradres is gelijk aan verzendadres** worden de
  factuurvelden verborgen. Bestaande aparte factuurgegevens verschijnen weer
  wanneer je de optie uitzet.
- Bij een Nederlandse postcode en huisnummer kan Spoelboek via PDOK straat en
  woonplaats aanvullen. Alle velden blijven handmatig bewerkbaar.
- Via **Verzendlabel** print je vanuit de klant of een gekoppelde opdracht een
  adreslabel van 100 mm breed. Voor frankering gebruik je het label van je
  vervoerder.
- Onder **Printen → Printers** voer je per printer de naam, het type, de valuta
  en het uurtarief in. Een opdracht neemt het tarief over als de valuta
  overeenkomt. Een wijziging aan de printer achteraf laat het opgeslagen
  opdrachttarief intact.

### Standaardwaarden instellen

Open **Beheer → Algemene instellingen**. Stel daar voor nieuwe opdrachten
de overige kosten, procentuele opslag op de kostprijs, valuta en eventueel
een standaardprinter in. De velden zijn bij de opdracht aan te passen.
Eerder opgeslagen opdrachten behouden hun bedragen en printer. Een
wijziging in de algemene instellingen verschijnt in het logboek.

### Een opdracht van offerte tot levering

Open een offerte of order en klik op **Dupliceren als offerte**. De kopie krijgt de status **Offerte**, de datum van vandaag en een nieuw offertenummer. Klant, printer, 3MF-project, filamentregels en raming gaan mee. Leverdatum, verbruik, printpogingen, factuur en verzendgegevens blijven bij de oorspronkelijke opdracht.

Spoelboek gebruikt per maand één volgnummerreeks voor offertes en orders.
De maand komt uit de opdrachtdatum op het moment van nummeruitgifte. Als
`OFF-202612-0002` een order wordt, krijgt die de aanduiding
`ORD-202612-0002`. De maand en het volgnummer blijven gelijk, ook als je
later de opdrachtdatum wijzigt.

Bij het bijwerken behoudt een bestaande order bij een botsing voorrang
op een offerte met dezelfde nummerbasis. De gewijzigde nummers staan in
het logboek. Het nummer in een eerder vastgelegde offertemomentopname
blijft bewaard.

1. Open **Verkoop → Orderboek** en kies **Opdracht toevoegen**.
2. Kies eventueel een klant en printer. Geef de opdracht een status en stel zo
   nodig een leverdatum in.
3. Selecteer een gepland filament en vul de geraamde grammen in. Spoelboek
   neemt de meest recente bekende aankoopprijs per kilo over in de valuta
   van de opdracht, mits het rolgewicht van die aankoop bekend is.
4. Kies **Filamentkleur toevoegen** voor een meerkleurige print. Vul per extra
   kleur de grammen en zo nodig de aankoopprijs in.
5. Vul printuren, overige kosten, eventuele opslag en afgesproken verkoopprijs
   in. De opdracht toont geraamde kostprijs, adviesprijs en marge.
6. Boek verbruik van de gebruikte rollen bij de opdracht. Gekoppelde
   materiaalinkopen kun je afzonderlijk registreren op de opdrachtpagina.
7. Zet de opdracht op **Geleverd** om de verkoopwaarde als geleverde omzet terug
   te zien in Financiën.

De kostprijs telt verbruikt materiaal, machinekosten en overige kosten.
De aankoop van een hele rol staat apart. Onbekende materiaalprijzen en
afwijkende valuta kunnen een geboekte kostprijs onvolledig maken.

## 3MF-projecten en STL-ramingen

### Creality Print-project bewaren

1. Open **Printen → 3MF-projecten** en kies een 3MF-bestand van maximaal 25 MB.
2. Vul een herkenbare naam in en wijs eventueel categorieën toe.
3. Kies **Importeren en bewaren**. Spoelboek bewaart het origineel en toont
   een ingebouwde preview als die leesbaar is.
4. Open het project. Kies per filamentslot een variant uit je collectie.
   Spoelboek vult het gramgewicht in als Creality dat heeft opgeslagen. Vul
   ontbrekende waarden aan vanuit de slicerpreview.
5. Kies **Berekenen en opslaan** om het rolvoorstel, de bekende materiaalkosten en
   eventuele tekorten vast te leggen. De berekening kan naar een nieuwe
   opdracht worden overgenomen. Het originele 3MF-bestand blijft te downloaden.

Deze planning legt de voorraad op dat moment vast en reserveert geen rollen.
Bij een opdracht controleert Spoelboek de voorraad opnieuw.

### Meerdere categorieën en projecten terugvinden

Vink onder **Bestaande categorieën** alle relevante categorieën aan. Typ bij
**Nieuwe categorieën** eventueel meerdere namen gescheiden door komma’s,
bijvoorbeeld `Werkplaats, Prototype`. Bij bestaande projecten doe je dat via
**Categorieën wijzigen**. Verwijder een toewijzing door het vinkje uit te zetten
en op te slaan. Je kunt in het overzicht op één categorie filteren of de
categorie op een project aanklikken. Bestaande categorieën uit eerdere
Spoelboek-versies worden bij de migratie overgenomen.

Via **Naam wijzigen** pas je de weergavenaam aan. De naam van het
downloadbare bronbestand blijft hetzelfde. De STL-totaalraming en de berekening
per kleur kun je afzonderlijk wissen zonder de originele bestanden te wissen.

![3MF-project met preview, twee categorieën en filamentslots](screenshots/3mf-project.webp)

### STL gebruiken

- Via **STL toevoegen** op een 3MF-project voeg je één STL van het hele
  model toe. Spoelboek bewaart het origineel en berekent één totaalraming
  voor de hele opdracht. De kleurplanning blijft apart.
- Met de losse **STL-calculator** kun je een gesloten STL van maximaal 5 MB
  ramen of per onderdeel een bestand aan een filament koppelen. Bij deze
  losse calculator worden de STL-bestanden zelf niet opgeslagen.
- Spoelboek rekent met millimeters, materiaaldichtheid, effectief gevuld
  volume en het aantal exemplaren. Gebruik voor printtijd en voor
  materiaalverbruik inclusief support en purge de berekening uit je slicer.

## Financiën

- **Filamentinkoop** toont de bekende uitgaven per valuta, met grafieken per
  maand en leverancier. Combineer filters op jaar, leverancier, materiaal,
  kleur en variant. Bij een deel van een bestelling verdeelt Spoelboek
  verzending en korting naar rato van het filamentbedrag, mits de prijzen
  bekend zijn. Bij een totaal filamentbedrag van nul wordt het aantal rollen
  gebruikt.
- **Opdrachten en verkoop** toont geleverde omzet, open verkoopwaarde, kosten
  en marge per valuta. Filter op jaar, klant, printer of status. Geannuleerde
  opdrachten blijven in de lijst zichtbaar en tellen niet mee in de totalen.
  De kostprijs is gebaseerd op geboekt materiaal als dat compleet is, anders
  op de raming als die beschikbaar is.
- Ontbrekende prijzen krijgen een aparte melding. Valuta worden afzonderlijk
  getoond.

![Financieel inkoopoverzicht met filters, totalen en uitgavengrafieken](screenshots/financien.webp)

## Logboek en verwijderen

Open **Beheer → Logboek** om te zien wie records heeft aangemaakt, gewijzigd
of verwijderd. Klap een regel uit om de beschikbare oude en nieuwe waarden te
bekijken. De registratie begint bij v0.0.9.

Spoelboek vraagt bevestiging voordat een record wordt verwijderd. Bij het
wissen van een aankoop blijven ontvangen rollen als losse rollen beschikbaar.
Openstaande rollen vervallen. Het verwijderen van een opdracht behoudt de
gekoppelde inkopen en verbruiksboekingen. Een kleur of leverancier met
beschermde koppelingen kun je verwijderen nadat die koppelingen zijn
opgeruimd.

## Home Assistant

Gebruik de Spoelboek-sensoren om je voorraad op een dashboard te tonen of
een melding te sturen als er weinig vrije kastplekken zijn. De sensoren lezen
elke minuut de voorraad uit. Het bekende restgewicht telt alleen rollen
waarvan het netto restgewicht is ingevuld. Rollen met onbekend gewicht tellen
wel mee bij het aantal rollen op voorraad.

De sensor Vrije opslagplekken bevat ook de bezetting per kast, rek of losse
opslaglocatie in het attribuut `opslaglocaties`. Zie de
[Home Assistant-handleiding](../integrations/home-assistant/README.md) voor de
installatie en API.

Voor eigen dashboards en automatiseringen met een SSE-cliënt is er ook een
live voorraadstream. Die controleert elke vijf seconden of de voorraad,
rolgegevens of opslagtoewijzingen zijn gewijzigd. Zie de
[instructies voor live updates](../integrations/home-assistant/README.md#live-updates-voor-externe-apps).
