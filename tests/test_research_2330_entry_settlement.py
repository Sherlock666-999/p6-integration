"""Synthetic forward evidence through the real receipt and outcome stores."""
from datetime import date,datetime,time,timedelta
from decimal import Decimal
from io import StringIO
import json
from types import SimpleNamespace

import pytest
from django.core.management import call_command,CommandError
from django.test import override_settings

from market.providers.minute_candles import MinuteSourceResponse
from market.services.fugle_minute_permission import MINUTE_URL
from market.services.research_minute_source import ResearchMinuteSourceStore
from market.services import research_2330_entry_settlement as settlement
from market.services import research_2330_entry_runtime as runtime
from market.services import research_2330_entry_policy as policy
from market.services.research_2330_capital import COMPOSITE_SOURCE
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_corporate_actions import ActionCoverage,ResearchActionStore
from market.services.research_price_store import PriceObservation,ResearchPriceStore,_utc
from market.services.research_shadow_models import sha
from market.services.research_total_return import TAIPEI
from market.services.intraday_entry_model import MinuteBar

DAY=date(2026,11,23)
SIGNAL=datetime.combine(DAY,time(10,30),TAIPEI)
NOW=datetime(2026,11,26,19,0,tzinfo=TAIPEI)
VERSIONS={3:'a'*64,5:'b'*64}


def estimator(names):
    return dict(names=list(names),means=[0.]*len(names),scales=[1.]*len(names),
        logistic=[0.]*(len(names)+1),ridge=[0.]*(len(names)+1),
        baseline_probability=.5,baseline_return=0.)


def add_minutes(root,day,p,*,gap=None):
    start=datetime.combine(day,time(9),TAIPEI)
    packet=dict(symbol='2330',exchange='TWSE',market='TSE',type='EQUITY',timeframe='1',
        date=day.isoformat(),data=[dict(date=_utc(start+timedelta(minutes=i)),open=p,high=p,
            low=p,close=p,volume=10) for i in [*range(265),270] if i!=gap])
    received=datetime.combine(day,time(13,32),TAIPEI)
    store=ResearchMinuteSourceStore(root/settlement.MINUTE_ARCHIVE)
    return store.ingest(MinuteSourceResponse(json.dumps(packet).encode(),MINUTE_URL,received,200),
        permission_sha256='d'*64,now=received)['response_sha256']


@pytest.fixture
def workspace(tmp_path,monkeypatch):
    seen=SIGNAL-timedelta(days=70)
    cal=ResearchCalendarStore(tmp_path/settlement.CALENDAR);cal.initialize()
    cal.append_calendar(dict(exchange='TWSE',year=2026,closed_dates=[],
        source_url='https://www.twse.com.tw/synthetic-calendar',fetched_at=_utc(seen)),observed_at=seen)
    actions=ResearchActionStore(tmp_path/settlement.ACTIONS);actions.initialize()
    actions.append_actions(coverages=[ActionCoverage('TWSE','2330',COMPOSITE_SOURCE,
        DAY,DAY+timedelta(days=3),True,'e'*64,NOW,NOW,'synthetic')])
    prices=ResearchPriceStore(tmp_path/settlement.DAILY_ARCHIVE);prices.initialize()
    for i in range(4):
        day=DAY+timedelta(days=i);p=Decimal(1000+10*i);received=datetime.combine(day,time(18),TAIPEI)
        prices.append([PriceObservation('TWSE','2330','D','TWSEOfficialDailyOpenData',
            datetime.combine(day,time.min,TAIPEI),datetime.combine(day,time(13,30),TAIPEI),
            received,received,'synthetic',p,p,p,p,1000000)])
    digest=add_minutes(tmp_path,DAY,1000)
    add_minutes(tmp_path,DAY+timedelta(days=2),1020)
    review=dict(reviewed_at=_utc(seen))
    (tmp_path/settlement.COST_REVIEW).write_text(json.dumps(review))
    # Isolate official cost-source review (real source hashes tested elsewhere),
    # while using the real forward fee/tax/tick calculations.
    monkeypatch.setattr(runtime,'validate_review',lambda item:item)
    monkeypatch.setattr(settlement,'validate_review',lambda item:item)
    features=dict.fromkeys(policy.FAMILY['fused'],0.)
    evidence=dict(signal_at=_utc(SIGNAL),source_cutoff=_utc(SIGNAL-timedelta(seconds=10)),
        features_sha256=sha(features),reference_price='1000')
    payload=dict(status='ready',features=features,reference_price='1000',evidence=evidence,input_sha256=sha(evidence))
    empty={str(d):dict(adequate=False,eligible=False) for d in policy.DISCOUNTS}
    artifact=dict(next_session_model=estimator(policy.FAMILY['daily']),
        intraday_models={key:estimator(names) for key,names in policy.FAMILY.items()},
        policies={slot:{key:empty for key in ('all','up','down')} for slot in policy.SLOTS},
        trained_at=_utc(seen),holdout={})
    runs={(h,v):dict(report=artifact,artifact_sha256='c'*64,created_at=_utc(seen),manifest={'roles':{}})
          for h,v in VERSIONS.items()}
    monkeypatch.setattr(runtime,'model_runs',lambda *a:runs)
    monkeypatch.setattr(runtime,'live_input',lambda *a:payload)
    saved=runtime.run_current(tmp_path,versions=VERSIONS,execute=True,clock=lambda:SIGNAL+timedelta(seconds=15))
    assert saved['inserted']==2
    return tmp_path,digest,saved['records']


def test_real_receipts_maturity_wait_and_idempotent_outcome_revisions(workspace):
    root,digest,records=workspace
    path=root/runtime.ARCHIVE;before=path.read_bytes()
    early=settlement.run_settlement(root,clock=lambda:SIGNAL+timedelta(hours=1))
    assert early['states']=={'pending_maturity':2} and path.read_bytes()==before
    assert early['business_status']=='pending_maturity' and not early['settlement_complete']
    preview=settlement.run_settlement(root,clock=lambda:NOW)
    assert preview['states']=={'observed_price_only_proxy':1,'pending_maturity':1}
    assert preview['inserted']==0 and path.read_bytes()==before
    assert preview['business_status']=='partial' and not preview['settlement_complete']
    actual=settlement.run_settlement(root,execute=True,clock=lambda:NOW)
    assert actual['inserted']==2 and actual['requests']==actual['fit_calls']==actual['mysql_writes']==0
    assert settlement.run_settlement(root,execute=True,clock=lambda:NOW)['inserted']==0
    view=runtime.status(root,horizon=3,as_of=NOW)
    item=view['scores'][0]['outcome']
    result=item['result']
    assert result['immediate']['label_win']==1
    assert Decimal(result['immediate']['net_proxy_return'])>0
    assert result['immediate']['entry_at']==_utc(SIGNAL+timedelta(minutes=1))
    assert result['limit_scenario']['status']=='wait'
    assert result['limit_scenario']['assumed_fill'] is False and result['broker_fills_verified'] is False
    report=view['forward_comparison'][0]
    assert report['observed_dates']==1 and report['descriptive_probability_ranking']==[]
    assert report['matched_families']['fused']['brier']==.25
    assert report['automatic_selection'] is False and report['price_policy']['waits']==1
    assert runtime.status(root,horizon=5,as_of=NOW)['scores'][0]['outcome']['result']['status']=='pending_maturity'
    # A subsequent withdrawal changes the outcome state, never the score.
    later=NOW+timedelta(minutes=1)
    ResearchMinuteSourceStore(root/settlement.MINUTE_ARCHIVE).set_receipt_status(
        digest,'withdrawn',observed_at=later,reason='synthetic withdrawal')
    assert settlement.run_settlement(root,execute=True,clock=lambda:later)['inserted']==1
    after=runtime.status(root,horizon=3,as_of=later)['scores'][0]['outcome']
    assert after['result']['status']=='blocked_data'
    assert after['previous_digest']==item['record_sha256']
    assert after['result']['immediate'] is None


def test_limit_window_strict_penetration_and_missing_minutes():
    start=SIGNAL+timedelta(minutes=1);end=start+timedelta(minutes=30)
    day=DAY;last=DAY+timedelta(days=2)
    terminal=MinuteBar(datetime.combine(last,time(13,30),TAIPEI),
        Decimal(1030),Decimal(1030),Decimal(1030),Decimal(1030),10)
    bars=[MinuteBar(start+timedelta(minutes=i),Decimal(1000),Decimal(1005),Decimal(995),Decimal(1000),10)
        for i in range(30)]
    daily={d:SimpleNamespace(low=Decimal(990)) for d in (day,day+timedelta(days=1),last)}
    # Use the actual forward profiles with historical economics unchanged.
    from dataclasses import replace
    from market.services.trading_costs import FORWARD_TWSE_TICK_VERSION
    sell=replace(policy.PROFILE,valid_from=day,valid_through=last,tick_rule_version=FORWARD_TWSE_TICK_VERSION)
    buy=replace(sell,slippage_bps=Decimal(0))
    record=dict(created_at=_utc(SIGNAL+timedelta(seconds=15)),
        output=dict(limit_scenario=dict(status='research_candidate',candidate_price='995')))
    args=dict(terminal=terminal,start=start,end=end,daily=daily,days=list(daily),sell=sell,buy=buy)
    assert settlement._limit(record,bars,**args)['status']=='assumed_not_filled'
    assert settlement._limit(record,bars[:-1],**args)['status']=='unknown'
    record['output']['limit_scenario']['candidate_price']='1000'
    filled=settlement._limit(record,bars,**args)
    assert filled['status']=='assumed_fill' and filled['penetration_at']==_utc(start)
    assert Decimal(filled['net_per_signal'])>0
    record['output']['limit_scenario']['strategy']='2330-adaptive-price-policy-v2'
    assert settlement._limit(record,bars,**args)['whole_day_risk_fallback'] is True


def test_absent_score_archive_and_execute_guard(tmp_path):
    assert settlement.run_settlement(tmp_path,execute=True,clock=lambda:NOW)['status']=='no_forward_scores'
    assert not list(tmp_path.iterdir())
    with override_settings(INTRADAY_READ_ONLY_CACHE=False):
        with pytest.raises(CommandError):
            call_command('settle_2330_entry_research',root=tmp_path,execute=True,stdout=StringIO())
    assert not list(tmp_path.iterdir())


def test_next_session_uses_next_open_and_third_holding_day(workspace,monkeypatch):
    root,_,_=workspace
    signal=datetime.combine(DAY,time(20),TAIPEI)
    # The synthetic prior forecast features are enough to exercise the
    # actual-clock save; the outcome itself uses real synthetic receipts.
    features=dict.fromkeys(policy.FAMILY['daily'],0.)
    evidence=dict(signal_at=_utc(signal),source_cutoff=_utc(signal-timedelta(hours=1)),
        features_sha256=sha(features),reference_price='1000')
    payload=dict(status='ready',features=features,reference_price='1000',evidence=evidence,input_sha256=sha(evidence))
    monkeypatch.setattr(runtime,'live_input',lambda *a:payload)
    saved=runtime.run_current(root,versions=VERSIONS,execute=True,clock=lambda:signal+timedelta(seconds=30))
    assert saved['inserted']==2
    score=saved['records'][0]
    assert score['context']['entry_date']=='2026-11-24' and score['context']['exit_date']=='2026-11-26'
    assert settlement.evaluate(root,score,datetime(2026,11,26,13,30,tzinfo=TAIPEI))['status']=='pending_maturity'
    add_minutes(root,DAY+timedelta(days=1),1010)
    add_minutes(root,DAY+timedelta(days=3),1030)
    result=settlement.evaluate(root,score,NOW)
    assert result['status']=='observed_price_only_proxy',result
    assert result['immediate']['entry_at']==_utc(datetime(2026,11,24,9,tzinfo=TAIPEI))
    assert result['immediate']['exit_at']==_utc(datetime(2026,11,26,13,30,tzinfo=TAIPEI))
    assert result['limit_scenario']['status']=='wait'


def test_corrupt_outcome_does_not_hide_valid_score(workspace):
    import sqlite3
    root,_,_=workspace
    settlement.run_settlement(root,execute=True,clock=lambda:NOW)
    with sqlite3.connect(root/runtime.ARCHIVE) as con:
        con.execute("UPDATE entry_outcome SET digest='bad'||id")
    view=runtime.status(root,horizon=3,as_of=NOW)
    assert len(view['scores'])==1
    assert view['scores'][0]['outcome'] is None
    assert view['settlement_status']=='unavailable' and view['forward_comparison']==[]


def test_maintenance_scope_requires_explicit_twse_2330(tmp_path):
    with override_settings(INTRADAY_READ_ONLY_CACHE=True):
        with pytest.raises(CommandError):
            call_command('run_research_maintenance',root=tmp_path,job_kind='retrain',
                exchange='TWSE',symbols=['2330'],settle_entry_research=True,stdout=StringIO())
        with pytest.raises(CommandError):
            call_command('run_research_maintenance',root=tmp_path,job_kind='evaluate',
                exchange='TWSE',symbols=['2317'],settle_entry_research=True,stdout=StringIO())
    assert not list(tmp_path.iterdir())


def test_exploratory_price_uses_original_score_without_changing_wait(workspace,monkeypatch):
    root,_,_=workspace
    signal=datetime.combine(DAY,time(20),TAIPEI)
    features=dict.fromkeys(policy.FAMILY['daily'],0.)
    evidence=dict(signal_at=_utc(signal),source_cutoff=_utc(signal-timedelta(hours=1)),
        features_sha256=sha(features),reference_price='1000')
    payload=dict(status='ready',features=features,reference_price='1000',evidence=evidence,input_sha256=sha(evidence))
    monkeypatch.setattr(runtime,'live_input',lambda *a:payload)
    original_score=runtime.score
    def score(run,payload,slot,context):
        value=original_score(run,payload,slot,context)
        if slot=='next_session':
            value['limit_scenario']=dict(status='wait',candidate_price=None,
                strategy='2330-adaptive-price-policy-v2',exploratory_best={'limit_price':'1020'})
        return value
    monkeypatch.setattr(runtime,'score',score)
    saved=runtime.run_current(root,versions=VERSIONS,execute=True,clock=lambda:signal+timedelta(seconds=30))
    assert saved['inserted']==2
    record=saved['records'][0]
    add_minutes(root,DAY+timedelta(days=1),1010)
    add_minutes(root,DAY+timedelta(days=3),1030)
    result=settlement.evaluate(root,record,NOW)
    assert result['status']=='observed_price_only_proxy',result
    assert record['output']['limit_scenario']['candidate_price'] is None
    assert result['limit_scenario']['status']=='wait'
    exploratory=result['exploratory_limit_scenario']
    assert exploratory['status']=='assumed_fill' and exploratory['limit_price']=='1020'
    settlement._validate_result(result,record)
    from copy import deepcopy
    bad=deepcopy(result)
    bad['exploratory_limit_scenario']['limit_price']='1025'
    with pytest.raises(ValueError):
        settlement._validate_result(bad,record)
    first=settlement.run_settlement(root,execute=True,clock=lambda:NOW)
    assert first['inserted']==4
    assert settlement.run_settlement(root,execute=True,clock=lambda:NOW)['inserted']==0
    view=runtime.status(root,horizon=3,as_of=NOW)
    report=next(row for row in view['forward_comparison'] if row['slot']=='next_session')
    assert report['price_policy']['waits']==1 and report['price_policy']['assumed_fills']==0
    assert report['exploratory_price_policy']['assumed_fills']==1
    assert report['exploratory_price_policy']['candidate_signals']==1


def test_forward_adaptive_matrix_is_complete_frozen_and_separate(workspace,monkeypatch):
    from copy import deepcopy
    from market.services import research_2330_adaptive_price as adaptive
    root,_,_=workspace
    signal=datetime.combine(DAY,time(20),TAIPEI)
    features=dict.fromkeys(policy.FAMILY['daily'],0.)
    evidence=dict(signal_at=_utc(signal),source_cutoff=_utc(signal-timedelta(hours=1)),
        features_sha256=sha(features),reference_price='1030')
    payload=dict(status='ready',features=features,reference_price='1030',
        evidence=evidence,input_sha256=sha(evidence))
    monkeypatch.setattr(runtime,'live_input',lambda *a:payload)
    original_score=runtime.score
    def score(run,payload,slot,context):
        value=original_score(run,payload,slot,context)
        if slot=='next_session':
            candidates=[dict(action=a,limit_price=str(adaptive.candidate_price(
                Decimal(payload['reference_price']),payload['features'],a))) for a in adaptive.ACTIONS]
            value['limit_scenario']=dict(status='wait',candidate_price=None,
                strategy=adaptive.SCHEMA,exploratory_best=candidates[0],candidates=candidates)
        return value
    monkeypatch.setattr(runtime,'score',score)
    saved=runtime.run_current(root,versions=VERSIONS,execute=True,clock=lambda:signal+timedelta(seconds=30))
    record=saved['records'][0]
    receipt=add_minutes(root,DAY+timedelta(days=1),1010)
    add_minutes(root,DAY+timedelta(days=3),1030)
    result=settlement.evaluate(root,record,NOW)
    assert result['status']=='observed_price_only_proxy'
    matrix=result['adaptive_candidate_outcomes']
    assert set(matrix)==set(adaptive.ACTIONS)
    assert matrix['fixed_0']['status']=='assumed_fill'
    assert result['limit_scenario']['status']=='wait'
    assert matrix['fixed_0']==result['exploratory_limit_scenario']
    settlement._validate_result(result,record)
    bad=deepcopy(result)
    bad['adaptive_candidate_outcomes']['fixed_0']['limit_price']='1035'
    with pytest.raises(ValueError):settlement._validate_result(bad,record)
    settlement.run_settlement(root,execute=True,clock=lambda:NOW)
    assert settlement.run_settlement(root,execute=True,clock=lambda:NOW)['inserted']==0
    view=runtime.status(root,horizon=3,as_of=NOW)
    report=next(r for r in view['forward_comparison'] if r['slot']=='next_session')
    readiness=report['adaptive_learning_inputs']
    assert readiness['candidate_outcome_dates']==1
    assert readiness['candidate_assumed_fills']['fixed_0']==1
    assert readiness['status']=='accumulating_mature_candidate_outcomes'
    assert readiness['fit_calls']==0

    # Actual isolated original receipts -> saved outcomes -> learner.
    from market.services import research_2330_forward_adaptive_learning as learning
    rows,counts,contracts,stale=learning._collect(root,3,NOW,verify=True)
    assert len(rows)==counts['complete_candidate_dates']==1
    assert not stale and len(contracts)==1
    assert rows[0]['adaptive_limits']['fixed_0']['assumed_fill'] is True
    assert rows[0]['original_selected'] is None
    report=learning.run_forward_learning(root,execute=True,clock=lambda:NOW)
    assert report['registered_models']==report['fit_calls']==0
    assert not (root/learning.REGISTRY).exists()

    # A withdrawn receipt must invalidate the previous label before fitting.
    later=NOW+timedelta(minutes=2)
    ResearchMinuteSourceStore(root/settlement.MINUTE_ARCHIVE).set_receipt_status(
        receipt,'withdrawn',observed_at=later,reason='synthetic learning withdrawal')
    rows,counts,contracts,stale=learning._collect(root,3,later,verify=True)
    assert stale==['2026-11-24'] and rows[0]['adaptive_limits'] is None


def test_learning_reconciliation_uses_same_bounded_score_cohort(monkeypatch):
    import sqlite3
    from datetime import timezone
    # Isolate the archive selection from the separately tested payload
    # integrity and original-receipt validation.
    with sqlite3.connect(':memory:') as con:
        con.execute(runtime.SQL)
        base=datetime(2025,1,1,12,tzinfo=timezone.utc)
        for i in range(255):
            signal=_utc(base+timedelta(days=i))
            con.execute('INSERT INTO entry_score VALUES (?,?,?,?,?,?)',
                (signal,3,'a'*64,signal,'{}',sha([i,3])))
        cutoff=base+timedelta(days=256)
        monkeypatch.setattr(runtime,'read_record',lambda row,runs:dict(slot='next_session',
            signal_at=row[0],version=row[2]))
        recent,omitted=settlement.bounded_scores(con,{},horizon=3,as_of=cutoff)
        learned,older=settlement.bounded_scores(con,{},horizon=3,as_of=cutoff,reconcile_learning=True)
        raw,skipped=settlement.next_session_learning_scores(con,horizon=3,as_of=cutoff)
        assert len(recent)==60 and omitted==195
        assert len(learned)==250 and older==skipped==5
        assert [digest for _,digest in learned]==[row[-1] for row in raw]
        assert raw[-1][0]==_utc(base+timedelta(days=5))
        boundary=raw[-1][0]
        con.execute('INSERT INTO entry_score VALUES (?,?,?,?,?,?)',
            (boundary,3,'b'*64,boundary,'{}',sha(['boundary'])))
        with pytest.raises(ValueError):
            settlement.next_session_learning_scores(con,horizon=3,as_of=cutoff)
