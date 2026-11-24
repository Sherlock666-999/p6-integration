"""Synthetic acquisition checks; never make real provider requests."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
import hashlib,json,sqlite3
from unittest.mock import patch
from urllib.request import Request

import pytest
from django.test import override_settings
from market.providers.fugle_http import fugle_urlopen
from market.providers.intraday import IntradayProviderError
from market.providers.minute_candles import MinuteSourceResponse,FugleMinuteCandleProvider
from market.services.fugle_minute_permission import record_historical_permission,reviewed_minute_permission
from market.services.research_historical_minute_backfill import (
    ARCHIVE,SOURCE,RECEIPTS,historical_url,ingest,run_backfill,groups_at,complete_day,windows,
)
from market.services.research_price_store import ResearchPriceStore
from market.services.research_total_return import TAIPEI
from market.services.research_calendar import ResearchCalendarStore
from tests.test_fugle_readonly_control import control,settings_for,NOW,KEY
from tests.test_m1_minute_source import permission


def make_grant(tmp_path):
    existing=permission(tmp_path)
    grant=tmp_path/'historical.json'
    record_historical_permission(KEY,existing,grant,confirmed=True,now=NOW)
    return existing,grant


def test_separate_historical_grant_and_account_budget(tmp_path):
    original,grant=make_grant(tmp_path)
    with pytest.raises(ValueError):
        reviewed_minute_permission(KEY,original,now=NOW,historical=True)
    with pytest.raises(ValueError):
        reviewed_minute_permission(KEY,grant,now=NOW)
    item=control(tmp_path)
    day=NOW.astimezone(TAIPEI).date()-timedelta(days=1)
    url=historical_url(day,day)
    request=Request(url,headers={'X-API-KEY':KEY})
    request.fugle_historical_minute=True
    with settings_for(item),override_settings(FUGLE_HISTORICAL_MINUTE_PERMISSION_FILE=grant),\
            patch('market.providers.fugle_http.datetime') as clock,\
            patch('market.providers.fugle_http._FUGLE_OPENER.open',return_value=BytesIO(b'{}')) as http:
        clock.now.return_value=NOW
        with fugle_urlopen(request,timeout=5) as response:
            assert response.read()==b'{}'
        assert http.call_count==1
    with sqlite3.connect(item.path) as c:
        assert c.execute('SELECT symbol,scope,status FROM request_run').fetchall()==[('2330','minute','received')]


@pytest.mark.parametrize('change',['duplicate','other_stock','wrong_frame','oversize','no_intent','no_grant'])
def test_historical_scope_rejects_before_reserving(tmp_path,change):
    _,grant=make_grant(tmp_path)
    item=control(tmp_path);day=NOW.astimezone(TAIPEI).date()-timedelta(days=1)
    url=historical_url(day,day)
    if change=='duplicate':url+='&timeframe=1'
    if change=='other_stock':url=url.replace('2330','6488')
    if change=='wrong_frame':url=url.replace('timeframe=1','timeframe=5')
    if change=='oversize':url=historical_url(day-timedelta(days=20),day)
    request=Request(url,headers={'X-API-KEY':KEY})
    request.fugle_historical_minute=change!='no_intent'
    with settings_for(item),override_settings(FUGLE_HISTORICAL_MINUTE_PERMISSION_FILE=None if change=='no_grant' else grant),\
            patch('market.providers.fugle_http.datetime') as clock,\
            patch('market.providers.fugle_http._FUGLE_OPENER.open') as http:
        clock.now.return_value=NOW
        with pytest.raises(IntradayProviderError):
            with fugle_urlopen(request,timeout=5):pass
        http.assert_not_called()
    with sqlite3.connect(item.path) as c:
        assert c.execute('SELECT COUNT(*) FROM request_run').fetchone()[0]==0


def test_grant_does_not_renew_and_requires_confirmation(tmp_path):
    original,grant=make_grant(tmp_path)
    before=grant.read_bytes()
    record_historical_permission(KEY,original,grant,confirmed=True,now=NOW+timedelta(seconds=30))
    assert grant.read_bytes()==before
    with pytest.raises(ValueError):
        record_historical_permission(KEY,original,tmp_path/'other.json',confirmed=False,now=NOW)


def packet(day,received,*,exchange='TWSE'):
    start=datetime.combine(day,datetime.min.time(),TAIPEI).replace(hour=9)
    data=[dict(date=(start+timedelta(minutes=i)).isoformat(),open=1000,high=1000,low=1000,close=1000,volume=3)
          for i in [*range(20),270]]
    return MinuteSourceResponse(json.dumps(dict(symbol='2330',exchange=exchange,timeframe='1',data=data)).encode(),
                                historical_url(day,day),received,200)


def test_backfill_preserves_actual_availability_and_idempotency(tmp_path):
    day=NOW.astimezone(TAIPEI).date()-timedelta(days=1)
    receipt=packet(day,NOW)
    first=ingest(tmp_path,receipt,first=day,last=day,permission_sha256='a'*64,now=NOW)
    again=ingest(tmp_path,receipt,first=day,last=day,permission_sha256='a'*64,now=NOW+timedelta(seconds=4))
    assert first['inserted']==21 and again['inserted']==0
    assert (tmp_path/RECEIPTS/(first['revision']+'.body')).read_bytes()==receipt.body
    assert not (tmp_path/'v3-cached-minute-observations.sqlite3').exists()
    rows=groups_at(tmp_path,day,day,NOW)[day]
    assert complete_day(rows) and rows[0].volume_shares==3000 and rows[0].source==SOURCE
    assert rows[0].available_at==NOW
    assert groups_at(tmp_path,day,day,NOW-timedelta(seconds=1))=={}
    with pytest.raises(ValueError):
        ingest(tmp_path,packet(day,NOW,exchange='TPEX'),first=day,last=day,permission_sha256='a'*64,now=NOW)


def test_plan_and_execute_resume_without_new_requests(tmp_path):
    day=NOW.astimezone(TAIPEI).date()-timedelta(days=1)
    while day.weekday()>=5:day-=timedelta(days=1)
    calendar=ResearchCalendarStore(tmp_path/'v3-calendar-observations.sqlite3')
    calendar.initialize()
    calendar.append_calendar(dict(exchange='TWSE',year=day.year,closed_dates=[],
        source_url='https://www.twse.com.tw/synthetic-calendar',fetched_at=NOW.isoformat()),observed_at=NOW)
    class Provider:
        requests=0
        def fetch_historical_receipt(self,first,last):
            assert first==last==day
            self.requests+=1
            return packet(day,NOW)
    provider=Provider()
    args=dict(first=day,last=day,clock=lambda:NOW)
    dry=run_backfill(tmp_path,**args)
    assert dry['status']=='backfill_planned' and dry['requests']==0 and not (tmp_path/ARCHIVE).exists()
    done=run_backfill(tmp_path,**args,execute=True,provider=provider,permission_sha256='a'*64)
    assert done['status']=='coverage_ready' and done['inserted']==21 and provider.requests==1
    again=run_backfill(tmp_path,**args,execute=True,provider=provider,permission_sha256='a'*64)
    assert again['status']=='coverage_ready' and again['requests']==0 and provider.requests==1


def test_historical_windows_bound_each_request():
    first,last=date(2024,11,21),date(2026,11,20)
    batches=list(windows(first,last))
    assert batches[0][0]==first and batches[-1][1]==last
    assert all(0<=(b-a).days<=19 for a,b in batches)
    assert all(b+timedelta(days=1)==c for (_,b),(c,_) in zip(batches,batches[1:]))
