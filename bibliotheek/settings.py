import json
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("FILAMENT_DATA", BASE / "data"))
DATA.mkdir(parents=True, exist_ok=True)
PRINTERIMPORT = json.loads(os.environ.get("SPOELBOEK_PRINTERIMPORT", "{}"))
SECRET_KEY = os.environ["FILAMENT_SECRET_KEY"]
GO2RTC_URL = os.environ.get("SPOELBOEK_GO2RTC_URL", "").strip()
VOORRAAD_API_TOKEN = os.environ.get("SPOELBOEK_API_TOKEN", "")
TRACKING_17TRACK_TOKEN = os.environ.get("SPOELBOEK_17TRACK_TOKEN", "").strip()
HTTPS = os.environ.get("FILAMENT_HTTPS") == "1"
ALLOWED_HOSTS = os.environ.get("FILAMENT_HOSTS", "localhost,127.0.0.1").split(",")
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = HTTPS
SECURE_CONTENT_TYPE_NOSNIFF = True
ROOT_URLCONF = "bibliotheek.urls"
LOGIN_URL = "/inloggen/"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = LOGIN_URL
LANGUAGE_CODE = "nl"
TIME_ZONE = "Europe/Amsterdam"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": DATA / "filament.sqlite3"}}
INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions", "bibliotheek"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "bibliotheek.toegang.WerkplaatsToegang",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
              "OPTIONS": {"context_processors": ["django.contrib.auth.context_processors.auth", "django.template.context_processors.request",
                                                 "bibliotheek.versie.context"]}}]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{validator}"}
    for validator in ("UserAttributeSimilarityValidator", "MinimumLengthValidator",
                      "CommonPasswordValidator", "NumericPasswordValidator")
]
