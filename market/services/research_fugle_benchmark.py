"""Promote licensed IR0001 minute endpoints; no stock-volume or daily-close proxy."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import hashlib
import json

from market.services.research_price_store import _utc
from market.services.research_return_evidence import BenchmarkObservation, FUGLE_TR_SOURCE, fugle_total_return_url
from market.services.research_total_return import TAIPEI


def _reject_constant(value):
    raise ValueError('Nonfinite JSON constant in index receipt')


def _level(value):
    if isinstance(value,bool) or not isinstance(value,(int,Decimal)):
        raise ValueError('Index levels must be decimal JSON numbers')
    number=Decimal(value)
    if not number.is_finite() or not 0<number<=Decimal('1000000'):
        raise ValueError('Index level outside evidence bounds')
    return number


def promote_benchmark_receipt(evidence, *, body, trade_date, fetched_at, execute=False):
    """The caller retains the exact HTTP receipt and its actual acquisition time.

    This reconstructs a benchmark endpoint, not historical feature availability,
    observed trading fills, a TPEx benchmark or a complete research cash label.
    Missing middle minutes are reported; neither endpoint may be substituted.
    """
    if (not isinstance(body,bytes) or not 0<len(body)<=5_000_000 or type(trade_date) is not date
            or type(execute) is not bool or _utc(fetched_at)>_utc(datetime.now(timezone.utc))):
        raise ValueError('Bounded original receipt, real acquisition and explicit mode required')
    payload=json.loads(body.decode('utf-8'),parse_float=Decimal,parse_constant=_reject_constant)
    identity=dict(symbol='IR0001',exchange='TWSE',market='TSE',type='INDEX',timeframe='1',sort='asc')
    if not isinstance(payload,dict) or any(payload.get(key)!=value for key,value in identity.items()):
        raise ValueError('Receipt is not the reviewed TWSE total-return minute index')
    rows=payload.get('data')
    if not isinstance(rows,list) or not 2<=len(rows)<=1000:
        raise ValueError('Bounded nonempty index endpoint path required')
    by_time={};previous=None
    for row in rows:
        if not isinstance(row,dict):raise ValueError('Index row must be an object')
        stamp=datetime.fromisoformat(row['date'].replace('Z','+00:00'))
        _utc(stamp);stamp=stamp.astimezone(TAIPEI)
        if (stamp.date()!=trade_date or stamp.second or stamp.microsecond
                or not time(9)<=stamp.time()<=time(13,30) or previous is not None and stamp<=previous
                or stamp+timedelta(minutes=1)>fetched_at):
            raise ValueError('Incomplete, duplicate, unordered or out-of-session index minute')
        opening,high,low,close=(_level(row[key]) for key in ('open','high','low','close'))
        if not low<=min(opening,close)<=max(opening,close)<=high:
            raise ValueError('Inconsistent index OHLC')
        by_time[stamp.time()]=(opening,close);previous=stamp
    if time(9) not in by_time or time(13,30) not in by_time:
        raise ValueError('Exact 09:00 opening and 13:30 terminal index minutes required')
    digest=hashlib.sha256(body).hexdigest()
    item=BenchmarkObservation('TWSE','IR0001',FUGLE_TR_SOURCE,trade_date,digest+'@'+_utc(fetched_at),
        fetched_at,fetched_at,fugle_total_return_url(trade_date),digest,
        'Fugle licensed TWSE IR0001 total-return index; first 09:00 minute open / last 13:30 minute close; volume unused',
        by_time[time(9)][0],by_time[time(13,30)][1],'TWSE')
    item.payload()
    result=dict(version='fugle-total-return-receipt-v1',source=FUGLE_TR_SOURCE,symbol='IR0001',exchange='TWSE',
        trade_date=trade_date.isoformat(),minute_rows=len(rows),minute_gaps=271-len(rows),
        source_url=item.source_url,document_sha256=digest,first_seen_at=_utc(fetched_at),available_at=_utc(fetched_at),
        volume_interpretation='unused_index_not_stock_shares',status='ready_to_promote',inserted=0,
        requests=0,mysql_writes=0,ready_research_labels=0,servable=False)
    if execute:
        evidence.initialize();result['inserted']=evidence.append_evidence([item]);result['status']='committed_benchmark_evidence'
    return result
