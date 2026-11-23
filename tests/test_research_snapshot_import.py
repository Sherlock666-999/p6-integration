from datetime import datetime, timezone, date
from types import SimpleNamespace
from decimal import Decimal
from io import StringIO
import json

import pytest
from django.core.management import call_command

from market.services.research_snapshot_import import snapshot_releases
from market.services.research_fundamentals import ResearchFundamentalStore
from market.management.commands import archive_fundamental_snapshots as command


NOW = datetime(2026, 11, 19, 12, tzinfo=timezone.utc)


def snapshot():
    return SimpleNamespace(
        instrument=SimpleNamespace(exchange="TWSE", symbol="2330"),
        fetched_at=NOW,
        source_urls={"monthly_revenue": "https://openapi.twse.com.tw/v1/monthly",
                     "profit": "https://openapi.twse.com.tw/v1/income"},
        metrics={"monthly_revenue": {
            "period": "11510", "revenue_thousand_twd": "1000", "source_date": "2026-11-10",
        }, "profit": {"periods": [{
            "period": "115Q3", "period_basis": "year_to_date",
            "eps_twd": "-0.5", "source_date": "2026-11-10",
        }]}},
    )


def test_snapshot_conversion_records_current_observation_and_explicit_period_basis(tmp_path):
    rows, missing = snapshot_releases(snapshot(), observed_at=NOW)
    assert missing == []
    assert len(rows) == 6
    assert {row.period_end for row in rows} == {date(2026, 10, 31), date(2026, 9, 30)}
    assert all(row.announced_at is None and row.available_at == NOW for row in rows)
    eps, = [row for row in rows if row.metric == "profit.eps_twd"]
    assert eps.value == Decimal("-0.5")
    assert eps.period_basis == "year_to_date"
    store = ResearchFundamentalStore(tmp_path / "archive.sqlite3")
    store.initialize()
    assert store.append_releases(rows) == 6
    assert store.append_releases(rows) == 0


def test_unknown_period_or_unverified_source_returns_missing_reasons():
    data = snapshot()
    data.metrics["monthly_revenue"]["period"] = "unknown"
    data.source_urls["profit"] = "https://unverified.invalid/report"
    rows, missing = snapshot_releases(data, observed_at=NOW)
    assert rows == []
    assert {item["reason"] for item in missing} == {"period_unknown", "source_url_unverified"}


@pytest.mark.parametrize("value", [True, 0.5, "NaN"])
def test_invalid_snapshot_numbers_are_rejected(value):
    data = snapshot()
    data.metrics["monthly_revenue"]["revenue_thousand_twd"] = value
    with pytest.raises(ValueError):
        snapshot_releases(data, observed_at=NOW)


def test_command_archives_cached_snapshot_without_saving_to_django_database(tmp_path, monkeypatch):
    class Query:
        def select_related(self, *args):
            return self
        def order_by(self, *args):
            return [snapshot()]
    monkeypatch.setattr(command.CompanyFundamentalSnapshot.objects, "filter", lambda **kw: Query())
    path = tmp_path / "archive.sqlite3"
    output = StringIO()
    call_command("archive_fundamental_snapshots", archive=path, exchange="TWSE",
                 symbols=["2330", "2882"], stdout=output)
    assert not path.exists()
    assert json.loads(output.getvalue())["missing_symbols"] == ["2882"]
    output = StringIO()
    call_command("archive_fundamental_snapshots", archive=path, exchange="TWSE",
                 symbols=["2330"], execute=True, stdout=output)
    assert json.loads(output.getvalue())["inserted"] == 6
    coverage = ResearchFundamentalStore(path).release_coverage()
    assert len(coverage) == 2
    assert sum(row["periods"] for row in coverage) == 2
    assert sum(row["revisions"] for row in coverage) == 6
