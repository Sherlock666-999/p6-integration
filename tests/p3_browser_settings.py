from config.settings import *  # noqa: F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
MIDDLEWARE = [*MIDDLEWARE, "tests.p3_browser_fixtures.P3BrowserFixtureMiddleware"]  # noqa: F405
API_RATE_LIMIT_COUNT = 600
MARKET_DATA_AUTO_REFRESH = False
