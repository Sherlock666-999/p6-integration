"""Bounded current-clock orchestration; no past score or automatic promotion."""
from datetime import datetime,time,timedelta,timezone
from io import StringIO
import json
from time import sleep

from market.services.fugle_minute_permission import SOURCE
from market.services.research_calendar import ResearchCalendarStore,validate_calendar_supplements
from market.services.research_features import ResearchFeatureStore
from market.services.research_intraday_inputs import FEATURE_VERSION,build_intraday_input,validate_intraday_input
from market.services.research_historical_minute_bootstrap import CLOCKS
from market.services.research_historical_minute_shadow import (
    WINDOW,checked_path,registered,root_path,run_score,
)
from market.services.research_historical_minute_settlement import run_settlement
from market.services.research_price_store import ResearchPriceStore,_utc
from market.services.research_shadow_models import check_sha
from market.services.research_total_return import TAIPEI


def slot_at(now):
    _utc(now);local=now.astimezone(TAIPEI)
    for fixed in CLOCKS:
        signal=datetime.combine(local.date(),fixed,TAIPEI)
        if signal-timedelta(seconds=50)<=local<signal:
            return 'pre_signal',signal
        if signal<=local<=signal+timedelta(seconds=30):
            return 'score_only',signal
    if local.time()>=time(13,32):
        return 'close',None
    return 'idle',None


def collect_current(root,permission_file):
    from django.core.management import call_command
    output=StringIO()
    call_command('sync_m1_minute_source',root=root,permission_file=permission_file,
                 execute=True,stdout=output)
    return json.loads(output.getvalue())


def available_today(prices,day,now):
    if not prices.path.is_file():
        return []
    rows=prices.as_of(exchange='TWSE',symbol='2330',timeframe='1m',source=SOURCE,
        start_at=datetime.combine(day,time(9),TAIPEI),
        end_at=datetime.combine(day+timedelta(days=1),time.min,TAIPEI),prediction_at=now)
    if len(rows)>266:
        raise ValueError('Unexpected current session minute count')
    return [row for row in rows if row.volume_shares is not None and row.volume_shares>0]


def run_cycle(root,*,versions,permission_file,execute=False,clock=lambda:datetime.now(timezone.utc),
              pause=sleep,collector=collect_current):
    root=root_path(root);now=clock();_utc(now)
    if set(versions)!={3,5} or type(execute) is not bool or now>datetime.now(timezone.utc):
        raise ValueError('Explicit two pinned research horizons and actual clock required')
    for value in versions.values():check_sha(value)
    slot,signal=slot_at(now)
    report=dict(scope='TWSE2330',slot=slot,signal_at=_utc(signal) if signal else None,
        mode='execute' if execute else 'dry_run',requests=0,fit_calls=0,mysql_writes=0,
        snapshots_inserted=0,scores={},settlement=None,research_only=True,servable=False)
    if slot=='idle':
        return dict(report,status='idle_outside_live_clock')
    calendar_path=checked_path(root,'v3-calendar-observations.sqlite3')
    if not calendar_path.is_file():
        return dict(report,status='blocked_calendar')
    calendars=ResearchCalendarStore(calendar_path);day=now.astimezone(TAIPEI).date()
    calendar=calendars.sessions_as_of(exchange='TWSE',since=day,until=day,prediction_at=now)
    if calendar['status']!='available':
        return dict(report,status='blocked_calendar')
    for source in calendar['sources']:validate_calendar_supplements(source,as_of=now)
    opened=day in calendar['sessions']
    if slot!='close' and not opened:
        return dict(report,status='closed')
    if slot!='close':
        runs=registered(root,now)
        if any((h,versions[h]) not in runs for h in (3,5)):
            return dict(report,status='blocked_pinned_models')
    if not execute:
        return dict(report,status='planned_current_slot')
    prices=ResearchPriceStore(checked_path(root,'v3-cached-minute-observations.sqlite3'))
    rows=available_today(prices,day,now) if opened else []
    fresh=bool(rows and (rows[-1].bar_start_at.astimezone(TAIPEI).time()==time(13,30) if slot=='close'
                        else rows[-1].bar_end_at>=signal-timedelta(minutes=2)))
    # At/after signal no network response can become part of its PIT input.
    if opened and not fresh and slot in {'pre_signal','close'}:
        collected=collector(root,permission_file)
        report['requests']=collected['requests']
        report['source_status']=collected['status']
    else:
        report['source_status']='existing_or_no_request'
    if slot=='close':
        report['settlement']=run_settlement(root,execute=True,clock=clock)
        return dict(report,status='close_cycle_complete')
    remaining=(signal-clock()).total_seconds()
    if remaining>0:
        if remaining>50:
            raise ValueError('Unexpected clock reversal')
        pause(remaining)
    current=clock()
    if not signal<=current<=signal+WINDOW:
        return dict(report,status='outside_live_window')
    # Reuse an immutable current snapshot if another reviewed collector has
    # already saved it; otherwise build only from original available receipts.
    features=ResearchFeatureStore(checked_path(root,'v3-intraday-feature-observations.sqlite3'))
    existing=features.load_feature(exchange='TWSE',symbol='2330',prediction_at=signal,
        feature_version=FEATURE_VERSION) if features.path.is_file() else None
    if existing is None:
        payload=build_intraday_input(prices,calendars,signal_at=signal,receipt_root=root,source=SOURCE)
        if payload['status']!='ready_intraday_input':
            return dict(report,status='blocked_current_input',missing=payload['missing_reasons'])
        validate_intraday_input(payload,receipt_root=root)
        if clock()>signal+WINDOW:
            return dict(report,status='outside_live_window')
        features.initialize()
        report['snapshots_inserted']=int(features.save_feature(exchange='TWSE',symbol='2330',
            prediction_at=signal,feature_version=FEATURE_VERSION,input_sha256=payload['input_sha256'],
            source_cutoff=datetime.fromisoformat(payload['source_cutoff']),features=payload))
    for h in (3,5):
        value=run_score(root,horizon=h,version=versions[h],signal_at=signal,execute=True,clock=clock)
        report['scores'][str(h)]={k:v for k,v in value.items() if k!='record'}
    return dict(report,status='score_cycle_complete')
