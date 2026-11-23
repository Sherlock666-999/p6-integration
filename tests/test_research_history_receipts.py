"""Synthetic engineering receipts, never real history or strategy performance."""
from datetime import date,datetime,timezone,timedelta
from decimal import Decimal
import hashlib
import json

import pytest
from market.services.research_history_receipts import promote_history_receipt
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_price_store import ResearchPriceStore

NOW=datetime(2026,11,22,8,tzinfo=timezone.utc)


@pytest.fixture
def inputs(tmp_path):
    prices=ResearchPriceStore(tmp_path/'prices.sqlite3')
    calendars=ResearchCalendarStore(tmp_path/'calendar.sqlite3');calendars.initialize()
    calendars.append_calendar(dict(exchange='TWSE',year=2021,closed_dates=[],
        source_url='https://www.twse.com.tw/synthetic-calendar',fetched_at=(NOW-timedelta(hours=1)).isoformat()),
        observed_at=NOW-timedelta(hours=1))
    payload=dict(symbol='2330',exchange='TWSE',market='TSE',timeframe='D',sort='asc',data=[
        dict(date=day,open=10,high=12,low=9,close=11,volume=1234,turnover=13574) for day in ('2021-01-04','2021-01-05')])
    return prices,calendars,payload


def promote(inputs,execute=False,clock=lambda:NOW,**changes):
    prices,calendars,payload=inputs
    body=json.dumps(payload).encode()
    receipt=dict(http_status=200,received_at=(NOW-timedelta(minutes=1)).isoformat(),
        body_sha256=hashlib.sha256(body).hexdigest(),source_published_at=None,
        source_url='https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/2330?from=2021-01-04&to=2021-01-05&timeframe=D&adjusted=false&fields=open,high,low,close,volume,turnover&sort=asc')
    receipt.update(changes)
    return promote_history_receipt(prices,calendars,body=body,receipt=receipt,exchange='TWSE',symbol='2330',
        since=date(2021,1,4),until=date(2021,1,5),raw_reference='isolated-receipt.json',execute=execute,clock=clock)


def test_dry_run_has_no_output_archive_or_http(inputs):
    result=promote(inputs)
    assert result['status']=='dry_run' and result['would_insert']==2
    assert result['actual_http_requests']==0 and not inputs[0].path.exists()


def test_real_writer_keeps_units_actual_time_receipt_and_idempotent_resume(inputs):
    result=promote(inputs,execute=True)
    prices=inputs[0]
    assert result['inserted']==2 and result['turnover_present']==2 and result['actual_http_requests']==0
    rows=prices.as_of(exchange='TWSE',symbol='2330',timeframe='D',source='FugleHistoricalProvider',
                      start_at=datetime(2021,1,1,tzinfo=timezone.utc),prediction_at=NOW)
    assert len(rows)==2 and rows[0].volume_shares==1234 and rows[0].first_seen_at==NOW
    assert rows[0].close==Decimal('11')
    assert prices.as_of(exchange='TWSE',symbol='2330',timeframe='D',source='FugleHistoricalProvider',
        start_at=datetime(2021,1,1,tzinfo=timezone.utc),prediction_at=datetime(2021,2,1,tzinfo=timezone.utc))==[]
    prior=prices.path.read_bytes()
    again=promote(inputs,execute=True,clock=lambda:NOW+timedelta(minutes=2))
    assert again['status']=='already_complete' and again['inserted']==0 and again['adapter_calls']==0
    assert prices.path.read_bytes()==prior
    plan=prices.runs()[0]['plan']
    assert plan['calendar_sources'][-1]['price_receipt']['body_sha256']==result['body_sha256']
    assert plan['calendar_sources'][-1]['price_receipt']['turnover_unit']=='TWD'


def test_incomplete_window_is_not_relabelled_holiday_or_complete(inputs):
    inputs[2]['data'].pop()
    result=promote(inputs,execute=True)
    assert result['status']=='blocked_data' and result['missing_scheduled_dates']==['2021-01-05']
    assert not inputs[0].path.exists()


def test_source_hash_adjustment_and_future_receipt_are_rejected(inputs):
    with pytest.raises(ValueError,match='original receipt'):
        promote(inputs,execute=True,body_sha256='0'*64)
    with pytest.raises(ValueError,match='future'):
        promote(inputs,execute=True,received_at=(NOW+timedelta(seconds=1)).isoformat())
    inputs[2]['adjusted']=True
    with pytest.raises(ValueError,match='adjustment'):
        promote(inputs,execute=True)
    assert not inputs[0].path.exists()


def test_conflicting_existing_source_value_is_preserved(inputs):
    promote(inputs,execute=True)
    original=inputs[0].path.read_bytes()
    inputs[2]['data'][0]['close']=10
    result=promote(inputs,execute=True)
    assert result['status']=='source_conflict' and result['conflicting_dates']==['2021-01-04']
    assert inputs[0].path.read_bytes()==original
