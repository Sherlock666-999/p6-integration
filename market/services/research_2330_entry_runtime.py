"""Actual-clock, version-pinned 2330 entry research. No provider, ORM or fit.

The immediate-entry probability and the limit-order scenario are intentionally
separate targets. No selected candidate is a broker order or formal advice.
"""
from contextlib import closing
from datetime import date,datetime,time,timedelta,timezone
from decimal import Decimal
import json,math,sqlite3

from market.services import research_2330_entry_policy as policy
from market.services import research_2330_adaptive_price as adaptive
from market.services.research_2330_entry_training import (
    MODEL_ID,KIND,REGISTRY,CALENDAR,ACTIONS,private_path,daily_rows,daily_vector,
)
from market.services.research_historical_minute_shadow import root_path
from market.services.research_calendar import ResearchCalendarStore,validate_calendar_supplements
from market.services.research_historical_minute_proxy_inputs import build_proxy_input
from market.services.research_2330_capital import Composite2330Actions,COMPOSITE_SOURCE
from market.services.research_forward_costs import validate_review
from market.services.research_2330_entry_cost_renewal import select_renewal
from market.services.research_observed_labels import holding_schedule
from market.services.research_price_store import _utc
from market.services.research_registry import ResearchRegistry
from market.services.research_shadow_models import sha,check_sha
from market.services.research_total_return import TAIPEI

SCHEMA='2330-entry-forward-research-v1'
ARCHIVE='v3-2330-entry-research-scores.sqlite3'
SQL="""CREATE TABLE IF NOT EXISTS entry_score (
    signal_at TEXT NOT NULL,horizon INTEGER NOT NULL,version TEXT NOT NULL,
    created_at TEXT NOT NULL,payload TEXT NOT NULL,digest TEXT NOT NULL UNIQUE,
    PRIMARY KEY(signal_at,horizon,version))"""
SELECT="""SELECT signal_at,horizon,version,created_at,SUBSTR(payload,1,40001),digest
          FROM entry_score"""


def model_runs(root,as_of):
    path=private_path(root,REGISTRY)
    if not path.is_file():return {}
    models={}
    for run in ResearchRegistry(path).status(prediction_at=as_of):
        a=run['report']
        if (run['model_id']!=MODEL_ID or run['artifact_kind']!=KIND
                or sha(run['manifest'])!=run['version'] or a['schema']!=policy.SCHEMA
                or a['model_id']!=MODEL_ID or a['version']!=run['version']
                or a['horizon']!=run['horizon'] or run['horizon'] not in (3,5)
                or a['research_only'] is not True or a['reused_historical_period'] is not True
                or any(a[k] is not False for k in ('servable','historical_pit_certified',
                    'independent_blind_oos_verified','probability_calibrated','broker_fills_verified'))
                or datetime.fromisoformat(a['trained_at'])>datetime.fromisoformat(run['created_at'])):
            raise ValueError('Invalid dedicated entry research registry')
        if tuple(a['next_session_model']['names'])!=policy.FAMILY['daily'] or set(a['intraday_models'])!=set(policy.FAMILY):
            raise ValueError('Entry estimator family mismatch')
        for key,model in a['intraday_models'].items():
            if tuple(model['names'])!=policy.FAMILY[key]:raise ValueError('Entry model feature mismatch')
            policy.predict(model,dict.fromkeys(policy.FAMILY[key],0))
        policy.predict(a['next_session_model'],dict.fromkeys(policy.FAMILY['daily'],0))
        if set(a['policies'])!=set(policy.SLOTS):raise ValueError('Entry policy slots mismatch')
        if 'price_policy_v2' in a:
            challenger=a['price_policy_v2'];manifest=run['manifest']
            if (challenger['schema']!=adaptive.SCHEMA or manifest['adaptive_policy_schema']!=adaptive.SCHEMA
                or challenger['parent_version']!=manifest['parent_version']
                or set(challenger['slots'])!=set(policy.SLOTS)):
                raise ValueError('Adaptive price model manifest mismatch')
            check_sha(challenger['parent_version']);check_sha(manifest['parent_artifact_sha256'])
            for slot,item in challenger['slots'].items():
                adaptive.choose(item,dict.fromkeys(adaptive.names(slot),0.),slot,Decimal(1000))
        models[(run['horizon'],run['version'])]=run
    for (h,v),run in models.items():
        if 'price_policy_v2' not in run['report']:continue
        m=run['manifest'];parent=models.get((h,m['parent_version']))
        if (parent is None or 'price_policy_v2' in parent['report']
            or parent['artifact_sha256']!=m['parent_artifact_sha256']
            or datetime.fromisoformat(parent['created_at'])>datetime.fromisoformat(run['created_at'])
            or any(run['report'][key]!=parent['report'][key] for key in
                   ('next_session_model','intraday_models','policies'))):
            raise ValueError('Adaptive price parent is missing or immediate-entry models changed')
    return models


def slot_at(now):
    _utc(now);local=now.astimezone(TAIPEI)
    for fixed in (*policy.CLOCKS,time(20)):
        signal=datetime.combine(local.date(),fixed,TAIPEI)
        deadline=signal+timedelta(minutes=5) if fixed==time(20) else signal+timedelta(seconds=45)
        if signal<=local<=deadline:
            return ('next_session' if fixed==time(20) else fixed.strftime('%H:%M')),signal,deadline
    return None,None,None


def live_input(root,slot,signal,*,price_session=None):
    path=private_path(root,CALENDAR)
    local=signal.astimezone(TAIPEI)
    if not path.is_file():return dict(status='blocked_data',missing=['calendar_missing'])
    session = price_session or local.date()
    if price_session is not None and (slot != 'next_session' or datetime.combine(session,time(13,30),TAIPEI)>signal):
        raise ValueError('Preview requires a completed daily session')
    cal=ResearchCalendarStore(path).sessions_as_of(exchange='TWSE',
        since=session-timedelta(days=65),until=session,prediction_at=signal)
    if cal['status']!='available' or not cal['sessions'] or cal['sessions'][-1]!=session:
        return dict(status='blocked_data',missing=['signal_not_in_available_calendar'])
    for source in cal['sources']:validate_calendar_supplements(source,as_of=signal)
    days=cal['sessions'][-21:] if slot=='next_session' else cal['sessions'][-22:-1]
    if len(days)!=21:return dict(status='blocked_data',missing=['daily_warmup_missing'])
    daily=daily_rows(root,days,signal);features=daily_vector(daily,days)
    if features is None:return dict(status='blocked_data',missing=['daily_input_missing'])
    reference=daily[days[-1]].close
    cutoffs=[cal['available_at'],*(_utc(daily[d].available_at) for d in days)]
    evidence=dict(calendar_sha256=sha([cal['sources'],[d.isoformat() for d in days]]),
        daily_rows_sha256=sha([list(daily[d].row()) for d in days]),
        daily_dates=[d.isoformat() for d in days],minute_input_sha256=None)
    if slot!='next_session':
        payload=build_proxy_input(root,signal)
        if payload['status']!='ready_proxy_input':return dict(status='blocked_data',missing=payload['missing'])
        if sha(payload['provenance'])!=payload['input_sha256'] or sha(payload['features'])!=payload['feature_sha256']:
            raise ValueError('Proxy feature provenance mismatch')
        features.update({'minute_'+k:float(v) for k,v in payload['features'].items()})
        reference=Decimal(payload['provenance']['reference_price'])
        evidence['minute_input_sha256']=payload['input_sha256']
        cutoffs.append(payload['source_cutoff'])
    policy.legal_limit(reference,0)
    evidence.update(schema=SCHEMA,signal_at=_utc(signal),slot=slot,
                    reference_price=str(reference),source_cutoff=max(cutoffs),
                    features_sha256=sha(features))
    if datetime.fromisoformat(evidence['source_cutoff'])>signal:raise ValueError('Future input rejected')
    return dict(status='ready',features=features,reference_price=str(reference),
                evidence=evidence,input_sha256=sha(evidence),missing=[])


def context_for_horizon(root,slot,signal,horizon,*,price_session=None):
    """Check future schedule and explicit reviewed cost window, not future prices."""
    cal=ResearchCalendarStore(private_path(root,CALENDAR))
    day=price_session or signal.astimezone(TAIPEI).date()
    h=horizon if slot=='next_session' else horizon-1
    schedule=holding_schedule(cal,exchange='TWSE',signal_date=day,horizon=h,as_of=signal)
    if schedule['status']!='available':
        return dict(status='blocked_calendar',entry_date=None,exit_date=None,reason=schedule.get('missing_reason'))
    for source in schedule['sources']:validate_calendar_supplements(source,as_of=signal)
    days=schedule['sessions'][1:] if slot=='next_session' else schedule['sessions']
    first,last=days[0],days[-1]
    context=dict(status='ready',entry_date=first.isoformat(),exit_date=last.isoformat(),
        calendar_sha256=sha([schedule['sources'],[d.isoformat() for d in days]]),
        holding_action_coverage='unknown',broker_fills_verified=False,tradability_verified=False)
    if date(2026,11,23)<=first<=last<=date(2026,12,31):
        review=private_path(root,'v3-forward-cost-review-20261123.json')
        if not review.is_file() or review.stat().st_size>32000:
            return dict(context,status='blocked_cost_evidence',reason='forward_cost_review_missing')
        try:
            item=validate_review(json.loads(review.read_text(encoding='utf-8-sig')))
            if datetime.fromisoformat(item['reviewed_at'])>signal:raise ValueError('Review acquired after signal')
        except (OSError,ValueError,KeyError,TypeError):
            return dict(context,status='blocked_cost_evidence',reason='forward_cost_review_invalid')
    else:
        try:
            item=select_renewal(root,signal=signal,first=first,last=last)
        except (OSError,ValueError,KeyError,TypeError):
            return dict(context,status='blocked_cost_evidence',reason='forward_cost_renewal_invalid')
        if item is None:
            return dict(context,status='blocked_cost_window',reason='forward_cost_window_expired_or_unavailable')
    context['cost_review_sha256']=sha(item)
    path=private_path(root,ACTIONS)
    if not path.is_file():
        return dict(context,status='blocked_action_evidence',reason='action_archive_missing')
    actions=Composite2330Actions(path).actions_as_of(exchange='TWSE',symbol='2330',
        source=COMPOSITE_SOURCE,starts_on=first,ends_on=last,prediction_at=signal)
    context['holding_action_coverage']=actions['coverage_status']
    context['known_actions_sha256']=sha([list(a.row()) for a in actions['actions']])
    if any(a.kind!='issuer_share_count_change' for a in actions['actions']):
        return dict(context,status='blocked_known_holder_action',reason='price_only_target_excludes_holder_action')
    # Future action coverage may not yet be complete; no claim that an order is
    # executable. Historical research scores remain available with this caveat.
    return context


def score(run,payload,slot,context):
    a=run['report'];features=payload['features']
    if slot=='next_session':
        scores={'daily_next_open':policy.predict(a['next_session_model'],features)}
    else:
        scores={k:policy.predict(v,features) for k,v in a['intraday_models'].items()}
    if context['status']=='ready':
        if 'price_policy_v2' in a:
            price=adaptive.choose(a['price_policy_v2']['slots'][slot],features,slot,Decimal(payload['reference_price']))
        else:
            price=policy.choose_price(a['policies'][slot],features,slot,Decimal(payload['reference_price']))
    else:
        price=dict(status='blocked_context',candidate_price=None,discount_bps=None,
                   broker_fill_probability=None,broker_fills_verified=False,tradability_verified=False,
                   reason=context.get('reason'),research_only=True,servable=False,candidates=[])
    return dict(immediate_entry_scores=scores,limit_scenario=price,
                immediate_entry_target='cost_scenario_entry_then_3_or_5_session_close',
                limit_target='strict_penetration_proxy_then_same_close_not_broker_fill')


def read_record(row,runs):
    signal,horizon,version,created,raw,digest=row
    if len(raw)>40000:raise ValueError('Entry score payload too large')
    value=json.loads(raw)
    if (sha(value)!=digest or value['schema']!=SCHEMA or value['scope']!='TWSE2330'
        or (value['signal_at'],value['horizon'],value['version'],value['created_at'])!=(signal,horizon,version,created)
        or value['research_only'] is not True or value['servable'] is not False):
        raise ValueError('Entry score record integrity mismatch')
    run=runs[(horizon,version)]
    if value['artifact_sha256']!=run['artifact_sha256'] or sha(value['evidence'])!=value['input_sha256']:
        raise ValueError('Entry score input/model binding mismatch')
    sig=datetime.fromisoformat(signal);actual=datetime.fromisoformat(created)
    slot,sig_check,deadline=slot_at(actual)
    if (slot!=value['slot'] or sig_check!=sig or actual>deadline
        or datetime.fromisoformat(run['created_at'])>sig
        or datetime.fromisoformat(value['evidence']['source_cutoff'])>sig
        or value['evidence']['signal_at']!=signal
        or value['evidence']['features_sha256']!=sha(value['features'])
        or value['evidence']['reference_price']!=value['reference_price']):
        raise ValueError('Entry score timestamp or input mismatch')
    if score(run,value,slot,value['context'])!=value['output']:
        raise ValueError('Entry score does not reproduce')
    return value


def run_current(root,*,versions,execute=False,next_session_only=False,clock=lambda:datetime.now(timezone.utc)):
    root=root_path(root);now=clock();_utc(now)
    if set(versions)!={3,5} or type(execute) is not bool or type(next_session_only) is not bool or now>datetime.now(timezone.utc):
        raise ValueError('Actual clock and explicit two model versions required')
    for version in versions.values():check_sha(version)
    result=dict(scope='TWSE2330',schema=SCHEMA,requests=0,mysql_writes=0,fit_calls=0,inserted=0,
        research_only=True,servable=False,mode='execute' if execute else 'dry_run')
    runs=model_runs(root,now)
    missing=[h for h in (3,5) if (h,versions[h]) not in runs]
    if missing:return dict(result,status='blocked_models',missing_horizons=missing)
    slot,signal,deadline=slot_at(now)
    if slot is None or (next_session_only and slot != 'next_session'):
        return dict(result,status='idle_outside_live_clock',pinned_models_ready=True)
    runs=model_runs(root,signal)
    if any((h,versions[h]) not in runs for h in (3,5)):
        return dict(result,status='blocked_models_registered_after_signal')
    payload=live_input(root,slot,signal)
    if payload['status']!='ready':return dict(result,status='blocked_input',missing=payload['missing'])
    records=[]
    for h in (3,5):
        run=runs[(h,versions[h])]
        context=context_for_horizon(root,slot,signal,h)
        output=score(run,payload,slot,context)
        records.append(dict(schema=SCHEMA,scope='TWSE2330',slot=slot,signal_at=_utc(signal),
            horizon=h,version=versions[h],artifact_sha256=run['artifact_sha256'],
            features=payload['features'],reference_price=payload['reference_price'],
            evidence=payload['evidence'],input_sha256=payload['input_sha256'],
            context=context,output=output,research_only=True,servable=False))
    actual=clock()
    if not now<=actual<=deadline or actual>datetime.now(timezone.utc):
        return dict(result,status='outside_live_window')
    result.update(slot=slot,signal_at=_utc(signal),records=[dict(r,created_at=_utc(actual)) for r in records])
    if not execute:return dict(result,status='ready_research_scores')
    path=private_path(root,ARCHIVE)
    inserted=0
    with closing(sqlite3.connect(path,timeout=2)) as con,con:
        tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables-{'entry_score','entry_outcome'}:raise ValueError('Dedicated entry score archive required')
        con.execute(SQL);con.execute('BEGIN IMMEDIATE')
        saved=[]
        for record in result['records']:
            keys=(record['signal_at'],record['horizon'],record['version'])
            prior=con.execute(SELECT+' WHERE signal_at=? AND horizon=? AND version=?',keys).fetchone()
            if prior:
                value=read_record(prior,runs)
                if {k:v for k,v in value.items() if k!='created_at'}!={k:v for k,v in record.items() if k!='created_at'}:
                    raise ValueError('Immutable current entry evidence changed')
                saved.append(value);continue
            raw=json.dumps(record,sort_keys=True,separators=(',',':'),allow_nan=False);digest=sha(record)
            read_record((*keys,record['created_at'],raw,digest),runs)
            con.execute('INSERT INTO entry_score VALUES (?,?,?,?,?,?)',(*keys,record['created_at'],raw,digest))
            inserted+=1;saved.append(record)
        if clock()>deadline:raise ValueError('Entry score write exceeded pre-entry deadline')
    return dict(result,status='entry_scores_saved' if inserted else 'existing_entry_scores',inserted=inserted,records=saved)


def status(root,*,horizon,as_of):
    root=root_path(root);runs=model_runs(root,as_of)
    models=[dict(version=v,trained_at=r['report']['trained_at'],holdout=r['report']['holdout'],
                 roles=r['manifest']['roles']) for (h,v),r in runs.items() if h==horizon]
    records=[];comparisons=[];settlement_status='no_forward_scores';omitted=0
    path=private_path(root,ARCHIVE)
    if path.is_file():
        from market.services.research_2330_entry_settlement import bounded_scores,latest_outcome,comparison
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as con:
            items,omitted=bounded_scores(con,runs,horizon=horizon,as_of=as_of)
            outcomes=[]
            try:
                for record,digest in items:
                    outcomes.append((record,latest_outcome(con,record,digest,as_of)))
                comparisons=comparison(outcomes,runs)
                if items:settlement_status='evaluated_research_only' if any(o for _,o in outcomes) else 'awaiting_evaluation'
            except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,ArithmeticError):
                # Do not hide intact prospective scores because a result is corrupt.
                settlement_status='unavailable';outcomes=[(r,None) for r,_ in items];comparisons=[]
            for record,outcome in outcomes[:100]:
                item={k:v for k,v in record.items() if k not in ('features','evidence')}
                item['outcome']=outcome;records.append(item)
    return dict(schema=SCHEMA,scope='TWSE2330',horizon=horizon,models=models,scores=records,
        settlement_status=settlement_status,forward_comparison=comparisons,omitted_older_scores=omitted,
        automatic_selection=False,
        status='research_only' if models else 'no_entry_models',research_only=True,servable=False,
        probability_calibrated=False,broker_fills_verified=False)
