"""Validate retained raw Fugle history and reuse the existing research batch writer.

No network, ORM, historical publication-time inference or alternate price store.
Turnover remains in the immutable raw receipt referenced by the job's evidence.
"""
from datetime import datetime, date, time, timezone
from decimal import Decimal
import hashlib
import json
import re
from urllib.parse import urlsplit, parse_qs

from market.providers.historical import parse_daily_candles
from market.providers.intraday import _reject_json_constant,IntradayProviderError
from market.services.research_daily_sync import sync_daily_batch, TAIPEI


VERSION='retained-raw-ohlcv-receipt-v1'


def promote_history_receipt(prices, calendars, *, body, receipt, exchange, symbol,
                            since, until, raw_reference, execute=False,
                            clock=lambda:datetime.now(timezone.utc)):
    """Only a complete, market-matched source window can advance its cursor.

    An already matching window is read-only and skips even the offline adapter.
    A conflict is reported and never silently resolves two competing values.
    """
    now=clock()
    if (exchange not in {'TWSE','TPEX'} or not isinstance(symbol,str)
            or re.fullmatch(r'[A-Za-z0-9._-]{1,12}',symbol) is None
            or type(since) is not date or type(until) is not date or since>until
            or type(execute) is not bool or not isinstance(body,bytes) or not 0<len(body)<=1_000_000
            or prices.path==calendars.path):
        raise ValueError('Explicit separate archives and bounded historical identity required')
    received=datetime.fromisoformat(receipt['received_at'])
    if received.utcoffset() is None or now.utcoffset() is None or received>now:
        raise ValueError('Actual receipt cannot be from the future')
    digest=hashlib.sha256(body).hexdigest()
    if receipt['http_status']!=200 or receipt['body_sha256']!=digest:
        raise ValueError('Successful exact original receipt required')
    url=urlsplit(receipt['source_url']);query=parse_qs(url.query)
    if (url.scheme!='https' or url.netloc!='api.fugle.tw'
            or url.path!='/marketdata/v1.0/stock/historical/candles/'+symbol
            or set(query)!={'from','to','timeframe','adjusted','fields','sort'}
            or any(query[k]!=[v] for k,v in dict(
                timeframe='D',adjusted='false',sort='asc',**{'from':since.isoformat(),'to':until.isoformat()}).items())):
        raise ValueError('Receipt URL does not prove the requested unadjusted daily source')
    fields=query['fields']
    if len(fields)!=1 or set(fields[0].split(',')) not in (
            {'open','high','low','close','volume'}, {'open','high','low','close','volume','turnover'}):
        raise ValueError('Unknown raw daily fields')
    payload=json.loads(body.decode('utf-8'),parse_float=Decimal,parse_constant=_reject_json_constant)
    if not isinstance(payload,dict):raise ValueError('Original receipt payload must be an object')
    if (payload.get('exchange','').upper()!=exchange or (payload.get('adjusted') is not None and payload.get('adjusted') is not False)
            or payload.get('market') not in (None,'TSE' if exchange=='TWSE' else 'OTC')):
        raise ValueError('Original market or adjustment identity conflicts')
    try:
        candles=parse_daily_candles(payload,symbol,since,until)
    except IntradayProviderError as error:
        raise ValueError('Retained source validation failed: '+error.code) from None
    schedule=calendars.sessions_as_of(exchange=exchange,since=since,until=until,prediction_at=now)
    if schedule['status']!='available':
        return dict(status='blocked_data',missing=['official_calendar_unavailable'],inserted=0,actual_http_requests=0)
    dates={row.trade_date for row in candles};expected=set(schedule['sessions'])
    missing=sorted(expected-dates);extra=sorted(dates-expected)
    result=dict(version=VERSION,exchange=exchange,symbol=symbol,since=since.isoformat(),until=until.isoformat(),
        rows=len(candles),expected_sessions=len(expected),missing_scheduled_dates=[d.isoformat() for d in missing],
        outside_annual_schedule=[d.isoformat() for d in extra],source='FugleHistoricalProvider',
        body_sha256=digest,retrieved_at=receipt['received_at'],source_published_at=receipt.get('source_published_at'),
        adjustment_policy='raw_unadjusted',volume_unit='shares',turnover_unit='TWD',actual_http_requests=0,
        historical_availability_class='C_posthoc_pending_independent_PIT_evidence',inserted=0,
        features_created=0,production_predictions_enabled=False)
    if missing or extra or any(row.open is None or row.high is None or row.low is None or row.volume_shares is None for row in candles):
        return dict(result,status='blocked_data',missing=['incomplete_source_window_not_assumed_tradable'])
    turnover=[row.get('turnover') for row in payload['data']]
    for value in turnover:
        if value is not None and (type(value) not in {int,Decimal} or not Decimal(value).is_finite() or value<0):
            raise ValueError('Turnover must be finite nonnegative TWD, never float/bool')
    result.update(turnover_present=sum(v is not None for v in turnover),
                  turnover_missing=sum(v is None for v in turnover),zero_volume=sum(row.volume_shares==0 for row in candles))
    prior=prices.as_of(exchange=exchange,symbol=symbol,timeframe='D',source='FugleHistoricalProvider',
        start_at=datetime.combine(since,time(0),TAIPEI),prediction_at=now) if prices.path.exists() else []
    by_day={row.bar_start_at.astimezone(TAIPEI).date():row for row in prior}
    conflicts=[]
    for row in candles:
        saved=by_day.get(row.trade_date)
        if saved and (saved.open,saved.high,saved.low,saved.close,saved.volume_shares)!=(
                row.open,row.high,row.low,row.close,row.volume_shares):
            conflicts.append(row.trade_date.isoformat())
    if conflicts:return dict(result,status='source_conflict',conflicting_dates=conflicts)
    if dates<=set(by_day):return dict(result,status='already_complete',adapter_calls=0)
    if not execute:return dict(result,status='dry_run',would_insert=sum(day not in by_day for day in dates))
    evidence=dict(version=VERSION,source_url=receipt['source_url'],body_sha256=digest,
        retrieved_at=receipt['received_at'],source_published_at=receipt.get('source_published_at'),
        raw_reference=raw_reference,adjustment_policy='raw_unadjusted',volume_unit='shares',turnover_unit='TWD',
        turnover_storage='original_raw_receipt_by_trading_date',historical_availability_class=result['historical_availability_class'])
    def replay(requested,start,end):
        if (requested,start,end)!=(symbol,min(expected),max(expected)):
            raise ValueError('Offline adapter range changed')
        return candles
    prices.initialize()
    batch=sync_daily_batch(prices,exchange=exchange,symbol=symbol,source='FugleHistoricalProvider',
        sessions=schedule['sessions'],fetch=replay,max_requests=1,max_wait_seconds=0,dry_run=False,clock=clock,
        calendar_sources=schedule['sources']+[dict(price_receipt=evidence)])
    return {**result,**{k:v for k,v in batch.items() if k!='requests'},
            'status':batch['status'],'inserted':batch['inserted'],'adapter_calls':batch['requests']}
