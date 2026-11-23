"""Isolated TWSE CSV and market-routing checks; no upstream requests."""
import csv
from datetime import datetime,timezone
from io import StringIO
import pytest

from market.providers.research_daily_quotes import parse_twse_daily_csv
from market.providers.research_official import OfficialResearchProvider,SOURCES
from market.services.research_public_feeds import ResearchPublicFeedStore,sync_official_feed
from market.services.research_companies import ResearchCompanyStore,CompanyObservation
from market.services.research_price_store import ResearchPriceStore
from market.services.research_daily_pipeline import run_public_daily_data
from datetime import date,timedelta

NOW=datetime(2026,11,21,12,tzinfo=timezone.utc)
HEADER='attachment; filename="STOCK_DAY_ALL_20261120.csv"'


def body(rows=None):
    fields=['日期','證券代號','證券名稱','成交股數','成交金額','開盤價','最高價','最低價','收盤價','漲跌價差','成交筆數']
    stream=StringIO();writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
    for code,close,volume in rows or [('2330','2000.00','1000000')]:
        row={name:'' for name in fields};row.update({'日期':'1151120','證券代號':code,'證券名稱':'fixture',
            '開盤價':'1990.00','最高價':'2010.00','最低價':'1980.00','收盤價':close,'成交股數':volume})
        writer.writerow(row)
    return stream.getvalue().encode('utf-8-sig')


def test_twse_keeps_text_prices_share_units_and_no_invented_limits():
    row=parse_twse_daily_csv(body(),fetched_at=NOW,content_disposition=HEADER)[0]
    assert row['exchange']=='TWSE' and row['source_key']=='twse_daily_quotes'
    assert row['close']=='2000.00' and row['volume_shares']==1000000 and row['ohlcv_complete']
    assert row['next_session_limit_up'] is None and row['limit_scope']=='not_provided'
    assert 'name' not in row and row['dataset']=='https://data.gov.tw/dataset/11549'


@pytest.mark.parametrize('case',['filename_date','missing_filename','duplicate','science','before_close'])
def test_twse_rejects_ambiguous_data(case):
    raw=body();header=HEADER;when=NOW
    if case=='filename_date':header=HEADER.replace('20261120','20261119')
    elif case=='missing_filename':header=''
    elif case=='duplicate':raw=body([('2330','2000.00','1'),('2330','2000.00','1')])
    elif case=='science':raw=body([('2330','2e3','1000')])
    else:when=datetime(2026,11,20,5,tzinfo=timezone.utc)
    with pytest.raises(ValueError):parse_twse_daily_csv(raw,fetched_at=when,content_disposition=header)


def test_twse_pipeline_routes_market_without_merging_fugle_and_is_idempotent(tmp_path):
    feeds=ResearchPublicFeedStore(tmp_path/'feeds.sqlite3')
    companies=ResearchCompanyStore(tmp_path/'companies.sqlite3');companies.initialize()
    companies.append_companies([CompanyObservation(market,'2330','fixture',(), '24',True,'TWD',1000,'isolated',
        date(2026,11,20),NOW-timedelta(days=1),NOW-timedelta(days=1),'v1') for market in ('TWSE','TPEX')])
    prices=ResearchPriceStore(tmp_path/'prices.sqlite3');calls=[]
    class Response:
        status=200;headers={'Content-Disposition':HEADER}
        def __enter__(self):return self
        def __exit__(self,*args):return False
        def geturl(self):return SOURCES['twse_daily_quotes']['url']
        def read(self,size):return body()[:size]
    def opener(request,**kwargs):calls.append(request);return Response()
    provider=OfficialResearchProvider(opener=opener)
    first=run_public_daily_data(feeds,companies,prices,execute=True,source_authorized=True,
        provider=provider,clock=lambda:NOW,source_key='twse_daily_quotes')
    second=run_public_daily_data(feeds,companies,prices,execute=True,source_authorized=True,
        provider=provider,clock=lambda:NOW,source_key='twse_daily_quotes')
    assert first['requests']==1 and first['promotion']['inserted']==1
    assert second['requests']==0 and second['promotion']['inserted']==0 and len(calls)==1
    with prices._connect('ro') as connection:
        assert connection.execute('SELECT DISTINCT exchange,source FROM research_price_bar').fetchall()==[('TWSE','TWSEOfficialDailyOpenData')]


def test_twse_latest_batch_rejects_date_regression(tmp_path):
    import hashlib
    feeds=ResearchPublicFeedStore(tmp_path/'feeds.sqlite3');feeds.initialize()
    class Provider:
        older=False
        def fetch(self,key,*,clock):
            data=body().replace(b'1151120',b'1151119') if self.older else body()
            header=HEADER.replace('20261120','20261119') if self.older else HEADER
            return dict(rows=parse_twse_daily_csv(data,fetched_at=clock(),content_disposition=header),fetched_at=clock(),
                response_sha256=hashlib.sha256(data).hexdigest(),http_status=200)
    provider=Provider();sync_official_feed(feeds,source_key='twse_daily_quotes',provider=provider,clock=lambda:NOW)
    provider.older=True
    with pytest.raises(ValueError):sync_official_feed(feeds,source_key='twse_daily_quotes',provider=provider,clock=lambda:NOW+timedelta(hours=13))
    assert {row['trade_date'] for row in feeds.observations_as_of(source_key='twse_daily_quotes',prediction_at=NOW+timedelta(hours=13),latest_members_only=True)}=={'2026-11-20'}
