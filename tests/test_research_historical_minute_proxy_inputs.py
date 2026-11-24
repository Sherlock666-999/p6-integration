"""Real SQLite fixtures for proxy warmup, no real API calls or M1 writes."""
from datetime import date,datetime,time,timedelta
from decimal import Decimal
import json
from market.providers.minute_candles import MinuteSourceResponse
from market.services.fugle_minute_permission import MINUTE_URL
from market.services.research_minute_source import ResearchMinuteSourceStore
from market.services import research_historical_minute_proxy_inputs as proxy
from market.services.research_historical_minute_backfill import ARCHIVE,SOURCE
from market.services.research_minute_cache import SOURCE as LEGACY
from market.services.research_price_store import PriceObservation,ResearchPriceStore,_utc
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_total_return import TAIPEI
from market.services.research_historical_minute_bootstrap import _features
from market.services.intraday_entry_model import MinuteBar


def fixture(root):
    day=date(2026,11,20)
    days=[]
    cursor=day-timedelta(days=20)
    while cursor<=day:
        if cursor.weekday()<5:days.append(cursor)
        cursor+=timedelta(days=1)
    days=days[-11:]
    signal=datetime.combine(day,time(10,30),TAIPEI)
    seen=datetime.combine(days[0]-timedelta(days=1),time(8),TAIPEI)
    calendar=ResearchCalendarStore(root/'v3-calendar-observations.sqlite3');calendar.initialize()
    calendar.append_calendar(dict(exchange='TWSE',year=2026,closed_dates=[],
        source_url='https://www.twse.com.tw/synthetic-calendar',fetched_at=_utc(seen)),observed_at=seen)
    historical=ResearchPriceStore(root/ARCHIVE);historical.initialize()
    legacy=ResearchPriceStore(root/proxy.LEGACY_ARCHIVE);legacy.initialize()
    groups={};history=[];cache=[];today=[]
    for i,d in enumerate(days):
        rows=[]
        for minute in [*range(265),270]:
            start=datetime.combine(d,time(9),TAIPEI)+timedelta(minutes=minute)
            p=Decimal(1000+5*(i%4))
            if d==day and minute>=89:continue
            observed=(start+timedelta(minutes=1)) if d==day else datetime.combine(d,time(15),TAIPEI)
            source=proxy.ORIGINAL_SOURCE if d==day else SOURCE if i<5 else LEGACY
            row=PriceObservation('TWSE','2330','1m',source,start,start+timedelta(minutes=1),
                observed,observed,'a'*64,p,p,p,p,(10+i)*1000)
            (today if d==day else history if source==SOURCE else cache).append(row)
            rows.append(MinuteBar(start,p,p,p,p,10+i))
        groups[d]=rows
    historical.append(history);legacy.append(cache)
    # Ingest a synthetic original response through the actual receipt path.
    packet=dict(symbol='2330',exchange='TWSE',market='TSE',type='EQUITY',timeframe='1',
        date=day.isoformat(),data=[dict(date=_utc(r.bar_start_at),open=int(r.open),high=int(r.high),
            low=int(r.low),close=int(r.close),volume=r.volume_shares//1000) for r in today])
    received=signal-timedelta(seconds=35)
    store=ResearchMinuteSourceStore(legacy.path)
    store.ingest(MinuteSourceResponse(json.dumps(packet).encode(),MINUTE_URL,received,200),
        permission_sha256='b'*64,now=received)
    return days,signal,groups


def test_proxy_uses_identical_feature_transform_with_current_original(tmp_path,monkeypatch):
    days,signal,groups=fixture(tmp_path)
    result=proxy.build_proxy_input(tmp_path,signal)
    assert result['status']=='ready_proxy_input'
    assert result['features']==_features(groups,days,10,signal)
    assert len(result['provenance']['sessions'])==11
    assert result['provenance']['sessions'][-1]['source']==proxy.ORIGINAL_SOURCE
    assert result['historical_pit_certified'] is False and result['servable'] is False
    assert proxy.warmup_status(tmp_path,day=days[-1],as_of=signal)['status']=='warmup_ready'
    assert not (tmp_path/'v3-intraday-feature-observations.sqlite3').exists()


def test_proxy_does_not_use_legacy_current_or_unverified_receipt(tmp_path,monkeypatch):
    days,signal,_=fixture(tmp_path)
    def invalid(*a):raise FileNotFoundError('synthetic missing original')
    monkeypatch.setattr(proxy,'original_minute_receipt_proofs',invalid)
    result=proxy.build_proxy_input(tmp_path,signal)
    assert result['missing']==['current_original_receipt_unverified']
    monkeypatch.setattr(proxy,'original_rows',lambda *a:[])
    result=proxy.build_proxy_input(tmp_path,signal)
    assert result['missing']==['current_original_minute_missing']


def test_future_arrival_is_not_current_signal_evidence(tmp_path,monkeypatch):
    days,signal,_=fixture(tmp_path)
    real=proxy.original_rows
    def hide_current(root,first,last,as_of):
        rows=real(root,first,last,as_of)
        return [] if first==days[-1] else rows
    monkeypatch.setattr(proxy,'original_rows',hide_current)
    assert proxy.build_proxy_input(tmp_path,signal)['missing']==['current_original_minute_missing']
