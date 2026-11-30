@echo off
setlocal
cd /d "%~dp0"
set "SPOELBOEK_PY=.venv\Scripts\python.exe"
if not exist "%SPOELBOEK_PY%" (
    echo Maak eerst de Python-omgeving aan volgens install.md.
    exit /b 1
)

if not defined FILAMENT_DATA set "FILAMENT_DATA=%CD%\data"
if not exist "%FILAMENT_DATA%" mkdir "%FILAMENT_DATA%"
if not exist "%FILAMENT_DATA%\" exit /b 1
set "SPOELBOEK_KEY_FILE=%FILAMENT_DATA%\spoelboek.secret"
if not defined FILAMENT_SECRET_KEY (
    "%SPOELBOEK_PY%" -c "import os,secrets; from pathlib import Path; p=Path(os.environ['SPOELBOEK_KEY_FILE']); p.open('x').write(secrets.token_urlsafe(48)) if not p.exists() else None"
    if errorlevel 1 exit /b 1
    set /p FILAMENT_SECRET_KEY=<"%SPOELBOEK_KEY_FILE%"
)
if not defined FILAMENT_SECRET_KEY (
    echo De geheime sleutel kon niet worden gelezen.
    exit /b 1
)

if /i "%~1"=="migrate" (
    "%SPOELBOEK_PY%" manage.py migrate
    exit /b
)

"%SPOELBOEK_PY%" manage.py migrate --check
if errorlevel 1 (
    echo Spoelboek is nog niet gestart. Controleer de melding hierboven.
    echo Als er migraties openstaan, maak eerst een backup van je datamap.
    echo Voer daarna start-spoelboek.bat migrate uit.
    exit /b 1
)
"%SPOELBOEK_PY%" manage.py runserver 127.0.0.1:8000
