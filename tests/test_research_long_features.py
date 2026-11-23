from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal as D
from io import StringIO
import json
from unittest.mock import patch

from django.core.management import call_command
import pytest

from market.services.research_calendar import ResearchCalendarStore
from market.services.research_companies import CompanyObservation, ResearchCompanyStore
from market.services.research_corporate_actions import ActionCoverage, CorporateAction, ResearchActionStore
from market.services.research_features import ResearchFeatureStore
from market.services.research_fundamentals import FundamentalRelease, ResearchFundamentalStore
from market.services.research_fundamental_features import financial_features
from market.services.research_long_features import FEATURE_VERSION, build_long_features
from market.services.research_news import ResearchNewsStore
from market.services.research_price_store import PriceObservation, ResearchPriceStore
from market.services.research_total_return import TAIPEI


def stamp(day, hour=20):
    return datetime.combine(day, time(hour), TAIPEI)


def fixture(tmp_path):
    stores = {}
    for name, cls in (("companies", ResearchCompanyStore), ("calendars", ResearchCalendarStore),
                      ("prices", ResearchPriceStore), ("actions", ResearchActionStore),
                      ("fundamentals", ResearchFundamentalStore), ("news", ResearchNewsStore)):
        stores[name] = cls(tmp_path / (name+".sqlite3"))
        stores[name].initialize()
    sessions = []
    current = date(2025, 1, 2)
    while len(sessions) < 410:
        if current.weekday() < 5:
            sessions.append(current)
        current += timedelta(days=1)
    cutoff = stamp(sessions[150])
    company = CompanyObservation("TWSE", "2330", "fixture issuer", ("fixture",), "24", True, "TWD", 1000,
                                 "fixture-official-directory", sessions[0], stamp(sessions[0]), stamp(sessions[0]), "v1")
    stores["companies"].append_companies([company])
    schedule = {"exchange": "TWSE", "year": 2025, "source_url": "https://www.twse.com.tw/fixture",
                "closed_dates": [], "fetched_at": stamp(sessions[0]).isoformat()}
    stores["calendars"].append_calendar(schedule, observed_at=stamp(sessions[0]))
    rows = []
    for index, day in enumerate(sessions):
        price = D("100") if index < 120 else D("96")
        rows.append(PriceObservation("TWSE", "2330", "D", "fixture-raw", stamp(day, 9),
                    datetime.combine(day, time(13, 30), TAIPEI), stamp(day, 15), stamp(day, 15),
                    "v1", price, price, price, price, 100_000))
    stores["prices"].append(rows)
    action = CorporateAction("TWSE", "2330", "fixture-actions", "cash4", sessions[120], "cash_dividend",
                             D("1"), D("4"), stamp(sessions[119]), stamp(sessions[119]), stamp(sessions[119]), "v1")
    coverage = ActionCoverage("TWSE", "2330", "fixture-actions", sessions[0], sessions[150], True,
                              "a"*64, cutoff, cutoff, "v1")
    stores["actions"].append_actions([action], [coverage])
    releases = [release(date(2025, 6, 30), "monthly_revenue.year_over_year_pct", "20", cutoff)]
    for period in (date(2024, 9, 30), date(2024, 12, 31), date(2025, 3, 31), date(2025, 6, 30)):
        releases.extend([release(period, "profit.revenue_thousand_twd", "100", cutoff),
                         release(period, "profit.net_income_thousand_twd", "10", cutoff)])
    stores["fundamentals"].append_releases(releases)
    args = dict(exchange="TWSE", symbol="2330", prediction_at=cutoff, price_source="fixture-raw",
                action_source="fixture-actions", **stores)
    return args, company, schedule, releases


def release(period, metric, value, available, *, source="fixture", basis="single_period"):
    unit = "percent" if metric.startswith("monthly") else "TWD_thousand"
    return FundamentalRelease("TWSE", "2330", source, period, metric, unit, basis, D(value),
                              None, available, available, "v1")


def test_pit_components_reconcile_dividend_and_persist_immutable_snapshot(tmp_path):
    args, _, _, _ = fixture(tmp_path)
    result = build_long_features(**args)
    assert result["status"] == "ready_research_features"
    # Price dropped 4%, but holder received 4 per share; expected answer is independent.
    assert result["model_vector"] == ["0", "0.2", "0.1", 0, 0, 0]
    assert result["explanatory_news"]["news_score"] is None
    assert result["news_used_by_baseline_model"] is False
    assert result["servable"] is False
    store = ResearchFeatureStore(tmp_path / "features.sqlite3")
    store.initialize()
    save = dict(exchange="TWSE", symbol="2330", prediction_at=args["prediction_at"],
                feature_version=FEATURE_VERSION, input_sha256=result["input_sha256"],
                source_cutoff=datetime.fromisoformat(result["source_cutoff"]), features=result)
    assert store.save_feature(**save) is True
    assert store.save_feature(**save) is False
    assert store.load_feature(**{key: save[key] for key in ("exchange", "symbol", "prediction_at", "feature_version")})["features"] == result


def test_future_revisions_cannot_change_earlier_snapshot(tmp_path):
    args, company, schedule, releases = fixture(tmp_path)
    before = build_long_features(**args)
    later = args["prediction_at"]+timedelta(days=1)
    args["companies"].append_companies([replace(company, industry_code="17", first_seen_at=later, available_at=later, revision="v2")])
    args["calendars"].append_calendar({**schedule, "closed_dates": ["2025-07-30"], "fetched_at": later.isoformat()}, observed_at=later)
    args["fundamentals"].append_releases([replace(releases[0], value=D("999"), first_seen_at=later, available_at=later, revision="v2")])
    assert build_long_features(**args) == before


def test_missing_actions_blocks_vector_and_financial_sector_uses_mask(tmp_path):
    args, company, _, _ = fixture(tmp_path)
    empty = ResearchActionStore(tmp_path / "empty.sqlite3")
    empty.initialize()
    result = build_long_features(**dict(args, actions=empty))
    assert result["model_vector"] is None
    assert "corporate_action_coverage_not_complete" in result["missing_reasons"]
    args["companies"].append_companies([replace(company, industry_code="17", first_seen_at=args["prediction_at"],
                                               available_at=args["prediction_at"], revision="v2")])
    result = build_long_features(**args)
    assert result["model_vector"] == ["0", "0.2", "0", 1, 0, 1]


def test_missing_calendar_and_company_do_not_fall_back_to_current_metadata(tmp_path):
    args, _, _, _ = fixture(tmp_path)
    args["prediction_at"] = stamp(date(2025, 1, 1))
    result = build_long_features(**args)
    assert result["model_vector"] is None
    assert set(result["missing_reasons"]) == {"company_not_observed_at_cutoff", "official_calendar_not_observed_at_cutoff"}


def test_multi_source_financial_asof_keeps_conflicting_sources_separate(tmp_path):
    args, _, _, releases = fixture(tmp_path)
    args["fundamentals"].append_releases([replace(releases[0], source="other", value=D("30"))])
    result = build_long_features(**args)
    assert result["model_vector"][1] == "0"
    assert result["model_vector"][4] == 1
    assert result["features"]["revenue_missing_reason"] == "monthly_revenue_source_conflict"
    rows = args["fundamentals"].releases_as_of(exchange="TWSE", symbol="2330", source="fixture", prediction_at=args["prediction_at"])
    assert len(rows) == len(releases)
    args["fundamentals"].append_releases([release(date(2025, 6, 30), "profit.net_income_thousand_twd",
                                                "999", args["prediction_at"], source="incomplete-other")])
    result = build_long_features(**args)
    assert result["features"]["net_margin_ttm"] is None
    assert result["features"]["margin_missing_reason"] == "ttm_profit_source_or_basis_conflict"


def test_ytd_is_differenced_before_ttm_and_conflict_is_not_annualized():
    cutoff = stamp(date(2026, 2, 20))
    rows = []
    for month, cumulative in ((3, "100"), (6, "200"), (9, "300"), (12, "400")):
        import calendar
        period = date(2025, month, calendar.monthrange(2025, month)[1])
        rows.extend([release(period, "profit.revenue_thousand_twd", cumulative, cutoff, basis="year_to_date"),
                     release(period, "profit.net_income_thousand_twd", str(D(cumulative)/10), cutoff, basis="year_to_date")])
    result, _ = financial_features(rows, prediction_at=cutoff, sector_group="nonfinancial")
    assert result["net_margin_ttm"] == "0.1"
    rows.append(release(date(2025, 12, 31), "profit.revenue_thousand_twd", "999", cutoff))
    result, _ = financial_features(rows, prediction_at=cutoff, sector_group="nonfinancial")
    assert result["net_margin_ttm"] is None


def test_calendar_retries_preserve_first_seen_and_correction_is_asof(tmp_path):
    _, _, schedule, _ = fixture(tmp_path)
    store = ResearchCalendarStore(tmp_path / "calendar-test.sqlite3")
    store.initialize()
    first = stamp(date(2025, 1, 2))
    assert store.append_calendar(schedule, observed_at=first)
    assert not store.append_calendar(schedule, observed_at=first+timedelta(days=1))
    revised = {**schedule, "closed_dates": ["2025-01-03"]}
    assert store.append_calendar(revised, observed_at=first+timedelta(days=2))
    assert store.calendar_as_of(exchange="TWSE", year=2025, prediction_at=first)["closed_dates"] == []
    assert store.calendar_as_of(exchange="TWSE", year=2025, prediction_at=first+timedelta(days=2))["closed_dates"] == ["2025-01-03"]
    with pytest.raises(ValueError, match="official HTTPS"):
        store.append_calendar({**schedule, "source_url": "https://evil.example/"}, observed_at=first)


def test_feature_command_dry_run_has_no_output_archive_and_fixed_cutoff_is_idempotent(tmp_path):
    args, _, _, _ = fixture(tmp_path)
    paths = {"company_archive": args["companies"].path, "calendar_archive": args["calendars"].path,
             "price_archive": args["prices"].path, "action_archive": args["actions"].path,
             "fundamental_archive": args["fundamentals"].path, "news_archive": args["news"].path}
    output_path = tmp_path / "output.sqlite3"
    kwargs = dict(**paths, feature_archive=output_path, exchange="TWSE", symbols=["2330"],
                  price_source="fixture-raw", action_source="fixture-actions", as_of=args["prediction_at"].isoformat())
    before = {name: path.read_bytes() for name, path in paths.items()}
    call_command("build_long_research_features", **kwargs, stdout=StringIO())
    assert not output_path.exists()
    assert {name: path.read_bytes() for name, path in paths.items()} == before
    for count in (1, 0):
        output = StringIO()
        call_command("build_long_research_features", **kwargs, execute=True, stdout=output)
        assert json.loads(output.getvalue())["inserted"] == count


def test_assembled_feature_joins_actual_label_kernel_without_future_feature_data(tmp_path):
    from market.services.research_long_samples import long_sample_from_snapshot
    from market.services.research_long_labels import ResearchLongLabelStore
    from market.services.research_total_return import ReturnBar, TotalReturnBenchmark, build_total_return_label
    from market.services.trading_costs import CostProfile

    args, _, _, _ = fixture(tmp_path)
    feature = build_long_features(**args)
    store = ResearchFeatureStore(tmp_path / "joined-features.sqlite3")
    store.initialize()
    identity = dict(exchange="TWSE", symbol="2330", prediction_at=args["prediction_at"], feature_version=FEATURE_VERSION)
    store.save_feature(**identity, input_sha256=feature["input_sha256"],
                       source_cutoff=datetime.fromisoformat(feature["source_cutoff"]), features=feature)
    snapshot = store.load_feature(**identity)
    end = stamp(date(2026, 8, 1))
    rows = args["prices"].as_of(exchange="TWSE", symbol="2330", timeframe="D", source="fixture-raw",
                               start_at=stamp(date(2025, 1, 1), 0), prediction_at=end)
    bars = [ReturnBar("TWSE", "2330", row.bar_start_at.astimezone(TAIPEI).date(), row.open, row.high,
                      row.low, row.close, row.volume_shares, row.available_at, row.source, row.revision,
                      tradable=True, limit_down=D("1"), limit_up=D("1000")) for row in rows]
    sessions = [bar.trade_date for bar in bars]
    coverage = ActionCoverage("TWSE", "2330", "fixture-actions", sessions[0], sessions[-1], True,
                              "b"*64, end, end, "v2")
    args["actions"].append_actions(coverages=[coverage])
    # Future complete coverage does not retroactively change the signal's feature manifest.
    assert build_long_features(**args) == feature
    references = [TotalReturnBenchmark(day, D("100"), D("100"), stamp(day, 15), "fixture-tr", "v1") for day in sessions]
    state = args["actions"].actions_as_of(exchange="TWSE", symbol="2330", source="fixture-actions",
        starts_on=sessions[151], ends_on=sessions[276], prediction_at=end)
    profile = CostProfile("zero-fixture", date(2025, 1, 1), date(2026, 12, 31),
                          D("0"), D("10"), D("0"), D("0"), D("0"), "isolated fixture")
    label = build_total_return_label(exchange="TWSE", symbol="2330", sessions=sessions,
        signal_date=args["prediction_at"].astimezone(TAIPEI).date(), horizon_sessions=126,
        stock_bars=bars, benchmark_bars=references, action_state=state, profile=profile, label_as_of=end)
    labels = ResearchLongLabelStore(tmp_path / "joined-labels.sqlite3")
    labels.initialize()
    labels.append_label(label, computed_at=end)
    saved = labels.labels_as_of(exchange="TWSE", symbol="2330", horizon_sessions=126,
                               label_version=label["label_version"], prediction_at=end)[0]
    sample = long_sample_from_snapshot(snapshot, saved)
    assert sample.features == (0.0, 0.2, 0.1, 0.0, 0.0, 0.0)
    assert sample.net_excess_return == 0
    assert sample.feature_available_at <= sample.signal_at < sample.label_available_at
    with pytest.raises(ValueError, match="stock or decision"):
        long_sample_from_snapshot(snapshot, {**saved, "symbol": "2882"})
    with pytest.raises(ValueError, match="checksum"):
        long_sample_from_snapshot({**snapshot, "feature_sha256": "f"*64}, saved)


def test_missing_scheduled_bar_blocks_instead_of_forward_filling(tmp_path):
    args, _, _, _ = fixture(tmp_path)
    empty = ResearchPriceStore(tmp_path / "empty-prices.sqlite3")
    empty.initialize()
    result = build_long_features(**dict(args, prices=empty))
    assert result["model_vector"] is None
    assert result["missing_reasons"] == ["price_calendar_gap_or_unexpected_session"]


def test_partial_coverage_revocation_is_in_manifest_and_input_cutoff(tmp_path):
    args, _, _, _ = fixture(tmp_path)
    prior = build_long_features(**args)
    later = args["prediction_at"]+timedelta(hours=1)
    revoked_day = date.fromisoformat(prior["provenance"]["price_window"]["expected_sessions"][-2])
    args["actions"].append_actions(coverages=[ActionCoverage("TWSE", "2330", "fixture-actions",
        revoked_day, revoked_day, False, "c"*64, later, later, "revoked-partial")])
    result = build_long_features(**dict(args, prediction_at=later))
    assert result["source_cutoff"] == later.astimezone(timezone.utc).isoformat(timespec="microseconds")
    assert result["model_vector"] is None
    assert result["input_sha256"] != prior["input_sha256"]
    assert result["provenance"]["actions"]["coverage_inputs"][0]["revision"] == "revoked-partial"
    assert build_long_features(**args) == prior
