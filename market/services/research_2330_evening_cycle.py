"""Single local evening worker. Actual clock, immutable reports and an OS-held lock."""
from contextlib import contextmanager
from datetime import datetime, time, timedelta, timezone
import json
import os
from pathlib import Path
from sqlite3 import Error as SQLiteError
import subprocess
import sys
from time import sleep
from uuid import uuid4

from market.services.fugle_minute_permission import AFTER_CLOSE_CAPTURE_START
from market.services.research_calendar import ResearchCalendarStore, validate_calendar_supplements
from market.services.research_total_return import TAIPEI


SCHEMA = "twse2330-evening-cycle-v1"
PHASES = ("official_daily", "prediction", "market_news", "minute_and_fixed_settlement",
          "daily_settlement_and_learning", "monthly_retrain")
SUCCESS = {"complete", "not_due"}
DISPLAY_REASONS = (
    "blocked_source_permission", "approved_news_scope_missing", "missed_20_05_no_backfill",
    "current_2330_daily_bar_unconfirmed", "market_control_unconfirmed", "received_incomplete_session",
    "official_daily_after_prediction_cutoff",
    "official_daily_validation_failed", "child_report_unavailable", "timeout", "blocked_data",
    "accumulating_mature_candidate_outcomes", "no_forward_scores", "no_inputs", "pending_maturity",
    "original_minutes_already_present", "received_266_bars",
)
OUTCOME_STATES = {"pending_maturity", "blocked_data", "excluded_holder_action", "observed_price_only_proxy"}
NO_MONTHLY_SAMPLES = {"missing_features_archive", "missing_labels_archive", "no_observed_target",
                      "insufficient_chronological_training_calibration", "insufficient_purged_training_calibration"}
TRAINING_CHECKS = {"daily_cash_candidate_training": "cash", "daily_adaptive_candidate_training": "adaptive"}
TRAINING_STATES = {"blocked_data", "busy", "accumulating_mature_candidate_outcomes", "unchanged_inputs",
                   "research_candidate_registered", "existing_research_candidate", "ready_to_retrain",
                   "forward_adaptive_candidate_registered", "existing_forward_adaptive_candidate"}
MARKET_CONTROLS = {"market_control": "market", "institutional_control": "institutional",
                   "monthly_revenue_control": "revenue"}
SOURCE_STATES = {"committed", "not_due", "already_attempted_today", "blocked_local_evidence", "blocked_source",
                 "blocked_permission", "blocked_prior_official_session", "cooldown", "failed", "busy"}


def _source_checks(value):
    if not isinstance(value, dict):
        raise ValueError("Invalid market source summary")
    return {key: value[key] for key in ("news", *MARKET_CONTROLS.values()) if value.get(key) in SOURCE_STATES}


def _training_checks(value):
    if not isinstance(value, dict):
        raise ValueError("Invalid training report fields")
    result = {}
    for family in ("cash", "adaptive", "monthly_cash"):
        check = value.get(family, {})
        horizons = {}
        for horizon in ("3", "5"):
            row = check.get("horizons", {}).get(horizon, {})
            if row.get("status") in TRAINING_STATES:
                horizons[horizon] = {"status": row["status"]}
                if type(row.get("validation_gate_passed")) is bool:
                    horizons[horizon]["validation_gate_passed"] = row["validation_gate_passed"]
        counts = {key: check[key] for key in ("fit_calls", "models_trained")
                  if type(check.get(key)) is int and 0 <= check[key] <= 10_000}
        if horizons or counts:
            result[family] = {"horizons": horizons, **counts}
    return result


def _outcome_counts(value):
    if not isinstance(value, dict) or set(value) - {"3", "5"}:
        raise ValueError("Invalid settlement horizons")
    for counts in value.values():
        if (not isinstance(counts, dict) or not counts or set(counts) - OUTCOME_STATES
                or any(type(count) is not int or not 1 <= count <= 10_000 for count in counts.values())):
            raise ValueError("Invalid settlement counts")
    return value


def _settlement_details(report):
    nested = report.get("entry_research_settlement", {})
    status = report.get("settlement_status") or nested.get("business_status")
    counts = _outcome_counts(report.get("outcome_states_by_horizon", nested.get("outcome_states_by_horizon", {})))
    states = {state for horizon in counts.values() for state in horizon}
    only_waiting = status == "partial" and "pending_maturity" in states and len(states) > 1 and "blocked_data" not in states
    return status, counts, only_waiting


@contextmanager
def process_lock(path):
    """The operating system releases this lock if the owner exits or loses power."""
    with path.open("a+b") as stream:
        stream.seek(0, os.SEEK_END)
        if not stream.tell():
            stream.write(b"\0")
            stream.flush()
        stream.seek(0)
        if os.name == "nt":
            import msvcrt
            def lock():
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            def unlock():
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            def lock():
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            def unlock():
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        try:
            lock()
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            unlock()


def _atomic(path, result):
    pending = path.with_name(".evening-" + uuid4().hex + ".tmp")
    with pending.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    # Windows readers or scanners can briefly hold a non-share-delete handle.
    for delay in (0.03, 0.07, 0.15, None):
        try:
            os.replace(pending, path)
            return
        except PermissionError as error:
            if delay is None or getattr(error, "winerror", None) not in {5, 32, 33}:
                raise
            sleep(delay)


def _start(project, work, args, name, *, env=None):
    log = work / f"v3-evening-{name}-{uuid4().hex}.log"
    startup = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    with log.open("xb") as stream:
        child = subprocess.Popen(args, cwd=project, env=env, stdout=stream, stderr=subprocess.STDOUT, **startup)
    return child, log


def _finish(child, log, timeout):
    try:
        code = child.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        if os.name == "nt" and child.poll() is None:
            subprocess.run(["taskkill.exe", "/PID", str(child.pid), "/T", "/F"],
                           capture_output=True, timeout=12, check=False, creationflags=subprocess.CREATE_NO_WINDOW)
        elif child.poll() is None:
            from signal import SIGKILL
            os.killpg(child.pid, SIGKILL)
        child.wait(timeout=12)
        return {"state": "failed", "reason": "timeout", "exit_code": child.returncode, "log": log.name}
    reports = []
    with log.open("rb") as stream:
        for line in stream:
            if len(line) <= 2_000_000 and line.lstrip().startswith(b"{"):
                try:
                    row = json.loads(line.decode("utf-8", errors="replace"))
                    if isinstance(row, dict):
                        reports.append(row)
                except (ValueError, UnicodeError):
                    continue
    if code:
        return {"state": "failed", "exit_code": code, "log": log.name, "reports": reports}
    return {"state": "checked", "exit_code": code, "log": log.name, "reports": reports}


def _phase_result(name, result):
    reports = result.pop("reports", [])
    if result["state"] != "checked":
        if reports:
            result["business_statuses"] = [row.get("business_status") or row.get("status") or "unreported"
                                           for row in reports]
        return result
    statuses = [row.get("business_status") or row.get("status") for row in reports]
    completed = set()
    if name == "official_daily":
        completed = {"ready"}
    elif name == "prediction":
        statuses = [row.get("status") for row in reports]
        completed = {"entry_scores_saved", "existing_entry_scores", "observations_saved",
                     "predictions_saved", "completed", "already_completed"}
        if not any(row.get("status") in {"entry_scores_saved", "existing_entry_scores"}
                   and row.get("scope") == "TWSE2330"
                   and row.get("slot") == "next_session"
                   and [record.get("horizon") for record in row.get("records", [])] == [3, 5]
                   for row in reports):
            statuses.append("entry_scores_unconfirmed")
        if not any(row.get("prediction_status") == "recorded_research_only"
                   and row.get("exchange") == "TWSE" and row.get("symbols") == ["2330"]
                   and row.get("missing") == []
                   and len(row.get("results", [])) == 1
                   and row["results"][0].get("symbol") == "2330"
                   and row["results"][0].get("status") == "ready"
                   and row["results"][0].get("missing") == []
                   for row in reports):
            statuses.append("daily_predictions_unconfirmed")
    elif name == "market_news":
        completed = {"committed", "not_due"}
        controls = [child for row in reports for key in MARKET_CONTROLS
                    if isinstance(child := row.get(key), dict)]
        statuses = ["committed" if row.get("status") == "already_attempted_today"
                    and row.get("previous_status") == "committed" else row.get("status") for row in [*reports, *controls]]
        if any(not isinstance(row.get("market_control"), dict) for row in reports):
            statuses.append("market_control_unconfirmed")
        if len(reports) == 1:
            identities = ["news", *(label for key, label in MARKET_CONTROLS.items() if isinstance(reports[0].get(key), dict))]
            if checks := _source_checks(dict(zip(identities, statuses))):
                result["source_checks"] = checks
    elif name == "minute_and_fixed_settlement":
        settlement_details = [_settlement_details(row) for row in reports]
        if reports and all(row.get("source_status") in {"received_266_bars", "original_minutes_already_present"}
                           and (row.get("settlement_complete") is True
                                or status in {"pending_maturity", "no_forward_scores"} or only_waiting)
                           for row, (status, _, only_waiting) in zip(reports, settlement_details)):
            completed = set(statuses)
    else:
        completed = {"completed", "evaluated_research_only", "unchanged_inputs", "existing_research_candidate",
                     "research_candidates_registered", "existing_research_candidates", "existing_research_report"}
        if name == "daily_settlement_and_learning":
            for row in reports:
                for key in ("entry_research_settlement", "daily_cash_candidate_training", "daily_adaptive_candidate_training"):
                    child = row.get(key, {})
                    statuses.append(child.get("business_status") or child.get("status"))
                    # A top-level candidate_registered can hide a blocked/busy
                    # sibling horizon. Preserve each real training outcome.
                    if key != "entry_research_settlement" and isinstance(child.get("horizons"), dict):
                        statuses.extend(horizon.get("status") for horizon in child["horizons"].values())
            completed.update({"research_candidate_registered", "existing_research_candidate",
                              "forward_adaptive_candidate_registered", "existing_forward_adaptive_candidate"})
        elif name == "monthly_retrain":
            for row in reports:
                if isinstance(row.get("horizons"), dict):
                    statuses.extend(horizon.get("status") for horizon in row["horizons"].values())
            completed.update({"research_candidate_registered", "existing_research_candidate"})
            if len(reports) == 1:
                horizons = reports[0].get("horizons", {})
                if (reports[0].get("status") in completed | {"blocked_data"}
                        and isinstance(horizons, dict) and set(horizons) == {"3", "5"}
                        and all(item.get("status") in completed or (item.get("status") == "blocked_data"
                                and item.get("missing") and set(item["missing"]) <= NO_MONTHLY_SAMPLES)
                                for item in horizons.values())):
                    result["monthly_eligibility_checked"] = True
    # A command's process exit code alone is never a successful phase.
    result["state"] = "complete" if statuses and all(status in completed for status in statuses) else "blocked"
    result["business_statuses"] = [status or "unreported" for status in statuses]
    if name == "minute_and_fixed_settlement" and len(reports) == 1:
        result["capture_status"] = reports[0].get("source_status")
        status, counts, only_waiting = settlement_details[0]
        result["maturity_status"] = status
        if counts:
            result["outcome_states_by_horizon"] = counts
        if only_waiting and result["state"] == "complete":
            result["reason"] = "pending_maturity"
        elif any("blocked_data" in horizon for horizon in counts.values()):
            result["reason"] = "blocked_data"
    if name == "daily_settlement_and_learning" and len(reports) == 1:
        checks = _training_checks({label: reports[0].get(key, {}) for key, label in TRAINING_CHECKS.items()})
        if checks:
            result["training_checks"] = checks
    if name == "monthly_retrain" and len(reports) == 1:
        if checks := _training_checks({"monthly_cash": reports[0]}):
            result["training_checks"] = checks
    return result


def _commands(project, work, day, month_due):
    def ps(name, *arguments):
        return ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
                "-File", str(project / "ops" / name), *arguments]

    def py(*arguments):
        return [sys.executable, "manage.py", *arguments]

    def config(name):
        return str(work / name)

    official_config = "v3-public-daily-twse-task.json"
    try:
        official = json.loads((work / official_config).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        official = {}
    news = None
    if (official.get("source_authorized") is True and official.get("capture_2330_official_news") is True
            and official.get("project") == str(project) and official.get("exchange") == "TWSE"):
        news = py("capture_2330_research_news", "--scheduled", "--execute", "--evening-cycle")
        if official.get("capture_2330_prior_finmind") is True:
            news.append("--with-prior-finmind")
    fixed = day.isoformat() in {"2026-11-30", "2026-12-02", "2026-12-04"}
    capture = py("run_2330_preview_followup", "--root", str(work), "--execute", "--retry-unspent-once")
    if not fixed:
        capture.append("--daily")
    return {
        "official_daily": ps("v3-research.ps1", "-Action", "run", "-JobKind", "official_daily", "-OfficialSource",
                             "twse_daily_quotes", "-ConfigPath", config(official_config)),
        "prediction": ps("v3-daily-prediction.ps1", "-Action", "run", "-Exchange", "TWSE", "-ConfigPath",
                         config("v3-daily-prediction-twse.json")),
        "market_news": news,
        "minute_and_fixed_settlement": capture,
        "daily_settlement_and_learning": ps("v3-maintenance-scheduler.ps1", "-Action", "run", "-JobKind", "evaluate",
                                           "-Exchange", "TWSE", "-ConfigPath", config("v3-maintenance-task-evaluate-TWSE.json")),
        "monthly_retrain": ps("v3-maintenance-scheduler.ps1", "-Action", "run", "-JobKind", "retrain",
                              "-Exchange", "TWSE", "-ConfigPath", config("v3-maintenance-task-retrain-TWSE.json")) if month_due else None,
    }


def read_cycle_status(work, *, as_of):
    day = as_of.astimezone(TAIPEI).date()
    path = Path(work) / f"v3-2330-evening-state-{day}.json"
    try:
        with path.open("rb") as stream:
            result = json.loads(stream.read(75_001))
        if result["schema"] != SCHEMA or result["market_date"] != day.isoformat():
            raise ValueError("Wrong cycle report")
        updated = datetime.fromisoformat(result["updated_at"])
        if not updated <= as_of:
            return None
        state = result["status"]
        if state == "running" and as_of - updated > timedelta(minutes=20):
            state = "interrupted_or_stale"
        saved = result["phases"]
        phases = []
        for name in PHASES:
            if detail := saved.get(name):
                codes = [detail.get("reason"), detail.get("capture_status"), detail.get("maturity_status"),
                         *detail.get("business_statuses", [])]
                reason = next((code for code in DISPLAY_REASONS if code in codes), None)
                phase_state = detail["state"]
                if phase_state == "running" and state != "running":
                    phase_state = "unconfirmed"
                phase = {"name": name, "state": phase_state, "reason": reason}
                at_cutoff = detail.get("available_at_prediction_cutoff")
                if type(at_cutoff) is bool:
                    phase["available_at_prediction_cutoff"] = at_cutoff
                if counts := _outcome_counts(detail.get("outcome_states_by_horizon", {})):
                    phase["outcome_states_by_horizon"] = counts
                if checks := _training_checks(detail.get("training_checks", {})):
                    phase["training_checks"] = checks
                if checks := _source_checks(detail.get("source_checks", {})):
                    phase["source_checks"] = checks
                if name == "minute_and_fixed_settlement" and detail.get("capture_status") in {
                    "original_minutes_already_present", "received_266_bars",
                }:
                    phase["verified_minutes"] = 266
                phases.append(phase)
            elif state in {"running", "failed", "interrupted_or_stale"}:
                phases.append({"name": name, "state": "not_started", "reason": None})
        ready_to_stop = (result["can_shutdown"] is True and state in {"completed", "completed_with_blocks"}
                         and all(saved.get(name, {}).get("state") in SUCCESS | {"blocked"} for name in PHASES))
        return {"status": state, "market_date": day.isoformat(), "updated_at": result["updated_at"],
                "can_shutdown": ready_to_stop,
                "phases": phases}
    except (OSError, AttributeError, ValueError, KeyError, TypeError):
        return None


def run_cycle(project, *, clock=lambda: datetime.now(timezone.utc), wait=sleep, start=_start, finish=_finish):
    project = Path(project).resolve()
    work = project / "work"
    now = clock().astimezone(TAIPEI)
    day = now.date()
    if not time(19, 55) <= now.time() < time(23):
        return {"status": "outside_evening_window", "can_shutdown": False}
    with process_lock(work / "v3-2330-evening.lock") as locked:
        if not locked:
            return {"status": "busy", "can_shutdown": False}
        state_file = work / f"v3-2330-evening-state-{day}.json"
        state = json.loads(state_file.read_bytes()) if state_file.is_file() else {
            "schema": SCHEMA, "market_date": day.isoformat(), "phases": {}, "started_at": now.isoformat()}
        if (state.get("schema") != SCHEMA or state.get("market_date") != day.isoformat()
                or not isinstance(state.get("phases"), dict)):
            raise ValueError("Invalid saved evening state; no market job launched")
        # Verify the retained calendar before any child starts. An early return
        # must still leave a durable witness and suppress a stale shutdown flag.
        gate = None
        try:
            from market.services.research_2330_entry_training import private_path
            archive = ResearchCalendarStore(private_path(work, "v3-calendar-observations.sqlite3"))
            calendar = archive.sessions_as_of(exchange="TWSE", since=day.replace(day=1), until=day, prediction_at=now)
            if calendar["status"] != "available":
                gate = "blocked_calendar"
            else:
                for source in calendar.get("sources", []):
                    validate_calendar_supplements(source, as_of=now)
                if day not in calendar["sessions"]:
                    gate = "closed_session"
        except (OSError, SQLiteError, ValueError, KeyError, TypeError, ArithmeticError):
            gate = "blocked_calendar"
        if gate:
            finished_at = clock().isoformat()
            # Preserve completed phase proof for safe same-day recovery after
            # the calendar is restored; do not synthesize any phase result.
            state.update(status=gate, can_shutdown=False, finished_at=finished_at, updated_at=finished_at)
            _atomic(work / f"v3-2330-evening-run-{day}-{uuid4().hex}.json", state)
            _atomic(state_file, state)
            return state
        steps = state["phases"]
        # A resumed run records a separate attempt and retains existing phase proof.
        state.pop("finished_at", None)
        state.update(status="running", can_shutdown=False)
        month_file = work / f"v3-2330-evening-monthly-{day:%Y-%m}.json"
        commands = _commands(project, work, day, day.isoformat() >= "2026-12-01" and not month_file.is_file())
        active = {}
        prediction_cutoff = datetime.combine(day, time(20), TAIPEI)
        env = dict(os.environ, DJANGO_SETTINGS_MODULE="config.readonly_acceptance_settings",
                   DJANGO_DEBUG="1", PYTHONIOENCODING="utf-8", V3_2330_EVENING_DEFER_NEWS="1")

        def save():
            state["updated_at"] = clock().isoformat()
            _atomic(state_file, state)

        def settle_phase(name, timeout):
            child, log = active[name]
            try:
                child_report = finish(child, log, timeout)
            except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
                steps[name] = {"state": "failed", "reason": "child_report_unavailable", "log": log.name}
                if child.poll() is not None:
                    del active[name]
                save()
                return
            del active[name]
            try:
                result = _phase_result(name, child_report)
            except (AttributeError, ValueError, TypeError, KeyError):
                # Structurally invalid child JSON is a failure of this phase.
                # The child is already reaped, so later phases can still run.
                result = {"state": "failed", "reason": "child_report_unavailable", "log": log.name}
            if name == "official_daily" and result["state"] == "complete":
                from market.services.research_2330_entry_training import daily_rows

                try:
                    observed_at = clock()
                    at_cutoff = day in daily_rows(work, [day], min(prediction_cutoff, observed_at))
                    result["available_at_prediction_cutoff"] = at_cutoff
                    if not at_cutoff and day not in daily_rows(work, [day], observed_at):
                        result.update(state="blocked", reason="current_2330_daily_bar_unconfirmed")
                    elif not at_cutoff:
                        result["reason"] = "official_daily_after_prediction_cutoff"
                except (OSError, SQLiteError, ValueError, TypeError, KeyError, ArithmeticError):
                    result.update(state="failed", reason="official_daily_validation_failed")
            steps[name] = result
            save()

        def launch(name):
            steps[name] = {"state": "running"}
            save()
            try:
                active[name] = start(project, work, commands[name], name, env=env)
            except OSError:
                steps[name] = {"state": "failed", "reason": "process_start_failed"}
                save()

        def should_run(name):
            if (name == "monthly_retrain" and steps.get(name, {}).get("monthly_eligibility_checked") is True
                    and month_file.is_file()):
                return False
            return steps.get(name, {}).get("state") not in SUCCESS

        def launch_market_news():
            if not should_run("market_news"):
                return
            if commands["market_news"]:
                launch("market_news")
            else:
                steps["market_news"] = {"state": "blocked", "reason": "approved_news_scope_missing"}
                save()

        def wait_until(hour, minute):
            boundary = datetime.combine(day, time(hour, minute), TAIPEI)
            while (seconds := (boundary - clock()).total_seconds()) > 0:
                wait(min(seconds, 30))

        interrupted = False
        try:
            save()
            if should_run("official_daily"):
                launch("official_daily")
            news_before_cutoff = clock() < prediction_cutoff
            if news_before_cutoff:
                # Never wait for news before the fixed signal. Receipts that
                # arrive late remain available only to subsequent research.
                launch_market_news()
            wait_until(20, 0)
            if should_run("prediction"):
                if clock() < datetime.combine(day, time(20, 5), TAIPEI):
                    launch("prediction")
                    if "prediction" in active:
                        settle_phase("prediction", max(0.1, (datetime.combine(day,time(20,5),TAIPEI)-clock()).total_seconds()))
                else:
                    steps["prediction"] = {"state": "blocked", "reason": "missed_20_05_no_backfill"}
                    save()
            if "official_daily" in active:
                settle_phase("official_daily", 90)
            if not news_before_cutoff:
                launch_market_news()
            wait_until(AFTER_CLOSE_CAPTURE_START.hour, AFTER_CLOSE_CAPTURE_START.minute)
            for name, timeout in (("minute_and_fixed_settlement", 180), ("daily_settlement_and_learning", 900),
                                  ("monthly_retrain", 900)):
                if not should_run(name):
                    continue
                if not commands[name]:
                    steps[name] = {"state": "not_due"}
                    save()
                    continue
                launch(name)
                if name in active:
                    settle_phase(name, timeout)
                if name == "monthly_retrain" and (steps[name]["state"] == "complete"
                        or steps[name].get("monthly_eligibility_checked") is True):
                    _atomic(month_file, {"date": day.isoformat(), "phase": steps[name]})
            if "market_news" in active:
                settle_phase("market_news", 90)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            interrupted = True
        finally:
            for name in tuple(active):
                try:
                    settle_phase(name, 1)
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                    interrupted = True
        failed = interrupted or bool(active) or any(item["state"] == "failed" for item in steps.values())
        complete = all(steps.get(name, {}).get("state") in SUCCESS for name in PHASES)
        finished_at = clock().isoformat()
        state.update(status="failed" if failed else "completed" if complete else "completed_with_blocks",
                     can_shutdown=not failed and not active and all(name in steps for name in PHASES),
                     finished_at=finished_at, updated_at=finished_at)
        # The website can show a safe end only after the run report is durable.
        _atomic(work / f"v3-2330-evening-run-{day}-{uuid4().hex}.json", state)
        _atomic(state_file, state)
        return state
