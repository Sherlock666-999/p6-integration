from datetime import datetime,timezone
import pytest
from django.test import Client,override_settings
from market.services.research_observation_status import observation_status
from market.services.research_predictions import ResearchPredictionStore
from market.services.research_registry import ResearchRegistry


def test_empty_observation_read_is_pending_without_creating_database(tmp_path):
    result=observation_status(tmp_path,horizon=3,as_of=datetime.now(timezone.utc))
    assert result['prospective']==result['historical_replay']==[]
    assert result['first_natural_prediction_status']=='PENDING_OBSERVATION'
    assert not list(tmp_path.iterdir())


def test_report_replay_is_idempotent_and_cannot_be_mistaken_for_live(tmp_path):
    registry=ResearchRegistry(tmp_path/'registry.sqlite3');registry.initialize()
    signal=datetime(2026,1,5,12,tzinfo=timezone.utc)
    report=dict(probability_method='raw_probability',servable=False,target_contract={'isolated':True},
        predictions=[dict(historical_signal_at=signal.isoformat(),symbol='2330',raw_probability='.4',
            expected_conditional_net_return='.001',feature_input_sha256='a'*64,label_input_sha256='b'*64)])
    registry.register_report(model_id='2330-raw-logistic-probability-v1',version='v1',horizon=3,report=report,manifest={'isolated':True})
    store=ResearchPredictionStore(tmp_path/'v3-prediction-replays.sqlite3');store.initialize()
    opts=dict(model_id='2330-raw-logistic-probability-v1',version='v1',horizon=3,signal_at=signal)
    assert store.save_report_replay(registry,**opts)[0]
    assert not store.save_report_replay(registry,**opts)[0]
    before=store.path.read_bytes()
    result=observation_status(tmp_path,horizon=3,as_of=datetime.now(timezone.utc))
    assert result['first_natural_prediction_status']=='PENDING_OBSERVATION'
    row=result['historical_replay'][0]
    assert row['is_prospective_prediction'] is False and row['servable'] is False
    assert row['prediction_created_at']>row['signal_at']
    assert store.path.read_bytes()==before
    registry.register_report(model_id='engineering-fixture',version='v1',horizon=3,report=report,manifest={'isolated':True})
    store.save_report_replay(registry,**dict(opts,model_id='engineering-fixture'))
    assert len(observation_status(tmp_path,horizon=3,as_of=datetime.now(timezone.utc))['historical_replay'])==1


def test_observation_endpoint_is_separate_and_rejects_invalid_horizon(tmp_path):
    from market.middleware import _requests
    _requests.clear()
    with override_settings(V3_RESEARCH_ROOT=tmp_path):
        client=Client()
        assert client.get('/api/v3/research-observations/2330/?horizon=5d').status_code==200
        assert client.get('/api/v3/research-observations/2330/?horizon=6m').status_code==400
        assert client.get('/api/v3/research-observations/2603/').status_code==404
    _requests.clear()
    assert not list(tmp_path.iterdir())


def test_manual_prospective_record_does_not_prove_a_natural_scheduler_trigger(tmp_path,monkeypatch):
    from market.services.research_shadow import ResearchShadowStore
    store=ResearchShadowStore(tmp_path/'v3-prospective-predictions.sqlite3');store.initialize()
    # Reader classification fixture only; no model fit or claimed market result.
    record=dict(symbol='2330',exchange='TWSE',horizon=3,model_id='2330-raw-logistic-runtime-v1',
        model_version='isolated-manual-v1',mode='prospective_shadow',
        signal_at='2026-11-23T12:00:00+00:00',prediction_at='2026-11-23T12:00:51+00:00',
        output={'status':'research_only'},servable=False)
    monkeypatch.setattr(ResearchShadowStore,'history',lambda self,**kwargs:[dict(record=record,
        created_at=record['prediction_at'],record_sha256='a'*64)])
    before=store.path.read_bytes()
    result=observation_status(tmp_path,horizon=3,as_of=datetime(2026,11,24,tzinfo=timezone.utc))
    assert len(result['prospective'])==1
    assert result['first_natural_prediction_status']=='PENDING_OBSERVATION'
    assert result['first_prospective_prediction_status']=='OBSERVED'
    assert result['natural_trigger_provenance']=='not_recorded_in_prediction_archive'
    assert store.path.read_bytes()==before
