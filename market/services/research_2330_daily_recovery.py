"""Bounded recovery of missing completed 2330 daily warmup observations.

Only two existing official sources are accepted. The latest-feed journal is
never rewound. No HTTP, ORM, prediction, fit, publication or scheduler mutation.
Recovered bars become usable no earlier than the actual recovery attempt.
"""
from dataclasses import replace
from datetime import datetime,time,timedelta,timezone
from decimal import Decimal
from pathlib import Path
import os

from market.services.research_calendar import ResearchCalendarStore,validate_calendar_supplements
from market.services.research_companies import ResearchCompanyStore
from market.services.research_price_store import PriceObservation,ResearchPriceStore,_utc
from market.services.research_public_feeds import ResearchPublicFeedStore
from market.services.research_shadow_models import sha
from market.services.research_total_return import ReturnBar,TAIPEI
from market.services.research_twse_csv import _raw_day,SOURCE as RAW_SOURCE

SCHEMA='2330-daily-warmup-recovery-v1'
PRICE='v3-cached-price-observations.sqlite3'
CALENDAR='v3-calendar-observations.sqlite3'
COMPANY='v3-company-observations.sqlite3'
FEED='v3-public-official-feeds.sqlite3'
FEED_KEY='twse_daily_quotes'
FEED_SOURCE='TWSEOfficialDailyOpenData'
SOURCES=(FEED_SOURCE,RAW_SOURCE)
JOB='2330-daily-warmup-recovery'


def _paths(root):
    root=Path(root)
    if not root.is_dir() or root.is_symlink():
        raise ValueError('Existing private research directory required')
    root=root.resolve()
    paths={name:root/name for name in (PRICE,CALENDAR,COMPANY,FEED)}
    identities=[]
    for path in paths.values():
        for suffix in ('','-wal','-journal','-shm'):
            item=Path(str(path)+suffix)
            if item.is_symlink() or (item.exists() and not item.is_file()):
                raise ValueError('Research archive alias rejected')
            if item.exists():
                if any(os.path.samefile(item,prior) for prior in identities):
                    raise ValueError('Research archives must be independent files')
                identities.append(item)
    return paths


def _sessions(calendars,now):
    local=now.astimezone(TAIPEI)
    last=local.date() if local.time()>=time(13,30) else local.date()-timedelta(days=1)
    schedule=calendars.sessions_as_of(exchange='TWSE',since=last-timedelta(days=65),
        until=last,prediction_at=now)
    if schedule['status']!='available':return [],None
    for source in schedule['sources']:validate_calendar_supplements(source,as_of=now)
    days=schedule['sessions'][-21:]
    if len(days)!=21:return [],None
    return days,sha(dict(sources=schedule['sources'],sessions=[d.isoformat() for d in days]))


def _prices(prices,days,now):
    seen={};conflicts=set()
    for source in SOURCES:
        rows=prices.as_of(exchange='TWSE',symbol='2330',timeframe='D',source=source,
            start_at=datetime.combine(days[0],time.min,TAIPEI),
            end_at=datetime.combine(days[-1]+timedelta(days=1),time.min,TAIPEI),prediction_at=now)
        if len(rows)>42:raise ValueError('Daily recovery input budget exceeded')
        dates=set()
        for row in rows:
            row.row();day=row.bar_start_at.astimezone(TAIPEI).date()
            if day not in days:raise ValueError('Saved price outside the official session list')
            if (day in dates or row.bar_end_at<datetime.combine(day,time(13,30),TAIPEI)
                or row.volume_shares is None or row.volume_shares<=0):
                conflicts.add(day)
            dates.add(day)
            previous=seen.get(day)
            if previous and (row.open,row.high,row.low,row.close)!=(previous.open,previous.high,previous.low,previous.close):
                conflicts.add(day)
            seen.setdefault(day,row)
    return seen,conflicts


def _ordinary(companies,received):
    company=companies.company_as_of(exchange='TWSE',symbol='2330',prediction_at=received)
    if (company is None or company['active'] is not True or company['currency']!='TWD'
        or company['lot_size']!=1000 or company['exchange']!='TWSE' or company['symbol']!='2330'):
        return None
    return company['revision']


def _observation(day,source,received,now,revision,values,volume):
    if type(volume) is not int or volume<=0:
        raise ValueError('Positive exact share volume required')
    ReturnBar('TWSE','2330',day,*values,volume,now,source,revision).validate()
    start=time.min if source==FEED_SOURCE else time(9)
    row=PriceObservation('TWSE','2330','D',source,datetime.combine(day,start,TAIPEI),
        datetime.combine(day,time(13,30),TAIPEI),received,now,revision,*values,volume)
    row.row();return row


def _candidate(day,quote,companies,raw_root,now):
    if quote is not None:
        received=datetime.fromisoformat(quote['available_at'])
        if (quote['exchange']!='TWSE' or quote['symbol']!='2330' or quote['trade_date']!=day.isoformat()
            or quote['parser_version']!='twse-official-daily-csv-v1' or received>now):
            raise ValueError('Retained official quote identity mismatch')
        company=_ordinary(companies,received)
        if company is None:return None,dict(reason='ordinary_directory_missing_at_acquisition')
        if quote['ohlcv_complete'] is not True:return None,dict(reason='retained_official_quote_incomplete')
        values=tuple(Decimal(quote[k]) for k in ('open','high','low','close'))
        volume=quote['volume_shares']
        revision=sha(dict(source=FEED_SOURCE,symbol='2330',trade_date=day.isoformat(),
            prices=[str(v) for v in values],volume_shares=volume))
        row=_observation(day,FEED_SOURCE,received,now,revision,values,volume)
        return row,dict(source=FEED_SOURCE,source_observation_revision=quote['revision'],
            company_revision=company,quote_sha256=sha(quote),received_at=_utc(received))
    if raw_root is None:return None,dict(reason='official_source_receipt_missing')
    path=raw_root/(day.strftime('%Y%m%d')+'.json.gz')
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError('Official receipt alias rejected')
    if not path.is_file():return None,dict(reason='official_source_receipt_missing')
    if path.stat().st_size>10_000_000:raise ValueError('Official receipt exceeds compressed size budget')
    rows,evidence=_raw_day(raw_root,day,now)
    if evidence['wire_sha_independently_recomputed'] is not True:
        return None,dict(reason='original_wire_bytes_not_verified')
    received=datetime.fromisoformat(evidence['retrieved_at'])
    company=_ordinary(companies,received)
    if company is None:return None,dict(reason='ordinary_directory_missing_at_acquisition')
    values=rows.get('2330')
    if not values or any(not values[k] for k in ('open','high','low','close','volume_shares')):
        return None,dict(reason='official_2330_ohlcv_missing')
    volume=Decimal(values['volume_shares'])
    if not volume.is_finite() or volume!=volume.to_integral_value() or not 0<volume<2**63:
        return None,dict(reason='official_positive_share_volume_missing')
    row=_observation(day,RAW_SOURCE,received,now,evidence['parsed_payload_sha256'],
        tuple(Decimal(values[k]) for k in ('open','high','low','close')),int(volume))
    return row,dict(source=RAW_SOURCE,company_revision=company,received_at=_utc(received),receipt=evidence)


def run(root,*,raw_root=None,execute=False,clock=lambda:datetime.now(timezone.utc)):
    if type(execute) is not bool:raise ValueError('Explicit recovery mode required')
    now=clock();_utc(now)
    if now>datetime.now(timezone.utc):raise ValueError('Actual recovery clock required')
    paths=_paths(root)
    if raw_root is not None:
        raw_root=Path(raw_root)
        if raw_root.is_symlink() or not raw_root.is_dir():raise ValueError('Existing original receipt directory required')
        raw_root=raw_root.resolve()
    result=dict(schema=SCHEMA,scope='TWSE2330',mode='execute' if execute else 'dry_run',
        checked_at=_utc(now),status='blocked_data',expected_dates=[],present_dates=[],missing_dates=[],
        conflicts=[],recoverable_dates=[],unresolved=[],inserted=0,requests=0,fit_calls=0,
        mysql_writes=0,predictions_inserted=0,production_predictions_enabled=False,
        availability_policy='actual_recovery_time_not_backdated')
    missing=[name for name in (PRICE,CALENDAR) if not paths[name].is_file()]
    if missing:return dict(result,missing_archives=missing)
    prices=ResearchPriceStore(paths[PRICE])
    days,calendar_sha=_sessions(ResearchCalendarStore(paths[CALENDAR]),now)
    if not days:return dict(result,unresolved=[dict(reason='official_21_session_calendar_unavailable')])
    present,conflicts=_prices(prices,days,now)
    absent=[d for d in days if d not in present]
    result.update(expected_dates=[d.isoformat() for d in days],present_dates=[d.isoformat() for d in days if d in present],
        missing_dates=[d.isoformat() for d in absent],conflicts=[d.isoformat() for d in sorted(conflicts)],
        calendar_sha256=calendar_sha)
    if conflicts:return dict(result,status='source_conflict')
    if not absent:return dict(result,status='already_complete')
    if not paths[COMPANY].is_file():
        return dict(result,missing_archives=[COMPANY])
    companies=ResearchCompanyStore(paths[COMPANY])
    quotes={}
    if paths[FEED].is_file():
        retained=ResearchPublicFeedStore(paths[FEED]).observations_for_events(source_key=FEED_KEY,
            event_keys=['2330:'+d.isoformat() for d in absent],prediction_at=now)
        quotes={date['trade_date']:date for date in retained}
    observations=[];proof=[]
    for day in absent:
        row,evidence=_candidate(day,quotes.get(day.isoformat()),companies,raw_root,now)
        if row is None:result['unresolved'].append(dict(date=day.isoformat(),**evidence));continue
        observations.append(row);proof.append(dict(date=day.isoformat(),**evidence))
    result['recoverable_dates']=proof
    if not observations:return result
    if not execute:return dict(result,status='ready_recovery')
    token=prices.claim_job(JOB,now=now,seconds=120)
    if token is None:return dict(result,status='busy')
    run_id=None
    try:
        # Recheck before committing. Do not replace either existing source.
        current=clock();_utc(current)
        if not now<=current<=datetime.now(timezone.utc):raise ValueError('Recovery clock changed')
        existing,conflicts=_prices(prices,days,current)
        if conflicts or any(d in existing for d in absent if d.isoformat() in {p['date'] for p in proof}):
            return dict(result,status='replan_required')
        old=prices.checkpoint(JOB);checkpoint=sha(dict(previous=old,evidence=proof,calendar=calendar_sha))
        run_id=prices.start_run(JOB,dict(schema=SCHEMA,calendar_sha256=calendar_sha,receipts=proof),
            now=current,lease_token=token)
        # Use the latest actual intake clock, not the earlier acquisition date.
        committed=clock();_utc(committed)
        if not current<=committed<=datetime.now(timezone.utc):raise ValueError('Recovery commit clock changed')
        rows=[replace(row,available_at=committed) for row in observations]
        outcome=dict(result,attempted_dates=[p['date'] for p in proof],
            recovery_available_at=_utc(committed),run_id=run_id)
        inserted=prices.append(rows,job_key=JOB,expected_checkpoint=old,checkpoint=checkpoint,
            lease_token=token,now=committed,run_id=run_id,run_result=outcome,
            expected_revisions=[None]*len(rows))
        run_id=None # Atomic append already completed the journal.
        # An identical revision with unknown availability may have prevented
        # insertion. Never claim a complete warmup merely from a commit.
        final,conflicts=_prices(prices,days,clock())
        remaining=[d.isoformat() for d in days if d not in final]
        recovered=[p['date'] for p in proof if p['date'] not in remaining
                   and p['date'] not in {d.isoformat() for d in conflicts}]
        status='source_conflict' if conflicts else (
            'recovered' if not remaining else 'partial_recovery' if recovered else 'blocked_data')
        return dict(outcome,status=status,inserted=inserted,checkpoint=checkpoint,
            recovered_dates=recovered,remaining_dates=remaining,conflicts=[d.isoformat() for d in sorted(conflicts)])
    except Exception:
        if run_id is not None:
            prices.finish_run(run_id,now=clock(),result=dict(status='failed',error_code='DAILY_RECOVERY_FAILED'))
        raise
    finally:
        prices.release_job(JOB,token)
