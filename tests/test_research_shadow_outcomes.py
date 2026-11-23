"""Synthetic isolated settlement fixtures; these are not actual shadow performance."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json

import pytest

from market.services.research_shadow import ResearchShadowStore
from market.services.research_shadow_outcomes import ResearchShadowOutcomeStore
from tests.test_research_short_labels import inputs


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)


@pytest.fixture
def system(tmp_path):
    shadow=ResearchShadowStore(tmp_path/'predictions.sqlite3');shadow.initialize()
    signal='2026-11-13T12:00:00.000000+00:00'
    inferred='2026-11-13T12:00:01.000000+00:00'
    record=dict(exchange='TWSE',symbol='2330',model_id='isolated',model_version='v1',horizon=3,
        signal_at=signal,prediction_at=inferred,mode='prospective_shadow',servable=False,
        validation_status='research_only',output=dict(probability='0.5',expected_net_return='0.001'),
        model_artifact_sha256='a'*64,model_manifest_sha256='b'*64,feature_sha256='c'*64,
        input_sha256='d'*64,control_event_sha256='e'*64,source_cutoff=signal)
    raw=canonical(record);digest=hashlib.sha256(raw.encode()).hexdigest()
    with shadow._connect('rw') as connection:
        connection.execute('''INSERT INTO research_shadow_prediction
          (exchange,symbol,model_id,model_version,horizon,signal_at,record_json,record_sha256,created_at)
          VALUES (?,?,?,?,?,?,?,?,?)''',('TWSE','2330','isolated','v1',3,signal,raw,digest,inferred))
    outcomes=ResearchShadowOutcomeStore(tmp_path/'outcomes.sqlite3')
    options=inputs();options.pop('label_as_of')
    return shadow,outcomes,digest,options


def settle(system,**kwargs):
    shadow,outcomes,digest,options=system
    return outcomes.settle(shadow,prediction_sha256=digest,label_options=options,**kwargs)


def test_dry_run_has_no_archive_side_effect_and_declares_cost_mismatch(system):
    result=settle(system)
    assert result['mode']=='dry_run' and result['changed'] is False
    assert result['record']['status']=='settled_research'
    assert result['record']['label_win']==1
    assert not system[1].path.exists()
    assert result['record']['eligible_for_model_calibration'] is False
    assert result['record']['prediction_target_compatibility']=='not_verified'
    assert result['record']['servable'] is False


def test_duplicate_execution_is_immutable_and_reuses_first_computation(system):
    first=settle(system,execute=True)
    again=settle(system,execute=True)
    assert first['changed'] is True and again['changed'] is False
    assert first['record']==again['record']
    assert len(system[1].history())==1
    assert first['record']['prediction_sha256']==system[2]
    assert Decimal(first['record']['label']['net_total_return'])>0
    label=first['record']['label']
    assert label['execution_cashflows']['buy']['fee']=='143'
    assert label['execution_cashflows']['sell']['fee']=='144'
    assert label['execution_cashflows']['sell']['tax']=='303'
    assert Decimal(label['execution_cashflows']['buy']['execution_price'])==100
    assert label['label_start_at']=='2026-11-16T01:00:00.000000+00:00'
    assert label['label_end_at']=='2026-11-18T05:30:00.000000+00:00'


def test_immature_and_missing_prices_are_not_zero_or_losses(system):
    when=datetime(2026,11,16,12,tzinfo=timezone.utc)
    pending=settle(system,as_of=when,execute=True)['record']
    assert pending['status']=='pending_maturity' and pending['label_win'] is None
    system[3]['stock_bars']=[]
    blocked=settle(system,execute=True)['record']
    assert blocked['status']=='blocked_data' and blocked['label_win'] is None
    assert blocked['label']['net_total_return'] is None
    assert len(system[1].history())==2


def test_correction_appends_revision_without_overwriting_original(system):
    first=settle(system,execute=True)['record']
    from dataclasses import replace
    system[3]['profile']=replace(system[3]['profile'],version='cost-v2',slippage_bps=Decimal('30'))
    revised=settle(system,execute=True)['record']
    assert revised['settlement_key']!=first['settlement_key']
    assert revised['label']['net_total_return']!=first['label']['net_total_return']
    history=system[1].history()
    assert len(history)==2 and history[-1]['record']==first
    assert revised['label']['cost_profile_version']=='cost-v2'


@pytest.mark.parametrize('same_clock',[False,True])
def test_same_inputs_restored_after_withdrawal_become_a_new_effective_revision(system,monkeypatch,same_clock):
    if same_clock:
        fixed=datetime.now(timezone.utc)
        class ClockType(type):
            def __instancecheck__(cls,value):return isinstance(value,datetime)
        class Clock(datetime,metaclass=ClockType):
            @classmethod
            def now(cls,tz=None):return fixed.astimezone(tz) if tz else fixed.replace(tzinfo=None)
        monkeypatch.setattr('market.services.research_shadow_outcomes.datetime',Clock)
    first=settle(system,execute=True)
    bars=system[3]['stock_bars'];system[3]['stock_bars']=[]
    withdrawn=settle(system,execute=True)
    assert withdrawn['record']['status']=='blocked_data'
    system[3]['stock_bars']=bars
    restored=settle(system,execute=True)
    assert restored['changed'] is True and restored['record']['status']=='settled_research'
    assert restored['record']['evidence_key']==first['record']['evidence_key']
    assert restored['record']['settlement_key']!=first['record']['settlement_key']
    assert restored['record']['previous_settlement_key']==withdrawn['record']['settlement_key']
    assert len(system[1].history())==3
    assert [item['record']['revision'] for item in system[1].history()]==[3,2,1]
    assert settle(system,execute=True)['changed'] is False


def test_legacy_settlement_is_reused_without_rewriting_existing_rows(system):
    first=settle(system,execute=True)['record']
    legacy=dict(first,settlement_key=first['evidence_key'])
    del legacy['evidence_key'];del legacy['previous_settlement_key'];del legacy['revision']
    raw=canonical(legacy)
    with system[1]._connect('rw') as connection:
        connection.execute('UPDATE research_shadow_outcome SET settlement_key=?,record_json=?,record_sha256=?',
            (legacy['settlement_key'],raw,hashlib.sha256(raw.encode()).hexdigest()))
    again=settle(system,execute=True)
    assert again['changed'] is False and again['record']==legacy
    assert len(system[1].history())==1


@pytest.mark.parametrize('field,value',[('symbol','2618'),('exchange','TPEX'),('horizon_sessions',5)])
def test_inputs_cannot_be_settled_for_another_prediction(system,field,value):
    system[3][field]=value
    with pytest.raises(ValueError,match='identity'):
        settle(system,execute=True)
    assert not system[1].path.exists()


def test_past_or_future_observation_cutoff_cannot_backdate_computation(system):
    with pytest.raises(ValueError,match='cutoff'):
        settle(system,as_of=datetime(2026,11,13,11,tzinfo=timezone.utc))
    with pytest.raises(ValueError,match='cutoff'):
        settle(system,as_of=datetime.now(timezone.utc)+timedelta(days=1))
    system[3]['label_as_of']=datetime(2026,11,16,12,tzinfo=timezone.utc)
    # Caller cannot conceal a conflicting cutoff inside label inputs.
    with pytest.raises(ValueError,match='cutoff'):
        settle(system)


def test_historical_replay_or_corrupted_prediction_is_not_prospective(system):
    shadow=system[0]
    with shadow._connect('rw') as connection:
        connection.execute("UPDATE research_shadow_prediction SET record_json='{}'")
    with pytest.raises(ValueError,match='integrity'):
        settle(system,execute=True)
    assert not system[1].path.exists()


@pytest.mark.parametrize('damage',['historical_mode','late_inference','column_identity','wrong_horizon'])
def test_recomputed_hash_does_not_bypass_prospective_metadata_checks(system,damage):
    shadow,outcomes,digest,options=system
    with shadow._connect('rw') as connection:
        record=json.loads(connection.execute('SELECT record_json FROM research_shadow_prediction').fetchone()[0])
        if damage=='historical_mode': record['mode']='historical_replay'
        elif damage=='late_inference': record['prediction_at']='2026-11-13T12:10:00.000000+00:00'
        elif damage=='wrong_horizon': record['horizon']=True
        raw=canonical(record);new_digest=hashlib.sha256(raw.encode()).hexdigest()
        connection.execute('UPDATE research_shadow_prediction SET record_json=?,record_sha256=?,created_at=?',
                           (raw,new_digest,record['prediction_at']))
        if damage=='column_identity': connection.execute("UPDATE research_shadow_prediction SET symbol='2618'")
    with pytest.raises(ValueError):
        outcomes.settle(shadow,prediction_sha256=new_digest,label_options=options,execute=True)
    assert not outcomes.path.exists()


def test_outcomes_cannot_share_the_prediction_archive(system):
    system=(system[0],ResearchShadowOutcomeStore(system[0].path),system[2],system[3])
    with pytest.raises(ValueError,match='separate'):
        settle(system,execute=True)


def test_tampering_with_saved_outcome_is_detected(system):
    settle(system,execute=True)
    with system[1]._connect('rw') as connection:
        connection.execute("UPDATE research_shadow_outcome SET record_json='{}'")
    with pytest.raises(ValueError,match='integrity'):
        system[1].history()


def test_concurrent_same_inputs_only_append_once(system):
    from concurrent.futures import ThreadPoolExecutor
    # Schema creation is an explicit one-time setup for concurrent workers.
    system[1].initialize()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:settle(system,execute=True),range(2)))
    assert sum(item['changed'] for item in results)==1
    assert len(system[1].history())==1


@pytest.mark.parametrize('cutoff',[False,True,0,'2026-11-20',datetime(2026,11,20)])
def test_invalid_cutoff_is_not_silently_treated_as_now(system,cutoff):
    with pytest.raises(ValueError,match='timezone'):
        settle(system,as_of=cutoff)
    assert not system[1].path.exists()


@pytest.mark.parametrize('closing',['100','99'])
def test_zero_and_negative_realized_net_returns_are_nonwins(system,closing):
    from dataclasses import replace
    options=system[3]
    options['profile']=replace(options['profile'],commission_rate=Decimal('0'),
                               minimum_fee=Decimal('0'),sell_tax_rate=Decimal('0'))
    options['stock_bars']=[replace(bar,close=Decimal(closing)) for bar in options['stock_bars']]
    result=settle(system)['record']
    assert result['status']=='settled_research' and result['label_win']==0
    assert Decimal(result['label']['net_total_return'])<=0


@pytest.mark.parametrize('matching',[True,False])
def test_target_match_permits_research_comparison_without_claiming_calibration(system,matching):
    from dataclasses import replace
    from market.services.research_target_contracts import cash_target_contract
    shadow,outcomes,_,options=system
    profile=options['profile'] if matching else replace(options['profile'],version='another-policy')
    with shadow._connect('rw') as connection:
        record=json.loads(connection.execute('SELECT record_json FROM research_shadow_prediction').fetchone()[0])
        record['target_contract']=cash_target_contract(profile)
        raw=canonical(record);digest=hashlib.sha256(raw.encode()).hexdigest()
        connection.execute('UPDATE research_shadow_prediction SET record_json=?,record_sha256=?',(raw,digest))
    result=outcomes.settle(shadow,prediction_sha256=digest,label_options=options)['record']
    assert result['eligible_for_target_matched_research_evaluation'] is matching
    assert result['eligible_for_model_calibration'] is False
    assert result['servable'] is False and result['research_only'] is True
