"""Bounded offline training from the existing 2330 daily and minute archives."""
from collections import Counter
from datetime import date,datetime,time,timedelta,timezone
from decimal import Decimal
import hashlib
from pathlib import Path

from market.services.daily_forecast_research import DailyBar,daily_price_features,FEATURE_NAMES as DAILY_NAMES
from market.services.intraday_entry_model import MinuteBar
from market.services.research_2330_capital import Composite2330Actions,COMPOSITE_SOURCE
from market.services.research_calendar import ResearchCalendarStore,validate_calendar_supplements
from market.services.research_historical_minute_backfill import groups_at,complete_day,ARCHIVE as MINUTE_ARCHIVE
from market.services.research_historical_minute_bootstrap import _features,PROFILE,CLOCKS
from market.services.research_price_store import ResearchPriceStore,_utc
from market.services.research_registry import ResearchRegistry
from market.services.research_shadow_models import sha
from market.services.research_total_return import TAIPEI
from market.services.trading_costs import compute_roundtrip_net_return,ordinary_stock_tick
from market.services import research_2330_entry_policy as policy

MODEL_ID='2330-integrated-entry-research'
KIND='2330_entry_research_json'
REGISTRY='v3-2330-entry-research-registry.sqlite3'
DAILY_ARCHIVE='v3-cached-price-observations.sqlite3'
CALENDAR='v3-calendar-observations.sqlite3'
ACTIONS='v3-corporate-actions.sqlite3'
DAILY_SOURCES=('TWSEOfficialDailyOpenData','TWSE_MI_INDEX_ALLBUT0999')


def private_path(root,name):
    path=root/name
    for suffix in ('','-wal','-journal','-shm'):
        target=Path(str(path)+suffix)
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise ValueError('Private archive alias rejected')
    return path


def daily_rows(root,days,as_of):
    if not days:return {}
    path=private_path(root,DAILY_ARCHIVE)
    if not path.is_file():return {}
    result={}
    for source in DAILY_SOURCES:
        rows=ResearchPriceStore(path).as_of(exchange='TWSE',symbol='2330',timeframe='D',
            source=source,start_at=datetime.combine(days[0],time.min,TAIPEI),
            end_at=datetime.combine(days[-1]+timedelta(days=1),time.min,TAIPEI),prediction_at=as_of)
        if len(rows)>800:raise ValueError('Daily input budget exceeded')
        for r in rows:
            r.row();d=r.bar_start_at.astimezone(TAIPEI).date()
            if d not in days or r.bar_end_at<datetime.combine(d,time(13,30),TAIPEI):
                raise ValueError('Unexpected daily source session')
            previous=result.get(d)
            if previous and (r.open,r.high,r.low,r.close)!=(previous.open,previous.high,previous.low,previous.close):
                raise ValueError('Official daily sources disagree')
            result.setdefault(d,r)
    return result


def daily_vector(rows,days):
    if len(days)!=21 or any(d not in rows for d in days):
        return None
    bars=[DailyBar('2330',d,rows[d].open,rows[d].high,rows[d].low,rows[d].close,
                   rows[d].volume_shares) for d in days]
    return {'daily_'+k:v for k,v in zip(DAILY_NAMES,daily_price_features(bars))}


def minute_groups(root,sessions,as_of):
    result={};source_rows=[];first=sessions[0];last=sessions[-1]
    while first<=last:
        stop=min(last,first+timedelta(days=19))
        batch=groups_at(root,first,stop,as_of)
        for d,rows in batch.items():
            if d not in sessions:raise ValueError('Unexpected historical minute date')
            if not complete_day(rows):continue
            bars=[]
            for r in rows:
                r.row();local=r.bar_start_at.astimezone(TAIPEI)
                if (local.second or local.microsecond or not (time(9)<=local.time()<=time(13,24) or local.time()==time(13,30))
                    or r.volume_shares is None or r.volume_shares%1000
                    or any(p%ordinary_stock_tick(p) for p in (r.open,r.high,r.low,r.close))):
                    raise ValueError('Invalid retained minute')
                bars.append(MinuteBar(r.bar_start_at,r.open,r.high,r.low,r.close,r.volume_shares//1000))
                source_rows.append(list(r.row()))
            result[d]=bars
        first=stop+timedelta(days=1)
    if len(source_rows)>150000:raise ValueError('Minute input budget exceeded')
    return result,sha(source_rows),len(source_rows)


def sample(sessions,daily,minutes,i,slot,horizon,event_days):
    day=sessions[i];last=sessions[i+horizon-1]
    history=sessions[i-21:i]
    if any(sessions[i-1]<d<=last for d in event_days):
        return None,'holder_action_window'
    vector=daily_vector(daily,history)
    if vector is None or any(d not in daily for d in sessions[i:i+horizon]):
        return None,'missing_daily_window'
    if day not in minutes or last not in minutes:
        return None,'missing_minute_endpoint'
    bars=minutes[day]
    terminal=next((b.close for b in minutes[last] if b.started_at.astimezone(TAIPEI).time()==time(13,30) and b.volume_lots>0),None)
    if terminal is None:return None,'missing_close'
    if slot=='next_session':
        signal=datetime.combine(sessions[i-1],time(20),TAIPEI)
        reference=daily[history[-1]].close
        start=datetime.combine(day,time(9),TAIPEI)
        end=datetime.combine(day,time(13,25),TAIPEI)
        entry=next((b for b in bars if b.started_at==start and b.volume_lots>0),None)
    else:
        fixed=time.fromisoformat(slot);signal=datetime.combine(day,fixed,TAIPEI)
        if any(d not in minutes for d in sessions[i-10:i+1]):
            return None,'missing_minute_warmup'
        features=_features(minutes,sessions,i,signal)
        if features is None:return None,'missing_minute_features'
        vector.update({'minute_'+k:float(v) for k,v in features.items()})
        pre=[b for b in bars if b.completed_at<=signal and b.volume_lots>0]
        reference=pre[-1].close
        start=signal+timedelta(minutes=1);end=start+timedelta(minutes=30)
        # Match forward settlement: only a recorded zero-volume first minute
        # permits the second. Missing first-minute evidence is not a no-trade.
        entry=next((b for b in bars if b.started_at==start),None)
        if entry is not None and entry.volume_lots==0:
            second=start+timedelta(minutes=1)
            entry=next((b for b in bars if b.started_at==second),None)
    if entry is None or entry.volume_lots<=0:return None,'missing_entry'
    # For the immediate-entry comparison, match the historical minute target.
    net=compute_roundtrip_net_return(entry.open,terminal,1000,entry_date=day,exit_date=last,
        unit='board',buy_profile=PROFILE,sell_profile=PROFILE)['net_return']
    low=min(daily[d].low for d in sessions[i:i+horizon])
    limits=policy.limit_outcomes(reference=reference,bars=bars,start=start,end=end,terminal=terminal,
        holding_low=low,entry_date=day,exit_date=last)
    return dict(slot=slot,signal_at=_utc(signal),entry_date=day.isoformat(),exit_date=last.isoformat(),
        features=vector,reference=str(reference),net=float(net),win=int(net>0),limits=limits),None


def run_training(root,*,since,until,as_of,horizon,execute=False,confirmed=False,
                 clock=lambda:datetime.now(timezone.utc)):
    root=Path(root)
    now=clock();_utc(now);_utc(as_of)
    if (not root.is_dir() or root.is_symlink() or type(since) is not date or type(until) is not date
        or not PROFILE.valid_from<=since<until<=PROFILE.valid_through or (until-since).days>730
        or as_of>now or as_of<datetime.combine(until,time(13,31),TAIPEI)
        or type(horizon) is not int or horizon not in (3,5) or type(execute) is not bool
        or execute and confirmed is not True):
        raise ValueError('Explicit bounded completed research range required')
    root=root.resolve()
    out=dict(schema=policy.SCHEMA,scope='TWSE2330',horizon=horizon,mode='execute' if execute else 'dry_run',
        status='blocked_data',missing=[],requests=0,mysql_writes=0,fit_calls=0,registered_models=0,
        historical_pit_certified=False,independent_blind_oos_verified=False,reused_historical_period=True,
        research_only=True,servable=False)
    for name in (DAILY_ARCHIVE,CALENDAR,ACTIONS,MINUTE_ARCHIVE):
        if not private_path(root,name).is_file():out['missing'].append(name)
    if out['missing']:return out
    calendars=ResearchCalendarStore(root/CALENDAR)
    cal=calendars.sessions_as_of(exchange='TWSE',since=since,until=until,prediction_at=as_of)
    if cal['status']!='available':return dict(out,missing=['historical_calendar_missing'])
    for source in cal['sources']:validate_calendar_supplements(source,as_of=as_of)
    sessions=cal['sessions']
    if len(sessions)<80:return dict(out,missing=['insufficient_calendar_sessions'])
    actions=Composite2330Actions(root/ACTIONS).actions_as_of(exchange='TWSE',symbol='2330',
        source=COMPOSITE_SOURCE,starts_on=since,ends_on=until,prediction_at=as_of)
    if actions['coverage_status']!='complete':return dict(out,missing=['historical_holder_action_coverage_missing'])
    events={a.effective_date for a in actions['actions'] if a.kind!='issuer_share_count_change'}
    daily=daily_rows(root,sessions,as_of)
    minutes,minute_sha,count=minute_groups(root,sessions,as_of)
    daily_sha=sha([list(daily[d].row()) for d in sorted(daily)])
    cohorts=[];roles={}
    for role,indices in zip(('training','holdout'),policy.partition(len(sessions),horizon)):
        rows=[];reasons=Counter()
        for i in indices:
            for slot in policy.SLOTS:
                row,reason=sample(sessions,daily,minutes,i,slot,horizon,events)
                if row is None:reasons[reason]+=1
                else:rows.append(row)
        cohorts.append(rows)
        roles[role]=dict(rows=len(rows),dates=len({r['entry_date'] for r in rows}),
            slots={slot:sum(r['slot']==slot for r in rows) for slot in policy.SLOTS},
            complete_limit_rows=sum(r['limits'] is not None for r in rows),exclusions=dict(reasons))
    out.update(roles=roles,official_sessions=len(sessions),daily_sessions=len(daily),
        minute_sessions=len(minutes),minute_rows=count)
    train,test=cohorts
    for role,rows in zip(('training','holdout'),cohorts):
        for family,subset in (('daily',[r for r in rows if r['slot']=='next_session']),
                              ('intraday',[r for r in rows if r['slot']!='next_session'])):
            minimum=policy.MIN_DATES if role=='training' else 10
            if len({r['entry_date'] for r in subset})<minimum or role=='training' and len({r['win'] for r in subset})!=2:
                out['missing'].append(role+'_'+family+'_minimum')
    if out['missing']:return out
    folder=Path(__file__).parent
    code=sha([[name,hashlib.sha256((folder/name).read_bytes()).hexdigest()] for name in (
        'research_2330_entry_training.py','research_2330_entry_policy.py','research_historical_minute_bootstrap.py',
        'daily_forecast_research.py','intraday_entry_model.py','trading_costs.py')])
    manifest=dict(schema=policy.SCHEMA,scope='TWSE2330',horizon=horizon,since=since.isoformat(),until=until.isoformat(),
        archive_as_of=_utc(as_of),code_sha256=code,daily_sha256=daily_sha,minute_sha256=minute_sha,
        calendar_sha256=sha([cal['sources'],[d.isoformat() for d in sessions]]),
        action_coverage_sha256=actions['coverage_sha256'],action_rows_sha256=sha([list(a.row()) for a in actions['actions']]),
        training_sha256=sha(train),holdout_sha256=sha(test),roles=roles,
        target='same_entry_session_3_or_5_day_close_price_only_net_return',
        embargo_sessions=policy.EMBARGO,discounts_bps=list(policy.DISCOUNTS),
        historical_pit_certified=False,reused_historical_period=True)
    version=sha(manifest);out['version']=version
    if not execute:return dict(out,status='ready_historical_research_only')
    registry=ResearchRegistry(private_path(root,REGISTRY));registry.initialize()
    key='2330-entry-research:'+version;token=registry.claim_job(key,now=clock(),seconds=600)
    if token is None:return dict(out,status='busy')
    try:
        for run in registry.status():
            if (run['model_id'],run['version'],run['horizon'])==(MODEL_ID,version,horizon):
                if run['artifact_kind']!=KIND or run['manifest']!=manifest:raise ValueError('Immutable model conflict')
                return dict(out,status='existing_entry_model',holdout=run['report']['holdout'])
        fitted=policy.fit_research(train,test)
        completed=clock()
        if completed<now or completed>datetime.now(timezone.utc):raise ValueError('Training clock invalid')
        with registry._connect('ro') as con:
            lease=con.execute('SELECT token,expires_at FROM research_job_lease WHERE job_key=?',(key,)).fetchone()
        if lease is None or lease[0]!=token or datetime.fromisoformat(lease[1])<=completed:
            raise ValueError('Entry training lease expired or was reclaimed')
        artifact=dict(schema=policy.SCHEMA,model_id=MODEL_ID,version=version,horizon=horizon,
            trained_at=_utc(completed),historical_pit_certified=False,independent_blind_oos_verified=False,
            reused_historical_period=True,research_only=True,servable=False,
            probability_calibrated=False,broker_fills_verified=False,**fitted)
        registry._register(model_id=MODEL_ID,version=version,horizon=horizon,report=artifact,manifest=manifest,kind=KIND)
        return dict(out,status='entry_model_registered',fit_calls=8,registered_models=1,holdout=fitted['holdout'])
    finally:registry.release_job(key,token)
