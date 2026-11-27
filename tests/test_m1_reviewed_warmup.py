"""Receipt-backed mixed prior warmup and live-only signal engineering."""
from datetime import date,datetime,time,timedelta
import json

import pytest

from market.providers.minute_candles import MinuteSourceResponse
from market.services.fugle_minute_permission import MINUTE_URL
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_historical_minute_backfill import RECEIPTS,historical_url,ingest
from market.services.research_historical_minute_cycle import save_m1_snapshot
from market.services.research_intraday_inputs import build_intraday_input
from market.services.research_intraday_lineage import reviewed_historical_session_receipt
from market.services.research_intraday_settlement import assemble_intraday_cash_inputs
from market.services.research_minute_source import ResearchMinuteSourceStore,SOURCE
from market.services.research_price_store import _utc
from market.services.research_total_return import TAIPEI


def body(days, *, history):
    rows=[]
    for day in days:
        opening=datetime.combine(day,time(9),TAIPEI)
        for minute in (*range(19),88,*([270] if history else [])):
            rows.append(dict(date=(opening+timedelta(minutes=minute)).isoformat(),
                             open=100,high=101,low=99,close=100,volume=10))
    return json.dumps(dict(symbol="2330",date=days[-1].isoformat(),exchange="TWSE",
                           market="TSE",type="EQUITY",timeframe="1",data=rows)).encode()


def test_historical_prior_receipt_allows_live_snapshot_and_rejects_tampering(tmp_path):
    signal=datetime(2026,11,23,10,30,tzinfo=TAIPEI)
    start=date(2026,11,9)
    days=[start+timedelta(days=i) for i in range(14) if (start+timedelta(days=i)).weekday()<5]
    calendars=ResearchCalendarStore(tmp_path/'v3-calendar-observations.sqlite3')
    calendars.initialize()
    seen=signal-timedelta(days=40)
    calendars.append_calendar(dict(exchange='TWSE',year=2026,closed_dates=[],
        source_url='https://www.twse.com.tw/isolated-calendar',fetched_at=_utc(seen)),observed_at=seen)
    hist_received=signal-timedelta(days=1)
    hist=MinuteSourceResponse(body(days,history=True),historical_url(days[0],days[-1]),hist_received,200)
    saved=ingest(tmp_path,hist,first=days[0],last=days[-1],permission_sha256='a'*64,now=hist_received)
    prices=ResearchMinuteSourceStore(tmp_path/'v3-cached-minute-observations.sqlite3')
    received=signal-timedelta(seconds=40)
    live=MinuteSourceResponse(body([signal.date()],history=False),MINUTE_URL,received,200)
    prices.ingest(live,permission_sha256='b'*64,now=received)
    args=dict(signal_at=signal,source=SOURCE,receipt_root=tmp_path)
    assert build_intraday_input(prices,calendars,**args)['status']=='blocked_data'
    first=save_m1_snapshot(tmp_path,prices,calendars,signal)
    assert first==dict(status='ready_intraday_input',missing=[],receipt_status='original_receipts_verified',inserted=1)
    assert save_m1_snapshot(tmp_path,prices,calendars,signal)['inserted']==0
    settlement=assemble_intraday_cash_inputs(tmp_path,signal_at=signal,horizon=3,
        as_of=signal+timedelta(days=4),profile=None)
    assert settlement['input_status']=='ready_intraday_input'
    assert 'original_exit_minute_receipt_missing' in settlement['missing']
    selected=reviewed_historical_session_receipt(tmp_path,days[-1],signal)
    assert selected.body==hist.body
    assert selected.received_at==hist_received
    candles=selected.candles(days[-1],signal)
    assert candles[-1].started_at==datetime.combine(days[-1],time(13,30),TAIPEI)
    assert {bar.started_at.astimezone(TAIPEI).date() for bar in candles}=={days[-1]}
    assert selected.candles(days[-1],hist_received-timedelta(seconds=1)) is None
    original=tmp_path/RECEIPTS/(saved['revision']+'.body')
    original.write_bytes(original.read_bytes()+b' ')
    with pytest.raises(ValueError,match='SHA-mismatched'):
        build_intraday_input(prices,calendars,reviewed_warmup=True,**args)
