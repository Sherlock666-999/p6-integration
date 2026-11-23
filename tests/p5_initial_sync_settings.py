from config.settings import *  # noqa: F403

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
        "CONN_MAX_AGE": None,
    }
}
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]
MARKET_DATA_AUTO_REFRESH = False
