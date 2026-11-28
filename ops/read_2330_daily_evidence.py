"""Print a shareable read-only summary of one official 2330 signal's local archives."""
import argparse
import hashlib
import json
import re
import sqlite3
import stat
from contextlib import closing
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

# Taiwan has used UTC+08:00 without seasonal changes throughout this V3 window.
TAIPEI = timezone(timedelta(hours=8))
SOURCE = "TWSEOfficialDailyOpenData"
JOB_ARCHIVE = "v3-daily-prediction-jobs.sqlite3"
PREDICTION_ARCHIVE = "v3-prospective-predictions.sqlite3"
MAX_ROWS = 32
RUN_ID = re.compile(r"[a-f0-9]{32}")
SHA256 = re.compile(r"[a-f0-9]{64}")
JOB_STATES = {"running", "closed", "missed", "blocked_data", "completed", "failed", "interrupted"}
PREDICTION_STATES = {
    "not_evaluated", "no_selected_model", "recorded_research_only", "blocked_or_dry_run",
}
REASONS = {
    "missing_calendar_archive", "official_calendar_unavailable_at_signal",
    "prospective_window_missed", "missing_prices_archive", "missing_companies_archive",
    "requested_company_unavailable_at_signal", "ordinary_universe_empty_or_over_budget",
    "model_or_governance_archive_missing", "selected_model_unavailable",
    "exact_cash_target_required", "holding_dates_outside_verified_cost_window",
    "no_explicit_shadow_model", "batch_deadline_reached",
    "fewer_than_21_scheduled_sessions", "non_scheduled_signal_date",
    "observed_available_daily_price_window_incomplete",
    "shadow_activation_or_inference_blocked", "invalid_or_unavailable_retained_input",
    "holding_calendar_missing_year", "signal_not_scheduled",
    "holding_calendar_search_limit", "DAILY_JOB_FAILED", "LEASE_RECLAIMED",
}
MODEL_VERSIONS = {
    "2330-raw-logistic-runtime-v1": re.compile(r"v1-[a-f0-9]{20}-raw-v1-forward-cost-v1"),
    "2330-C1-logistic-runtime-v1": re.compile(r"[a-f0-9]{20}-[35]d-forward-v1"),
}


def utc(value):
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def read_time(value):
    if not isinstance(value, str) or len(value) != 32 or not value.endswith("+00:00"):
        raise ValueError
    parsed = datetime.fromisoformat(value)
    if utc(parsed) != value:
        raise ValueError
    return parsed


def read_rows(path, query, params, convert):
    try:
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or path.resolve(strict=True) != path.absolute():
            return {"status": "unreadable_archive", "records": []}
    except FileNotFoundError:
        return {"status": "missing_archive", "records": []}
    except (OSError, RuntimeError):
        return {"status": "unreadable_archive", "records": []}
    try:
        # Don't open a live WAL archive: even a mode=ro connection can create
        # a -shm sidecar. Ordinary V3 archives use SQLite's default journal.
        for suffix in ("-wal", "-shm", "-journal"):
            try:
                path.with_name(path.name + suffix).stat()
            except FileNotFoundError:
                continue
            return {"status": "archive_busy_or_nonstandard_journal", "records": []}
        # Inspect the database format before SQLite can open it with WAL
        # support. Header bytes 18/19 are the write/read format versions.
        with path.open("rb") as stream:
            header = stream.read(100)
        if len(header) != 100 or header[:16] != b"SQLite format 3\x00":
            return {"status": "unreadable_archive", "records": []}
        if header[18:20] != b"\x01\x01":
            return {"status": "archive_busy_or_nonstandard_journal", "records": []}
        # A private cache, query-only session and mode=ro; never use immutable,
        # because ignoring a live journal could silently misreport evidence.
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&cache=private", uri=True,
                                     timeout=0.25)) as con:
            con.execute("PRAGMA query_only=ON")
            if con.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
                return {"status": "archive_busy_or_nonstandard_journal", "records": []}
            rows = con.execute(query, (*params, MAX_ROWS + 1)).fetchall()
    except (OSError, sqlite3.Error):
        return {"status": "unreadable_archive", "records": []}
    records, rejected = [], 0
    for row in rows[:MAX_ROWS]:
        try:
            record = convert(*row)
            if record is not None:
                records.append(record)
        except (ValueError, TypeError, KeyError, RecursionError):
            rejected += 1
    partial = len(rows) > MAX_ROWS or bool(rejected)
    return {
        "status": "partial_evidence" if partial else
                  "records_found" if records else "no_matching_records",
        "records": records, "truncated": len(rows) > MAX_ROWS, "unverified_rows": rejected,
    }


def reasons(raw):
    if not isinstance(raw, list):
        raise ValueError
    known = {v for v in raw if isinstance(v, str) and v in REASONS}
    return sorted(known), any(not isinstance(v, str) or v not in REASONS for v in raw)


def job_row(signal, run_id, key, started, finished, state, plan_raw, raw):
    plan = json.loads(plan_raw)
    if not isinstance(plan, dict):
        raise ValueError
    if plan.get("exchange") not in {"TWSE", "TPEX"} or not isinstance(plan.get("source"), str):
        raise ValueError
    if (plan["exchange"], plan["source"]) != ("TWSE", SOURCE):
        return None
    symbols = plan.get("symbols", [])
    if not isinstance(symbols, list) or any(not isinstance(s, str) for s in symbols):
        raise ValueError
    if symbols and "2330" not in symbols:
        return None
    config_sha = key.rsplit(":", 1)[-1]
    canonical = json.dumps(plan, sort_keys=True, separators=(",", ":"), allow_nan=False)
    if (state not in JOB_STATES or not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id)
            or config_sha != hashlib.sha256(canonical.encode()).hexdigest()):
        raise ValueError
    beginning = read_time(started)
    ended = read_time(finished) if finished is not None else None
    if (ended is None) != (state == "running") or (ended is not None and ended < beginning):
        raise ValueError
    summary = {
        "scope": "only_2330" if symbols == ["2330"] else "includes_2330" if symbols else "full_market",
        "journal_run_id": run_id, "job_config_sha256": config_sha,
        "journal_started_at": utc(beginning), "journal_finished_at": finished,
        "journal_status": state,
        "worker_started_at": None, "worker_finished_at": None, "worker_start_in_signal_window": None,
        "job_reported_total_predictions": None, "job_reported_total_features": None,
        "prediction_status": None, "known_reasons": [], "other_reason_omitted": False,
    }
    if state == "running":
        if raw is not None:
            raise ValueError
        return summary
    result = json.loads(raw)
    if not isinstance(result, dict) or result.get("status") != state:
        raise ValueError
    if state in {"failed", "interrupted"}:
        summary["known_reasons"], summary["other_reason_omitted"] = reasons([result.get("error_code")])
        return summary
    if (result.get("signal_at") != utc(signal) or result.get("exchange") != "TWSE"
            or result.get("price_source") != SOURCE or result.get("symbols") != symbols
            or result.get("mode") != "execute"):
        raise ValueError
    worker = read_time(result["started_at"])
    worker_finished = read_time(result["finished_at"])
    verdict = result.get("prediction_status")
    if not worker <= beginning <= worker_finished <= ended or verdict not in PREDICTION_STATES:
        raise ValueError
    counts = [result.get(k) for k in ("predictions_inserted", "features_inserted")]
    if any(type(v) is not int or not 0 <= v <= 10_000 for v in counts):
        raise ValueError
    specific = result.get("results", [])
    if not isinstance(specific, list) or not all(isinstance(row, dict) for row in specific):
        raise ValueError
    bits = [reasons(result.get("missing", []))]
    bits += [reasons(row.get("missing", [])) for row in specific if row.get("symbol") == "2330"]
    summary.update(
        worker_started_at=utc(worker), worker_finished_at=utc(worker_finished),
        worker_start_in_signal_window=signal <= worker <= signal + timedelta(minutes=5),
        job_reported_total_predictions=counts[0], job_reported_total_features=counts[1],
        prediction_status=verdict, known_reasons=sorted({v for found, _ in bits for v in found}),
        other_reason_omitted=any(other for _, other in bits),
    )
    return summary


def prediction_row(signal, model_id, version, horizon, raw, digest, created):
    rule = MODEL_VERSIONS.get(model_id)
    if (not rule or not isinstance(version, str) or not rule.fullmatch(version)
            or type(horizon) is not int or horizon not in {3, 5}
            or not isinstance(digest, str) or not SHA256.fullmatch(digest)
            or not isinstance(raw, str) or hashlib.sha256(raw.encode()).hexdigest() != digest):
        raise ValueError
    if model_id == "2330-C1-logistic-runtime-v1" and not version.endswith(f"-{horizon}d-forward-v1"):
        raise ValueError
    record = json.loads(raw)
    fields = ("exchange", "symbol", "model_id", "model_version", "horizon", "signal_at", "prediction_at")
    if (not isinstance(record, dict)
            or tuple(record.get(k) for k in fields) != ("TWSE", "2330", model_id, version, horizon, utc(signal), created)
            or record.get("mode") != "prospective_shadow" or record.get("servable") is not False
            or record.get("validation_status") != "research_only" or type(record.get("horizon")) is not int
            or not signal <= read_time(created) <= signal + timedelta(minutes=5)):
        raise ValueError
    return {"model_id": model_id, "model_version": version, "horizon": horizon,
            "record_sha256": digest, "saved_at": created}


def read_evidence(root, market_day):
    signal = datetime.combine(market_day, time(20), TAIPEI)
    key = "daily-prediction:" + utc(signal) + ":*"
    jobs = read_rows(root / JOB_ARCHIVE, """
        SELECT run_id,job_key,started_at,finished_at,status,
               CASE WHEN length(plan_json)<=16384 THEN plan_json END,
               CASE WHEN length(result_json)<=2000000 THEN result_json END
        FROM research_job_run WHERE job_key GLOB ? ORDER BY started_at,rowid LIMIT ?
        """, (key,), lambda *row: job_row(signal, *row))
    predictions = read_rows(root / PREDICTION_ARCHIVE, """
        SELECT model_id,model_version,horizon,
               CASE WHEN length(record_json)<=100000 THEN record_json END,record_sha256,created_at
        FROM research_shadow_prediction WHERE exchange='TWSE' AND symbol='2330' AND signal_at=?
        ORDER BY created_at,id LIMIT ?
        """, (utc(signal),), lambda *row: prediction_row(signal, *row))
    return {"schema": "local-2330-daily-evidence-v1", "exchange": "TWSE", "symbol": "2330",
            "expected_job_price_source": SOURCE, "signal_date_taipei": market_day.isoformat(),
            "signal_at": utc(signal), "deadline_at": utc(signal + timedelta(minutes=5)),
            "scheduler_trigger": "not_verified_by_archives",
            "prediction_to_job_attribution": "not_linked_by_archives",
            "job_journal": jobs, "prediction_archive": predictions}


def date_argument(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise argparse.ArgumentTypeError("invalid date; use YYYY-MM-DD")
    return date.fromisoformat(value)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, type=date_argument, metavar="YYYY-MM-DD",
                        help="historical 20:00 Taiwan market date")
    args = parser.parse_args(argv)
    if not 2025 <= args.date.year <= datetime.now(TAIPEI).year or args.date > datetime.now(TAIPEI).date():
        parser.error("choose a Taiwan market date from 2025 through today")
    root = Path(__file__).resolve().parents[1] / "work"
    print(json.dumps(read_evidence(root, args.date), indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
