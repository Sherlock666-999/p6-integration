"""Invented retained source histories -> real long features/labels -> research fit.

All exchange URLs, prices, financial disclosures and coverage statements below
are synthetic pytest fixtures, never imported market data or performance claims.
"""
import calendar
from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal as D
import hashlib
from unittest.mock import patch

import pytest

from market.services.research_calendar import ResearchCalendarStore
from market.services.research_companies import CompanyObservation, ResearchCompanyStore
from market.services.research_corporate_actions import ActionCoverage, ResearchActionStore
from market.services.research_features import ResearchFeatureStore
from market.services.research_fundamentals import FundamentalRelease, ResearchFundamentalStore
from market.services.research_long_features import FEATURE_VERSION, build_long_features
from market.services.research_long_labels import ResearchLongLabelStore
from market.services.research_long_training import run_long_training
from market.services.research_news import ResearchNewsStore
from market.services.research_price_store import PriceObservation, ResearchPriceStore, _utc
from market.services.research_registry import ResearchRegistry
from market.services.research_return_evidence import BenchmarkObservation, ResearchReturnEvidenceStore, SessionConstraint
from market.services.research_total_return import LABEL_VERSION, TAIPEI
from market.services.trading_costs import CostProfile, HISTORICAL_TWSE_TICK_VERSION


AS_OF = datetime(2026, 11, 20, 20, tzinfo=TAIPEI)
NOW = datetime(2026, 11, 23, tzinfo=timezone.utc)
TRAINING_CUTOFF = datetime(2025, 1, 1, tzinfo=TAIPEI)
VALIDATION_FROM = datetime(2025, 1, 8, tzinfo=TAIPEI)
# Exercise the existing reviewed-source contract with invented fixture rows.
PRICE_SOURCE = "TWSE_MI_INDEX_ALLBUT0999"
ACTION_SOURCE = "synthetic-complete-actions"
CONSTRAINT_SOURCE = "synthetic-official-session-constraints"
BENCHMARK_SOURCE = "synthetic-total-return-index"


def stamp(day, hour=20):
    return datetime.combine(day, time(hour), TAIPEI)


def digest(value):
    return hashlib.sha256(str(value).encode()).hexdigest()


def session_days(start, end):
    days = []
    while start <= end:
        if start.weekday() < 5:
            days.append(start)
        start += timedelta(days=1)
    return days


def cost_profile():
    return CostProfile("synthetic-long-producer-cost-v1", date(2021, 1, 1), date(2026, 11, 20),
        D("0.001425"), D("10"), D("20"), D("0.003"), D("0"),
        "invented isolated engineering fixture, not a broker or market study",
        tick_rule_version=HISTORICAL_TWSE_TICK_VERSION)


def seed_long_sources(root):
    stores = {}
    for name, cls in (("prices", ResearchPriceStore), ("calendars", ResearchCalendarStore),
                      ("actions", ResearchActionStore), ("evidence", ResearchReturnEvidenceStore),
                      ("companies", ResearchCompanyStore), ("fundamentals", ResearchFundamentalStore),
                      ("news", ResearchNewsStore), ("features", ResearchFeatureStore)):
        stores[name] = cls(root / (name + ".sqlite3"))
        stores[name].initialize()
    days = session_days(date(2020, 9, 1), AS_OF.date())
    positions = {day: index for index, day in enumerate(days)}
    training_days = [day for day in days if date(2021, 1, 4) <= day < date(2025, 1, 1)][::10]
    evaluation_days = [day for day in days if date(2025, 1, 8) <= day < date(2025, 7, 1)][::20][:6]
    signals = training_days + evaluation_days
    assert 90 <= len(signals) <= 200
    for year in range(2020, 2027):
        seen = stamp(date(year - 1, 12, 1), 16)
        stores["calendars"].append_calendar(dict(exchange="TWSE", year=year, closed_dates=[],
            source_url="https://www.twse.com.tw/synthetic-long-calendar", fetched_at=_utc(seen)), observed_at=seen)
    company_seen = stamp(days[0], 16)
    stores["companies"].append_companies([CompanyObservation("TWSE", "2330", "synthetic ordinary issuer",
        ("synthetic only",), "24", True, "TWD", 1000, "synthetic-company-directory", days[0],
        company_seen, company_seen, "synthetic-v1")])

    prices, evidence = [], []
    for index, day in enumerate(days):
        value = D("100") + D(index % 5) / 2
        known = stamp(day, 15)
        prices.append(PriceObservation("TWSE", "2330", "D", PRICE_SOURCE, stamp(day, 9),
            datetime.combine(day, time(13, 30), TAIPEI), known, known, "synthetic-v1",
            value, D("102"), D("100"), value, 100_000))
        evidence.append(SessionConstraint("TWSE", "2330", CONSTRAINT_SOURCE, day, "synthetic-v1", known, known,
            "https://www.twse.com.tw/synthetic-long-constraints", digest(("limits", day)),
            "invented complete tradability fixture", True, D("80"), D("120")))
        evidence.append(BenchmarkObservation("TWSE", "SYNTHETIC_TR", BENCHMARK_SOURCE, day, "synthetic-v1", known, known,
            "https://www.twse.com.tw/synthetic-long-total-return", digest(("benchmark", day)),
            "invented total-return benchmark fixture", D("100"), D("100"), "TWSE"))
    stores["prices"].append(prices)
    stores["evidence"].append_evidence(evidence)

    coverage = []
    for day in signals:
        index = positions[day]
        # Short feature windows cannot supersede a long label's whole coverage.
        starts = days[index - 60]
        known = stamp(day, 16)
        coverage.append(ActionCoverage("TWSE", "2330", ACTION_SOURCE, starts, day, True,
            digest(("feature", starts, day)), known, known, "synthetic-feature-" + day.isoformat()))
        for horizon in (126, 252):
            entry, end = days[index + 1], days[index + horizon]
            known = stamp(end, 16)
            coverage.append(ActionCoverage("TWSE", "2330", ACTION_SOURCE, entry, end, True,
                digest(("holding", entry, end)), known, known, "synthetic-holding-" + end.isoformat()))
    stores["actions"].append_actions(coverages=coverage)

    releases = []
    for year in range(2019, 2026):
        for month in range(1, 13):
            period = date(year, month, calendar.monthrange(year, month)[1])
            available = stamp(period + timedelta(days=10), 16)
            releases.append(FundamentalRelease("TWSE", "2330", "synthetic-monthly-financials", period,
                "monthly_revenue.year_over_year_pct", "percent", "single_period", D("20"),
                available, available, available, "synthetic-v1"))
            if month in (3, 6, 9, 12):
                available = stamp(period + timedelta(days=40), 16)
                for metric, value in (("profit.revenue_thousand_twd", "100"),
                                      ("profit.net_income_thousand_twd", "10")):
                    releases.append(FundamentalRelease("TWSE", "2330", "synthetic-quarterly-financials", period,
                        metric, "TWD_thousand", "single_period", D(value), available, available, available, "synthetic-v1"))
    stores["fundamentals"].append_releases(releases)

    for day in signals:
        signal = stamp(day)
        feature = build_long_features(exchange="TWSE", symbol="2330", prediction_at=signal,
            price_source=PRICE_SOURCE, action_source=ACTION_SOURCE,
            **{name: stores[name] for name in ("companies", "calendars", "prices", "actions", "fundamentals", "news")})
        assert feature["status"] == "ready_research_features", feature["missing_reasons"]
        assert feature["feature_version"] == FEATURE_VERSION and feature["source_cutoff"] <= _utc(signal)
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return (signal + timedelta(seconds=10)).astimezone(tz)
        with patch("market.services.research_features.datetime", Clock):
            stores["features"].save_feature(exchange="TWSE", symbol="2330", prediction_at=signal,
                feature_version=FEATURE_VERSION, input_sha256=feature["input_sha256"],
                source_cutoff=datetime.fromisoformat(feature["source_cutoff"]), features=feature)
    stores.update(labels=ResearchLongLabelStore(root / "long-labels.sqlite3"),
                  registry=ResearchRegistry(root / "long-models.sqlite3"), jobs=ResearchPriceStore(root / "long-training-jobs.sqlite3"))
    return stores, signals


@pytest.fixture(scope="module")
def long_source_archive(tmp_path_factory):
    return seed_long_sources(tmp_path_factory.mktemp("synthetic-long-producer"))


def produce(stores, signal_dates, **options):
    from market.services.research_long_label_producer import run_long_label_producer
    arguments = dict(signal_dates=signal_dates, as_of=AS_OF, price_source=PRICE_SOURCE,
        action_source=ACTION_SOURCE, constraint_source=CONSTRAINT_SOURCE, benchmark_exchange="TWSE",
        benchmark_symbol="SYNTHETIC_TR", benchmark_source=BENCHMARK_SOURCE, profile=cost_profile(), clock=lambda: NOW)
    arguments.update(options)
    return run_long_label_producer(*(stores[name] for name in ("prices", "calendars", "actions", "evidence", "labels")), **arguments)


def train(stores, **options):
    arguments = dict(exchange="TWSE", symbols=["2330"], training_from=stamp(date(2021, 1, 1), 0),
        training_cutoff=TRAINING_CUTOFF, validation_from=VALIDATION_FROM, evaluation_as_of=AS_OF, clock=lambda: NOW)
    arguments.update(options)
    return run_long_training(*(stores[name] for name in ("features", "labels", "registry", "jobs")), **arguments)


def test_retained_sources_to_long_labels_and_both_horizon_models_are_repeatable(long_source_archive):
    stores, signals = long_source_archive
    source_names = ("prices", "calendars", "actions", "evidence", "companies", "fundamentals", "news", "features")
    originals = {name: stores[name].path.read_bytes() for name in source_names}
    planned = produce(stores, signals)
    assert planned["labels_inserted"] == planned["observations_inserted"] == 0
    assert not stores["labels"].path.exists()
    assert len(planned["records"]) == 2 * len(signals)
    assert all(record["status"] == "ready_research_label" for record in planned["records"])
    for record in planned["records"]:
        label = record["label"]
        assert label["label_version"] == LABEL_VERSION
        assert label["execution_constraints"] == "supplied_source_constraints"
        assert label["research_only"] is True and label["servable"] is False
    saved = produce(stores, signals, execute=True)
    assert saved["labels_inserted"] == saved["observations_inserted"] == 2 * len(signals)
    repeated = produce(stores, signals, execute=True)
    assert repeated["labels_inserted"] == repeated["observations_inserted"] == 0
    assert {name: stores[name].path.read_bytes() for name in source_names} == originals

    with patch("market.services.research_long_training.fit_long_ridge", side_effect=AssertionError("dry-run fit")):
        readiness = train(stores)
        no_model = train(stores, mode="evaluate")
    assert readiness["fit_calls"] == no_model["fit_calls"] == 0
    assert no_model["registered_reports"] == 0
    for horizon in ("126", "252"):
        detail = readiness["horizons"][horizon]["sectors"]["nonfinancial"]
        assert detail["status"] == "ready_to_train"
        assert detail["counts"]["training"] >= 50
        assert detail["counts"]["signal_dates"] >= 30
        assert detail["counts"]["nonoverlapping_windows"] >= 3
        assert detail["counts"]["evaluation"] >= 5
    labels_before_training = stores["labels"].path.read_bytes()
    first = train(stores, mode="train")
    assert first["fit_calls"] == 4 and first["registered_reports"] == 2
    with patch("market.services.research_long_training.fit_long_ridge", side_effect=AssertionError("repeat/evaluate fit")):
        repeated = train(stores, mode="train")
        evaluated = train(stores, mode="evaluate")
        evaluated_again = train(stores, mode="evaluate")
    assert repeated["fit_calls"] == repeated["registered_reports"] == 0
    assert evaluated["fit_calls"] == evaluated_again["fit_calls"] == 0
    assert evaluated["registered_reports"] == 2 and evaluated_again["registered_reports"] == 0
    assert len(stores["registry"].status()) == 4
    assert all(row["report"]["historical_evaluation_not_blind"] and not row["servable"]
               for row in stores["registry"].status())
    assert stores["labels"].path.read_bytes() == labels_before_training
    assert {name: stores[name].path.read_bytes() for name in source_names} == originals


def test_latest_ready_journal_pins_restored_immutable_label_and_preserves_history(long_source_archive, tmp_path):
    originals, signals = long_source_archive
    stores = {}
    for name in ("prices", "calendars", "actions", "evidence"):
        store = type(originals[name])(tmp_path / (name + ".sqlite3"))
        store.path.write_bytes(originals[name].path.read_bytes())
        stores[name] = store
    stores["labels"] = ResearchLongLabelStore(tmp_path / "long-labels.sqlite3")
    signal = signals[0]
    original_prices = stores["prices"].path.read_bytes()
    first = produce(stores, [signal], execute=True)
    expected_a = {row["label"]["horizon_sessions"]: row["label"] for row in first["records"]}
    assert first["labels_inserted"] == first["observations_inserted"] == 2

    def read(at, horizon):
        return stores["labels"].labels_as_of(exchange="TWSE", symbol="2330", horizon_sessions=horizon,
            label_version=LABEL_VERSION, prediction_at=at)

    # The observed journal is new; source-PIT reconstruction before any journal
    # remains supported for historical research with already available inputs.
    historical_at = TRAINING_CUTOFF
    assert all(read(historical_at, horizon) == [expected_a[horizon]] for horizon in (126, 252))
    corrected_at, withdrawn_at, restored_at = [AS_OF + timedelta(hours=n) for n in (1, 2, 3)]
    entry = date.fromisoformat(expected_a[126]["entry_date"])
    original_entry = stores["prices"].as_of(exchange="TWSE", symbol="2330", timeframe="D", source=PRICE_SOURCE,
        start_at=stamp(entry, 0), end_at=stamp(entry + timedelta(days=1), 0), prediction_at=AS_OF)[0]
    stores["prices"].append([replace(original_entry, revision="synthetic-corrected-entry",
        first_seen_at=corrected_at, available_at=corrected_at,
        open=D("103"), high=D("104"), low=D("99"), close=D("103"))])
    second = produce(stores, [signal], as_of=corrected_at, execute=True)
    expected_b = {row["label"]["horizon_sessions"]: row["label"] for row in second["records"]}
    assert second["labels_inserted"] == second["observations_inserted"] == 2
    for horizon in (126, 252):
        assert expected_a[horizon]["input_sha256"] != expected_b[horizon]["input_sha256"]
        assert expected_a[horizon]["net_total_return"] != expected_b[horizon]["net_total_return"]
        assert read(corrected_at, horizon) == [expected_b[horizon]]

    stores["prices"].path.rename(tmp_path / "temporarily-unavailable-prices.sqlite3")
    withdrawn = produce(stores, [signal], as_of=withdrawn_at, execute=True)
    assert withdrawn["labels_inserted"] == 0 and withdrawn["observations_inserted"] == 2
    assert all(read(withdrawn_at, horizon) == [] for horizon in (126, 252))
    stores["prices"].path.write_bytes(original_prices)
    restored = produce(stores, [signal], as_of=restored_at, execute=True)
    assert restored["labels_inserted"] == 0 and restored["observations_inserted"] == 2
    for horizon in (126, 252):
        record = next(row["label"] for row in restored["records"] if row["label"]["horizon_sessions"] == horizon)
        assert record == expected_a[horizon]
        assert read(historical_at, horizon) == [expected_a[horizon]]
        assert read(corrected_at, horizon) == [expected_b[horizon]]
        assert read(withdrawn_at + timedelta(minutes=30), horizon) == []
        assert read(restored_at, horizon) == [expected_a[horizon]]
    repeated = produce(stores, [signal], as_of=restored_at, execute=True)
    assert repeated["labels_inserted"] == repeated["observations_inserted"] == 0

