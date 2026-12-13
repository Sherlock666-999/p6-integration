import os
from pathlib import Path

from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured
from config.database_tls import build_mysql_tls_options
from market.services.stock_universe import FOCUS_STOCKS

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=False)

DEBUG = os.environ.get("DJANGO_DEBUG", "1").strip().lower() in {"1", "true", "yes"}
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY is required when DJANGO_DEBUG=0.")
    SECRET_KEY = "local-development-only-change-before-deploy"
if not DEBUG and (len(SECRET_KEY) < 50 or SECRET_KEY.startswith("replace-with-")):
    raise ImproperlyConfigured("Production DJANGO_SECRET_KEY must be a generated secret of at least 50 characters.")

default_hosts = "127.0.0.1,localhost,testserver" if DEBUG else ""
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", default_hosts).split(",")
    if host.strip()
]
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
if not DEBUG:
    if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
        raise ImproperlyConfigured("Set DJANGO_ALLOWED_HOSTS to the exact public host names; wildcards are not accepted.")
    if not CSRF_TRUSTED_ORIGINS or any(not origin.startswith("https://") for origin in CSRF_TRUSTED_ORIGINS):
        raise ImproperlyConfigured("Set DJANGO_CSRF_TRUSTED_ORIGINS to explicit https:// origins.")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "market.apps.MarketConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
    "market.middleware.ApiPolicyMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
APPEND_SLASH = False

ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": []},
    }
]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

test_database = os.environ.get("MYSQL_TEST_DATABASE", "").strip()
test_settings = {"NAME": test_database} if test_database else {}
database_name = os.environ.get("MYSQL_DATABASE", "")
if not DEBUG and any(
    not os.environ.get(name, "").strip()
    for name in ("MYSQL_DATABASE", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_HOST", "MYSQL_PORT")
):
    raise ImproperlyConfigured("Set the MySQL database, user, password, host, and port in the deployment environment.")
mysql_options = {
    "charset": "utf8mb4",
    "connect_timeout": int(os.environ.get("MYSQL_CONNECT_TIMEOUT", "2")),
    "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
}
mysql_options.update(build_mysql_tls_options(os.environ, debug=DEBUG))

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": database_name,
        "USER": os.environ.get("MYSQL_USER", "stock_app"),
        "PASSWORD": os.environ.get("MYSQL_PASSWORD", ""),
        "HOST": os.environ.get("MYSQL_HOST", "127.0.0.1"),
        "PORT": os.environ.get("MYSQL_PORT", "3306"),
        "CONN_MAX_AGE": 0,
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": mysql_options,
        "TEST": test_settings,
    }
}

LANGUAGE_CODE = "zh-hant"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

DATA_UPLOAD_MAX_MEMORY_SIZE = 65_536
FILE_UPLOAD_MAX_MEMORY_SIZE = 65_536
CSRF_FAILURE_VIEW = "market.views.csrf_failure"
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_SECURE = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_SSL_REDIRECT = not DEBUG
SECURE_REDIRECT_EXEMPT = [r"^healthz$", r"^readyz$"]
SECURE_HSTS_SECONDS = 31_536_000 if not DEBUG else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG
SECURE_HSTS_PRELOAD = False
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if not DEBUG else None
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

API_RATE_LIMIT_COUNT = int(os.environ.get("API_RATE_LIMIT_COUNT", "60"))
API_RATE_LIMIT_WINDOW_SECONDS = int(os.environ.get("API_RATE_LIMIT_WINDOW_SECONDS", "60"))
MARKET_DATA_AUTO_REFRESH = os.environ.get("MARKET_DATA_AUTO_REFRESH", "1").strip().lower() in {"1", "true", "yes"}

INTRADAY_QUOTE_MODE = os.environ.get("INTRADAY_QUOTE_MODE", "disabled").strip().lower()
# Only isolated test settings/override_settings may enable this. DEBUG or an
# accidental .env value must never authorize demo prices on the local website.
INTRADAY_FIXTURE_TEST_MODE = False
FUGLE_API_KEY = os.environ.get("FUGLE_API_KEY", "").strip()
# A reviewed private account/retention grant is required; no implicit .env opt-in.
FUGLE_M1_MINUTE_PERMISSION_FILE = None
FUGLE_IR0001_BENCHMARK_PERMISSION_FILE = None
INTRADAY_PUBLIC_REALTIME_AUTHORIZED = os.environ.get(
    "INTRADAY_PUBLIC_REALTIME_AUTHORIZED", "0"
).strip().lower() in {"1", "true", "yes"}
HISTORICAL_PUBLIC_DATA_AUTHORIZED = os.environ.get(
    "HISTORICAL_PUBLIC_DATA_AUTHORIZED", "0"
).strip().lower() in {"1", "true", "yes"}
INTRADAY_TIMEOUT_SECONDS = int(os.environ.get("INTRADAY_TIMEOUT_SECONDS", "5"))
INTRADAY_QUOTE_TTL_SECONDS = int(os.environ.get("INTRADAY_QUOTE_TTL_SECONDS", "5"))
HISTORICAL_CACHE_TTL_SECONDS = int(os.environ.get("HISTORICAL_CACHE_TTL_SECONDS", "3600"))
HISTORICAL_LOOKBACK_DAYS = 364
INTRADAY_MAX_REQUESTS_PER_MINUTE = int(os.environ.get("INTRADAY_MAX_REQUESTS_PER_MINUTE", "45"))
INTRADAY_MIN_REQUEST_INTERVAL_SECONDS = int(os.environ.get("INTRADAY_MIN_REQUEST_INTERVAL_SECONDS", "2"))
INTRADAY_MAX_ACTIVE_SYMBOLS = int(os.environ.get("INTRADAY_MAX_ACTIVE_SYMBOLS", "50"))
INTRADAY_ACTIVE_SYMBOL_SECONDS = int(os.environ.get("INTRADAY_ACTIVE_SYMBOL_SECONDS", "60"))
INTRADAY_AFTER_CLOSE_RETRY_SECONDS = int(os.environ.get("INTRADAY_AFTER_CLOSE_RETRY_SECONDS", "30"))
INTRADAY_REFRESH_LEASE_SECONDS = int(os.environ.get(
    "INTRADAY_REFRESH_LEASE_SECONDS", str(INTRADAY_TIMEOUT_SECONDS + 10)
))
INTRADAY_STALE_RESPONSE_BACKOFF_SECONDS = int(
    os.environ.get("INTRADAY_STALE_RESPONSE_BACKOFF_SECONDS", "30")
)
if INTRADAY_QUOTE_MODE not in {"disabled", "fixture", "fugle"}:
    raise ImproperlyConfigured("INTRADAY_QUOTE_MODE must be disabled, fixture, or fugle.")
if not 1 <= INTRADAY_TIMEOUT_SECONDS <= 30:
    raise ImproperlyConfigured("INTRADAY_TIMEOUT_SECONDS must be between 1 and 30.")
if not 1 <= INTRADAY_QUOTE_TTL_SECONDS <= 300:
    raise ImproperlyConfigured("INTRADAY_QUOTE_TTL_SECONDS must be between 1 and 300.")
if not 60 <= HISTORICAL_CACHE_TTL_SECONDS <= 86_400:
    raise ImproperlyConfigured("HISTORICAL_CACHE_TTL_SECONDS must be between 60 and 86400.")
if not 1 <= INTRADAY_MAX_REQUESTS_PER_MINUTE <= 60:
    raise ImproperlyConfigured("INTRADAY_MAX_REQUESTS_PER_MINUTE must be between 1 and 60.")
if not 1 <= INTRADAY_MIN_REQUEST_INTERVAL_SECONDS <= 60:
    raise ImproperlyConfigured("INTRADAY_MIN_REQUEST_INTERVAL_SECONDS must be between 1 and 60.")
if not 1 <= INTRADAY_MAX_ACTIVE_SYMBOLS <= 500:
    raise ImproperlyConfigured("INTRADAY_MAX_ACTIVE_SYMBOLS must be between 1 and 500.")
if not 30 <= INTRADAY_ACTIVE_SYMBOL_SECONDS <= 3600:
    raise ImproperlyConfigured("INTRADAY_ACTIVE_SYMBOL_SECONDS must be between 30 and 3600.")
if not 5 <= INTRADAY_AFTER_CLOSE_RETRY_SECONDS <= 600:
    raise ImproperlyConfigured("INTRADAY_AFTER_CLOSE_RETRY_SECONDS must be between 5 and 600.")
if INTRADAY_REFRESH_LEASE_SECONDS <= INTRADAY_TIMEOUT_SECONDS or INTRADAY_REFRESH_LEASE_SECONDS > 60:
    raise ImproperlyConfigured("INTRADAY_REFRESH_LEASE_SECONDS must exceed the provider timeout and be at most 60.")
V3_RESEARCH_ROOT = BASE_DIR / "work"
# Website picker, not a provider grant or a model allowlist.
P6_STOCK_UNIVERSE = FOCUS_STOCKS

if INTRADAY_STALE_RESPONSE_BACKOFF_SECONDS < 1:
    raise ImproperlyConfigured("INTRADAY_STALE_RESPONSE_BACKOFF_SECONDS must be positive.")

# Private Actions metadata is opt-in and served only to direct local clients.
LOCAL_CI_STATUS_ENABLED = os.environ.get("LOCAL_CI_STATUS_ENABLED", "") == "1"
LOCAL_CI_STATUS_TOKEN = os.environ.get("LOCAL_CI_STATUS_TOKEN", "").strip()
