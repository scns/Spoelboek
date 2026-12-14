# Versielogboek van Spoelboek

## v0.0.50b20

- Groepeer orderstatussen onder Verkoop, Productie en Verzending en afhalen.
- Voeg Openstaande order en Printen toe. Tijdens Printen blijft filament gereserveerd.

## v0.0.50b19

- Kies een vrije opslagplek direct vanaf het scherm dat opent na het scannen van een rollabel.
- Exporteer labels als print-PDF en losse labels als PNG voor DYMO Connect op iPhone.

## v0.0.50b18

- Toon afmetingen en bestandsgrootte van proefprintfoto’s en sla nieuwe uploads op als WebP.
- Open de Werkplaats op het startadres. Mijn kleuren staat op /kleuren/.

## v0.0.50b17

- Groepeer de Werkplaats per werkstroom en zet leveringsmeldingen bovenaan.
- Open het mobiele menu over de pagina en groepeer filters en weergavekeuzes in de overzichten.

## v0.0.50b16

- Upload HEIC/HEIF-foto’s van je iPhone bij proefprints.
- Voeg een proefprint toe vanuit het overzicht en kies een geregistreerde printer uit de keuzelijst.

## v0.0.50b15

- Open alle proefprints via het menu Printen. Zoek op code, kleur, merk of bewaarplek en filter op materiaal.

## v0.0.50b14

- Sleep en schaal het uitsnedekader over de volledige proefprintfoto en bekijk de kleurbanner live.

## v0.0.50b13

- Bekijk de uitsnede direct bij het kiezen, verschuiven en zoomen van de kleurbanner.

## v0.0.50b12

- Koppel een externe spoel aan een Creality-printer en volg het verbruik als de printer die als actieve bron meldt.
- Toon voorraadgewicht en andere voorraadweetjes op de Werkplaats.
- Nummer proefprints automatisch vanaf 0001. Voeg meerdere foto’s toe, pas kleurbanners aan en kies per rol desgewenst alleen de HEX-kleur.
- Gebruik duidelijkere voorraadtekst op de filamentpagina’s.

## v0.0.50b11

- Print de SKU op rollabels.
- Kies bij een handmatige verbruiksboeking uit opdrachten met status Gepland, Klaar om te printen of Nabewerking.
- Scan EAN-codes en barcodes met de mobiele camera bij filamentkleuren en aankopen.

## v0.0.50b10

- Corrigeer de directe DHL-link en open track-and-tracelinks in een nieuw tabblad.
- Voeg een SKU-veld toe aan filamentkleuren en toon EAN als onderdeel van het bestaande barcodeveld.
- Toon te late leveringen op de Werkplaats zolang er rollen onderweg zijn.

## v0.0.50b09

- De Werkplaats meldt openstaande leveringen die vandaag worden verwacht.
- Voeg bij aankopen en uitgaande orders een directe track-and-tracelink voor DHL, GLS of PostNL toe.

## v0.0.50b08

- De Werkplaats toont tellers voor orders die op filament wachten, inkoopvoorstellen en verwachte leveringen.

## v0.0.50b07

- Toon de ingestelde Creality-kleuren als kleurvakjes met HEX-code per CFS-sleuf, ook bij sleuven met meerdere kleuren.

## v0.0.50b06

- Bekijk de filamentgegevens van de printer per CFS-sleuf en kies zelf welke voorraadrol in de sleuf zit.
- Wijs bij het boeken van printverbruik een voorraadrol toe per gemeten sleuf. Millimeters zonder betrouwbare sleuf blijven onverdeeld.

## v0.0.50b05

- Nieuwe rollen nemen het gewicht per rol uit de aankoopregel over als netto restgewicht.

## v0.0.50b04

- Kies vanuit Gereed voor Te verzenden of Af te halen. Beide statussen hebben een eigen wachtrij in de Werkplaats en een kolom en filter in het Orderboek.

## v0.0.50b03

- De Werkplaats toont Klaar om te printen en Nabewerking als aparte productiestappen. Bestaande opdrachten met In uitvoering krijgen het label Klaar om te printen.
- Dupliceer een offerte of order als nieuwe offerte met een eigen offertenummer. De raming en filamentregels gaan mee.

## v0.0.43

- Bekijk de livecamera van je Creality K2 op de live printerpagina. Start en stop het beeld met de cameraknoppen.
- Het camerabeeld gaat via WebRTC rechtstreeks naar de browser. Gebruik het lokale netwerk van de printer of een VPN naar dat netwerk.

## v0.0.42

- Gebruik voor een actieve print de voortgang van Creality als het gemelde bestand overeenkomt. Moonraker blijft beschikbaar als alternatief.
- Toon de bron van de voortgang op de live printerpagina.

## v0.0.41

- Herstelt ontbrekende voortgang, looptijd en temperaturen op Creality-printers wanneer Moonraker een gecombineerde statusquery afwijst.
- Toont een herkenbare schatting van de resterende printtijd wanneer de printer geen resterende tijd meldt.

## v0.0.40

- Handel verzending en afhalen af vanuit de Werkplaats. Print verzendlabels, bewaar track-and-trace en volg orders tot levering.
- Leg printpogingen, gebruikte rollen, kosten en uitkomsten vast. Plan een mislukte opdracht opnieuw.
- Verreken verzendkosten en korting in de filamentprijs per kilo.
- Registreer droogbeurten met datum, temperatuur en duur.
- Plan automatische back-ups met bewaartermijn en bekijk wanneer de laatste back-up geslaagd is.

## v0.0.39

- Zoek, archiveer en verwijder 3MF-projecten. Verwijder eventueel alleen de STL, beheer categorieën en bekijk gekoppelde orders vóór verwijdering.
- Bekijk in **Werkplaats → Opdrachten gereed** welke prints nog verzonden of geleverd moeten worden.
- Bewerk leveranciers, proefprints en voorraadfilters. Beheer ongebruikte klanten, printers, printerposities en spoeltypes.
- Download offertes en facturen als PDF, leg betaalstatus vast en beperk de toegang van werkplaatsaccounts.
- Download en controleer back-ups, herstel gegevens met het beheercommando en bevestig voorraadverschillen na een QR-controle.
- Lees voorraad uit met Home Assistant of Server-Sent Events. Haal verbruiksvoorstellen op uit Moonraker of OctoPrint.
- Vind printers en 3MF-projecten onder **Printen** en gebruik het verbeterde mobiele menu.

## v0.0.38

- Kleurkaarten tonen alleen open opdrachten. Afgeronde en geannuleerde orders blijven terug te vinden op het tabblad **Orders** van de kleur.
- Wijzig een orderstatus direct in de tabel, op het orderbord of op de orderpagina.

## v0.0.37

- Bekijk per rol de afgeschreven grammen, datum en gekoppelde opdracht in het verbruikslog.
- Verwijder een foutieve boeking of verplaats die naar een andere rol. Spoelboek corrigeert bekende restgewichten en waarschuwt voor extra tekorten bij andere opdrachten.
- Open de handleiding via **Beheer → Handleiding**. Bij veelgebruikte formuliervelden en vinkjes staat korte uitleg.
- De voorraadstatus **Op** heet nu **Leeg**.

## v0.0.35

- Bekijk de live printerstatus met temperaturen, printvoortgang, looptijd en actieve CFS-sleuf.
- Bevestig geschat CFS-verbruik per opgeslagen print en boek het in één keer bij de opdracht.
- Controleer de geladen rollen en gewichten vooraf tegen de 3MF-materiaalposities.
- Gebruik rolstatussen, eigen filamentvelden en fabrikantbarcodes.
- Exporteer gefilterde rollen, verbruik en aankopen naar CSV en kies zelf welke velden op labels staan.
- Bekijk opdrachten op een orderbord en vergelijk cataloguswaarden per veld met SpoolmanDB.

## v0.0.34

- Meet CFS-verbruik per gekoppelde rol op de achtergrond en bewaar schattingen per print.
- Stel het verversingsinterval in en bekijk de actieve sleuf en Moonraker-printstatus.
- Configureer maximaal vier CFS-boxen met vier vaste sleuven per printer en bekijk ze onder Kasten en rekken.

## v0.0.30

- Reserveer filament voor geplande opdrachten en opdrachten in uitvoering.
- Open een picklijst met rollen, grammen en opslagplekken per opdracht.
- Print QR-vaklabels en gebruik bestaande rollabels om rollen te verplaatsen.
- Bekijk tekorten, onderweg filament en inkoopvoorstellen per kleur.
- Vergelijk de raming met werkelijk verbruik, printuren en marge.
- Kies je eigen kastcode, toon tweecijferige rij- en plaatsnummers en voeg een offerte-/ordernummer toe aan opdrachten.

## v0.0.27

- Verwijder lege opslaglocaties en genereer vaknummers opnieuw op basis van de opgeslagen indeling.

## v0.0.26

- Bewerk de naam en indeling van een kast of rek rechtstreeks vanuit het opslagoverzicht.

## v0.0.25

- Deel kasten en rekken in met rijen en plaatsen. Wijs rollen toe aan vrije plekken en zie hun opslagplek in het rollenoverzicht en op de kleurkaart.

## v0.0.24

- Algemene instellingen met standaard overige kosten, opslag, valuta en printer voor nieuwe opdrachten.

## v0.0.23

- Ken meerdere categorieën toe aan een 3MF-project en filter het overzicht per categorie. Bestaande categorieën worden overgenomen.
- Projectintroductie en screenshots in de README, met aparte installatie- en gebruikershandleidingen.

## v0.0.22

- De naam van een opgeslagen 3MF-project kan worden gewijzigd. De oorspronkelijke bestandsnaam blijft behouden.

## v0.0.21

- Nieuwe vormgeving voor de hele app met een Spoelboek-logo, vaste navigatie en opnieuw vormgegeven tabellen, kaarten en formulieren.
- Vernieuwd inlogscherm met een filamentfoto en een opmaak die ook op kleine schermen past.
- Factuurvelden verbergen als verzend- en factuuradres gelijk zijn.
- Straat en plaats aanvullen via PDOK na invoer van Nederlandse postcode en huisnummer.

## v0.0.20

- Neem bij een opdracht de inkoopprijs per kilo over uit de meest recente aankoopprijs voor het gekozen filament en de opdrachtvaluta.
- Selecteer meerdere filamentkleuren per opdracht. Open gekoppelde opdrachten vanaf de kleurkaart.
- Verwijder opdrachten met behoud van de inkopen en verbruiksboekingen.
- Leg verzend- en factuuradressen per klant vast en print een adreslabel.
- Hoofdnavigatie gegroepeerd in Voorraad, Inkoop, Verkoop en Beheer, met Financiën rechtstreeks bereikbaar.

## v0.0.19

- Beheer printers met type, valuta en kostprijs per uur. Een gekozen printer vult het tarief op een opdracht in.
- Beheer klanten apart en koppel meerdere opdrachten aan dezelfde klant.
- Geef per aankoopregel aan of het filament besteld of binnen is. Op kleurkaarten staat hoeveel rollen onderweg zijn.
- Bekijk omzet, open verkoopwaarde en marge van opdrachten in Financiën.

## v0.0.18

- Deel 3MF-projecten in categorieën in en filter het overzicht per categorie.
- Verwijder de STL-totaalraming of berekening per kleur afzonderlijk met behoud van de bestanden.

## v0.0.17

- Bewaar bij een 3MF-project één STL van de volledige opdracht, met download en aparte totaalraming.
- Neem het STL-totaal desgewenst mee in een nieuwe opdracht, samen met de opgeslagen kleurplanning.

## v0.0.16

- Creality Print-3MF-projecten importeren, met filamentslots, beschikbare gewichten en ingebouwde preview.
- Berekeningen per slot naast het originele 3MF-bestand bewaren, later openen en gebruiken bij een opdracht.
- Het oorspronkelijke 3MF-bestand vanuit het projectenoverzicht opnieuw downloaden.

## v0.0.15

- Bereken een meerkleurige print met afzonderlijke STL-onderdelen en filament uit je collectie.
- Bekijk benodigde grammen, voorgestelde rollen, bekende kosten en tekorten per kleur, en bewaar de planning bij een opdracht.

## v0.0.14

- Verbruik per rol boeken, restgewicht bijwerken en bekende voorraad per kleur tonen.
- QR-code op rollabels om direct verbruik te boeken.
- Orderboek met opdrachtstatus, verbruik van meerdere rollen, inkoopregistratie, kostenraming en verkoopmarge.
- STL-calculator voor een materiaalraming op basis van volume.
- Windows-startscript met controle op openstaande databasemigraties.

## v0.0.13

- Dupliceer een aankoop om de leverancier, aankoopregels, prijzen, verzending en korting over te nemen in een nieuw formulier.

## v0.0.12

- Financiën filteren op leverancier, materiaal, kleur en filamentvariant, met uitgavengrafieken per maand en leverancier.
- In Mijn kleuren wisselen tussen kaarten en een compacte tabel.

## v0.0.11

- Het aankoopformulier verbergt de velden voor een nieuwe leverancier zodra een bestaande leverancier is gekozen.

## v0.0.10

- Overzicht van alle rollen, met zoeken op rolnummer, filament of batch en filteren op voorraadstatus.
- Meerdere rollen tegelijk bijwerken voor voorraadstatus, restgewicht en batch. Wijzigingen verschijnen per rol in het logboek.

## v0.0.9

- Logboek in de app voor toevoegen, wijzigen en verwijderen van records.
- Overzicht van wijzigingen per release in dit bestand.

## v0.0.8

- Prijsverloop per filamentkleur en per valuta bij de aankoophistorie.

## v0.0.7

- Bestellingen in het aankoopoverzicht zijn standaard ingeklapt.

## v0.0.6

- Printbare labels en zoeken op rolnummer.
- Financieel overzicht met uitgaven per jaar en per valuta.
- Procentuele korting als alternatief voor een vast bedrag.

## v0.0.5

- Sorteren op kleurtint in Mijn kleuren.

## v0.0.4

- Bestelgegevens en aankoopregels bewerken.

## v0.0.3

- Meerdere HEX-kleuren per filament bij handmatige invoer, SpoolmanDB-import en op kleurkaarten.

## v0.0.2

- HEX-kleurkiezer in het filamentformulier en kleurvlakken op de kleurkaarten.

## v0.0.1

- Eerste genummerde release met de filamentcollectie, proefprints, rollen, aankopen en leveranciers.
- SpoolmanDB-import en suggesties uit eerdere invoer.
- Bevestigde verwijderacties voor records.
- Kleurvlakken met hexcodes in de zoekresultaten van SpoolmanDB.
