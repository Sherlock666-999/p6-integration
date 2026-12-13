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
    assert result["new_outcomes"]==2  # Neither the opening nor touch is a return.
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


def test_live_weighting_uses_confirmed_stories_not_reader_count(tmp_path):
    from market.services.core_v2_npa import live_weights
    import math
    path=tmp_path/"news-intelligence-v1.sqlite3"
    assert live_weights(path,"TWSE","2330",CUTOFF)["positive"] is None
    source_observation(path)
    result=live_weights(path,"TWSE","2330",CUTOFF)
    assert result["announcements"]==result["active_stories"]==1
    assert result["positive"]==pytest.approx(math.log1p(.5*.75*2**(-15/1440)))
    assert result["negative"]==0 and not result["applied_to_core"]
    assert live_weights(path,"TWSE","2330",CUTOFF-timedelta(minutes=10))["active_stories"]==0
    assert live_weights(path,"TWSE","2603",CUTOFF) is None


def test_attribution_separates_intercept_and_uses_only_the_bound_capture(tmp_path,monkeypatch):
    from market.services import core_v2_npa as study
    from market.services.npa_historical_shadow import SCHEMA as SHADOW_SCHEMA,manifest_path
    from market.services.news_probability_adjustment import STRUCTURED_FEATURE_CONTRACT,fingerprint,sigmoid,logit
    cutoff=CUTOFF.replace(hour=12,minute=0)
    base=record(cutoff,kind="opening")
    registry=ForecastRegistry(ledger_paths(tmp_path)["core"])
    saved=registry.append(base)
    model=dict(schema=SHADOW_SCHEMA,serving=False,feature_contract=STRUCTURED_FEATURE_CONTRACT,
               frozen_at=CUTOFF.isoformat(),kind="D",core_versions={"core":["frozen-core","fixed-calibration"]},
               groups={"evening/H3":[.4,0,0,.2,0,0,0],"evening/H5":[.4,0,0,-.2,0,0,0]})
    path=manifest_path(tmp_path,"D")
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(dict(model=model,sha256=fingerprint(model))))
    snapshot=dict(schema="npa-evidence-v1",feature_contract=STRUCTURED_FEATURE_CONTRACT,
                  market="TWSE",symbol="2330",coverage="usable",as_of=saved["data_cutoff"],events=[],
                  macro=[dict(metric="cpi_mom_pct",value=1.0,story_id="cpi",source_key="bls-cpi-research",
                              received_at=saved["data_cutoff"],confirmed_at=saved["data_cutoff"])])
    monkeypatch.setattr(study,"evidence_snapshot",lambda *_:snapshot)
    capture_forecast(tmp_path,"core",saved,now=cutoff+timedelta(seconds=4))
    result=study.opening_attribution(tmp_path,saved)
    h3,h5=result["horizons"].values()
    assert h3["intercept_only"]==pytest.approx(sigmoid(logit(.51)+.4))
    assert h3["feature_delta_pp"]==pytest.approx(100*(sigmoid(logit(.51)+.6)-h3["intercept_only"]))
    assert h5["feature_delta_pp"]<0 and h5["shadow"]>h5["core"]
    assert not result["servable"] and result["structured_stories"]==1
    assert study.opening_attribution(tmp_path,dict(saved,forecast_id="unknown")) is None
    path.write_text("{}")
    assert study.opening_attribution(tmp_path,saved) is None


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


def test_frozen_historical_shadow_matches_mature_outcomes_without_backfill(tmp_path):
    from market.services.npa_historical_shadow import SCHEMA as SHADOW_SCHEMA,manifest_path
    from market.services.news_probability_adjustment import STRUCTURED_FEATURE_CONTRACT,fingerprint
    from market.services.research_calendar import ResearchCalendarStore

    calendar=ResearchCalendarStore(tmp_path/"v3-calendar-observations.sqlite3")
    calendar.initialize()
    calendar.append_calendar({"exchange":"TWSE","year":2026,"source_url":"https://www.twse.com.tw/calendar",
        "closed_dates":[],"fetched_at":CUTOFF.isoformat()},observed_at=CUTOFF)
    model=dict(schema=SHADOW_SCHEMA,serving=False,feature_contract=STRUCTURED_FEATURE_CONTRACT,
               frozen_at=(CUTOFF-timedelta(minutes=10)).isoformat(),
               core_versions={"core":["frozen-core","fixed-calibration"]})
    for kind,coef in (("D",[.1,0,0,.2,.3,.4,.5]),("B0",[.25,.8])):
        item=dict(model,kind=kind,groups={"10:30/H3":coef,"10:30/H5":coef})
        path=manifest_path(tmp_path,kind)
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps({"model":item,"sha256":fingerprint(item)}))
    registry=ForecastRegistry(ledger_paths(tmp_path)["core"])
    saved=registry.append(record())
    before=registry.path.read_bytes()
    assert capture_forecast(tmp_path,"core",saved,now=CUTOFF+timedelta(seconds=4))=="npa_recorded"
    assert registry.path.read_bytes()==before
    summary=study_status(store_path(tmp_path))["historical_shadow"]
    captured=summary["latest"]["candidates"]
    assert captured["D"]["3"]["shadow"]==captured["D"]["3"]["core"]==.51
    assert captured["B0"]["3"]["shadow"]!=.51
    assert all(r["mature"]==0 for r in summary["groups"])
    ident=saved["forecast_id"]
    origin=dict(sources_sha256="a"*64,settled_at=SETTLED.isoformat())
    registry.settle(ident,"touch",dict(origin,strict_penetration=True))
    for h,day,ret in (("3","2026-12-09",.01),("5","2026-12-11",-.01)):
        registry.settle(ident,h,dict(origin,entry_session="2026-12-07",exit_session=day,
                                     assumed_entry=2260,net_return=ret,win=ret>0))
    assert reconcile(tmp_path,now=SETTLED+timedelta(minutes=1))["historical_shadow_matched"]==2
    assert reconcile(tmp_path,now=SETTLED+timedelta(minutes=2))["historical_shadow_matched"]==0
    summary=study_status(store_path(tmp_path))["historical_shadow"]
    assert not summary["serving"]
    assert len(summary["groups"])==4
    assert all(r["mature"]==1 and r["metrics"] for r in summary["groups"])


def test_historical_d_only_uses_confirmed_structured_features_and_frozen_scope(tmp_path):
    from market.services.npa_historical_shadow import SCHEMA as SHADOW_SCHEMA,capture,manifest_path
    from market.services.news_probability_adjustment import STRUCTURED_FEATURE_CONTRACT,Signal,fingerprint
    model=dict(schema=SHADOW_SCHEMA,kind="D",serving=False,feature_contract=STRUCTURED_FEATURE_CONTRACT,
               frozen_at=(CUTOFF-timedelta(seconds=5)).isoformat(),
               core_versions={"core":["frozen-core","fixed-calibration"]},groups={"10:30/H3":[0,0,0,1,0,0,0]})
    path=manifest_path(tmp_path,"D")
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"model":model,"sha256":fingerprint(model)}))
    rec={**record(),"data_cutoff":CUTOFF.isoformat()}
    signal=Signal(1,0,("direction","macro"),"example",(.5,0,0,0),("macro",))
    result=capture(tmp_path,"core",rec,signal,CUTOFF+timedelta(seconds=5))["D"]["3"]
    assert result["shadow"]>result["core"] and result["stories"]==("macro",)
    assert not capture(tmp_path,"core",dict(rec,model_version="other"),signal,CUTOFF+timedelta(seconds=5))
    assert not capture(tmp_path,"core",dict(rec,data_cutoff=(CUTOFF-timedelta(days=7)).isoformat()),
                       signal,CUTOFF)
