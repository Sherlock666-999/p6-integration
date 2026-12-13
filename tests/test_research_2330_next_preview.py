from datetime import datetime, timezone
import json

import pytest

from market.services.research_2330_next_preview import SCHEMA, read_preview
from market.services.research_shadow_models import sha


def test_preview_visible_only_after_creation_and_before_open(tmp_path):
    record = dict(schema=SCHEMA, exchange="TWSE", symbol="2330", target_date="2026-11-30",
                  research_only=True, servable=False, source_cutoff="2026-11-27T15:50:00.000000+00:00",
                  created_at="2026-11-28T05:00:00.000000+00:00", expires_at="2026-11-30T01:00:00.000000+00:00")
    path = tmp_path / "v3-next-session-preview-2026-11-30.json"
    path.write_text(json.dumps(dict(record, document_sha256=sha(record))), encoding="utf-8")
    assert read_preview(tmp_path, as_of=datetime(2026, 11, 28, 4, tzinfo=timezone.utc)) is None
    assert read_preview(tmp_path, as_of=datetime(2026, 11, 28, 6, tzinfo=timezone.utc)) == record
    assert read_preview(tmp_path, as_of=datetime(2026, 11, 30, 1, tzinfo=timezone.utc)) is None
    assert read_preview(tmp_path, as_of=datetime(2026, 11, 30, 1, tzinfo=timezone.utc), show_on_target_date=True) == record
    assert read_preview(tmp_path, as_of=datetime(2026, 12, 1, 1, tzinfo=timezone.utc), show_on_target_date=True) is None
    path.write_text(json.dumps(dict(record, servable=True, document_sha256=sha(record))), encoding="utf-8")
    assert read_preview(tmp_path, as_of=datetime(2026, 11, 28, 6, tzinfo=timezone.utc)) is None


def test_expired_today_does_not_mask_next_session(tmp_path):
    base = dict(schema=SCHEMA, exchange="TWSE", symbol="2330",
                research_only=True, servable=False,
                source_cutoff="2026-11-27T15:50:00.000000+00:00")
    for target, created, expiry in (
        ("2026-11-30", "2026-11-28T05:00:00.000000+00:00", "2026-11-30T01:00:00.000000+00:00"),
        ("2026-12-01", "2026-11-30T12:01:00.000000+00:00", "2026-12-01T01:00:00.000000+00:00"),
    ):
        record = dict(base, target_date=target, created_at=created, expires_at=expiry)
        (tmp_path / f"v3-next-session-preview-{target}.json").write_text(
            json.dumps(dict(record, document_sha256=sha(record))), encoding="utf-8")
    assert read_preview(tmp_path, as_of=datetime(2026, 11, 30, 11, tzinfo=timezone.utc),
                        show_on_target_date=True)["target_date"] == "2026-11-30"
    assert read_preview(tmp_path, as_of=datetime(2026, 11, 30, 12, 2, tzinfo=timezone.utc),
                        show_on_target_date=True)["target_date"] == "2026-12-01"


@pytest.mark.parametrize("five_day_calendar_blocked",[False,True])
def test_daily_score_pair_reaches_main_plan_without_writes(tmp_path, monkeypatch, five_day_calendar_blocked):
    from datetime import timedelta
    from types import SimpleNamespace
    from market.services import research_2330_entry_runtime as runtime
    from market.services.research_2330_next_preview import read_scheduled_plan
    from market.services.research_price_store import _utc
    from market.services.v3_status import _add_next_preview

    signal = datetime(2026, 11, 24, 12, tzinfo=timezone.utc)
    actual = signal + timedelta(seconds=10)
    versions = {3: "a"*64, 5: "b"*64}
    features = {"example": 0.0}
    evidence = dict(signal_at=_utc(signal), source_cutoff=_utc(signal-timedelta(seconds=1)),
                    features_sha256=sha(features), reference_price="2180")
    payload = dict(status="ready", features=features, reference_price="2180",
                   evidence=evidence, input_sha256=sha(evidence))
    runs = {(h, version): dict(horizon=h, artifact_sha256="c"*64,
                               created_at=_utc(signal-timedelta(days=1)))
            for h, version in versions.items()}
    monkeypatch.setattr(runtime, "model_runs", lambda *a: runs)
    monkeypatch.setattr(runtime, "live_input", lambda *a: payload)
    def context(root, slot, signal, h):
        if h==5 and five_day_calendar_blocked:
            return dict(status="blocked_calendar",entry_date=None,exit_date=None,reason="calendar_missing")
        return dict(status="ready",entry_date="2026-11-25",
                    exit_date="2026-11-27" if h==3 else "2026-12-01")
    monkeypatch.setattr(runtime, "context_for_horizon", context)
    def score(run, payload, slot, context):
        best={"action":"fixed_50","limit_price":"2110","expected_net_per_signal_score":0.003}
        if context["status"]!="ready":
            return dict(immediate_entry_scores={"daily_next_open":{"net_return_score":-0.01}},
                        limit_scenario=dict(status="blocked_context",candidate_price=None,reason=context["reason"],candidates=[]))
        return dict(immediate_entry_scores={"daily_next_open": {"net_return_score": -0.01}},
                    limit_scenario=dict(status="wait", candidate_price=None,
                                        reason="validation_gate_not_passed",
                                        exploratory_best=best if run["horizon"]==3 else None,
                                        candidates=[best] if run["horizon"]==3 else []))
    monkeypatch.setattr(runtime, "score", score)
    out = runtime.run_current(tmp_path, versions=versions, execute=True,
                              next_session_only=True, clock=lambda: actual)
    assert out["inserted"] == 2
    path = tmp_path / runtime.ARCHIVE
    before = path.read_bytes()
    assert read_scheduled_plan(tmp_path, as_of=signal)[0] is None
    plan, refs = read_scheduled_plan(tmp_path, as_of=actual)
    assert plan["source"] == "scheduled_entry_scores" and plan["target_date"] == "2026-11-25"
    assert plan["rows"][0]["candidate_price"] is None and plan["rows"][0]["limit_status"] == "wait"
    assert refs["rows"][0]["exploratory_price"] == "2110"
    assert refs["rows"][1]["exploratory_price"] is None
    assert refs["rows"][0]["expected_net_per_signal_score"]==0.003
    assert refs["rows"][0]["price_kind"]=="exploratory"
    assert refs["rows"][1]["expected_net_per_signal_score"] is None
    if five_day_calendar_blocked:
        assert plan["rows"][1]["context_status"]=="blocked_calendar"
        assert refs["rows"][1]["exit_date"] is None
    assert all(row["conditional_net_win_rate"] is None for row in refs["rows"])
    # An expired file for today must not shadow tomorrow's scheduled score.
    expired = dict(schema=SCHEMA, exchange="TWSE", symbol="2330", research_only=True, servable=False,
                   target_date="2026-11-24", source_cutoff="2026-11-23T12:00:00.000000+00:00",
                   created_at="2026-11-23T12:01:00.000000+00:00", expires_at="2026-11-24T01:00:00.000000+00:00")
    (tmp_path / "v3-next-session-preview-2026-11-24.json").write_text(
        json.dumps(dict(expired, document_sha256=sha(expired))), encoding="utf-8")
    product = {}
    _add_next_preview(product, tmp_path, instrument=SimpleNamespace(exchange="TWSE", symbol="2330"), as_of=actual)
    assert product["research_preview"] == plan and product["research_reference_prices"] == refs
    other = {}
    _add_next_preview(other, tmp_path, instrument=SimpleNamespace(exchange="TWSE", symbol="2881"), as_of=actual)
    assert not other
    assert read_scheduled_plan(tmp_path, as_of=datetime(2026, 11, 26, 1, tzinfo=timezone.utc))[0] is None
    assert path.read_bytes() == before
