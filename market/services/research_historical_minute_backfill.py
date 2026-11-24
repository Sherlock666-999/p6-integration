"""Licensed, bounded 2330 minute backfill; never historical PIT or M1 data."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from time import sleep
from urllib.parse import urlencode

from market.providers.intraday import IntradayProviderError
from market.providers.minute_candles import parse_minute_payload
from market.services.fugle_minute_permission import HISTORICAL_MINUTE_URL
from market.services.research_calendar import ResearchCalendarStore, validate_calendar_supplements
from market.services.research_minute_cache import SOURCE as LEGACY_SOURCE
from market.services.research_minute_source import _write_once
from market.services.research_price_store import PriceObservation, ResearchPriceStore, _utc
from market.services.research_shadow_models import sha,check_sha
from market.services.research_total_return import TAIPEI
from market.services.trading_costs import ordinary_stock_tick

ARCHIVE='v3-historical-minute-backfill.sqlite3'
LEGACY_ARCHIVE='v3-cached-minute-observations.sqlite3'
SOURCE='historical-minute:FugleMinuteCandleProvider'
RECEIPTS='v3-historical-minute-receipts'
SCHEMA='2330-historical-minute-backfill-v1'
START=date(2023,5,23)
MAX_DAYS=730


def root_path(root):
    root=Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Existing private research root required')
    return root.resolve()


def checked_path(root,name):
    path=root/name
    for suffix in ('','-wal','-journal','-shm'):
        item=Path(str(path)+suffix)
        if item.is_symlink() or (item.exists() and not item.is_file()):
            raise ValueError('Archive alias rejected')
    if path.exists() and path.stat().st_size>300_000_000:
        raise ValueError('Minute archive exceeds bounded budget')
    return path


def historical_url(first,last):
    return HISTORICAL_MINUTE_URL+'?'+urlencode({'from':first.isoformat(),'to':last.isoformat(),
        'timeframe':'1','fields':'open,high,low,close,volume'})


def windows(first,last):
    while first<=last:
        stop=min(first+timedelta(days=19),last)
        yield first,stop
        first=stop+timedelta(days=1)


def groups_at(root,first,last,as_of,*,backfill=True):
    """Select whole sessions, not arbitrary rows across conflicting sources."""
    sources=[(LEGACY_ARCHIVE,LEGACY_SOURCE)]
    if backfill:
        sources.append((ARCHIVE,SOURCE))
    combined={}
    for name,source in sources:
        path=checked_path(root,name)
        if not path.is_file():
            continue
        rows=ResearchPriceStore(path).as_of(exchange='TWSE',symbol='2330',timeframe='1m',
            source=source,start_at=datetime.combine(first,time.min,TAIPEI),
            end_at=datetime.combine(last+timedelta(days=1),time.min,TAIPEI),prediction_at=as_of)
        if len(rows)>6000:
            raise ValueError('Minute batch exceeds row budget')
        local={}
        for row in rows:
            row.row()
            day=row.bar_start_at.astimezone(TAIPEI).date()
            local.setdefault(day,[]).append(row)
        for day,day_rows in local.items():
            previous=combined.get(day)
            # A fully observed legacy day need not be fetched again. Prefer a
            # complete historical response if available; never mix rows per day.
            if previous is None or complete_day(day_rows) or not complete_day(previous):
                combined[day]=day_rows
    return combined


def complete_day(rows):
    # Endpoint coverage plus a minimum observed-minute count, not a claim that
    # every minute traded or that exchange execution is certified.
    traded=[r for r in rows if r.volume_shares is not None and r.volume_shares>0]
    return (len(traded)>=20 and traded[0].bar_start_at.astimezone(TAIPEI).time()==time(9)
            and traded[-1].bar_start_at.astimezone(TAIPEI).time()==time(13,30))


def plan(root,first,last,now):
    calendar=checked_path(root,'v3-calendar-observations.sqlite3')
    if not calendar.is_file():
        return None,[],[]
    reviewed=ResearchCalendarStore(calendar).sessions_as_of(exchange='TWSE',since=first,until=last,prediction_at=now)
    if reviewed['status']!='available':
        return None,[],[]
    for source in reviewed['sources']:
        validate_calendar_supplements(source,as_of=now)
    sessions=set(reviewed['sessions'])
    missing=[];batches=[]
    for start,end in windows(first,last):
        groups=groups_at(root,start,end,now)
        gaps=sorted(day for day in sessions if start<=day<=end and not complete_day(groups.get(day,[])))
        if gaps:
            missing.extend(gaps)
            batches.append((gaps[0],gaps[-1]))
    return sessions,missing,batches


def ingest(root,receipt,*,first,last,permission_sha256,now):
    check_sha(permission_sha256);_utc(receipt.received_at);_utc(now)
    if (receipt.source_url!=historical_url(first,last) or receipt.http_status!=200
            or receipt.received_at>now or last>=receipt.received_at.astimezone(TAIPEI).date()
            or type(receipt.body) is not bytes or not 0<len(receipt.body)<=5_000_000):
        raise ValueError('Invalid completed historical receipt')
    folder=root/RECEIPTS
    if folder.is_symlink() or folder.resolve().parent!=root:
        raise ValueError('Private historical receipt directory alias rejected')
    folder.mkdir(exist_ok=True)
    body_sha=hashlib.sha256(receipt.body).hexdigest()
    revision=sha([receipt.source_url,body_sha])
    _write_once(folder/(revision+'.body'),receipt.body)
    def reject(value):
        raise ValueError('Nonfinite historical number')
    doc=json.loads(receipt.body.decode('utf-8'),parse_float=Decimal,parse_constant=reject)
    if (not isinstance(doc,dict) or doc.get('exchange')!='TWSE'
            or doc.get('market','TSE')!='TSE' or doc.get('type','EQUITY')!='EQUITY'):
        raise ValueError('Historical market/type mismatch')
    bars=parse_minute_payload(doc,'2330')
    if not bars or len(bars)>20*266:
        raise ValueError('Historical response outside bounded minute count')
    meta_path=folder/(revision+'.json')
    observed=receipt.received_at
    if meta_path.exists():
        if meta_path.is_symlink() or meta_path.stat().st_size>16000:
            raise ValueError('Historical receipt manifest invalid')
        meta=json.loads(meta_path.read_text(encoding='utf-8'))
        if (meta['body_sha256']!=body_sha or meta['source_url']!=receipt.source_url
                or meta['schema']!=SCHEMA or meta['revision']!=revision):
            raise ValueError('Historical receipt manifest mismatch')
        observed=datetime.fromisoformat(meta['received_at'])
        if observed>receipt.received_at:
            raise ValueError('Historical receipt chronology reversed')
    else:
        meta=dict(schema=SCHEMA,revision=revision,body_sha256=body_sha,
            source_url=receipt.source_url,received_at=_utc(observed),permission_sha256=permission_sha256,
            historical_pit_certified=False)
    rows=[]
    for bar in bars:
        local=bar.started_at.astimezone(TAIPEI)
        if (not first<=local.date()<=last
                or not (time(9)<=local.time()<=time(13,24) or local.time()==time(13,30))
                or type(bar.volume_lots) is not int or not 0<=bar.volume_lots<2**63//1000
                or any(p%ordinary_stock_tick(p) for p in (bar.open,bar.high,bar.low,bar.close))):
            raise ValueError('Historical minute outside reviewed stock/session/tick')
        row=PriceObservation('TWSE','2330','1m',SOURCE,bar.started_at,bar.started_at+timedelta(minutes=1),
            observed,observed,revision,bar.open,bar.high,bar.low,bar.close,bar.volume_lots*1000)
        row.row()
        rows.append(row)
    _write_once(meta_path,json.dumps(meta,sort_keys=True,separators=(',',':'),allow_nan=False).encode())
    store=ResearchPriceStore(checked_path(root,ARCHIVE));store.initialize()
    inserted=store.append(rows)
    return dict(receipt_sha256=body_sha,revision=revision,rows=len(rows),inserted=inserted,received_at=_utc(observed))


def run_backfill(root,*,first,last,execute=False,max_requests=8,provider=None,permission_sha256=None,
                 spacing=2,clock=lambda:datetime.now(timezone.utc),pause=sleep):
    root=root_path(root);now=clock();_utc(now)
    if (type(first) is not date or type(last) is not date or first<START
            or not 0<=(last-first).days<=MAX_DAYS or last>=now.astimezone(TAIPEI).date()
            or type(max_requests) is not int or not 1<=max_requests<=40
            or type(spacing) is not int or not 1<=spacing<=60
            or type(execute) is not bool):
        raise ValueError('Bounded completed historical minute dates required')
    result=dict(schema=SCHEMA,scope='TWSE2330',since=first.isoformat(),until=last.isoformat(),
        mode='execute' if execute else 'dry_run',requests=0,inserted=0,fit_calls=0,mysql_writes=0,
        historical_pit_certified=False,research_only=True,servable=False,batches=[])
    sessions,missing,batches=plan(root,first,last,now)
    if sessions is None:
        return dict(result,status='blocked_calendar')
    result.update(official_sessions=len(sessions),sessions_missing=len(missing),planned_requests=len(batches))
    if not missing:
        return dict(result,status='coverage_ready')
    if not execute:
        return dict(result,status='backfill_planned',windows=[[a.isoformat(),b.isoformat()] for a,b in batches])
    if provider is None:
        raise ValueError('Controlled historical provider required')
    check_sha(permission_sha256)
    store=ResearchPriceStore(checked_path(root,ARCHIVE));store.initialize()
    key='historical-minute-backfill:TWSE2330'
    token=store.claim_job(key,now=clock(),seconds=3600)
    if token is None:
        return dict(result,status='busy')
    stopped=None
    try:
        # Replan under the lease. Existing completed windows are never downloaded
        # again merely because a previous process was interrupted.
        sessions,missing,batches=plan(root,first,last,clock())
        if sessions is None:
            return dict(result,status='blocked_calendar')
        for start,end in batches[:max_requests]:
            if result['requests']:
                pause(spacing)
            try:
                receipt=provider.fetch_historical_receipt(start,end)
                result['requests']+=1
                saved=ingest(root,receipt,first=start,last=end,permission_sha256=permission_sha256,now=clock())
            except IntradayProviderError as exc:
                # Format errors after a returned receipt have already been
                # counted; transport/HTTP failure before return is counted once.
                attempted=bool(getattr(exc,'fugle_request_attempted',False))
                if attempted:
                    result['requests']+=1
                stopped=exc.code
                result['retry_after_seconds']=exc.retry_after_seconds
                break
            result['inserted']+=saved['inserted']
            result['batches'].append(dict(since=start.isoformat(),until=end.isoformat(),**saved))
            groups=groups_at(root,start,end,clock())
            if any(not complete_day(groups.get(d,[])) for d in sessions if start<=d<=end):
                stopped='incomplete_response_sessions'
                break
        _,missing,remaining=plan(root,first,last,clock())
        result.update(sessions_missing=len(missing),remaining_requests=len(remaining))
        return dict(result,status='coverage_ready' if not missing else 'paused' if stopped else 'partial',
                    stop_reason=stopped)
    finally:
        store.release_job(key,token)
