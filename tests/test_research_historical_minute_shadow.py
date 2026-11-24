"""Isolated minute proxy forward records; never real market observations."""
from datetime import datetime,time,timedelta,timezone
from pathlib import Path
import pytest

from market.services import research_historical_minute_shadow as shadow
from market.services import research_historical_minute_settlement as settlement
from market.services.research_historical_minute_bootstrap import KIND,MODEL_ID,REGISTRY,SCHEMA
from market.services.research_intraday_inputs import FEATURE_NAMES
from market.services.research_registry import ResearchRegistry
from market.services.research_price_store import _utc
from market.services.research_shadow_models import sha
from market.services.research_total_return import TAIPEI


def register(root):
    registry=ResearchRegistry(root/REGISTRY)
    registry.initialize()
    manifest=dict(since='2026-01-01',until='2026-02-01')
    version=sha(manifest)
    artifact=dict(schema=SCHEMA,model_id=MODEL_ID,version=version,horizon=3,
        trained_at=_utc(datetime.now(timezone.utc)-timedelta(days=20)),
        feature_names=list(FEATURE_NAMES),target=shadow.TARGET,
        historical_reconstruction=True,research_only=True,servable=False,
        historical_pit_certified=False,probability_calibrated=False,predictive_edge_verified=False,
        broker_fills_verified=False,independent_blind_oos_verified=False,
        means=[0.0]*6,scales=[1.0]*6,logistic=[0.0]*7,ridge_return=[0.0]*7,
        holdout=dict(rows=15,brier=.3,baseline_brier=.25,logloss=.8,baseline_logloss=.7,
                     rmse=.04,baseline_rmse=.03,classification_accuracy=.5))
    registry._register(model_id=MODEL_ID,version=version,horizon=3,report=artifact,manifest=manifest,kind=KIND)
    return version,artifact


def test_read_only_historical_status_separates_baseline_and_forward(tmp_path):
    assert shadow.status(tmp_path,horizon=3,as_of=datetime.now(timezone.utc))['models']==[]
    assert not list(tmp_path.iterdir())
    version,artifact=register(tmp_path)
    before=(tmp_path/REGISTRY).read_bytes()
    data=shadow.status(tmp_path,horizon=3,as_of=datetime.now(timezone.utc))
    assert data['models'][0]['version']==version
    assert not data['models'][0]['beats_baselines']
    assert data['forward_scores']==[] and data['servable'] is False
    assert (tmp_path/REGISTRY).read_bytes()==before
    assert not (tmp_path/shadow.ARCHIVE).exists()
    assert shadow.score_model(artifact,{key:0 for key in FEATURE_NAMES})==dict(
        raw_proxy_probability=.5,historical_cost_scenario_return_score=0.0)


def test_explicit_current_signal_write_idempotency_and_proxy_outcome_revisions(tmp_path,monkeypatch):
    version,artifact=register(tmp_path)
    # Synthetic clock/model/input boundary; original receipt lineage is tested
    # independently by the M1 suite. This does not certify real observations.
    signal=datetime.combine((datetime.now(TAIPEI)-timedelta(days=10)).date(),time(10,30),TAIPEI)
    actual=signal+timedelta(seconds=10)
    run=ResearchRegistry(tmp_path/REGISTRY).status()[0]
    run['created_at']=_utc(signal-timedelta(days=1))
    monkeypatch.setattr(shadow,'registered',lambda root,as_of:{(3,version):(run,artifact)})
    feature_file=tmp_path/'v3-intraday-feature-observations.sqlite3'
    feature_file.touch()
    source_cutoff=_utc(signal-timedelta(seconds=20))
    features={name:0 for name in FEATURE_NAMES}
    payload=dict(provenance={'source':shadow.ORIGINAL_SOURCE},input_sha256='a'*64,
        source_cutoff=source_cutoff,prediction_at=_utc(signal),features=features)
    snapshot=dict(features=payload,input_sha256='a'*64,feature_sha256='b'*64,
        source_cutoff=source_cutoff,created_at=_utc(signal+timedelta(seconds=2)))
    monkeypatch.setattr(shadow.ResearchFeatureStore,'load_feature',lambda *a,**k:snapshot)
    checked=[]
    monkeypatch.setattr(shadow,'validate_intraday_input',lambda *a,**k:checked.append(k['receipt_root']))
    opts=dict(horizon=3,version=version,signal_at=signal,clock=lambda:actual)
    assert shadow.run_score(tmp_path,**opts)['status']=='ready_research_score'
    assert not (tmp_path/shadow.ARCHIVE).exists()
    first=shadow.run_score(tmp_path,**opts,execute=True)
    assert first['inserted']==1 and first['record']['created_at']==_utc(actual)
    again=shadow.run_score(tmp_path,**opts,execute=True)
    assert again['status']=='existing_research_score' and again['inserted']==0
    assert checked
    late=shadow.run_score(tmp_path,**dict(opts,clock=lambda:signal+timedelta(minutes=1)),execute=True)
    assert late['status']=='outside_live_window' and late['inserted']==0
    assert len(shadow.read_scores(tmp_path,horizon=3,as_of=actual))==1
    outcome=dict(status='settled_price_only_proxy',net_proxy_return='0.01',label_win=1,
                 research_only=True,servable=False,broker_fills_verified=False,missing=[])
    monkeypatch.setattr(settlement,'evaluate',lambda *a:outcome)
    assert settlement.run_settlement(tmp_path,execute=True)['inserted']==1
    assert settlement.run_settlement(tmp_path,execute=True)['inserted']==0
    shown=shadow.status(tmp_path,horizon=3,as_of=datetime.now(timezone.utc))
    assert shown['forward_scores'][0]['outcome']['net_proxy_return']=='0.01'
    blocked=dict(outcome,status='blocked_data',net_proxy_return=None,label_win=None,missing=['withdrawn'])
    monkeypatch.setattr(settlement,'evaluate',lambda *a:blocked)
    assert settlement.run_settlement(tmp_path,execute=True)['inserted']==1
    shown=shadow.status(tmp_path,horizon=3,as_of=datetime.now(timezone.utc))
    assert shown['forward_scores'][0]['outcome']['net_proxy_return'] is None


def test_late_and_missing_inputs_never_make_scores(tmp_path):
    signal=datetime.combine((datetime.now(TAIPEI)-timedelta(days=3)).date(),time(11,30),TAIPEI)
    missing=shadow.run_score(tmp_path,horizon=3,version='a'*64,signal_at=signal,
                              clock=lambda:signal+timedelta(seconds=10),execute=True)
    assert missing['status']=='blocked_data' and not list(tmp_path.iterdir())
    late=shadow.run_score(tmp_path,horizon=3,version='a'*64,signal_at=signal,
                          clock=lambda:signal+timedelta(minutes=2),execute=True)
    assert late['status']=='outside_live_window' and not list(tmp_path.iterdir())
