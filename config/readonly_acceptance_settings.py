"""Explicit local acceptance: real Fugle, read-only MySQL, no background writes."""
from config.settings import *  # noqa: F403,F401

INTRADAY_QUOTE_MODE='fugle'
INTRADAY_FIXTURE_TEST_MODE=False
INTRADAY_READ_ONLY_CACHE=True
NEWS_INTELLIGENCE_CACHE=BASE_DIR / "work" / "news-intelligence-v1.sqlite3"  # noqa: F405
# Explicit stopped-client handoff must create this private ledger first.
# Runtime code never creates/reseeds a missing ledger or falls back to RAM quota.
FUGLE_READONLY_CONTROL_PATH=BASE_DIR / 'work' / 'v3-fugle-readonly-control.sqlite3'  # noqa: F405
MARKET_DATA_AUTO_REFRESH=False
MIDDLEWARE=['market.readonly_acceptance.ReadOnlyAcceptanceMiddleware',*MIDDLEWARE]  # noqa: F405
# Also protect management commands using this settings module, not just HTTP.
from market.readonly_acceptance import enforce_readonly_session  # noqa: F401,E402
