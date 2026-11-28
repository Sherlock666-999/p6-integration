from datetime import date, datetime, timedelta
from types import SimpleNamespace

from market.services import research_2330_evening_cycle as cycle
from market.services.research_total_return import TAIPEI


def test_clock_priority_resume_and_business_status(tmp_path, monkeypatch):
    (tmp_path / "work").mkdir()
    monday = date(2026, 11, 30)
    now = datetime(2026, 11, 30, 19, 55, tzinfo=TAIPEI)
    launches = []
    monkeypatch.setattr(cycle, "ResearchCalendarStore", lambda _: SimpleNamespace(
        sessions_as_of=lambda **_: {"status": "available", "sessions": [monday]}))
    monkeypatch.setattr(cycle, "_commands", lambda *_: {step: [step] for step in cycle.PHASES}
                        | {"monthly_retrain": None})

    def wait(seconds):
        nonlocal now
        now += timedelta(seconds=seconds)

    def start(_, work, args, name, **options):
        launches.append((name, now.time()))
        return name, work / name

    def finish(child, log, seconds):
        if child == "official_daily":
            return {"state": "failed", "exit_code": 1}
        if child == "prediction":
            return {"state": "checked", "reports": [
                {"status": "entry_scores_saved"}, {"status": "completed", "prediction_status": "recorded_research_only"}]}
        if child == "market_news":
            return {"state": "checked", "reports": [{"status": "committed", "market_control": {"status": "not_due"}}]}
        if child == "minute_and_fixed_settlement":
            return {"state": "checked", "reports": [{"status": "blocked_source_permission"}]}
        return {"state": "checked", "reports": [{"status": "no_inputs"}]}

    report = cycle.run_cycle(tmp_path, clock=lambda: now, wait=wait, start=start, finish=finish)
    assert launches[:3] == [("official_daily", datetime(2026,11,30,19,55).time()),
                            ("prediction", datetime(2026,11,30,20).time()),
                            ("market_news", datetime(2026,11,30,20).time())]
    assert launches[3][1] == datetime(2026,11,30,20,10).time()
    assert report["status"] == "failed" and report["can_shutdown"] is False
    assert report["phases"]["minute_and_fixed_settlement"]["state"] == "blocked"

    launches.clear()
    rerun = cycle.run_cycle(tmp_path, clock=lambda: now, wait=wait, start=start, finish=finish)
    assert all(name not in ("prediction", "market_news") for name, _ in launches)
    assert rerun["phases"]["prediction"]["state"] == "complete"
    status = cycle.read_cycle_status(tmp_path / "work", as_of=now)
    assert status["status"] == "failed" and status["can_shutdown"] is False
    assert all(set(step) == {"name", "state", "reason"} for step in status["phases"])


def test_after_deadline_never_starts_prediction(tmp_path, monkeypatch):
    (tmp_path / "work").mkdir()
    now = datetime(2026, 11, 30, 20, 12, tzinfo=TAIPEI)
    monkeypatch.setattr(cycle, "ResearchCalendarStore", lambda _: SimpleNamespace(
        sessions_as_of=lambda **_: {"status": "available", "sessions": [now.date()]}))
    monkeypatch.setattr(cycle, "_commands", lambda *_: dict.fromkeys(cycle.PHASES, None))
    names = []

    def start(_, work, args, name, **options):
        names.append(name)
        return name, work / name

    result = cycle.run_cycle(tmp_path, clock=lambda: now, start=start,
                             finish=lambda *_: {"state": "checked", "reports": []})
    assert "prediction" not in names
    assert result["phases"]["prediction"]["reason"] == "missed_20_05_no_backfill"


def test_exclusive_lock_and_exit_zero_without_evidence(tmp_path):
    path = tmp_path / "evening.lock"
    with cycle.process_lock(path) as first, cycle.process_lock(path) as second:
        assert first is True and second is False
    with cycle.process_lock(path) as again:
        assert again is True
    result = cycle._phase_result("prediction", {"state": "checked", "reports": [{"status": "completed"}]})
    assert result["state"] == "blocked"
