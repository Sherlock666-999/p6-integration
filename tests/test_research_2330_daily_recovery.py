"""Synthetic receipt recovery; no external request or production database."""
import base64,csv,gzip,hashlib,json
from datetime import date,datetime,time,timedelta,timezone
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command,CommandError
from django.test import override_settings

from market.providers.research_daily_quotes import parse_twse_daily_csv
from market.services import research_2330_daily_recovery as recovery
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_companies import ResearchCompanyStore,CompanyObservation
from market.services.research_price_store import PriceObservation,ResearchPriceStore
from market.services.research_public_feeds import ResearchPublicFeedStore,sync_official_feed
from market.services.research_total_return import TAIPEI

DAY=date(2026,11,20)
NOW=datetime.combine(DAY,time(19),TAIPEI)
MISSING=(date(2026,11,18),date(2026,11,19))


def daily(day,source=recovery.FEED_SOURCE,close='2000',available=None,revision='fixture'):
    seen=datetime.combine(day,time(18),TAIPEI)
    return PriceObservation('TWSE','2330','D',source,
        datetime.combine(day,time.min if source==recovery.FEED_SOURCE else time(9),TAIPEI),
        datetime.combine(day,time(13,30),TAIPEI),seen,available or seen,revision,
        Decimal(1990),Decimal(2010),Decimal(1980),Decimal(close),1000000)


def feed_body(day,close='2000'):
    fields=['日期','證券代號','開盤價','最高價','最低價','收盤價','成交股數']
    stream=StringIO();writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
    writer.writerow(dict(zip(fields,[day.strftime('%Y%m%d'),'2330','1990','2010','1980',close,'1000000'])))
    writer.writerow(dict(zip(fields,[day.strftime('%Y%m%d'),'2317','100','101','99','100','2000'])))
    return stream.getvalue().encode('utf-8-sig')


class FixtureProvider:
    def __init__(self,day):self.day=day
    def fetch(self,key,*,clock):
        data=feed_body(self.day)
        header='attachment; filename="STOCK_DAY_ALL_'+self.day.strftime('%Y%m%d')+'.csv"'
        return dict(rows=parse_twse_daily_csv(data,fetched_at=clock(),content_disposition=header),
            fetched_at=clock(),response_sha256=hashlib.sha256(data).hexdigest(),http_status=200)


@pytest.fixture
def workspace(tmp_path):
    cal=ResearchCalendarStore(tmp_path/recovery.CALENDAR);cal.initialize()
    seen=NOW-timedelta(days=70)
    cal.append_calendar(dict(exchange='TWSE',year=2026,closed_dates=[],
        source_url='https://www.twse.com.tw/fixture',fetched_at=seen.isoformat()),observed_at=seen)
    companies=ResearchCompanyStore(tmp_path/recovery.COMPANY);companies.initialize()
    companies.append_companies([CompanyObservation('TWSE','2330','fixture',(), '24',True,'TWD',1000,
        'isolated-directory',seen.date(),seen,seen,'fixture-company')])
    prices=ResearchPriceStore(tmp_path/recovery.PRICE);prices.initialize()
    days,_=recovery._sessions(cal,NOW)
    prices.append([daily(d) for d in days if d not in MISSING])
    feeds=ResearchPublicFeedStore(tmp_path/recovery.FEED);feeds.initialize()
    for day in (MISSING[0],DAY):
        acquired=datetime.combine(day,time(18),TAIPEI)
        result=sync_official_feed(feeds,source_key=recovery.FEED_KEY,
            provider=FixtureProvider(day),clock=lambda:acquired)
        assert result['status']=='committed'
    return tmp_path,prices,feeds


def raw_receipt(root,day,*,bad_sha=False):
    root.mkdir(exist_ok=True)
    payload=dict(stat='OK',date=day.strftime('%Y%m%d'),tables=[dict(
        fields=['證券代號','開盤價','最高價','最低價','收盤價','成交股數','成交金額','成交筆數'],
        data=[['2330','1990','2010','1980','2000','1000000','2000000000','100']])])
    body=json.dumps(payload,ensure_ascii=False).encode()
    received=NOW-timedelta(minutes=10)
    url='https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date='+day.strftime('%Y%m%d')+'&type=ALLBUT0999&response=json'
    record=dict(archive_version=1,date=day.isoformat(),kind='trading',source=recovery.RAW_SOURCE,
        source_url=url,retrieved_at_utc=received.isoformat(),
        receipt_sha256='a'*64 if bad_sha else hashlib.sha256(body).hexdigest(),
        response_date_status='matched',raw_response_b64=base64.b64encode(body).decode())
    (root/(day.strftime('%Y%m%d')+'.json.gz')).write_bytes(gzip.compress(json.dumps(record).encode()))


def snapshot(root):
    return {p.name:p.read_bytes() for p in root.glob('*.sqlite3')}


def test_older_retained_batch_and_original_receipt_recover_without_backdating(workspace):
    root,prices,feeds=workspace
    raw=root/'raw';raw_receipt(raw,MISSING[1])
    before=snapshot(root)
    latest=feeds.observations_as_of(source_key=recovery.FEED_KEY,prediction_at=NOW,latest_members_only=True)
    assert {r['trade_date'] for r in latest}=={DAY.isoformat()}
    preview=recovery.run(root,raw_root=raw,clock=lambda:NOW)
    assert preview['status']=='ready_recovery'
    assert preview['missing_dates']==[d.isoformat() for d in MISSING]
    assert [row['source'] for row in preview['recoverable_dates']]==list(recovery.SOURCES)
    assert snapshot(root)==before
    actual=recovery.run(root,raw_root=raw,execute=True,clock=lambda:NOW)
    assert actual['status']=='recovered' and actual['inserted']==2 and actual['remaining_dates']==[]
    assert actual['requests']==actual['fit_calls']==actual['predictions_inserted']==actual['mysql_writes']==0
    for source,day in zip(recovery.SOURCES,MISSING):
        args=dict(exchange='TWSE',symbol='2330',timeframe='D',source=source,
            start_at=datetime.combine(day,time.min,TAIPEI),
            end_at=datetime.combine(day+timedelta(days=1),time.min,TAIPEI))
        assert prices.as_of(**args,prediction_at=NOW-timedelta(seconds=1))==[]
        rows=prices.as_of(**args,prediction_at=NOW)
        assert len(rows)==1 and rows[0].available_at==NOW and rows[0].first_seen_at<NOW
        assert rows[0].close==Decimal(2000)
    assert recovery.run(root,raw_root=raw,execute=True,clock=lambda:NOW)['status']=='already_complete'
    assert all((root/name).read_bytes()==data for name,data in before.items() if name!=recovery.PRICE)
    assert len(prices.jobs())==1


def test_unknown_dates_remain_blocked_and_latest_cursor_is_unchanged(workspace):
    root,prices,feeds=workspace
    state=feeds.status()
    report=recovery.run(root,execute=True,clock=lambda:NOW)
    assert report['status']=='partial_recovery' and report['inserted']==1
    assert report['remaining_dates']==[MISSING[1].isoformat()]
    assert report['unresolved']==[dict(date=MISSING[1].isoformat(),reason='official_source_receipt_missing')]
    again=recovery.run(root,execute=True,clock=lambda:NOW)
    assert again['status']=='blocked_data' and again['inserted']==0
    assert feeds.status()==state


def test_bad_wire_or_conflicting_sources_do_not_write(workspace):
    root,prices,_=workspace
    raw=root/'raw';raw_receipt(raw,MISSING[1],bad_sha=True)
    before=snapshot(root)
    with pytest.raises(ValueError,match='checksum'):
        recovery.run(root,raw_root=raw,execute=True,clock=lambda:NOW)
    assert snapshot(root)==before
    prices.append([daily(DAY,source=recovery.RAW_SOURCE,close='2005')])
    before=snapshot(root)
    blocked=recovery.run(root,execute=True,clock=lambda:NOW)
    assert blocked['status']=='source_conflict' and blocked['conflicts']==[DAY.isoformat()]
    assert snapshot(root)==before


def test_unknown_availability_existing_revision_never_claims_recovered(workspace):
    root,prices,_=workspace
    from dataclasses import replace
    raw=root/'raw';raw_receipt(raw,MISSING[1])
    row,_=recovery._candidate(MISSING[1],None,ResearchCompanyStore(root/recovery.COMPANY),raw,NOW)
    prices.append([replace(row,available_at=None)])
    result=recovery.run(root,raw_root=raw,execute=True,clock=lambda:NOW)
    assert result['status']=='partial_recovery' and result['inserted']==1
    assert result['remaining_dates']==[MISSING[1].isoformat()]


def test_no_calendar_and_cli_execute_guard(tmp_path):
    before=snapshot(tmp_path)
    report=recovery.run(tmp_path,clock=lambda:NOW)
    assert report['status']=='blocked_data' and report['missing_archives']
    assert snapshot(tmp_path)==before
    with override_settings(INTRADAY_READ_ONLY_CACHE=False):
        with pytest.raises(CommandError):
            call_command('recover_2330_daily_warmup',root=tmp_path,execute=True,stdout=StringIO())
    assert snapshot(tmp_path)==before


def test_exact_event_lookup_rejects_unbounded_or_duplicate_keys(workspace):
    _,_,feeds=workspace
    for keys in ([],['2330:'+DAY.isoformat()]*2,[str(i) for i in range(22)]):
        with pytest.raises(ValueError):
            feeds.observations_for_events(source_key=recovery.FEED_KEY,event_keys=keys,prediction_at=NOW)


def test_approved_daily_job_runs_offline_recovery_even_if_fetch_failed(workspace,monkeypatch):
    root,prices,feeds=workspace
    from market.management.commands import run_public_daily_data as command
    from unittest.mock import Mock
    acquire=Mock(return_value=dict(status='failed',requests=1))
    monkeypatch.setattr(command,'run_public_daily_data',acquire)
    recover=recovery.run
    monkeypatch.setattr(command.warmup,'run',lambda root,**kwargs:recover(root,**kwargs,clock=lambda:NOW))
    output=StringIO()
    options=dict(official_archive=root/recovery.FEED,company_archive=root/recovery.COMPANY,
                 price_archive=root/recovery.PRICE,source_key=recovery.FEED_KEY,
                 recover_2330_warmup=True,source_authorized=True,execute=True,stdout=output)
    with override_settings(INTRADAY_READ_ONLY_CACHE=True):
        with pytest.raises(CommandError,match='Official source failed'):
            call_command('run_public_daily_data',**options)
    report=json.loads(output.getvalue())
    assert report['status']=='failed' and report['requests']==1
    assert report['warmup_recovery']['status']=='partial_recovery'
    assert report['warmup_recovery']['inserted']==1 and report['warmup_recovery']['requests']==0
    acquire.assert_called_once()
    with override_settings(INTRADAY_READ_ONLY_CACHE=True):
        with pytest.raises(CommandError):
            call_command('run_public_daily_data',**dict(options,source_key='tpex_daily_quotes'))
    acquire.assert_called_once()
