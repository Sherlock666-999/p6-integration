from contextlib import closing
from datetime import datetime, timedelta, timezone
import json

import pytest

from market.services.company_announcements import _announcement_key
from market.services.core_v2_npa import (
    capture_forecast, evidence_snapshot, ledger_paths, reconcile, store_path, study_status, try_capture_forecast,
)
from market.services.news_intelligence import SCHEMA, confirm_publications, connect, persist_event
from market.services.probabilistic_registry import ForecastRegistry

CUTOFF=datetime(2026,12,7,2,30,tzinfo=timezone.utc)
SETTLED=CUTOFF+timedelta(days=9)


def record(cutoff=CUTOFF,*,kind="intraday",mode=None,returns=True):
    result={"reference_buy":2260,"predicted_open":2260,"touch_probability":.73,
            "returns":{"3":{"win_probability":.51},"5":{"win_probability":.45}} if returns else None}
    return dict(symbol="2330",market="TWSE",forecast_type=kind,track="prospective",
                model_version="frozen-core",calibration_version="fixed-calibration",
                as_of=cutoff,data_cutoff=cutoff,generated_at=cutoff+timedelta(seconds=2),
                target_session=cutoff.date().isoformat(),publication_mode=mode,
                data_quality_status="inputs_verified",forecast=result)


def source_observation(path,*,failed=False):
    pub=CUTOFF-timedelta(minutes=15)
    received=CUTOFF-timedelta(minutes=10)
    with closing(connect(path)) as db:
        db.executescript(SCHEMA)
        with db:
            db.execute("INSERT INTO source_run(source,started_at,finished_at,status) VALUES(?,?,?,?)",
                       ("twse-announcements",pub.isoformat(),received.isoformat(),
                        "failed" if failed else "new_events"))
            persist_event(db,"twse-announcements",dict(event_id=_announcement_key("TWSE","2330",pub),
                market="TWSE",symbol="2330",published_at=pub.isoformat(),title="private test headline",
                direction_score=.5,claim_status="reported",evidence_strength="strong",research_eligible=True,
                relation="direct",event_impact="material_operations"),received,received)
            persist_event(db,"mops-live-rss",dict(event_id="reader",market="TWSE",symbol="2330",
                published_at=pub.isoformat(),title="excluded-reader",direction_score=1,
                claim_status="reported",evidence_strength="strong",research_eligible=False,
                relation="direct",event_impact="material_operations"),received,received)
        confirm_publications(db,clock=lambda:received+timedelta(seconds=1))


def test_adapter_uses_confirmed_owned_claim_and_excludes_reader(tmp_path):
    path=tmp_path/"news-intelligence-v1.sqlite3"
    source_observation(path)
    snapshot=evidence_snapshot(path,dict(market="TWSE",symbol="2330",data_cutoff=CUTOFF.isoformat()))
    assert snapshot["coverage"]=="usable"
    assert len(snapshot["events"])==1
    event=snapshot["events"][0]
    assert event["story_id"]==event["event_id"] and event["materiality"]=="high"
    assert event["available_at"]<event["confirmed_at"]
    assert "private test headline" not in str(snapshot)
    assert evidence_snapshot(path,dict(market="TWSE",symbol="5347",data_cutoff=CUTOFF.isoformat()))["events"]==[]


def test_failed_news_is_still_captured_as_exact_core_and_cannot_train(tmp_path):
    source_observation(tmp_path/"news-intelligence-v1.sqlite3",failed=True)
    registry=ForecastRegistry(ledger_paths(tmp_path)["core"])
    saved=registry.append(record())
    old=registry.path.read_bytes()
    assert capture_forecast(tmp_path,"core",saved,now=CUTOFF+timedelta(seconds=4))=="npa_recorded"
    assert old==registry.path.read_bytes()
    from sqlite3 import connect as db_connect
    with closing(db_connect(store_path(tmp_path))) as conn:
        payload=json.loads(conn.execute("SELECT payload FROM capture").fetchone()[0])
    assert payload["features"] is None and payload["evidence"]["coverage"]=="unavailable"
    assert payload["previews"]["3"]=={"win_probability":.51,"candidate_win_probability":None,"status":"news_unavailable"}
    assert payload["previews"]["5"]["win_probability"]==.45


@pytest.mark.parametrize("kind,ledger,mode",[
    ("opening","preopen","core_v2_preopen_research_baseline"),("intraday","core",None)
])
def test_live_capture_reconciles_real_ledger_horizons_without_mutating_core(tmp_path,kind,ledger,mode):
    from market.services.research_calendar import ResearchCalendarStore
    events=ResearchCalendarStore(tmp_path/"v3-calendar-observations.sqlite3")
    events.initialize()
    events.append_calendar({"exchange":"TWSE","year":2026,"source_url":"https://www.twse.com.tw/calendar",
                            "closed_dates":[],"fetched_at":CUTOFF.isoformat()},observed_at=CUTOFF)
    source_observation(tmp_path/"news-intelligence-v1.sqlite3")
    registry=ForecastRegistry(ledger_paths(tmp_path)[ledger])
    saved=registry.append(record(kind=kind,mode=mode))
    key=saved["forecast_id"]
    assert capture_forecast(tmp_path,ledger,saved,now=CUTOFF+timedelta(seconds=3))=="npa_recorded"
    origin={"sources_sha256":"a"*64,"settled_at":SETTLED.isoformat()}
    basis={"actual_open":2260} if kind=="opening" else {"strict_penetration":True,"true_execution_observed":False}
    registry.settle(key,"opening" if kind=="opening" else "touch",dict(origin,**basis))
    for h,day,ret in (("3","2026-12-09",.01),("5","2026-12-11",-.01)):
        registry.settle(key,h,dict(origin,entry_session="2026-12-07",exit_session=day,
                                   assumed_entry=2260,net_return=ret,win=ret>0))
    old=registry.path.read_bytes()
    result=reconcile(tmp_path,now=SETTLED+timedelta(minutes=1))
    assert old==registry.path.read_bytes()
    assert result["pairs"]==2 and result["fitted"]==0
    assert reconcile(tmp_path,now=SETTLED+timedelta(minutes=2))["new_outcomes"]==0
    status=study_status(store_path(tmp_path))
    assert status["forecasts"]==1 and status["settled_3"]==status["settled_5"]==1
    assert all(m["coefficients"] is None for m in status["models"])
    assert kind in status["models"][0]["scope"]
    assert "private test headline" not in str(status)


def test_five_minute_snapshot_with_no_core_probability_and_no_backfill(tmp_path):
    registry=ForecastRegistry(ledger_paths(tmp_path)["five_minute"])
    saved=registry.append(record(returns=False,mode="core_v2_5m_research"))
    assert capture_forecast(tmp_path,"five_minute",saved,now=CUTOFF+timedelta(minutes=1))=="npa_capture_window_elapsed"
    assert not store_path(tmp_path).exists()
    assert capture_forecast(tmp_path,"five_minute",saved,now=CUTOFF+timedelta(seconds=3))=="npa_recorded"
    assert study_status(store_path(tmp_path))["forecasts"]==1
    assert reconcile(tmp_path,now=SETTLED)["pairs"]==0


def test_broken_private_store_does_not_change_price_or_probability(tmp_path):
    registry=ForecastRegistry(ledger_paths(tmp_path)["core"])
    saved=registry.append(record(datetime.now(timezone.utc)-timedelta(seconds=4)))
    store_path(tmp_path).parent.mkdir(parents=True)
    store_path(tmp_path).write_text("invalid database")
    store=registry.path.read_bytes()
    assert try_capture_forecast(tmp_path,"core",saved)=="npa_record_unavailable"
    assert saved["forecast"]["reference_buy"]==2260
    assert saved["forecast"]["returns"]["3"]["win_probability"]==.51
    assert store==registry.path.read_bytes()
