"""Acceptance command integration tests against disposable SQLite archives."""
import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from market.services.research_daily_prediction import run_daily_prediction
from market.services.research_price_store import ResearchPriceStore
from market.services.research_shadow import ResearchShadowStore
from ops.read_2330_daily_evidence import JOB_ARCHIVE, PREDICTION_ARCHIVE

SOURCE = "TWSEOfficialDailyOpenData"
SIGNAL = "2026-01-05T12:00:00.000000+00:00"
START = "2026-01-05T12:00:05.100000+00:00"
JOURNAL = "2026-01-05T12:00:05.200000+00:00"
FINISH = "2026-01-05T12:00:06.000000+00:00"
MODEL = "2330-raw-logistic-runtime-v1"
VERSION = "v1-" + "a" * 20 + "-raw-v1-forward-cost-v1"


@pytest.fixture
def local(tmp_path):
    # Run the real standalone entry point as if installed in a separate
    # checkout. This deliberately has no Django settings or local environment.
    root = tmp_path / "repo # % 台"
    ops = root / "ops"
    ops.mkdir(parents=True)
    src = Path(__file__).resolve().parents[1] / "ops/read_2330_daily_evidence.py"
    shutil.copyfile(src, ops / src.name)
    return root


def audit(root, *, selected="2026-01-05", expect=0):
    result = subprocess.run(
        [sys.executable, "-B", "-m", "ops.read_2330_daily_evidence", "--date", selected],
        cwd=root, capture_output=True, text=True, check=False, timeout=5,
    )
    assert result.returncode == expect, result.stderr
    return json.loads(result.stdout) if expect == 0 else result.stderr


def archives(root):
    work = root / "work"
    work.mkdir()
    jobs, predictions = work / JOB_ARCHIVE, work / PREDICTION_ARCHIVE
    ResearchPriceStore(jobs).initialize()
    ResearchShadowStore(predictions).initialize()
    return jobs, predictions


def write_job(path, tag, *, signal=SIGNAL, start=START, journal=JOURNAL, source=SOURCE,
              exchange="TWSE", symbols=None, state="completed", observed=0, secret=False):
    symbols = ["2330"] if symbols is None else symbols
    # Different configs under the same signal have different job hashes.
    plan = dict(exchange=exchange, source=source, symbols=symbols,
                archives=["private-worktree-path", tag])
    data = dict(status=state, signal_at=signal, price_source=source, exchange=exchange,
                symbols=symbols, started_at=start, mode="execute",
                prediction_status="recorded_research_only" if observed else "not_evaluated",
                predictions_inserted=observed, features_inserted=1,
                missing=["prospective_window_missed"] if state == "missed" else [],
                results=[{"symbol": "2330", "missing": ["invalid_or_unavailable_retained_input"]},
                         {"symbol": "2303", "missing": ["missing_companies_archive"]}])
    if secret:
        data["missing"].append("secret environment path, token or provider response")
    raw_plan = json.dumps(plan, sort_keys=True, separators=(",", ":"))
    key = "daily-prediction:" + signal + ":" + hashlib.sha256(raw_plan.encode()).hexdigest()
    if state == "running":
        end, payload = None, None
    elif state == "failed":
        end, payload = FINISH, json.dumps(dict(status="failed", error_code="DAILY_JOB_FAILED"))
    else:
        end = max(FINISH, journal)
        data["finished_at"] = end
        payload = json.dumps(data)
    store = ResearchPriceStore(path)
    run_id = store.start_run(key, plan, now=datetime.fromisoformat(journal))
    if end is not None:
        store.finish_run(run_id, now=datetime.fromisoformat(end), result=json.loads(payload))


def write_prediction(path, *, symbol="2330", signal=SIGNAL, created=FINISH,
                     horizon=3, tamper=False, exchange="TWSE"):
    row = dict(exchange=exchange, symbol=symbol, model_id=MODEL, model_version=VERSION,
               horizon=horizon, signal_at=signal, prediction_at=created,
               mode="prospective_shadow", servable=False, validation_status="research_only",
               output={"private_model_score": "never export"})
    raw = json.dumps(row)
    digest = "0" * 64 if tamper else hashlib.sha256(raw.encode()).hexdigest()
    with sqlite3.connect(path) as con:
        con.execute("""
            INSERT INTO research_shadow_prediction
            (exchange,symbol,model_id,model_version,horizon,signal_at,record_json,record_sha256,created_at)
            VALUES (?,?,?,?,?,?,?,?,?)
            """, (exchange, symbol, MODEL, VERSION, horizon, signal, raw, digest, created))


def test_missing_and_unreadable_are_not_zero_or_a_created_archive(local):
    response = audit(local)
    assert response["job_journal"]["status"] == "missing_archive"
    assert response["prediction_archive"]["status"] == "missing_archive"
    assert not (local / "work").exists()
    (local / "work").mkdir()
    path = local / "work" / JOB_ARCHIVE
    path.write_bytes(b"bad")
    assert audit(local)["job_journal"]["status"] == "unreadable_archive"
    assert path.read_bytes() == b"bad"


def test_empty_archives_are_not_evidence_of_zero_predictions_in_a_run(local):
    archives(local)
    out = audit(local)
    assert out["job_journal"]["status"] == out["prediction_archive"]["status"] == "no_matching_records"
    assert out["job_journal"]["records"] == out["prediction_archive"]["records"] == []
    assert out["signal_at"] == SIGNAL
    assert out["scheduler_trigger"] == "not_verified_by_archives"


def test_window_reports_and_predictions_are_scoped_sanitized_and_separate(local):
    jobs, predictions = archives(local)
    write_job(jobs, "right", observed=1, secret=True)
    write_job(jobs, "full-market-independent-config", symbols=[], observed=2)
    write_job(jobs, "wrong-source", source="FugleHistoricalProvider")
    write_job(jobs, "wrong-market", exchange="TPEX")
    write_job(jobs, "wrong-symbol", symbols=["2303"])
    write_job(jobs, "wrong-date", signal="2026-01-06T12:00:00.000000+00:00")
    write_prediction(predictions)
    write_prediction(predictions, symbol="2303")
    write_prediction(predictions, exchange="TPEX")
    write_prediction(predictions, signal="2026-01-06T12:00:00.000000+00:00")
    before = {path.name: path.read_bytes() for path in (jobs, predictions)}
    out = audit(local)
    assert out["job_journal"]["status"] == out["prediction_archive"]["status"] == "records_found"
    assert out["prediction_to_job_attribution"] == "not_linked_by_archives"
    assert out["expected_job_price_source"] == SOURCE
    first, second = out["job_journal"]["records"]
    assert first["scope"] == "only_2330"
    assert len(first["journal_run_id"]) == 32 and len(first["job_config_sha256"]) == 64
    assert first["worker_started_at"] == START
    assert first["journal_started_at"] == JOURNAL
    assert first["worker_start_in_signal_window"] is True
    assert first["job_reported_total_predictions"] == 1
    assert second["scope"] == "full_market" and second["job_reported_total_predictions"] == 2
    assert first["known_reasons"] == ["invalid_or_unavailable_retained_input"]
    assert first["other_reason_omitted"] is True
    match, = out["prediction_archive"]["records"]
    assert (match["saved_at"], match["horizon"], match["model_version"]) == (FINISH, 3, VERSION)
    assert "secret" not in str(out) and "private" not in str(out)
    assert {p.name: p.read_bytes() for p in jobs.parent.iterdir()} == before


def test_explicit_late_job_has_reported_zero_but_running_failed_are_unknown(local):
    jobs, _ = archives(local)
    write_job(jobs, "late", state="missed", start="2026-01-05T12:05:50.000000+00:00",
              journal="2026-01-05T12:05:55.000000+00:00")
    write_job(jobs, "running", state="running")
    write_job(jobs, "failed", state="failed")
    rows = {row["journal_status"]: row for row in audit(local)["job_journal"]["records"]}
    assert rows["running"]["job_reported_total_predictions"] is None
    assert rows["failed"]["job_reported_total_predictions"] is None
    assert rows["missed"]["job_reported_total_predictions"] == 0
    assert rows["missed"]["worker_start_in_signal_window"] is False
    assert "prospective_window_missed" in rows["missed"]["known_reasons"]


@pytest.mark.parametrize("tamper,created", [(True, FINISH), (False, "2026-01-05T12:05:00.000001+00:00")])
def test_checksum_failure_or_late_save_is_partial_evidence_not_a_valid_record(local, tamper, created):
    _, predictions = archives(local)
    write_prediction(predictions, tamper=tamper, created=created)
    out = audit(local)["prediction_archive"]
    assert out["status"] == "partial_evidence" and out["unverified_rows"] == 1 and out["records"] == []


def test_wal_archive_is_not_read_or_modified(local):
    jobs, _ = archives(local)
    with sqlite3.connect(jobs) as con:
        assert con.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
    con.close()
    before = {p.name: p.read_bytes() for p in jobs.parent.iterdir()}
    assert audit(local)["job_journal"]["status"] == "archive_busy_or_nonstandard_journal"
    assert {p.name: p.read_bytes() for p in jobs.parent.iterdir()} == before


def test_excess_run_records_mark_truncation(local):
    jobs, _ = archives(local)
    for number in range(33):
        write_job(jobs, str(number), observed=1)
    result = audit(local)["job_journal"]
    assert result["truncated"] is True and result["status"] == "partial_evidence"
    assert len(result["records"]) == 32


def test_bad_date_is_rejected(local):
    assert "invalid" in audit(local, selected="11/27/2026", expect=2)


def test_corrupted_job_config_key_is_rejected(local):
    jobs, _ = archives(local)
    write_job(jobs, "genuine")
    with sqlite3.connect(jobs) as con:
        con.execute("UPDATE research_job_run SET job_key=?", ("daily-prediction:" + SIGNAL + ":" + "0" * 64,))
    out = audit(local)["job_journal"]
    assert out["status"] == "partial_evidence" and out["unverified_rows"] == 1 and out["records"] == []


def test_link_to_archive_outside_worktree_is_not_inspected(local, tmp_path):
    jobs, _ = archives(local)
    displaced = tmp_path / "other.sqlite3"
    jobs.rename(displaced)
    try:
        jobs.symlink_to(displaced)
    except OSError:
        pytest.skip("creating a symbolic link is not available")
    assert audit(local)["job_journal"]["status"] == "unreadable_archive"


def test_real_expired_lease_is_interrupted_without_inventing_worker_counts(local):
    path, _ = archives(local)
    store = ResearchPriceStore(path)
    now = datetime.fromisoformat(JOURNAL)
    plan = dict(exchange="TWSE", source=SOURCE, symbols=["2330"])
    raw_plan = json.dumps(plan, sort_keys=True, separators=(",", ":"))
    key = "daily-prediction:" + SIGNAL + ":" + hashlib.sha256(raw_plan.encode()).hexdigest()
    token = store.claim_job(key, now=now, seconds=1)
    interrupted = store.start_run(key, plan, now=now, lease_token=token)
    reclaimed = store.claim_job(key, now=now + timedelta(seconds=2), seconds=5)
    assert reclaimed and reclaimed != token
    evidence = audit(local)["job_journal"]
    assert evidence["status"] == "records_found"
    job, = evidence["records"]
    assert job["journal_run_id"] == interrupted
    assert job["journal_status"] == "interrupted"
    assert job["journal_finished_at"] == "2026-01-05T12:00:07.200000+00:00"
    assert job["worker_started_at"] is None
    assert job["job_reported_total_predictions"] is None
    assert job["known_reasons"] == ["LEASE_RECLAIMED"]


def test_actual_daily_worker_blocked_input_output_is_readable_by_the_audit_cli(local):
    work = local / "work"
    stores = [ResearchPriceStore(work / (name + ".sqlite3")) for name in
              ("prices", "calendars", "companies", "features", "registry", "governance")]
    stores += [ResearchShadowStore(work / PREDICTION_ARCHIVE), ResearchPriceStore(work / JOB_ARCHIVE)]
    now = datetime.fromisoformat(START)
    # The actual controller stops at the missing-calendar gate. It writes only
    # its independent job journal; no synthetic prediction or market data.
    work.mkdir()
    report = run_daily_prediction(*stores, exchange="TWSE", symbols=["2330"],
                                  execute=True, clock=lambda: now)
    assert report["status"] == "blocked_data"
    evidence = audit(local)
    assert evidence["prediction_archive"]["status"] == "missing_archive"
    assert evidence["job_journal"]["status"] == "records_found"
    job, = evidence["job_journal"]["records"]
    assert job["journal_status"] == report["status"]
    assert job["worker_started_at"] == job["worker_finished_at"] == START
    assert job["worker_start_in_signal_window"] is True
    assert job["job_reported_total_predictions"] == report["predictions_inserted"] == 0
    assert job["known_reasons"] == ["missing_calendar_archive"]
