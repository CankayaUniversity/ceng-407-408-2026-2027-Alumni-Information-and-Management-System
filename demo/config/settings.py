"""Ortam değişkenleriyle yönetilen ayarlar. Yerelde hiçbir değişken gerekmez."""
import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
VAR_DIR = Path(os.environ.get("VAR_DIR", BASE_DIR / "var"))
VAR_DIR.mkdir(parents=True, exist_ok=True)


def env_bool(name, default):
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "evet"}


DEBUG = env_bool("DEBUG", True)
# Test e-Devlet, test OBS ve test gelen kutusu. Canlı ortamda kapalı olmalıdır.
TEST_PROVIDERS = env_bool("TEST_PROVIDERS", DEBUG)
# Demoda biçimi bozuk telefon, e-posta, adres ve fotoğraf da kabul edilir. Canlı ortamda açılamaz.
LENIENT_INPUT = TEST_PROVIDERS and env_bool("ESNEK_GIRIS", True)

SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("DEBUG kapalıyken SECRET_KEY tanımlanmalıdır.")
    SECRET_KEY = "yalnizca-yerel-gelistirme-anahtari-canlida-kullanmayin"

ALLOWED_HOSTS = [h for h in os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]
CSRF_TRUSTED_ORIGINS = [h for h in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",") if h]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
    "graduates",
    "cards",
    "shipping",
    "notifications",
    "reporting",
    "catalogue",
    "testproviders",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "config.middleware.SecurityHeadersMiddleware",
    "accounts.middleware.PrincipalMiddleware",
    "config.middleware.RuleErrorMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
AUTH_USER_MODEL = "accounts.User"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "config.context.portal",
            ],
            "builtins": ["config.templatetags.portal"],
        },
    }
]


def database_from_url(url):
    if not url:
        # Docker olmadan hızlı başlangıç. IMMEDIATE, yazan işlemleri sıraya koyar.
        return {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": VAR_DIR / "mezun.sqlite3",
            # Testler de dosya kullanır ki her iş parçacığı kendi bağlantısını açsın.
            "TEST": {"NAME": VAR_DIR / f"test-{os.getpid()}.sqlite3"},
            "OPTIONS": {
                "transaction_mode": "IMMEDIATE",
                "timeout": 20,
                "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
            },
        }
    parts = urlparse(url)
    if parts.scheme not in {"postgres", "postgresql"}:
        raise ImproperlyConfigured("DATABASE_URL yalnızca postgresql:// adresi olabilir.")
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(parts.path.lstrip("/")),
        "USER": unquote(parts.username or ""),
        "PASSWORD": unquote(parts.password or ""),
        "HOST": parts.hostname or "",
        "PORT": str(parts.port or ""),
        "CONN_MAX_AGE": 60,
    }


DATABASES = {"default": database_from_url(os.environ.get("DATABASE_URL"))}

LANGUAGE_CODE = "tr"
TIME_ZONE = "Europe/Istanbul"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = VAR_DIR / "static"
# Fotoğraflar ve dışa aktarımlar bir adresle yayımlanmaz, yalnızca yetki denetleyen görünümlerden döner.
MEDIA_ROOT = VAR_DIR / "dosyalar"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        if DEBUG or "pytest" in sys.modules
        else "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}

LOGIN_URL = "giris"
SESSION_COOKIE_AGE = 60 * 60
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
if env_bool("HTTPS", False):
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30

# E-posta: EMAIL_HOST verilirse SMTP (Mailpit veya kurum), verilmezse yalnızca test gelen kutusu.
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "1025"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)
EMAIL_TIMEOUT = 10
EMAIL_BACKEND = (
    "django.core.mail.backends.smtp.EmailBackend" if EMAIL_HOST else "django.core.mail.backends.dummy.EmailBackend"
)
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "Mezun Ofisi <mezun@example.com>")
SITE_URL = os.environ.get("SITE_URL", "http://localhost:8000")



def provider(name, test_class):
    """Test sağlayıcıları kapalıyken gerçek bağlantı tanımlanmadan uygulama açılmaz."""
    path = os.environ.get(name) or (test_class if TEST_PROVIDERS else "")
    if not path or (path.startswith("testproviders.") and not TEST_PROVIDERS):
        raise ImproperlyConfigured(f"TEST_PROVIDERS kapalıyken {name} tanımlanmalıdır.")
    return path


IDENTITY_PROVIDER = provider("IDENTITY_PROVIDER", "testproviders.identity.TestIdentityProvider")
OBS_ADAPTER = provider("OBS_ADAPTER", "testproviders.obs.TestObsAdapter")
SMS_SENDER = provider("SMS_SENDER", "testproviders.sms.TestSmsSender")

PHOTO_MAX_BYTES = 5 * 1024 * 1024
PHOTO_MIN_SIZE = (240, 300)
IMPORT_MAX_ROWS = 2000
IMPORT_MAX_BYTES = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FIELDS = 5000
# Bu satır sayısını aşan dışa aktarımları worker hazırlar.
EXPORT_SYNC_LIMIT = int(os.environ.get("EXPORT_SYNC_LIMIT", "1000"))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"kisa": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"konsol": {"class": "logging.StreamHandler", "formatter": "kisa"}},
    "loggers": {"mezun": {"handlers": ["konsol"], "level": "INFO"}},
}
