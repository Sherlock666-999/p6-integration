"""Isolated contract checks, never real research training or performance."""
from copy import deepcopy
from datetime import datetime,timedelta,date
from decimal import Decimal
import pytest
from market.services.research_frozen_runtime import wrap_frozen_report,validate_frozen_runtime,predict_frozen_runtime,_sha
from market.services.research_absolute_labels import absolute_cash_target_contract,validate_research_cash_target
from market.services.research_target_contracts import validate_cash_target
from market.services.daily_forecast_research import FEATURE_NAMES
from market.services.research_total_return import TAIPEI
from tests.test_research_historical_qualification import profile,cash_inputs


def runtime():
    model=dict(means=[0]*7,scales=[1]*7,weights=[.1]*7,intercept=0)
    frozen=dict(frozen_at='2026-11-19T12:00:00+00:00',feature_names=list(FEATURE_NAMES),volume_excluded=True,
                logistic=model,ridge_return=deepcopy(model),ridge_adverse=deepcopy(model))
    parent=dict(schema='2330-reconstructed-price-cash-research-v1',model_id='2330-raw-logistic-probability-v1',
        horizon=3,trained_models=frozen,target_contract=absolute_cash_target_contract(profile()),probability_method='raw_probability',
        MODEL_TRAINABLE=True,BACKTEST_ELIGIBLE=False,FULLY_VALIDATED=False,servable=False,
        counts=dict(training=100,calibration=30),periods={k:dict(first='2025-01-01',last='2025-01-02') for k in ('training','validation','calibration','test')})
    return wrap_frozen_report(dict(artifact_kind='evaluation_report',status='research_only',horizon=3,report=parent,
        artifact_sha256=_sha(parent),manifest_sha256='a'*64),
        valid_from=datetime(2026,11,19,21,tzinfo=TAIPEI),expires_at=datetime(2026,11,27,tzinfo=TAIPEI))


def test_wrap_preserves_actual_fit_clock_and_masks_volume_for_inference():
    artifact=runtime();before=deepcopy(artifact);features=dict.fromkeys(FEATURE_NAMES,.2)
    first=predict_frozen_runtime(artifact,features=features,prediction_at=datetime(2026,11,20,20,tzinfo=TAIPEI))
    features['volume_ratio']=999999;features['volume_missing']=0
    second=predict_frozen_runtime(artifact,features=features,prediction_at=datetime(2026,11,20,20,tzinfo=TAIPEI))
    assert first==second and artifact==before
    assert first['calibrated_probability'] is None and first['servable'] is False
    assert artifact['trained_at']=='2026-11-19T12:00:00+00:00'


@pytest.mark.parametrize('field,value',[('probability_method','platt'),('feature_policy','all_volume'),('servable',True)])
def test_runtime_scope_and_probability_contract_are_not_relaxed(field,value):
    artifact=runtime();artifact[field]=value
    with pytest.raises(ValueError):validate_frozen_runtime(artifact)


def test_frozen_parent_hash_and_expired_cost_fail_closed():
    artifact=runtime();artifact['parent']['trained_models']['logistic']['weights'][0]=99
    with pytest.raises(ValueError):validate_frozen_runtime(artifact)
    with pytest.raises(ValueError,match='cost window expired'):
        predict_frozen_runtime(runtime(),features=dict.fromkeys(FEATURE_NAMES,0),prediction_at=datetime(2026,11,23,20,tzinfo=TAIPEI))


def test_absolute_dispatch_does_not_change_original_full_contract():
    target=runtime()['target_contract'];assert validate_research_cash_target(target)==target
    with pytest.raises(ValueError):validate_cash_target(target)


def test_fixed_challenger_wrapper_preserves_weights_without_2026_selection():
    artifact=runtime();parent=artifact['parent']
    parent.update(schema='2330-fixed-C1-finalist-v1',model_id='2330-strong-regularization-finalist-v1',
        confirmation_both_primary_metrics_improved=True,evaluated_2026=False)
    parent['counts']['calibration_diagnostic']=parent['counts'].pop('calibration')
    parent['trained_models'].update(training_parameters=dict(logistic_l2=5,ridge_l2=10),
        calibration_status='uncalibrated_raw_research_only')
    artifact['parent_artifact_sha256']=_sha(parent)
    validate_frozen_runtime(artifact)
    before=deepcopy(artifact)
    assert predict_frozen_runtime(artifact,features=dict.fromkeys(FEATURE_NAMES,0),
        prediction_at=datetime(2026,11,20,20,tzinfo=TAIPEI))['servable'] is False
    assert artifact==before
    for field,value in (('evaluated_2026',True),('confirmation_both_primary_metrics_improved',False)):
        bad=deepcopy(artifact);bad['parent'][field]=value;bad['parent_artifact_sha256']=_sha(bad['parent'])
        with pytest.raises(ValueError):validate_frozen_runtime(bad)
    parent['trained_models']['training_parameters']['logistic_l2']=6
    artifact['parent_artifact_sha256']=_sha(parent)
    with pytest.raises(ValueError):validate_frozen_runtime(artifact)


def test_absolute_outcome_uses_existing_append_only_store_and_exact_cash_core(tmp_path):
    from market.services.research_shadow_outcomes import ResearchShadowOutcomeStore
    from market.services.research_price_store import _utc
    from unittest.mock import Mock
    options=cash_inputs();cutoff=options.pop('label_as_of');signal=options['signal_date']
    shadow=Mock(path=tmp_path/'shadow.sqlite3')
    target=absolute_cash_target_contract(options['profile'])
    shadow.prediction_by_sha.return_value=dict(record=dict(exchange='TWSE',symbol='2330',horizon=3,signal_at=datetime.combine(signal,datetime.min.time(),TAIPEI).replace(hour=20).isoformat(),
        prediction_at=cutoff.isoformat(),model_id='isolated',model_version='test',target_contract=target))
    store=ResearchShadowOutcomeStore(tmp_path/'outcomes.sqlite3')
    first=store.settle(shadow,prediction_sha256='a'*64,label_options=options,as_of=cutoff,execute=True)
    second=store.settle(shadow,prediction_sha256='a'*64,label_options=options,as_of=cutoff,execute=True)
    assert first['changed'] and not second['changed']
    assert first['record']['prediction_target_compatibility']=='matched_absolute_cash_v1'
    assert first['record']['label']['label_version']=='short-absolute-net-return-raw-cash-v1'
    assert first['record']['eligible_for_target_matched_research_evaluation'] is True
    assert first['record']['servable'] is False
