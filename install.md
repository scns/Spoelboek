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

### Back-up downloaden en terugzetten

Een beheerder kan onder **Algemene instellingen → Back-up en herstel** een
ZIP-bestand downloaden en de inhoud van een back-up vooraf controleren.
De ZIP bevat de SQLite-database met foto’s en originele projectbestanden.
De omgevingsconfiguratie en geheime sleutels bewaar je afzonderlijk.

Herstel alleen een back-up die je vertrouwt. Stop vóór herstel Spoelboek en de eventuele CFS-monitor. Gebruik op de server
dezelfde virtuele omgeving en gegevensmap als voor Spoelboek:

```bash
python manage.py herstel_backup bestand.zip
python manage.py herstel_backup bestand.zip --herstellen
python manage.py migrate
```

De tweede opdracht vervangt de database, bewaart eerst een veiligheidsback-up
van de aanwezige database en trekt de herstelde sessies in. Start de diensten
na de migratie opnieuw.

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

## Productie op Linux met Cloudflare Tunnel

Dit voorbeeld is voor Debian of Ubuntu met systemd, Python 3.11 of nieuwer
en een bestaande Cloudflare Tunnel. Het gaat ervan uit dat `cloudflared`
op dezelfde server draait als Spoelboek. Vervang `spoelboek.example.com`
door de hostnaam van je tunnelroute.

### 1. Installeer Spoelboek en Gunicorn

```sh
sudo apt update
sudo apt install python3 python3-venv git openssh-client
sudo adduser --system --group --no-create-home --home /var/lib/spoelboek spoelboek
sudo install -d -o spoelboek -g spoelboek -m 0700 /var/lib/spoelboek
```

#### Via SSH klonen met een GitHub-deploykey

Maak een SSH-sleutel aan op de Linux-server. Omdat de Git-commando’s in deze
handleiding met `sudo` draaien, staat de sleutel in de SSH-map van root. Het
Spoelboek-serviceaccount hoeft geen toegang tot deze sleutel te hebben.

```sh
sudo install -d -m 0700 /root/.ssh
sudo ssh-keygen -t ed25519 -C "spoelboek-deploy" -f /root/.ssh/spoelboek_github
sudo cat /root/.ssh/spoelboek_github.pub
```

Open op GitHub **scns/Spoelboek → Settings → Deploy keys → Add deploy key**.
Plak de inhoud van het `.pub`-bestand en laat **Allow write access** uit.
De privésleutel blijft op de server. [GitHub-documentatie over deploykeys](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys#deploy-keys)

Maak de eerste SSH-verbinding en controleer de getoonde hostfingerprint met de
officiële GitHub-lijst voordat je de host vertrouwt. Bij succes meldt GitHub
dat de sleutel is herkend en dat shelltoegang niet beschikbaar is. [GitHub SSH-hostfingerprints](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints)

```sh
sudo ssh -T -i /root/.ssh/spoelboek_github -o IdentitiesOnly=yes git@github.com
```

Kloon daarna de repository. De optie `core.sshCommand` wordt lokaal bij de
checkout opgeslagen en geldt ook voor toekomstige `git fetch`-opdrachten.

```sh
sudo git clone \
  -c 'core.sshCommand=ssh -i /root/.ssh/spoelboek_github -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes' \
  --branch v0.0.35 git@github.com:scns/Spoelboek.git /opt/spoelboek
```

Heb je de repository al via HTTPS gekloond? Voer de sleutelstappen hierboven
uit en wijzig daarna de bestaande checkout:

```sh
sudo git -C /opt/spoelboek remote set-url origin git@github.com:scns/Spoelboek.git
sudo git -C /opt/spoelboek config --local core.sshCommand \
  'ssh -i /root/.ssh/spoelboek_github -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes'
sudo git -C /opt/spoelboek ls-remote --tags origin
```

Installeren via HTTPS blijft mogelijk voor de openbare repository:

```sh
sudo git clone --branch v0.0.35 https://github.com/scns/Spoelboek.git /opt/spoelboek
```

Maak na het klonen de Python-omgeving aan:

```sh
sudo python3 -m venv /opt/spoelboek/.venv
sudo /opt/spoelboek/.venv/bin/python -m pip install -r /opt/spoelboek/requirements.txt 'gunicorn>=23,<27'
```

`v0.0.35` is de versie in dit voorbeeld. Kies desgewenst een andere tag
van de [releasepagina](https://github.com/scns/Spoelboek/releases).
Het account `spoelboek` voert de app uit. De database staat buiten de bronmap.

### 2. Stel de omgeving in en neem eventueel je Windows-data mee

Maak een afgeschermd configuratiebestand:

```sh
sudo touch /etc/spoelboek.env
sudo chown root:root /etc/spoelboek.env
sudo chmod 0600 /etc/spoelboek.env
sudoedit /etc/spoelboek.env
```

Vul dit bestand als volgt in:

```ini
FILAMENT_DATA=/var/lib/spoelboek
FILAMENT_HOSTS=spoelboek.example.com
FILAMENT_HTTPS=1
FILAMENT_SECRET_KEY=vervang_dit_door_je_geheime_sleutel
```

Bij een lege installatie genereer je lokaal een sleutel met
`python3 -c 'import secrets; print(secrets.token_urlsafe(48))'`. Bij een
verhuizing gebruik je je bestaande `FILAMENT_SECRET_KEY` of de inhoud van
`data\spoelboek.secret` bij een Windows-installatie die het startscript gebruikt.
`FILAMENT_HTTPS=1` zorgt voor veilige cookies in de browser. Cloudflare
verzorgt de HTTPS-verbinding aan de buitenkant. Gunicorn ontvangt lokaal HTTP
via de tunnel.

Stop vóór een verhuizing de Windows-app en maak een back-up van `data`.
Kopieer `filament.sqlite3` naar je eigen thuismap op de Linux-server en
plaats die in de datamap. Dit commando kopieert alleen als er nog geen
database op de server staat:

```sh
sudo test ! -e /var/lib/spoelboek/filament.sqlite3 &&
  sudo install -o spoelboek -g spoelboek -m 0600 "$HOME/filament.sqlite3" /var/lib/spoelboek/filament.sqlite3
```

De database bevat ook je account, foto's en projectbestanden. Voer daarna
de migraties uit. Dat geldt voor zowel een verhuizing als een lege installatie:

```sh
sudo systemd-run --wait --pipe --collect \
  --property=User=spoelboek --property=Group=spoelboek \
  --property=WorkingDirectory=/opt/spoelboek --property=EnvironmentFile=/etc/spoelboek.env \
  /opt/spoelboek/.venv/bin/python manage.py migrate --noinput
```

Alleen bij een lege database maak je een account aan:

```sh
sudo systemd-run --wait --pty --collect \
  --property=User=spoelboek --property=Group=spoelboek \
  --property=WorkingDirectory=/opt/spoelboek --property=EnvironmentFile=/etc/spoelboek.env \
  /opt/spoelboek/.venv/bin/python manage.py createsuperuser
```

### 3. Start Gunicorn met systemd

Maak met `sudoedit /etc/spoelboek-gunicorn.py` het volgende bestand aan:

```python
secure_scheme_headers = {"X-FORWARDED-PROTO": "https"}
```

Zo herkent Django via Gunicorn of het verzoek oorspronkelijk via HTTPS
bij Cloudflare binnenkwam. Gunicorn vertrouwt die header in deze opstelling
alleen op de lokale verbinding. [Gunicorn-instellingen](https://docs.gunicorn.org/en/stable/settings.html#secure-scheme-headers) · [Cloudflare HTTP-headers](https://developers.cloudflare.com/fundamentals/reference/http-headers/#x-forwarded-proto)

Maak met `sudoedit /etc/systemd/system/spoelboek.service` de service aan:

```ini
[Unit]
Description=Spoelboek
After=network.target

[Service]
User=spoelboek
Group=spoelboek
WorkingDirectory=/opt/spoelboek
EnvironmentFile=/etc/spoelboek.env
ExecStartPre=/opt/spoelboek/.venv/bin/python manage.py migrate --check
ExecStart=/opt/spoelboek/.venv/bin/gunicorn --config /etc/spoelboek-gunicorn.py --bind 127.0.0.1:8000 --forwarded-allow-ips 127.0.0.1 --workers 1 --timeout 60 bibliotheek.wsgi:application
Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths=/var/lib/spoelboek

[Install]
WantedBy=multi-user.target
```

Schakel de service in en controleer of die draait:

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now spoelboek
sudo systemctl status spoelboek --no-pager
```

### 4. Verbind de Cloudflare Tunnel

Stel bij de gepubliceerde route in je bestaande tunnel deze waarden in:

| Veld | Waarde |
| --- | --- |
| Hostnaam | Dezelfde hostnaam als in `FILAMENT_HOSTS` |
| Type | HTTP |
| Service | `http://127.0.0.1:8000` |

Laat **HTTP Host Header** leeg, zodat de publieke hostnaam behouden blijft.
Gunicorn luistert alleen lokaal. Je hoeft poort 8000 niet open te zetten
in de firewall en installeert geen certificaat of tweede webserver op Linux.
Open je publieke Cloudflare-adres en test het inloggen. [Cloudflare Tunnel instellen](https://developers.cloudflare.com/tunnel/get-started/)

### CFS-monitor op de achtergrond

Als je Creality-printers met CFS hebt ingesteld, kun je Spoelboek ook laten
meten als geen browser openstaat. Voer eerst de databasemigraties uit. Maak
daarna `/etc/systemd/system/spoelboek-cfs.service` aan:

```ini
[Unit]
Description=Spoelboek CFS-monitor
Wants=network-online.target
After=network-online.target spoelboek.service

[Service]
User=spoelboek
Group=spoelboek
WorkingDirectory=/opt/spoelboek
EnvironmentFile=/etc/spoelboek.env
ExecStartPre=/opt/spoelboek/.venv/bin/python manage.py migrate --check
ExecStart=/opt/spoelboek/.venv/bin/python manage.py cfs_monitor
Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths=/var/lib/spoelboek

[Install]
WantedBy=multi-user.target
```

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now spoelboek-cfs
sudo systemctl status spoelboek-cfs --no-pager
```

De monitor leest het interval uit **Algemene instellingen → CFS-monitor** en
gebruikt de lokale Creality WebSocket op poort 9999 en Moonraker op poort 7125.
Het CFS-overzicht toont de laatste tien opgeslagen prints. Voorraadmutaties
boek je afzonderlijk. Stop en start ook `spoelboek-cfs` bij een update of
herstel van de database.

### Bijwerken op de Linux-server

Stop de service met `sudo systemctl stop spoelboek` en maak een back-up
van `/var/lib/spoelboek` en `/etc/spoelboek.env`. Haal de gewenste versie op:

```sh
sudo git -C /opt/spoelboek fetch --tags
sudo git -C /opt/spoelboek checkout v0.0.35
sudo /opt/spoelboek/.venv/bin/python -m pip install -r /opt/spoelboek/requirements.txt 'gunicorn>=23,<27'
```

Bij een SSH-checkout gebruikt `fetch` de eerder ingestelde deploykey.
Vervang `v0.0.35` hier door de versie waarnaar je wilt bijwerken. Voer het
migratiecommando uit stap 2 opnieuw uit en start met
`sudo systemctl start spoelboek`. Bekijk bij een fout de laatste meldingen
met `sudo journalctl -u spoelboek -n 50 --no-pager`.

### Moonraker en OctoPrint koppelen

Voeg de printer eerst toe in Spoelboek. Stel daarna `SPOELBOEK_PRINTERIMPORT`
in als JSON-object met het Spoelboek-printer-ID, het type, het adres en zo nodig
de API-sleutel. Herstart de Spoelboek-dienst en controleer bij de printer of
**Printverbruik ophalen** verschijnt. Zie de
[configuratievoorbeelden en voorwaarden](integrations/printersoftware/README.md).

## Veelvoorkomende meldingen

| Melding | Wat je doet |
| --- | --- |
| `export is not recognized` | Gebruik de stappen voor Windows Opdrachtprompt of PowerShell hierboven. |
| Migraties staan nog open | Stop de server en voer `start-spoelboek.bat migrate` of `python manage.py migrate` uit. |
| `FILAMENT_SECRET_KEY` ontbreekt | Start via het Windows-script of laad je sleutel in het huidige venster. |
| `DisallowedHost` | Voeg de hostnaam of het IP-adres toe aan `FILAMENT_HOSTS` en herstart. |
| QR-code opent niets op de telefoon | Open Spoelboek op de pc via zijn LAN-adres en druk het label opnieuw af. |

## Home Assistant koppelen

De voorraad-API is standaard uitgeschakeld. Genereer een apart API-token
en stel `SPOELBOEK_API_TOKEN` in voor de Spoelboek-dienst. Voor de systemd-installatie
hoort dit in `/etc/spoelboek.env`. Herstart de dienst nadat je het token hebt
ingesteld of gewijzigd.

Volg de [Home Assistant-handleiding](integrations/home-assistant/README.md)
om het meegeleverde REST-pakket en de bijbehorende geheimen te configureren.

### Live voorraadstream voor externe apps

De optionele SSE-route `/api/v1/voorraad/live/` gebruikt hetzelfde Bearer-token.
Draai Spoelboek voor die route onder ASGI. Het Home Assistant-pakket blijft
ook werken met de bestaande Gunicorn/WSGI-configuratie. Zie de
[ASGI- en cliëntinstructies](integrations/home-assistant/README.md#live-updates-voor-externe-apps).

### Dagelijkse back-ups op Linux

Voer `python manage.py maak_geplande_backup --bewaar-dagen 14` uit vanuit de
installatiemap met de omgeving en gebruiker van Spoelboek. Standaard staan de
back-ups in de map `backups` onder `FILAMENT_DATA`. Stel eventueel
`SPOELBOEK_BACKUP_MAP` in op een afzonderlijke schijf of back-uplocatie.
Gebruik dezelfde waarde voor de app en de geplande taak.

Maak voor de gebruikelijke systemd-installatie
`/etc/systemd/system/spoelboek-backup.service` aan:

```ini
[Unit]
Description=Maak een Spoelboek-back-up

[Service]
Type=oneshot
User=spoelboek
WorkingDirectory=/opt/spoelboek
EnvironmentFile=/etc/spoelboek.env
ExecStart=/opt/spoelboek/.venv/bin/python manage.py maak_geplande_backup --bewaar-dagen 14
```

Maak daarnaast `/etc/systemd/system/spoelboek-backup.timer` aan:

```ini
[Unit]
Description=Dagelijkse Spoelboek-back-up

[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
```

Activeer de timer met `sudo systemctl daemon-reload` en
`sudo systemctl enable --now spoelboek-backup.timer`. Test de eerste back-up
met `sudo systemctl start spoelboek-backup.service`. De pagina
**Back-up en herstel** toont de laatste geslaagde back-up.

### K2-camerabeeld via go2rtc

Als directe WebRTC geen beeld geeft, kan Spoelboek via een lokale go2rtc-server
periodiek JPEG-beelden ophalen. Dit werkt ook via een HTTPS-tunnel naar Spoelboek.
Stel `SPOELBOEK_GO2RTC_URL=http://127.0.0.1:1984` in voor de Spoelboek-dienst
of vul het lokale adres van je bestaande go2rtc-server in. Herstart Spoelboek.

Voor een K2 op `192.168.99.9` kan de go2rtc-configuratie er zo uitzien:

```yaml
streams:
  creality_k2_192_168_99_9:
    - "webrtc:http://192.168.99.9:8000/call/webrtc_local#format=creality"
    - "ffmpeg:creality_k2_192_168_99_9#video=mjpeg"
```

Pas het adres en de streamnaam aan je printer aan. Voor JPEG-omzetting heeft
go2rtc FFmpeg nodig. Kies op de live printerpagina **Beeld via server**.
Als de directe verbinding vastloopt en go2rtc is ingesteld, probeert
Spoelboek dit beeld automatisch te openen.

### Pakketstatus automatisch ophalen

Maak een API-sleutel aan bij [17TRACK](https://api.17track.net/en/doc) en
voeg `SPOELBOEK_17TRACK_TOKEN` toe aan je serveromgeving, bijvoorbeeld
in `/etc/spoelboek.env`. De koppeling gebruikt het tegoed van je eigen
17TRACK-account. Spoelboek verstuurt het trackingnummer en het vervoerders-ID.
Voor PostNL en GLS stuurt Spoelboek waar beschikbaar de benodigde afleverpostcode
mee, en voor PostNL ook het bestemmingsland. Vul bij een inkomende PostNL-zending
de Nederlandse afleverpostcode in. Voor uitgaande zendingen gebruikt Spoelboek
het verzendadres van de klant.

Voer na het bijwerken `python manage.py migrate` uit. Met
`python manage.py werk_pakketstatus_bij` kun je een ronde starten. Laat dit
commando op Linux periodiek uitvoeren. Maak hiervoor
`/etc/systemd/system/spoelboek-pakketstatus.service` aan:

```ini
[Unit]
Description=Spoelboek pakketstatus ophalen

[Service]
Type=oneshot
User=spoelboek
WorkingDirectory=/opt/spoelboek
EnvironmentFile=/etc/spoelboek.env
ExecStart=/opt/spoelboek/.venv/bin/python manage.py werk_pakketstatus_bij
```

Maak daarnaast `/etc/systemd/system/spoelboek-pakketstatus.timer` aan:

```ini
[Unit]
Description=Spoelboek pakketstatus elk kwartier bijwerken

[Timer]
OnCalendar=*:0/15
Persistent=true

[Install]
WantedBy=timers.target
```

Activeer de timer met `sudo systemctl daemon-reload` en
`sudo systemctl enable --now spoelboek-pakketstatus.timer`. Met
`sudo systemctl start spoelboek-pakketstatus.service` start je meteen een ronde.

De nieuwste opgehaalde status verschijnt bij de track-and-tracelink. Nieuwe
trackingcodes worden geregistreerd bij de eerstvolgende ronde en krijgen een
status zodra de dienst gegevens heeft. Pakketstatus en orderstatus worden los
bijgehouden. Je markeert orders en ontvangen rollen zelf.
