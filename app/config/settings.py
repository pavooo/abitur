from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BASE_DIR.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
)
environ.Env.read_env(REPO_ROOT / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

# Nicht erratbarer, nicht verlinkter Pfad zum Django-Admin (nur Notfälle/Superuser).
ADMIN_URL_PFAD = env("DJANGO_ADMIN_PFAD", default="django-admin/")

DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]
THIRD_PARTY_APPS = [
    "axes",
    "django_htmx",
]
LOCAL_APPS = [
    "accounts",
    "archiv",
    "importer",
    "adminbereich",
    "editor",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.middleware.LehrkraftSessionMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    "accounts.middleware.SusSessionMiddleware",
    "accounts.middleware.KeinCacheFuerAngemeldeteMiddleware",
    "axes.middleware.AxesMiddleware",
]
if not DEBUG:
    # Direkt nach SecurityMiddleware, wie von WhiteNoise gefordert. Nur in Produktion
    # aktiv: im Dev-Modus liefert runserver statische Dateien ohne vorheriges
    # collectstatic aus, WhiteNoise/CompressedManifestStaticFilesStorage würde dort
    # bei jeder neuen Datei ein collectstatic erzwingen und den Workflow verlangsamen.
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "archiv.context_processors.nachschreibmodus",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": env.db("DATABASE_URL"),
}

AUTH_USER_MODEL = "accounts.Lehrkraft"

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesBackend",
    "django.contrib.auth.backends.ModelBackend",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "accounts:login_waehlen"
LOGOUT_REDIRECT_URL = "accounts:login_waehlen"

LANGUAGE_CODE = "de-de"
TIME_ZONE = "Europe/Berlin"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "whitenoise.storage.CompressedManifestStaticFilesStorage"
            if not DEBUG
            else "django.contrib.staticfiles.storage.StaticFilesStorage"
        )
    },
}

# Klausur-PDFs & Vorschaubilder liegen außerhalb des Webroots. MEDIA_URL wird
# bewusst nicht in config/urls.py eingebunden – Auslieferung nur über eine
# Rechteprüfungs-View (folgt in Phase 5/6), nie direkt über den Webserver.
MEDIA_URL = "media/"
MEDIA_ROOT = REPO_ROOT / "media"

# Zwischenspeicher für hochgeladene Import-Pakete zwischen Vorschau und Bestätigung.
IMPORT_STAGING_ROOT = REPO_ROOT / "import_staging"

# Upload-Limits für Klausur-PDFs im Lehrkraft-Editor (siehe CLAUDE.md, Abschnitt
# Lehrkraft-Editor → Sicherheit). Admin-Importe durchlaufen diese Prüfung nicht, da
# sie fertig geprüfte Pakete übernehmen.
KLAUSUR_PDF_MAX_MB = env.int("KLAUSUR_PDF_MAX_MB", default=30)
KLAUSUR_PDF_MAX_SEITEN = env.int("KLAUSUR_PDF_MAX_SEITEN", default=60)

# Interner nginx-Pfad für X-Accel-Redirect bei geschützten Mediendateien (siehe
# archiv/dateien.py). Muss mit der nginx-Konfiguration aus Phase 6 übereinstimmen;
# im Dev-Modus (DEBUG) ungenutzt, da dort direkt ausgeliefert wird.
GESCHUETZTE_MEDIEN_INTERNER_PFAD = "/geschuetzte-medien/"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# django-axes: Rate-Limiting für Lehrkraft-Login und Zugangscode-Eingabe (siehe
# accounts.views für die manuelle Axes-Integration bei der Code-Eingabe).
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=30)
AXES_LOCKOUT_PARAMETERS = ["username", "ip_address"]
AXES_RESET_ON_SUCCESS = True

# Sicherheitseinstellungen für den Produktionsbetrieb hinter nginx (siehe CLAUDE.md).
# In der lokalen Dev-Umgebung läuft der Server ohne TLS, daher nur bei DEBUG=False aktiv.
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    # Nötig, da Django den Origin-Header sonst gegen den (internen, von nginx
    # proxyten) Host prüft – ohne dies schlägt jedes POST/PUT/DELETE mit 403 fehl.
    CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])
