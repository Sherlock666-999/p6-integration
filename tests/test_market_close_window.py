from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from market.services.intraday import _confirmed_close_until


def closed_cache(**overrides):
    fields = dict(
        status="ok", last_error_code=None, is_close=True, is_delayed_close=False,
        is_trial=False, last_trade_price=Decimal("126.00"),
        provider_date=date(2026, 10, 13), trade_date=date(2026, 10, 13),
    )
    return SimpleNamespace(**(fields | overrides))


@pytest.mark.parametrize("at", [
    datetime(2026, 10, 13, 15, 59, 59, tzinfo=timezone.utc),
    datetime(2026, 10, 13, 16, 0, tzinfo=timezone.utc),
    datetime(2026, 10, 14, 0, 59, 59, tzinfo=timezone.utc),
])
def test_final_close_crosses_midnight_without_changing_dates(at):
    cache = closed_cache()
    assert _confirmed_close_until(cache, at) == datetime(2026, 10, 14, 1, tzinfo=timezone.utc)
    assert cache.provider_date == cache.trade_date == date(2026, 10, 13)


@pytest.mark.parametrize("at", [
    datetime(2026, 10, 16, 16, 0, tzinfo=timezone.utc),
    datetime(2026, 10, 17, 16, 0, tzinfo=timezone.utc),
    datetime(2026, 10, 19, 0, 59, 59, tzinfo=timezone.utc),
])
def test_friday_close_holds_through_weekend(at):
    cache = closed_cache(provider_date=date(2026, 10, 16), trade_date=date(2026, 10, 16))
    assert _confirmed_close_until(cache, at) == datetime(2026, 10, 19, 1, tzinfo=timezone.utc)


@pytest.mark.parametrize("overrides,at", [
    ({}, datetime(2026, 10, 14, 1, tzinfo=timezone.utc)),
    ({}, datetime(2026, 10, 13, 1, tzinfo=timezone.utc)),
    ({"status": "update_failed"}, datetime(2026, 10, 13, 16, tzinfo=timezone.utc)),
    ({"last_error_code": "UPSTREAM_TIMEOUT"}, datetime(2026, 10, 13, 16, tzinfo=timezone.utc)),
    ({"is_delayed_close": True}, datetime(2026, 10, 13, 16, tzinfo=timezone.utc)),
    ({"is_trial": True}, datetime(2026, 10, 13, 16, tzinfo=timezone.utc)),
    ({"is_close": False}, datetime(2026, 10, 13, 16, tzinfo=timezone.utc)),
    ({"provider_date": None}, datetime(2026, 10, 13, 16, tzinfo=timezone.utc)),
    ({"trade_date": None}, datetime(2026, 10, 13, 16, tzinfo=timezone.utc)),
    ({"trade_date": date(2026, 10, 12)}, datetime(2026, 10, 13, 16, tzinfo=timezone.utc)),
    ({"last_trade_price": None}, datetime(2026, 10, 13, 16, tzinfo=timezone.utc)),
    ({"provider_date": date(2026, 10, 17), "trade_date": date(2026, 10, 17)}, datetime(2026, 10, 18, 0, tzinfo=timezone.utc)),
])
def test_nonfinal_unknown_future_or_opening_close_is_not_held(overrides, at):
    assert _confirmed_close_until(closed_cache(**overrides), at) is None
