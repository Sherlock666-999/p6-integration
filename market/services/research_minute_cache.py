"""Conservative legacy-minute preservation using the existing research journal."""
from collections import Counter
from datetime import datetime,time,timedelta,timezone
from decimal import Decimal
import hashlib,json
from market.services.research_price_store import PriceObservation,_utc
from market.services.research_total_return import TAIPEI

SOURCE='cached-minute:FugleMinuteCandleProvider'
SCHEMA='readonly-minute-cache-acquisition-v1'
VOLUME_REFERENCE='https://developer.fugle.tw/docs/data/http-api/intraday/candles/'


def minute_observations(rows,*,exchange,symbol,observed_at):
    _utc(observed_at)
    if exchange!='TWSE' or symbol!='2330':raise ValueError('This reviewed minute preservation cohort is TWSE2330 only')
    observations=[];skipped=Counter();seen=set()
    for index,row in enumerate(rows):
        if index>=10000:raise ValueError('Minute batch exceeds 10000 rows; narrow the date window')
        if row['completed'] is not True:skipped['not_marked_complete']+=1;continue
        start=row['started_at'];_utc(start);local=start.astimezone(TAIPEI)
        if start.second or start.microsecond or local.date()!=row['trade_date'] or not time(9)<=local.time()<=time(13,30):
            raise ValueError('Invalid ordinary minute identity or trading session')
        if time(13,25)<=local.time()<time(13,30):raise ValueError('Unexpected ordinary-stock close-auction minute')
        end=start+timedelta(minutes=1)
        if end>observed_at:skipped['minute_not_yet_complete']+=1;continue
        if row['source']!='FugleMinuteCandleProvider':raise ValueError('Unknown legacy minute source/volume unit')
        if start in seen:raise ValueError('Duplicate cached stock minute')
        seen.add(start)
        lots=row['volume_lots']
        if type(lots) is not int or not 0<=lots<=(2**63-1)//1000:raise ValueError('Invalid ordinary-stock lot volume')
        values=[row[k] for k in ('open','high','low','close')]
        if any(not isinstance(v,Decimal) for v in values):raise ValueError('Cached minute prices must remain Decimal')
        revision=hashlib.sha256(json.dumps([SCHEMA,exchange,symbol,_utc(start),*[str(v) for v in values],lots],
            separators=(',',':'),allow_nan=False).encode()).hexdigest()
        item=PriceObservation(exchange,symbol,'1m',SOURCE,start,end,observed_at,observed_at,revision,*values,lots*1000)
        item.row();observations.append(item)
    return observations,dict(skipped)


def preserve_minute_batch(store,rows,*,exchange,symbol,since,until,execute=False,
                          clock=lambda:datetime.now(timezone.utc)):
    if type(execute) is not bool or since>until or (until-since).days>31:raise ValueError('Explicit bounded minute batch required')
    observed=clock();_utc(observed)
    observations,skipped=minute_observations(rows,exchange=exchange,symbol=symbol,observed_at=observed)
    if any(not since<=item.bar_start_at.astimezone(TAIPEI).date()<=until for item in observations):
        raise ValueError('Minute batch escaped its declared date range')
    manifest=dict(schema=SCHEMA,exchange=exchange,symbol=symbol,since=since.isoformat(),until=until.isoformat(),
        source=SOURCE,source_kind='readonly_local_cache_snapshot',source_http_receipt_available=False,
        volume_unit='ordinary_stock_lots_converted_to_shares',volume_reference=VOLUME_REFERENCE)
    key='minute-cache:'+hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()
    checksum=hashlib.sha256(json.dumps([[ _utc(r.bar_start_at),r.revision] for r in observations],separators=(',',':')).encode()).hexdigest()
    result=dict(**manifest,job_key=key,status='dry_run',observed_at=_utc(observed),complete_rows=len(observations),
        skipped=skipped,inserted=0,input_sha256=checksum,requests=0,mysql_writes=0,provider_control_writes=0,
        historical_pit_certified=False,source_published_at=None,source_original_received_at=None,servable=False)
    if not execute:return result
    store.initialize();token=store.claim_job(key,now=clock(),seconds=180)
    if token is None:return dict(result,status='busy')
    run=None
    try:
        previous=store.checkpoint(key)
        run=store.start_run(key,dict(manifest,input_sha256=checksum),now=clock(),lease_token=token)
        if previous==checksum:
            result['status']='unchanged_inputs';store.finish_run(run,now=clock(),result=result);return result
        inserted=store.append(observations,job_key=key,expected_checkpoint=previous,checkpoint=checksum,
            lease_token=token,now=clock(),run_id=run,run_result=result)
        return dict(result,status='committed',inserted=inserted)
    except Exception:
        if run:store.finish_run(run,now=clock(),result=dict(status='failed',error_code='MINUTE_CACHE_ARCHIVE_FAILED'))
        raise
    finally:store.release_job(key,token)
