"""Local synthetic preflight. No provider, user files or production database."""
from datetime import date, datetime, timedelta
from hashlib import sha256
from io import StringIO
import json

import pytest
from django.core.management import call_command, CommandError
from django.test import override_settings

from market.providers.research_daily_quotes import parse_twse_daily_csv
from market.services.focus_readiness import audit_inputs, _minute_scope
from market.services.fugle_minute_grant_review import record_grant
from market.services.probabilistic_core import MAPPED_EVALUATION
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_companies import CompanyObservation, ResearchCompanyStore
from market.services.research_public_feeds import ResearchPublicFeedStore, sync_official_feed
from market.services.research_return_evidence import twse_price_bands_url
from tests.test_fugle_minute_grant_review import review
from tests.test_fugle_readonly_control import KEY, NOW, control


SESSION = date(2026, 12, 14)
CUTOFF = datetime.fromisoformat("2026-12-13T10:30:00+08:00")


def report(root, cutoff=CUTOFF):
    result = audit_inputs(root, session=SESSION, cutoff=cutoff, now=CUTOFF)
    assert result["requests"] == result["forecasts_written"] == 0
    assert result["authorizes_publication"] is False
    return {row["symbol"]: row for row in result["instruments"]}


def test_empty_work_tree_is_read_only_and_command_has_no_execute_path(tmp_path):
    with override_settings(V3_RESEARCH_ROOT=tmp_path, FUGLE_API_KEY="synthetic"):
        result = StringIO()
        call_command("audit_focus_inputs", "--session", "2026-12-14", stdout=result)
        rows = json.loads(result.getvalue())["instruments"]
        assert [r["symbol"] for r in rows] == ["2330", "2303", "6770", "2454", "3711"]
        assert all(r["artifact"] == "missing" for r in rows)
        assert "synthetic" not in result.getvalue()
        for bad in ("2026-12-13T16:00:00", "2099-12-13T16:00:00+08:00"):
            with pytest.raises(CommandError):
                call_command("audit_focus_inputs", "--session", "2026-12-14", "--cutoff", bad)
    assert not list(tmp_path.iterdir())


def test_review_match_for_2330_is_not_a_grant_for_any_other_instrument(tmp_path):
    record_grant(tmp_path, KEY, scope="m1", review_name=review(tmp_path, scope="m1"),
                 control=control(tmp_path), now=NOW, execute=True)
    assert _minute_scope(tmp_path, "2330", "TWSE", KEY, NOW) == "m1_review_matched_only"
    for symbol, market in (("2303", "TWSE"), ("2330", "TPEX"), ("6770", "TWSE")):
        assert _minute_scope(tmp_path, symbol, market, KEY, NOW) == "instrument_scope_unavailable"
    assert _minute_scope(tmp_path, "2330", "TWSE", "another-account", NOW) == "unverified"
    assert _minute_scope(tmp_path, "2330", "TWSE", KEY, NOW + timedelta(days=8)) == "unverified"


def test_same_raw_report_only_counts_rows_available_by_cutoff(tmp_path):
    folder = tmp_path / "probabilistic-core-v1"
    folder.mkdir()
    raw = json.dumps(dict(stat="OK",date="20261214",
        fields=["證券代號","證券名稱","漲停價","開盤競價基準","跌停價"],
        data=[["2303","聯電","55","50","45"],["2330","台積電","2200","2000","1800"]])).encode()
    key = "twse-dated-bounds-20261214-1"
    (folder / (key + ".json")).write_bytes(raw)
    receipt = dict(source_url=twse_price_bands_url(SESSION),status=200,received_at=CUTOFF.isoformat(),
                   sha256=sha256(raw).hexdigest())
    (folder / (key + ".receipt.json")).write_text(json.dumps(receipt))
    assert report(tmp_path, CUTOFF - timedelta(seconds=1))["2303"]["target_bounds"] == "not_verified"
    rows = report(tmp_path)
    assert rows["2303"]["target_bounds"] == rows["2330"]["target_bounds"] == "matched_receipt"
    assert rows["6770"]["target_bounds"] == "not_verified"
    (folder / (key + ".json")).write_bytes(raw + b" ")
    assert report(tmp_path)["2303"]["target_bounds"] == "not_verified"


def test_late_stock_day_all_batch_cannot_be_backdated_or_reused_for_missing_directory(tmp_path):
    seen = CUTOFF - timedelta(days=30)
    calendars = ResearchCalendarStore(tmp_path / "v3-calendar-observations.sqlite3")
    calendars.initialize()
    calendars.append_calendar(dict(exchange="TWSE", year=2026, closed_dates=[],
        source_url="https://www.twse.com.tw/fixture", fetched_at=seen.isoformat()), observed_at=seen)
    companies = ResearchCompanyStore(tmp_path / "v3-company-observations.sqlite3")
    companies.initialize()
    companies.append_companies([CompanyObservation("TWSE", "2303", "fixture", (), "24", True, "TWD",
        1000, "isolated-directory", seen.date(), seen, seen, "fixture-company")])
    store = ResearchPublicFeedStore(tmp_path / "v3-public-official-feeds.sqlite3")
    store.initialize()
    class Provider:
        def fetch(self, key, *, clock):
            body = ("日期,證券代號,開盤價,最高價,最低價,收盤價,成交股數\n"
                    "20261211,2303,100,101,99,100,10000\n"
                    "20261211,6770,102,103,101,102,20000\n").encode("utf-8-sig")
            rows = parse_twse_daily_csv(body, fetched_at=clock(),
                content_disposition='attachment; filename="STOCK_DAY_ALL_20261211.csv"')
            return dict(rows=rows, fetched_at=clock(), response_sha256=sha256(body).hexdigest(), http_status=200)
    sync_official_feed(store,source_key="twse_daily_quotes",provider=Provider(),clock=lambda:CUTOFF)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert report(tmp_path, CUTOFF - timedelta(seconds=1))["2303"]["previous_daily_committed_at"] is None
    result = report(tmp_path)
    assert datetime.fromisoformat(result["2303"]["previous_daily_committed_at"]) == CUTOFF
    assert result["6770"]["previous_daily_committed_at"] is None
    assert result["2303"]["adapter"] == "not_registered"
    assert before == {p.name: p.read_bytes() for p in tmp_path.iterdir()}


def test_exact_digest_still_rejects_a_relabelled_issuer_or_future_training(tmp_path):
    root = tmp_path / "probabilistic-core-v1"
    root.mkdir()
    for issuer, trained, expected in (
        ("2330", CUTOFF, "invalid"),
        ("2303", CUTOFF + timedelta(seconds=1), "invalid"),
        ("2303", CUTOFF, "identity_and_digest_match_only"),
    ):
        raw = json.dumps(dict(symbol=issuer,market="TWSE",model="empirical-date-distribution-v1",
            trained_at=trained.isoformat(),opening=[{}],intraday={
                s:[{}] for s in ("09:05","10:30","12:00","13:00")})).encode()
        metadata = dict(symbol="2303",market="TWSE",model_version="empirical-date-distribution-v1",
                        model_sha256=sha256(raw).hexdigest())
        (root / "2303-empirical-v1.json").write_bytes(raw)
        (root / "2303-validation-v1.json").write_text(json.dumps(metadata))
        (root / "2303-validation-v1-mapped-ticks.json").write_text(
            json.dumps(dict(metadata,evaluation_version=MAPPED_EVALUATION)))
        row = report(tmp_path)["2303"]
        assert row["artifact"] == expected and row["adapter"] == "not_registered"
