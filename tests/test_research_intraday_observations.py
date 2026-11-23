"""Isolated, synthetic end-to-end M1 archives; no real model/market claims."""
from copy import deepcopy
from datetime import datetime,time,timedelta
from decimal import Decimal as D
import json
import pytest
from market.services.research_price_store import ResearchPriceStore,PriceObservation,_utc
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_features import ResearchFeatureStore
from market.services.research_corporate_actions import ResearchActionStore,ActionCoverage
from market.services.research_return_evidence import ResearchReturnEvidenceStore,SessionConstraint
from market.services.research_intraday_inputs import build_intraday_input,validate_intraday_input,FEATURE_VERSION
from market.services.research_intraday_observations import ResearchIntradayObservationStore,intraday_target
from market.services.research_intraday_dataset import build_intraday_cash_dataset
from market.services.research_2330_capital import COMPOSITE_SOURCE
from market.services.research_2330_tradability import SOURCE as CONSTRAINT_SOURCE
from market.services.research_total_return import TAIPEI
from tests.test_research_intraday_labels import inputs,receipt


@pytest.fixture
def cohort(tmp_path,monkeypatch):
    data=inputs();signal=data['signal_at'];seen=data['label_as_of'];now=seen+timedelta(minutes=1)
    minutes=ResearchPriceStore(tmp_path/'v3-cached-minute-observations.sqlite3');minutes.initialize()
    calendar=ResearchCalendarStore(tmp_path/'v3-calendar-observations.sqlite3');calendar.initialize()
    prior=signal-timedelta(days=300)
    calendar.append_calendar(dict(exchange='TWSE',year=2026,closed_dates=[],
        source_url='https://www.twse.com.tw/synthetic-isolated-calendar',fetched_at=_utc(prior)),observed_at=prior)
    days=[];day=signal.date()
    while len(days)<11:
        if day.weekday()<5:days.append(day)
        day-=timedelta(days=1)
    observations=[]
    from market.services.research_minute_cache import SOURCE
    from tests.intraday_receipt_helpers import archive_packet
    for day in reversed(days):
        payload=json.loads(receipt(day).body)
        packets=[(payload['data'],datetime.combine(day,time(15),TAIPEI))]
        if day==signal.date():packets.insert(0,([r for r in payload['data'] if datetime.fromisoformat(r['date']).time()<time(10,29)],datetime.combine(day,time(10,29,5),TAIPEI)))
        for packet,received in packets:
            digest=archive_packet(tmp_path,packet,received)
            for r in packet:
                start=datetime.fromisoformat(r['date']);end=start+timedelta(minutes=1)
                observations.append(PriceObservation('TWSE','2330','1m',SOURCE,start,end,received,received,digest,
                    *[D(r[k]) for k in ('open','high','low','close')],r['volume']*1000))
    minutes.append(observations)
    payload=build_intraday_input(minutes,calendar,signal_at=signal,receipt_root=tmp_path);assert validate_intraday_input(payload,receipt_root=tmp_path)
    features=ResearchFeatureStore(tmp_path/'v3-intraday-feature-observations.sqlite3');features.initialize()
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):return data['actual_signal_at'].astimezone(tz)
    with monkeypatch.context() as patch:
        patch.setattr('market.services.research_features.datetime',Clock)
        features.save_feature(exchange='TWSE',symbol='2330',prediction_at=signal,feature_version=FEATURE_VERSION,
            input_sha256=payload['input_sha256'],source_cutoff=datetime.fromisoformat(payload['source_cutoff']),features=payload)
    prices=ResearchPriceStore(tmp_path/'v3-cached-price-observations.sqlite3');prices.initialize()
    daily=[PriceObservation('TWSE','2330','D','TWSE_MI_INDEX_ALLBUT0999',datetime.combine(b.trade_date,time(9),TAIPEI),
        datetime.combine(b.trade_date,time(13,30),TAIPEI),b.available_at,b.available_at,'isolated-v1',
        b.open,b.high,b.low,b.close,b.volume_shares) for b in data['stock_bars']]
    prices.append(daily)
    actions=ResearchActionStore(tmp_path/'v3-corporate-actions.sqlite3');actions.initialize()
    actions.append_actions(coverages=[ActionCoverage('TWSE','2330',COMPOSITE_SOURCE,data['sessions'][0],data['sessions'][-1],
        True,'a'*64,seen,seen,'isolated-complete-v1')])
    evidence=ResearchReturnEvidenceStore(tmp_path/'v3-return-evidence.sqlite3');evidence.initialize()
    evidence.append_evidence([SessionConstraint('TWSE','2330',CONSTRAINT_SOURCE,b.trade_date,'isolated-v1',seen,seen,
        'https://www.twse.com.tw/synthetic-isolated-constraint','c'*64,'isolated synthetic evidence, not actual trading history',
        True,b.limit_down,b.limit_up) for b in data['stock_bars']])
    store=ResearchIntradayObservationStore(tmp_path/'v3-intraday-cash-observations.sqlite3')
    return dict(root=tmp_path,data=data,now=now,minutes=minutes,calendar=calendar,features=features,
        prices=prices,daily=daily,actions=actions,store=store,payload=payload)


def observe(c,*,now=None,execute=True,horizon=3):
    data=c['data'];clock=c['now'] if now is None else now
    closing=data['exit_receipt'] if horizon==3 else receipt(data['sessions'][4],exit_price=103)
    return c['store'].observe(signal_at=data['signal_at'],horizon=horizon,profile=data['profile'],
        entry_receipt=data['entry_receipt'],exit_receipt=closing,execute=execute,clock=lambda:clock)


def test_snapshot_rebuild_excludes_naked_future_and_zero_opening_data(cohort):
    payload=cohort['payload'];assert validate_intraday_input(payload)
    bad=deepcopy(payload);bad['features']['day_return']='.99'
    with pytest.raises(ValueError):validate_intraday_input(bad)
    bad=deepcopy(payload);bad['provenance']['minute_rows'][-1][7]=_utc(cohort['data']['signal_at']+timedelta(seconds=1))
    from market.services.research_shadow_models import sha
    bad['input_sha256']=sha(bad['provenance'])
    with pytest.raises(ValueError):validate_intraday_input(bad)
    bad=deepcopy(payload);bad['provenance']['minute_rows'][0][-1]=0;bad['input_sha256']=sha(bad['provenance'])
    with pytest.raises(ValueError):validate_intraday_input(bad)


def test_real_sql_pipeline_dry_run_dedup_cache_rebuild_and_receipts(cohort,monkeypatch):
    c=cohort;dry=observe(c,execute=False)
    assert dry['status']=='ready_research_label' and not c['store'].path.exists()
    before=set((c['root']/'v3-intraday-original-receipts').glob('*.body'))
    first=observe(c)
    assert first['inserted']==1 and first['calculation_performed'] is True
    assert first['record']['history_kind']=='observed_intraday_signal'
    assert 'features' not in first['record']['feature_snapshot']  # retain the original feature once
    assert len(set((c['root']/'v3-intraday-original-receipts').glob('*.body'))-before)==2
    with monkeypatch.context() as patch:
        patch.setattr('market.services.research_intraday_observations.assemble_intraday_cash_inputs',
            lambda *a,**k:(_ for _ in ()).throw(AssertionError('unchanged evidence must not recalculate')))
        repeat=observe(c,now=c['now']+timedelta(seconds=10))
    assert repeat['inserted']==0 and repeat['calculation_performed'] is False
    assert repeat['record']['computed_at']==first['record']['computed_at']
    built=build_intraday_cash_dataset(c['store'],as_of=c['now']+timedelta(seconds=20),horizon=3)
    assert built['counts']['eligible_examples']==1 and built['counts']['observed_intraday_signals']==1
    assert built['status']=='eligible_examples_only_not_training_ready' and not built['training_performed']
    row=built['document']['examples'][0]
    assert row['label_win']==1 and row['actual_signal_at']==_utc(c['data']['actual_signal_at'])
    assert row['net_total_return']==first['record']['evaluation']['label']['net_total_return']


def test_withdrawal_wins_latest_without_overwriting_earlier_asof(cohort):
    c=cohort;first=observe(c);later=c['now']+timedelta(days=1)
    c['actions'].append_actions(coverages=[ActionCoverage('TWSE','2330',COMPOSITE_SOURCE,c['data']['sessions'][0],
        c['data']['sessions'][-1],False,'d'*64,later,later,'isolated-withdrawn-v2')])
    changed=observe(c,now=later)
    assert changed['inserted']==1 and changed['record']['status']=='blocked_data'
    assert changed['record']['change_kind']=='ready_label_withdrawal'
    assert changed['record']['previous_observation_key']==first['record']['observation_key']
    assert first['record']['sample_key']==changed['record']['sample_key']
    recent=build_intraday_cash_dataset(c['store'],as_of=later+timedelta(seconds=1),horizon=3)
    assert recent['counts']['scanned_observations']==2 and recent['counts']['latest_samples']==1
    assert recent['counts']['eligible_examples']==0 and recent['document'] is None
    earlier=build_intraday_cash_dataset(c['store'],as_of=c['now']+timedelta(seconds=1),horizon=3)
    assert earlier['counts']['eligible_examples']==1
    assert c['store'].snapshot(as_of=c['now'],horizon=3)[0]['record']==first['record']


def test_restoring_identical_source_bytes_creates_a_new_link_not_a_stale_dedup(cohort):
    c=cohort;first=observe(c);original=c['actions'].path.read_bytes();later=c['now']+timedelta(hours=1)
    # Simulate an unavailable source without changing any retained user file;
    # all artifacts here are owned pytest temporary fixtures.
    hidden=c['actions'].path.with_suffix('.offline')
    c['actions'].path.rename(hidden)
    withdrawn=observe(c,now=later)
    assert withdrawn['record']['change_kind']=='ready_label_withdrawal'
    hidden.rename(c['actions'].path)
    assert c['actions'].path.read_bytes()==original
    restored=observe(c,now=later+timedelta(hours=1))
    assert restored['inserted']==1 and restored['record']['change_kind']=='ready_label_restored'
    assert restored['record']['evidence_key']==first['record']['evidence_key']
    assert restored['record']['observation_key']!=first['record']['observation_key']
    assert restored['record']['previous_observation_key']==withdrawn['record']['observation_key']
    latest=build_intraday_cash_dataset(c['store'],as_of=later+timedelta(hours=1),horizon=3)
    assert latest['counts']['scanned_observations']==3 and latest['counts']['eligible_examples']==1
    before=build_intraday_cash_dataset(c['store'],as_of=c['now']+timedelta(seconds=1),horizon=3)
    withdrawn_view=build_intraday_cash_dataset(c['store'],as_of=later+timedelta(seconds=1),horizon=3)
    assert before['counts']['eligible_examples']==1 and withdrawn_view['counts']['eligible_examples']==0
    repeat=observe(c,now=later+timedelta(hours=1,seconds=1))
    assert repeat['inserted']==0 and repeat['calculation_performed'] is False
    assert repeat['record']['observation_key']==restored['record']['observation_key']
    assert len(c['store'].snapshot(as_of=later+timedelta(hours=1,seconds=1),horizon=3))==3


def test_negative_cash_outcome_is_retained_not_filtered_to_improve_results(cohort):
    from dataclasses import replace
    c=cohort;seen=c['data']['label_as_of']+timedelta(seconds=10)
    revised=[replace(row,revision='isolated-negative-v2',close=D(95),low=D(94),first_seen_at=seen,available_at=seen)
        for row in c['daily'][1:]]
    c['prices'].append(revised)
    c['data']['exit_receipt']=receipt(c['data']['sessions'][2],exit_price=95)
    saved=observe(c)
    assert saved['record']['evaluation']['label']['label_win']==0
    built=build_intraday_cash_dataset(c['store'],as_of=c['now']+timedelta(seconds=1),horizon=3)
    assert built['counts']['eligible_examples']==1
    assert D(built['document']['examples'][0]['net_total_return'])<0


def test_missing_receipt_or_corrupt_record_fail_closed(cohort):
    c=cohort;observe(c)
    # Filesystem iteration may select an unused post-signal full-day packet.
    # Delete a receipt actually bound to this sample's original PIT snapshot.
    ref=c['payload']['provenance']['source_receipts'][0]
    path=c['root']/'v3-intraday-original-receipts'/(ref['document_sha256']+'.body');path.unlink()
    with pytest.raises((ValueError,OSError)):build_intraday_cash_dataset(c['store'],as_of=c['now'],horizon=3)
    with pytest.raises((ValueError,OSError)):observe(c,now=c['now']+timedelta(seconds=1))
    with c['store']._connect('rw') as db:db.execute("UPDATE research_intraday_cash_observation SET record_json='{}'")
    with pytest.raises(ValueError):c['store'].snapshot(as_of=c['now'],horizon=3)


def test_busy_lease_and_time_limits_do_not_manufacture_another_sample(cohort):
    c=cohort;saved=observe(c);job='intraday-observe:'+saved['record']['sample_key']
    token=c['store'].claim_job(job,now=c['now']+timedelta(seconds=1),seconds=180)
    assert token is not None
    assert observe(c,now=c['now']+timedelta(seconds=2))['status']=='busy'
    c['store'].release_job(job,token)
    assert len(c['store'].snapshot(as_of=c['now']+timedelta(seconds=3),horizon=3))==1
    with pytest.raises(ValueError):c['store'].observe(signal_at=c['data']['signal_at'],horizon=3,profile=c['data']['profile'],
        as_of=c['now']-timedelta(seconds=1),execute=True,clock=lambda:c['now'])
    with pytest.raises(ValueError):c['store'].snapshot(as_of=c['now'],horizon=True)
    with pytest.raises(ValueError):observe(c,now=c['now']-timedelta(seconds=1))


def test_empty_root_readiness_is_an_audit_not_a_fake_observed_signal(tmp_path):
    data=inputs();store=ResearchIntradayObservationStore(tmp_path/'v3-intraday-cash-observations.sqlite3')
    saved=store.observe(signal_at=data['signal_at'],horizon=3,profile=data['profile'],execute=True,clock=lambda:data['label_as_of'])
    assert saved['record']['history_kind']=='readiness_audit_without_observed_signal'
    assert saved['record']['evaluation']['label'] is None
    result=build_intraday_cash_dataset(store,as_of=data['label_as_of'],horizon=3)
    assert result['counts']['eligible_examples']==result['counts']['observed_intraday_signals']==0


def test_separate_horizons_sql_snapshot_signal_outcome_and_fixture_evaluation(cohort):
    import math
    from market.services.research_prospective_monitor import descriptive_metrics
    c=cohort;three=observe(c);five=observe(c,horizon=5)
    assert three['record']['sample_key']!=five['record']['sample_key']
    for h in (3,5):
        first=c['store'].snapshot(as_of=c['now'],horizon=h)
        assert len(first)==1 and first[0]['record']['status']=='ready_research_label'
        assert first[0]['record']['actually_observed_fill'] is False
        result=build_intraday_cash_dataset(c['store'],as_of=c['now'],horizon=h)
        row=result['document']['examples'][0]
        # A constant .5 score is an explicit test-double, not a trained model or
        # a market forecast. This checks the final scoring leg only in tmp_path.
        metrics=descriptive_metrics([dict(probability=.5,win=row['label_win'],net_return=D(row['net_total_return']))])
        assert metrics['metrics']['brier']==.25 and metrics['metrics']['logloss']==pytest.approx(math.log(2))
        assert not metrics['trading_advantage_verified']
    assert observe(c,now=c['now']+timedelta(seconds=1),horizon=5)['calculation_performed'] is False


def test_pending_to_mature_never_uses_unreceived_future_exit_receipt(cohort):
    c=cohort;d=c['data'];earlier=datetime(2026,11,16,12,tzinfo=TAIPEI)
    pending=c['store'].observe(signal_at=d['signal_at'],horizon=3,profile=d['profile'],
        entry_receipt=d['entry_receipt'],execute=True,clock=lambda:earlier)
    assert pending['record']['maturity_status']=='pending_maturity'
    assert pending['record']['label_available_at'] is None and pending['record']['execution_state']=='unknown'
    assert pending['record']['evaluation']['label'] is None
    mature=observe(c)
    assert mature['inserted']==1 and mature['record']['change_kind']=='ready_label_completed'
    assert mature['record']['maturity_status']=='mature'
    assert mature['record']['label_available_at']<=mature['record']['as_of']
    assert mature['record']['previous_observation_key']==pending['record']['observation_key']
    before=build_intraday_cash_dataset(c['store'],as_of=earlier,horizon=3)
    assert before['counts']['eligible_examples']==0


def test_local_cache_hash_is_not_a_substitute_for_original_http_sha(cohort):
    from dataclasses import replace
    from market.services.research_minute_cache import SOURCE
    c=cohort;signal=c['data']['signal_at']
    legacy=ResearchPriceStore(c['root']/'legacy-only.sqlite3');legacy.initialize()
    rows=c['minutes'].as_of(exchange='TWSE',symbol='2330',timeframe='1m',source=SOURCE,
        start_at=signal-timedelta(days=60),prediction_at=signal)
    legacy.append([replace(r,revision='local-cache-row-hash-not-original-receipt') for r in rows])
    result=build_intraday_input(legacy,c['calendar'],signal_at=signal,receipt_root=c['root'])
    assert result['status']=='blocked_data' and result['source_receipt_status']=='original_receipt_missing'
    assert 'original_minute_receipt_body_or_metadata_missing' in result['missing_reasons']


def test_original_receipt_sha_or_future_source_clock_cannot_pass_pit(cohort):
    c=cohort;payload=c['payload'];ref=payload['provenance']['source_receipts'][0]
    folder=c['root']/'v3-intraday-original-receipts';body=folder/(ref['document_sha256']+'.body')
    saved=body.read_bytes();body.write_bytes(saved+b' ')
    with pytest.raises(ValueError,match='SHA'):validate_intraday_input(payload,receipt_root=c['root'])
    body.write_bytes(saved)
    path=folder/(ref['document_sha256']+'.meta.json');meta=json.loads(path.read_text(encoding='utf-8'))
    meta['received_at']=_utc(c['data']['signal_at']+timedelta(seconds=1));meta['first_seen_at']=meta['received_at']
    path.write_text(json.dumps(meta),encoding='utf-8')
    with pytest.raises(ValueError,match='before signal'):validate_intraday_input(payload,receipt_root=c['root'])


def test_maturity_alone_never_resolves_missing_original_source_receipts(cohort):
    c=cohort;d=c['data'];before=datetime(2026,11,16,12,tzinfo=TAIPEI)
    pending=c['store'].observe(signal_at=d['signal_at'],horizon=3,profile=d['profile'],execute=True,clock=lambda:before)
    matured=c['store'].observe(signal_at=d['signal_at'],horizon=3,profile=d['profile'],execute=True,clock=lambda:c['now'])
    assert pending['record']['maturity_status']=='pending_maturity'
    assert matured['record']['maturity_status']=='mature' and matured['record']['status']=='blocked_data'
    assert matured['record']['label_available_at'] is None and matured['record']['evaluation']['label'] is None
    assert 'original_entry_minute_receipt_missing' in matured['record']['evaluation']['missing']
    assert 'original_exit_minute_receipt_missing' in matured['record']['evaluation']['missing']
    data=build_intraday_cash_dataset(c['store'],as_of=c['now'],horizon=3)
    assert data['counts']['eligible_examples']==0 and data['document'] is None


def test_weekly_m1_monitor_separates_audits_and_revalidates_original_receipts(cohort):
    from market.services.research_weekly_monitor import _intraday_labels
    c=cohort;observe(c)
    # Horizon 5 has a real observed test snapshot but no supplied cash receipts.
    c['store'].observe(signal_at=c['data']['signal_at'],horizon=5,profile=c['data']['profile'],execute=True,clock=lambda:c['now'])
    summary=_intraday_labels(c['root'],c['now'])
    assert summary['3']['counts']==dict(archive_versions=1,latest_samples=1,audit_records=0,
        observed_signals=1,saved_ready_claims=1,verified_cash_examples=1)
    assert summary['5']['counts']['verified_cash_examples']==0
    assert summary['3']['model_ready'] is False and summary['3']['fit_calls']==0
    ref=c['payload']['provenance']['source_receipts'][0]
    body=c['root']/'v3-intraday-original-receipts'/(ref['document_sha256']+'.body')
    body.write_bytes(body.read_bytes()+b' ')
    rejected=_intraday_labels(c['root'],c['now'])
    assert rejected['3']['status']=='unreadable_or_invalid_source_evidence'
    assert rejected['3']['counts'] is None  # Unknown, never a claimed zero or prior ready count.


def test_weekly_saved_report_is_invalidated_when_only_original_receipt_changes(cohort):
    from market.services.research_weekly_monitor import run_weekly_monitor
    c=cohort;observe(c)
    result=run_weekly_monitor(c['root'],execute=True,clock=lambda:c['now'])
    assert result['status']=='report_saved'
    path=c['root']/'v3-weekly-monitor'/result['report_file'];original=path.read_bytes()
    assert run_weekly_monitor(c['root'],execute=True,clock=lambda:c['now'])['status']=='existing_report'
    ref=c['payload']['provenance']['source_receipts'][0]
    (c['root']/'v3-intraday-original-receipts'/(ref['document_sha256']+'.body')).unlink()
    invalidated=run_weekly_monitor(c['root'],execute=True,clock=lambda:c['now'])
    assert invalidated['status']=='report_saved' and invalidated['report_file']!=result['report_file']
    report=json.loads((c['root']/'v3-weekly-monitor'/invalidated['report_file']).read_text(encoding='utf-8'))['report']
    assert report['intraday_labels']['3']['counts'] is None
    assert 'm1_source_evidence_not_fully_readable' in report['alerts']
    assert path.read_bytes()==original
