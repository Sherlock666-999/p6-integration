import json
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import django
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections
from django.test import Client

django.setup()

from market.models import DailyPrice, Instrument, QuoteCache
from market.providers.open_data import ProviderFailure, parse_snapshot

root = Path(__file__).resolve().parents[1]
fixtures = root / "tests" / "fixtures"
market_csv = (fixtures / "twse_daily_market.csv").read_bytes()
company_csv = (fixtures / "twse_company_master.csv").read_bytes()
snapshot = parse_snapshot(
    market_csv,
    'attachment; filename="STOCK_DAY_ALL_20261008.csv"',
    company_csv,
    fetched_at=datetime(2026, 10, 12, 8, 0, tzinfo=timezone.utc),
)

call_command("migrate", verbosity=0, interactive=False)
assert Instrument.objects.count() == 0

client = Client()
with patch("market.services.market_data.OpenDataProvider.fetch_snapshot") as upstream:
    empty_search = client.get("/api/v1/instruments/?q=0123")
    missing_quote = client.get("/api/v1/quotes/0123/")
    ready = client.get("/readyz")
    assert empty_search.status_code == 200
    assert empty_search.json() == {"results": [], "count": 0}
    assert missing_quote.status_code == 404
    assert missing_quote.json()["error"]["code"] == "INSTRUMENT_NOT_FOUND"
    assert ready.status_code == 200
    upstream.assert_not_called()

first_sync_now = datetime(2026, 10, 12, 8, 0, tzinfo=timezone.utc)
with patch("market.services.market_data.timezone.now", return_value=first_sync_now):
    with patch(
        "market.services.market_data.OpenDataProvider.fetch_snapshot",
        side_effect=ProviderFailure("UPSTREAM_TIMEOUT"),
    ) as upstream:
        try:
            call_command("sync_market_data", verbosity=0)
        except CommandError as exc:
            assert "UPSTREAM_TIMEOUT" in str(exc)
        else:
            raise AssertionError("A failed first sync must return a command error.")
        assert upstream.call_count == 1
assert Instrument.objects.count() == 0

retry_now = first_sync_now + timedelta(seconds=1801)
output = StringIO()
with patch("market.services.market_data.timezone.now", return_value=retry_now):
    with patch(
        "market.services.market_data.OpenDataProvider.fetch_snapshot",
        return_value=snapshot,
    ) as upstream:
        call_command("sync_market_data", verbosity=0, stdout=output)
        assert upstream.call_count == 1
assert "盤後行情已同步" in output.getvalue()

search = client.get("/api/v1/instruments/?q=0123")
quote = client.get("/api/v1/quotes/0123/")
assert search.status_code == 200
assert search.json()["count"] == 1
assert search.json()["results"][0]["symbol"] == "0123"
assert quote.status_code == 200
assert quote.json()["symbol"] == "0123"
assert quote.json()["price"] == "1235.00"
assert quote.json()["trade_date"] == "2026-10-08"
assert quote.json()["source"] == "OpenDataProvider"
assert quote.json()["data_mode"] == "after_hours"

next_day = datetime(2026, 10, 13, 8, 0, tzinfo=timezone.utc)
repeat_output = StringIO()
with patch("market.services.market_data.timezone.now", return_value=next_day):
    with patch(
        "market.services.market_data.OpenDataProvider.fetch_snapshot",
        return_value=snapshot,
    ) as upstream:
        call_command("sync_market_data", verbosity=0, stdout=repeat_output)
        assert upstream.call_count == 1
row_counts = {
    "instruments": Instrument.objects.count(),
    "daily_prices": DailyPrice.objects.count(),
    "quotes": QuoteCache.objects.count(),
}
assert row_counts == {"instruments": 2, "daily_prices": 2, "quotes": 1}

print(json.dumps({
    "empty_search_count": empty_search.json()["count"],
    "empty_quote_code": missing_quote.json()["error"]["code"],
    "ready_before_sync": ready.status_code,
    "upstream_before_sync": 0,
    "initial_failure_code": "UPSTREAM_TIMEOUT",
    "search_count_after_sync": search.json()["count"],
    "quote_price": quote.json()["price"],
    "quote_trade_date": quote.json()["trade_date"],
    "quote_source": quote.json()["source"],
    "quote_data_mode": quote.json()["data_mode"],
    "row_counts_after_repeat": row_counts,
}, ensure_ascii=False))
connections.close_all()
