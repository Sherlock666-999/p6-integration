"""Isolated synthetic monitoring fixtures; never a real model performance report."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
from decimal import Decimal
import json,hashlib,math
import pytest
from market.services.research_prospective_monitor import descriptive_metrics,prospective_monitor
from market.services.research_registry import ResearchRegistry
from market.services.research_shadow import ResearchShadowStore
from market.services.research_shadow_outcomes import ResearchShadowOutcomeStore
from market.services.research_frozen_runtime import _sha,validate_frozen_runtime
from market.services.research_price_store import _utc
from tests.test_research_frozen_runtime import runtime

NOW=datetime(2026,11,23,14,tzinfo=timezone.utc)

def put_outcome(store,record):
    raw=json.dumps(record,sort_keys=True,separators=(',',':'))
    with store._connect('rw') as c:
        c.execute('''INSERT INTO research_shadow_outcome(prediction_sha256,settlement_key,status,computed_at,as_of,record_json,record_sha256)
            VALUES(?,?,?,?,?,?,?)''',(record['prediction_sha256'],record['settlement_key'],record['status'],record['computed_at'],record['as_of'],raw,hashlib.sha256(raw.encode()).hexdigest()))

@pytest.fixture
def retained(tmp_path,monkeypatch):
    class RegistryClock(datetime):
        @classmethod
        def now(cls,tz=None):return datetime(2026,11,15,13,tzinfo=timezone.utc).astimezone(tz)
    monkeypatch.setattr('market.services.research_registry.datetime',RegistryClock)
    identity=dict(model_id='2330-raw-logistic-runtime-v1',version='isolated-monitor-v1',horizon=3)
    (tmp_path/'v3-daily-prediction-twse.json').write_text(json.dumps(dict(exchange='TWSE',symbols=['2330'],models=[identity])))
    artifact=runtime();artifact['parent']['trained_models']['frozen_at']='2026-11-15T12:00:00+00:00'
    artifact['trained_at']=artifact['parent']['trained_models']['frozen_at'];artifact['valid_from']='2026-11-16T00:00:00+00:00'
    artifact['parent_artifact_sha256']=_sha(artifact['parent']);validate_frozen_runtime(artifact)
    registry=ResearchRegistry(tmp_path/'v3-model-registry.sqlite3')
    registry.initialize()
    registry.register_shadow_model(**identity,artifact=artifact,manifest=dict(scope='isolated synthetic monitoring test'))
    run=registry.status()[0]
    predictions=ResearchShadowStore(tmp_path/'v3-prospective-predictions.sqlite3');predictions.initialize()
    signal='2026-11-16T12:00:00.000000+00:00'
    record=dict(exchange='TWSE',symbol='2330',model_id=identity['model_id'],model_version=identity['version'],horizon=3,
        signal_at=signal,prediction_at=signal,mode='prospective_shadow',validation_status='research_only',servable=False,
        model_artifact_sha256=run['artifact_sha256'],model_manifest_sha256=run['manifest_sha256'],target_contract=artifact['target_contract'],
        output=dict(raw_probability='0.5'))
    raw=json.dumps(record,sort_keys=True,separators=(',',':'));checksum=hashlib.sha256(raw.encode()).hexdigest()
    with predictions._connect('rw') as c:
        c.execute('''INSERT INTO research_shadow_prediction(exchange,symbol,model_id,model_version,horizon,signal_at,record_json,record_sha256,created_at)
            VALUES(?,?,?,?,?,?,?,?,?)''',('TWSE','2330',identity['model_id'],identity['version'],3,signal,raw,checksum,signal))
    store=ResearchShadowOutcomeStore(tmp_path/'v3-shadow-outcomes.sqlite3');store.initialize()
    outcome=dict(schema='prospective-outcome-v1',servable=False,prediction_sha256=checksum,settlement_key='isolated-1',
        status='settled_research',computed_at=_utc(NOW-timedelta(hours=1)),as_of=_utc(NOW-timedelta(hours=1)),
        label=dict(status='ready_research_label',label_version='short-absolute-net-return-raw-cash-v1',
            available_at=_utc(NOW-timedelta(hours=2)),label_end_at='2026-11-19T05:30:00+00:00',net_total_return='0.01'),
        label_win=1,prediction_target_compatibility='matched_absolute_cash_v1',eligible_for_target_matched_research_evaluation=True,
        **{k:record[k] for k in ('exchange','symbol','model_id','model_version','horizon','signal_at','prediction_at')})
    put_outcome(store,outcome)
    return tmp_path,store,outcome

def test_metrics_are_independently_checkable_and_not_release_evidence():
    rows=[dict(probability=.5,win=1,net_return=Decimal('.01')),dict(probability=.5,win=0,net_return=Decimal('-.02'))]
    value=descriptive_metrics(rows)
    assert value['metrics']['brier']==.25 and value['metrics']['logloss']==pytest.approx(math.log(2))
    assert Decimal(value['metrics']['mean_conditional_net_return'])==Decimal('-.005')
    assert value['trading_advantage_verified'] is False and value['dependency_adjusted_interval'] is None
    assert descriptive_metrics([])['metrics'] is None
    assert descriptive_metrics([])['reliability'] is None
    for bad in (dict(rows[0],win=True),dict(rows[0],probability=float('nan')),dict(rows[0],win=0)):
        with pytest.raises(ValueError):descriptive_metrics([bad])

def test_reliability_uses_fixed_not_overlapping_bins_with_missing_rates():
    rows=[dict(probability=p,win=y,net_return=Decimal(1 if y else -1))
          for p,y in ((0,0),(.0999,1),(.1,1),(.3,0),(.9,1),(1,1))]
    value=descriptive_metrics(rows)
    reliability=value['reliability']
    bins=reliability['bins']
    assert [item['n'] for item in bins]==[2,1,0,1,0,0,0,0,0,2]
    assert bins[0]['mean_raw_probability']==pytest.approx(.04995)
    assert bins[0]['observed_positive_fraction']==.5
    assert bins[2]['mean_raw_probability'] is None and bins[2]['observed_positive_fraction'] is None
    assert bins[9]['upper_inclusive'] is True and bins[8]['upper_inclusive'] is False
    assert reliability['frozen_reference_status']=='not_verified'
    assert value['calibration_drift_verified'] is False


def test_exact_identity_matched_mature_outcome_only(retained):
    root,store,outcome=retained
    result=prospective_monitor(root,as_of=NOW)
    assert result['status']=='observed_research_status'
    assert result['models'][0]['diagnostics']['n']==1
    assert result['models'][0]['diagnostics']['reliability']['bins'][5]['n']==1
    assert result['models'][0]['metrics']['brier']==.25 and result['fit_calls']==0 and result['servable'] is False
    # A later verified withdrawal wins over the earlier ready outcome; no score survives.
    revised=deepcopy(outcome);revised.update(settlement_key='isolated-2',computed_at=_utc(NOW),status='blocked_data')
    put_outcome(store,revised)
    row=prospective_monitor(root,as_of=NOW)['models'][0]
    assert row['blocked']==1 and row['metrics'] is None
    assert row['diagnostics']['reliability'] is None
    assert prospective_monitor(root,as_of=NOW-timedelta(minutes=30))['models'][0]['diagnostics']['n']==1

@pytest.mark.parametrize('change',[
    dict(eligible_for_target_matched_research_evaluation=False),dict(observation_mode='historical_replay'),
    dict(prediction_target_compatibility='not_verified'),dict(model_version='other-version')])
def test_replay_or_mismatched_result_is_not_calibration_evidence(retained,change):
    root,store,outcome=retained
    newer=deepcopy(outcome);newer.update(change,settlement_key='isolated-2',computed_at=_utc(NOW))
    put_outcome(store,newer)
    row=prospective_monitor(root,as_of=NOW)['models'][0]
    assert row['target_or_evidence_mismatch']==1 and row['metrics'] is None
    assert row['diagnostics']['reliability'] is None

def test_missing_archive_and_expired_runtime_are_explicit(retained):
    root,store,outcome=retained
    assert prospective_monitor(root,as_of=NOW+timedelta(days=10))['models'][0]['status']=='expired'
    assert 'runtime_expired' in prospective_monitor(root,as_of=NOW+timedelta(days=10))['alerts']
    assert prospective_monitor(root/'nonexistent',as_of=NOW)['status']=='not_configured'


def test_future_maturity_and_future_result_revision_are_not_scored(retained):
    root,store,outcome=retained
    revised=deepcopy(outcome);revised.update(settlement_key='isolated-2',computed_at=_utc(NOW))
    revised['label']['label_end_at']=_utc(NOW+timedelta(days=1))
    put_outcome(store,revised)
    row=prospective_monitor(root,as_of=NOW)['models'][0]
    assert row['metrics'] is None and row['target_or_evidence_mismatch']==1
    future=deepcopy(outcome);future.update(settlement_key='isolated-3',computed_at=_utc(NOW+timedelta(hours=1)))
    put_outcome(store,future)
    assert prospective_monitor(root,as_of=NOW)['models'][0]['metrics'] is None


def test_late_old_cutoff_cannot_override_a_newer_withdrawal_in_monitor_or_ui(retained):
    from market.services.research_observation_status import observation_status
    root,store,outcome=retained
    withdrawn=deepcopy(outcome)
    withdrawn.update(settlement_key='withdrawn',status='blocked_data',
        as_of=_utc(NOW-timedelta(minutes=20)),computed_at=_utc(NOW-timedelta(minutes=10)))
    put_outcome(store,withdrawn)
    late=deepcopy(outcome);late.update(settlement_key='late-old-cutoff',computed_at=_utc(NOW))
    put_outcome(store,late)
    row=prospective_monitor(root,as_of=NOW)['models'][0]
    assert row['blocked']==1 and row['metrics'] is None
    ui=observation_status(root,horizon=3,as_of=NOW)
    assert ui['prospective'][0]['result_status']=='blocked_data'
    assert ui['first_natural_mature_result_status']=='PENDING_OBSERVATION'


def test_equal_timestamps_use_recorded_revision_for_withdrawal_and_recovery(retained):
    from market.services.research_observation_status import observation_status
    root,store,outcome=retained
    first=deepcopy(outcome)
    first.update(settlement_key='ready-revision-1',as_of=_utc(NOW),computed_at=_utc(NOW),revision=1)
    put_outcome(store,first)
    withdrawn=deepcopy(first);withdrawn.update(settlement_key='blocked-revision-2',status='blocked_data',revision=2)
    put_outcome(store,withdrawn)
    assert prospective_monitor(root,as_of=NOW)['models'][0]['metrics'] is None
    assert observation_status(root,horizon=3,as_of=NOW)['prospective'][0]['result_status']=='blocked_data'
    restored=deepcopy(first);restored.update(settlement_key='restored-revision-3',revision=3)
    put_outcome(store,restored)
    assert prospective_monitor(root,as_of=NOW)['models'][0]['diagnostics']['n']==1
    assert observation_status(root,horizon=3,as_of=NOW)['prospective'][0]['result_status']=='settled_research'


def test_weekly_report_preserves_descriptive_reliability_without_calling_drift(retained):
    from io import StringIO
    from django.core.management import call_command
    root,_,_=retained
    # Use the actual report CLI and its file output. The clock fixture is
    # historical, but all populated rows and artifacts are isolated test data.
    stdout=StringIO()
    call_command('report_research_weekly',root=root,execute=True,stdout=stdout)
    receipt=json.loads(stdout.getvalue())
    saved=json.loads((root/'v3-weekly-monitor'/receipt['report_file']).read_text(encoding='utf-8'))['report']
    row=saved['prospective_diagnostics']['models'][0]
    assert row['diagnostics']['reliability']['bins'][5]['n']==1
    assert saved['calibration_drift']['status']=='not_evaluated'
    assert saved['calibration_drift']['statistical_drift_verified'] is False
    assert saved['production_predictions_enabled'] is False and saved['servable'] is False
