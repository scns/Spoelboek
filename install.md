# Spoelboek installeren en bijwerken

[Projectintroductie](README.md) · [Gebruikershandleiding](docs/gebruik.md) · [Versielogboek](CHANGELOG.md)

## Voor je begint

Installeer **Python 3.11 of nieuwer**. Download bij de
[nieuwste release](https://github.com/scns/Spoelboek/releases/latest) **Source code (zip)** en pak die uit, of
kloon de [GitHub-repository](https://github.com/scns/Spoelboek). Voer de opdrachten
uit in de uitgepakte of gekloonde map waarin `manage.py` staat.

De installatie haalt Python-pakketten op. SpoolmanDB-import en Nederlandse
adresaanvulling hebben internet nodig. De gewone voorraad- en orderfuncties
werken lokaal.

## Windows

### Opdrachtprompt (cmd.exe)

```bat
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
start-spoelboek.bat migrate
if not defined FILAMENT_SECRET_KEY set /p FILAMENT_SECRET_KEY=<data\spoelboek.secret
.venv\Scripts\python.exe manage.py createsuperuser
start-spoelboek.bat
```

Als `py` ontbreekt maar `python` werkt, gebruik dan `python -m venv .venv`.
Het script genereert bij de eerste uitvoering een geheime sleutel in
`data\spoelboek.secret` als er nog geen `FILAMENT_SECRET_KEY` is ingesteld.
Gebruik bij een afwijkende `FILAMENT_DATA` de sleutel uit die datamap.

### PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start-spoelboek.bat migrate
if (-not $env:FILAMENT_SECRET_KEY) { $env:FILAMENT_SECRET_KEY = Get-Content -Raw .\data\spoelboek.secret }
.\.venv\Scripts\python.exe manage.py createsuperuser
.\start-spoelboek.bat
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) en log in met het account
dat je hebt aangemaakt. Bij normaal starten is `start-spoelboek.bat` voldoende.
Het script geeft een melding als er nog databasemigraties openstaan.

## macOS en Linux (Bash of Zsh)

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
mkdir -p data
(umask 077; test -f data/spoelboek.secret || python -c 'import secrets; print(secrets.token_urlsafe(48))' > data/spoelboek.secret)
export FILAMENT_SECRET_KEY="$(cat data/spoelboek.secret)"
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). In een volgend terminalvenster
activeer je opnieuw `.venv`, laad je dezelfde sleutel en start je de server.
Gebruik bij een afwijkende `FILAMENT_DATA` de sleutel uit die datamap.

## Bijwerken

1. Stop Spoelboek met **Ctrl+C** en maak een back-up van de datamap, standaard `data`.
2. Werk de bronbestanden bij.
   - **ZIP:** download **Source code (zip)** bij de [nieuwste release](https://github.com/scns/Spoelboek/releases/latest).
     Pak uit in een tijdelijke map en kopieer de **inhoud** naar je bestaande map met `manage.py`.
     Laat de bronbestanden vervangen en behoud `data`, `.venv` en je eigen configuratie.
   - **Git:** voer `git pull --ff-only` uit in je bestaande projectmap.
3. Installeer de Python-afhankelijkheden opnieuw en pas de migraties toe.

In Windows Opdrachtprompt:

```bat
.venv\Scripts\python.exe -m pip install -r requirements.txt
start-spoelboek.bat migrate
start-spoelboek.bat
```

Gebruik in PowerShell `.\.venv\Scripts\python.exe` en `.\start-spoelboek.bat`.
In macOS of Linux activeer je de omgeving, laad je dezelfde sleutel als bij de
installatie en voer je `python -m pip install -r requirements.txt`, `python manage.py migrate`
en `python manage.py runserver 127.0.0.1:8000` uit.

Je account staat in de database. Na de update meld je je aan met hetzelfde account.

## Gegevens, back-ups en herstel

| Bestand of map | Inhoud |
| --- | --- |
| `data/filament.sqlite3` | Accounts, collectie, inkopen, klanten, opdrachten, logboek, foto's, previews en originele opgeslagen 3MF- en STL-bestanden |
| `data/spoelboek.secret` | Geheime sleutel als je de hierboven beschreven bestandsmethode of het startscript gebruikt |
| `data/catalogus.json` | Lokale cataloguscache die via SpoolmanDB opnieuw kan worden opgehaald |

Stop Spoelboek voordat je de datamap kopieert of terugplaatst. Voor herstel zet
je de database en bijbehorende sleutel terug terwijl de app uit staat. Open je
een oude database met een nieuwere versie, voer dan eerst de migraties uit.
Een gewijzigde sleutel maakt bestaande sessies ongeldig.

## Optionele configuratie

| Instelling | Gebruik |
| --- | --- |
| `FILAMENT_DATA` | Alternatieve datamap |
| `FILAMENT_SECRET_KEY` | Vaste geheime sleutel uit je privé-omgevingsconfiguratie |
| `FILAMENT_HOSTS` | Toegestane hostnamen of IP-adressen, gescheiden door komma’s |
| `FILAMENT_HTTPS=1` | Beveiligde sessie- en CSRF-cookies bij HTTPS |

Voor gebruik via je telefoon moet Spoelboek bereikbaar zijn op je eigen netwerk.
Gebruik bijvoorbeeld vanuit Windows Opdrachtprompt:

```bat
set "FILAMENT_HOSTS=localhost,127.0.0.1,192.168.1.20"
.venv\Scripts\python.exe manage.py runserver 0.0.0.0:8000
```

Stel in hetzelfde venster eerst de geheime sleutel in. Vervang het voorbeeld-IP
door dat van je pc, verbind je telefoon met hetzelfde netwerk en open
`http://192.168.1.20:8000`. Open de labelpagina via datzelfde adres om een
rollabel te printen dat vanaf je telefoon werkt. De ontwikkelserver is bedoeld
voor lokaal gebruik. Gebruik voor hosting een WSGI-server met
`bibliotheek.wsgi:application`, persistente opslag, een vaste sleutel en HTTPS.

## Veelvoorkomende meldingen

| Melding | Wat je doet |
| --- | --- |
| `export is not recognized` | Gebruik de stappen voor Windows Opdrachtprompt of PowerShell hierboven. |
| Migraties staan nog open | Stop de server en voer `start-spoelboek.bat migrate` of `python manage.py migrate` uit. |
| `FILAMENT_SECRET_KEY` ontbreekt | Start via het Windows-script of laad je sleutel in het huidige venster. |
| `DisallowedHost` | Voeg de hostnaam of het IP-adres toe aan `FILAMENT_HOSTS` en herstart. |
| QR-code opent niets op de telefoon | Open Spoelboek op de pc via zijn LAN-adres en druk het label opnieuw af. |
