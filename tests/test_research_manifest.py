from dataclasses import replace
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from io import StringIO
import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from market.management.commands import research_daily_forecast as command

from market.services.daily_forecast_research import DailyBar, ForecastSample
from market.services.research_manifest import daily_data_manifest, sample_manifest


def bar():
    return DailyBar("TWSE:2330", date(2026, 11, 18), Decimal("100"),
                    Decimal("102"), Decimal("99"), Decimal("101.00"), 1000)


def test_manifest_is_order_and_decimal_scale_stable_but_detects_data_changes():
    first = bar()
    second = replace(first, trade_date=date(2026, 11, 19))
    before = daily_data_manifest({"TWSE:2330": [first, second]})
    reordered = daily_data_manifest({"TWSE:2330": [second, replace(first, close=Decimal("101.0"))]})
    assert before == reordered
    changed = daily_data_manifest({"TWSE:2330": [replace(first, volume_shares=1001), second]})
    assert changed["input_sha256"] != before["input_sha256"]
    assert before["series"][0]["rows"] == 2


def test_sample_hash_tracks_features_labels_and_label_dates():
    sample = ForecastSample(
        "TWSE:2330", date(2026, 11, 16), date(2026, 11, 17), date(2026, 11, 19),
        (0.1,)*7, Decimal("0.01"), Decimal("0.02"), Decimal("-0.03"),
    )
    base = sample_manifest([sample])
    for changed in (
        replace(sample, features=(0.2,)*7),
        replace(sample, net_return=Decimal("-0.01")),
        replace(sample, exit_date=date(2026, 11, 20)),
    ):
        assert sample_manifest([changed])["input_sha256"] != base["input_sha256"]
    assert sample_manifest([sample, sample])["count"] == 2


def test_research_command_rejects_ambiguous_daily_sources(monkeypatch):
    instrument = SimpleNamespace(exchange="TWSE", symbol="2330")
    rows = [SimpleNamespace(
        instrument=instrument, source=source, pk=index, fetched_at=None,
        candles=SimpleNamespace(order_by=lambda *args: []),
    ) for index, source in enumerate(("source-a", "source-b"))]
    class Query:
        def select_related(self, *args):
            return self
        def prefetch_related(self, *args):
            return rows
    monkeypatch.setattr(command.HistoricalSeriesCache.objects, "filter", lambda **kw: Query())
    with pytest.raises(CommandError, match="Multiple eligible daily series"):
        call_command("research_daily_forecast", stdout=StringIO())
