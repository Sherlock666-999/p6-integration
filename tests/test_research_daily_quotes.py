"""Synthetic official CSV fixtures; actual network results are reported separately."""
import csv
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
from io import StringIO
import json

import pytest
from django.core.management import call_command

from market.providers.research_daily_quotes import parse_tpex_daily_csv
from market.providers.research_official import SOURCES,OfficialResearchProvider
from market.services.research_daily_quotes import promote_daily_quotes,PRICE_SOURCE
from market.services.research_public_feeds import ResearchPublicFeedStore,sync_official_feed,official_input_readiness
from market.services.research_companies import ResearchCompanyStore,CompanyObservation
from market.services.research_price_store import ResearchPriceStore

KEY='tpex_daily_quotes';NOW=datetime(2026,11,21,11,tzinfo=timezone.utc)
FIELDS=['資料日期','代號','名稱','收盤','漲跌','開盤','最高','最低','成交股數','成交金額','成交筆數','最後買價','最後賣價','發行股數','次日漲停價','次日跌停價']


def csv_body(rows=None):
    rows=rows or [('6488','441.50','7605000'),('00679B','40.00','1000'),('9999','--','0'),('7777','441.50','1000')]
    stream=StringIO();writer=csv.DictWriter(stream,fieldnames=FIELDS);writer.writeheader()
    for code,close,volume in rows:
        row={name:'' for name in FIELDS}
        row.update({'資料日期':'1151120','代號':code,'名稱':'fixture security','收盤':close,
            '開盤':'450.00','最高':'461.50','最低':'400.00' if code=='00679B' else '441.00',
            '成交股數':volume,'次日漲停價':'485.50','次日跌停價':'397.50'})
        if code=='00679B':row.update({'開盤':'40.00','最高':'41.00','最低':'39.00'})
        writer.writerow(row)
    return stream.getvalue().encode('utf-8-sig')


class Response:
    status=200
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def geturl(self):return SOURCES[KEY]['url']
    def read(self,size):return csv_body()[:size]


def test_csv_source_requests_its_actual_media_type():
    requests=[]
    def opener(request,**kwargs):requests.append(request);return Response()
    OfficialResearchProvider(opener=opener).fetch(KEY,clock=lambda:NOW)
    assert requests[0].get_header('Accept')=='text/csv'


def test_verified_four_dash_marker_is_missing_price_never_zero():
    row=parse_tpex_daily_csv(csv_body([('6488','----','0')]),fetched_at=NOW)[0]
    assert row['close'] is None and row['ohlcv_complete'] is False and row['volume_shares']==0


def test_csv_prices_stay_text_and_next_session_limits_are_not_current_limits():
    rows=parse_tpex_daily_csv(csv_body(),fetched_at=NOW)
    row=next(item for item in rows if item['symbol']=='6488')
    assert row['trade_date']=='2026-11-20' and row['close']=='441.50'
    assert row['volume_shares']==7605000 and type(row['volume_shares']) is int
    assert row['next_session_limit_up']=='485.50' and 'limit_up' not in row
    assert row['limit_scope']=='next_trading_session_date_not_assumed'
    assert 'name' not in row


@pytest.mark.parametrize('kind',['before_close','duplicate','bad_number','science_volume'])
def test_csv_rejects_unfinished_or_ambiguous_data(kind):
    body=csv_body();when=NOW
    if kind=='before_close':when=datetime(2026,11,20,4,tzinfo=timezone.utc)
    elif kind=='duplicate':body=csv_body([('6488','441.50','1000'),('6488','441.50','1000')])
    elif kind=='bad_number':body=body.replace(b'441.50',b'NaN',1)
    else:body=csv_body([('6488','441.50','1e6')])
    with pytest.raises(ValueError):parse_tpex_daily_csv(body,fetched_at=when)


@pytest.fixture
def stores(tmp_path):
    feeds=ResearchPublicFeedStore(tmp_path/'feeds.sqlite3');feeds.initialize()
    companies=ResearchCompanyStore(tmp_path/'companies.sqlite3');companies.initialize()
    companies.append_companies([CompanyObservation('TPEX',code,'fixture',(), '24',active,'TWD',1000,
        'isolated-directory',date(2026,11,20),NOW-timedelta(days=1),NOW-timedelta(days=1),'v1')
        for code,active in [('6488',True),('9999',True),('7777',False)]])
    calls=[]
    def opener(*args,**kwargs):calls.append(1);return Response()
    provider=OfficialResearchProvider(opener=opener)
    first=sync_official_feed(feeds,source_key=KEY,provider=provider,clock=lambda:NOW)
    second=sync_official_feed(feeds,source_key=KEY,provider=provider,clock=lambda:NOW)
    assert first['inserted']==4 and second['requests']==0 and len(calls)==1
    return feeds,companies,ResearchPriceStore(tmp_path/'prices.sqlite3')


def test_promote_filters_current_ordinary_directory_and_never_backdates(stores):
    feeds,companies,prices=stores
    planned=promote_daily_quotes(feeds,companies,prices,as_of=NOW)
    assert planned['price_bars_planned']==1 and not prices.path.exists()
    result=promote_daily_quotes(feeds,companies,prices,as_of=NOW,execute=True)
    assert result['inserted']==1
    rows=prices.as_of(exchange='TPEX',symbol='6488',timeframe='D',source=PRICE_SOURCE,
        start_at=NOW-timedelta(days=5),prediction_at=NOW)
    assert len(rows)==1 and rows[0].close==Decimal('441.50') and rows[0].available_at==NOW
    assert prices.as_of(exchange='TPEX',symbol='6488',timeframe='D',source=PRICE_SOURCE,
        start_at=NOW-timedelta(days=5),prediction_at=NOW-timedelta(seconds=1))==[]
    assert promote_daily_quotes(feeds,companies,prices,as_of=NOW,execute=True)['inserted']==0
    assert {row['reason'] for row in result['excluded']}=={'not_in_saved_ordinary_directory','inactive_company','incomplete_or_zero_volume_ohlcv'}


def test_daily_feed_is_not_reported_as_complete_label_evidence(stores):
    report=official_input_readiness(stores[0],prediction_at=NOW)
    row=next(item for item in report['feeds'] if item['source_key']==KEY)
    assert row['known_rows']==4 and row['usable_for_labels'] is False
    assert row['missing_reason']=='daily_quotes_require_ordinary_filter_actions_execution_and_benchmark_evidence'


def test_company_universe_does_not_revive_prior_active_state(stores):
    companies=stores[1]
    companies.append_companies([CompanyObservation('TPEX','6488','fixture',(), '24',False,'TWD',1000,
        'isolated-directory',date(2026,11,21),NOW,NOW,'v2')])
    latest=companies.universe_as_of(exchange='TPEX',prediction_at=NOW)
    assert next(row for row in latest if row['symbol']=='6488')['active'] is False


def test_sync_command_retains_four_request_cap(tmp_path):
    from django.core.management.base import CommandError
    with pytest.raises(CommandError):
        call_command('sync_research_official_feeds',archive=tmp_path/'not-created.sqlite3',sources=list(SOURCES),stdout=StringIO())
    assert not (tmp_path/'not-created.sqlite3').exists()


def test_promotion_command_defaults_to_no_write_and_execute_is_idempotent(stores):
    feeds,companies,prices=stores
    options=dict(official_archive=feeds.path,company_archive=companies.path,
                 price_archive=prices.path,as_of=NOW)
    output=StringIO();call_command('promote_research_daily_quotes',stdout=output,**options)
    assert json.loads(output.getvalue())['inserted']==0 and not prices.path.exists()
    output=StringIO();call_command('promote_research_daily_quotes',execute=True,stdout=output,**options)
    assert json.loads(output.getvalue())['inserted']==1
    output=StringIO();call_command('promote_research_daily_quotes',execute=True,stdout=output,**options)
    assert json.loads(output.getvalue())['inserted']==0


def test_promotion_rejects_future_cutoff_and_overlapping_archives(stores):
    feeds,companies,prices=stores
    with pytest.raises(ValueError):
        promote_daily_quotes(feeds,companies,prices,as_of=datetime.now(timezone.utc)+timedelta(days=1))
    with pytest.raises(ValueError):
        promote_daily_quotes(feeds,companies,ResearchPriceStore(feeds.path),as_of=NOW)


def test_daily_pipeline_dry_run_and_not_due_reuses_saved_feed(stores):
    from market.services.research_daily_pipeline import run_public_daily_data
    feeds,companies,prices=stores
    class NeverFetch:
        def fetch(self,*args,**kwargs):raise AssertionError('Repeated job must share journal cooldown')
    before=feeds.path.read_bytes()
    result=run_public_daily_data(feeds,companies,prices,provider=NeverFetch(),clock=lambda:NOW)
    assert result['mode']=='dry_run' and result['requests']==0
    assert not prices.path.exists() and feeds.path.read_bytes()==before
    result=run_public_daily_data(feeds,companies,prices,execute=True,source_authorized=True,provider=NeverFetch(),clock=lambda:NOW)
    assert result['acquisition']['status']=='not_due' and result['promotion']['inserted']==1
    result=run_public_daily_data(feeds,companies,prices,execute=True,source_authorized=True,provider=NeverFetch(),clock=lambda:NOW)
    assert result['requests']==0 and result['promotion']['inserted']==0


def test_daily_pipeline_one_fetch_then_zero_and_no_model_work(stores,tmp_path):
    import hashlib
    from market.services.research_daily_pipeline import run_public_daily_data
    _,companies,prices=stores;feeds=ResearchPublicFeedStore(tmp_path/'fresh.sqlite3');calls=[]
    class Provider:
        def fetch(self,key,*,clock):
            calls.append(key)
            return dict(rows=parse_tpex_daily_csv(csv_body(),fetched_at=clock()),fetched_at=clock(),
                response_sha256=hashlib.sha256(csv_body()).hexdigest(),http_status=200)
    first=run_public_daily_data(feeds,companies,prices,execute=True,source_authorized=True,provider=Provider(),clock=lambda:NOW)
    second=run_public_daily_data(feeds,companies,prices,execute=True,source_authorized=True,provider=Provider(),clock=lambda:NOW)
    assert first['requests']==1 and first['promotion']['inserted']==1
    assert second['requests']==0 and second['promotion']['inserted']==0 and len(calls)==1
    assert first['mysql_writes']==0 and first['models_trained']==0 and not first['production_predictions_enabled']


def test_daily_pipeline_failure_retains_price_archive(stores,tmp_path):
    from market.providers.open_data import ProviderFailure
    from market.services.research_daily_pipeline import run_public_daily_data
    feeds,companies,prices=stores
    promote_daily_quotes(feeds,companies,prices,as_of=NOW,execute=True);before=prices.path.read_bytes()
    fresh=ResearchPublicFeedStore(tmp_path/'failed.sqlite3')
    class Failure:
        def fetch(self,*args,**kwargs):raise ProviderFailure('UPSTREAM_CONNECTION_FAILED')
    result=run_public_daily_data(fresh,companies,prices,execute=True,source_authorized=True,provider=Failure(),clock=lambda:NOW)
    assert result['status']=='failed' and result['promotion'] is None and prices.path.read_bytes()==before


def test_daily_pipeline_authorization_and_company_gate_before_any_creation(stores,tmp_path):
    from market.services.research_daily_pipeline import run_public_daily_data
    _,companies,prices=stores;feeds=ResearchPublicFeedStore(tmp_path/'not-created.sqlite3')
    with pytest.raises(ValueError):run_public_daily_data(feeds,companies,prices,execute=True,clock=lambda:NOW)
    absent=ResearchCompanyStore(tmp_path/'missing.sqlite3')
    result=run_public_daily_data(feeds,absent,prices,execute=True,source_authorized=True,clock=lambda:NOW)
    assert result['status']=='blocked_data' and result['requests']==0
    assert result['finished_at']==result['started_at']
    assert not feeds.path.exists() and not absent.path.exists() and not prices.path.exists()


def test_daily_job_command_default_is_readonly_and_rejects_aliasing(stores):
    from django.core.management.base import CommandError
    feeds,companies,prices=stores;before=feeds.path.read_bytes();output=StringIO()
    options=dict(official_archive=feeds.path,company_archive=companies.path,price_archive=prices.path)
    call_command('run_public_daily_data',stdout=output,**options)
    result=json.loads(output.getvalue())
    assert result['mode']=='dry_run' and result['requests']==0 and feeds.path.read_bytes()==before
    assert not prices.path.exists()
    with pytest.raises(CommandError):call_command('run_public_daily_data',execute=True,stdout=StringIO(),**options)
    options['price_archive']=feeds.path
    with pytest.raises(CommandError):call_command('run_public_daily_data',stdout=StringIO(),**options)


def test_official_scheduler_executes_isolated_saved_feed_without_network(stores,tmp_path):
    import os
    from pathlib import Path
    import shutil
    import subprocess
    import sys
    powershell=shutil.which('powershell.exe')
    if not powershell:pytest.skip('Windows PowerShell required')
    feeds,companies,prices=stores;root=Path(__file__).resolve().parents[1]
    # The financial fixture keeps its original dates. Only the temporary job
    # reservation follows the real subprocess clock, so tomorrow cannot expire
    # an assumed no-network condition and accidentally fetch a live source.
    live_now=datetime.now(timezone.utc)
    token=feeds.claim_job('official-feed:'+KEY,now=live_now,seconds=600)
    assert token is not None
    try:feeds.reserve(KEY,token=token,now=live_now)
    finally:feeds.release_job('official-feed:'+KEY,token)
    guard=tmp_path/'child_guard';guard.mkdir()
    (guard/'sitecustomize.py').write_text('''import socket
from pathlib import Path
import urllib.request
folder=Path(__file__).parent
(folder/'loaded').write_text('loaded',encoding='ascii')
def denied(*args,**kwargs):
    (folder/'attempted').write_text('blocked',encoding='ascii')
    raise RuntimeError('NETWORK_FORBIDDEN_IN_CHILD_FIXTURE')
socket.socket.connect=denied
socket.socket.connect_ex=denied
socket.create_connection=denied
socket.getaddrinfo=denied
urllib.request.urlopen=denied
''',encoding='utf-8')
    config=tmp_path/'job.json'
    config.write_text(json.dumps(dict(project=str(root),python=sys.executable,job_kind='official_daily',
        source_authorized=True,allow_control_writes=False,exchange='TPEX',symbols=['6488'],
        lookback_days=7,max_requests=3,archive=str(feeds.path),company_archive=str(companies.path),
        price_archive=str(prices.path))),encoding='utf-8-sig')
    env=dict(os.environ,DJANGO_DEBUG='1',PYTHONUTF8='1')
    env['PYTHONPATH']=str(guard)+(os.pathsep+env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
    result=subprocess.run([powershell,'-NoProfile','-NonInteractive','-ExecutionPolicy','RemoteSigned',
        '-File',str(root/'ops/v3-research.ps1'),'-Action','run','-JobKind','official_daily',
        '-ConfigPath',str(config)],cwd=root,env=env,capture_output=True,timeout=45)
    assert result.returncode==0,result.stderr.decode(errors='replace')
    assert (guard/'loaded').is_file() and not (guard/'attempted').exists()
    report=json.loads(result.stdout.decode('utf-8-sig'))
    assert report['acquisition']['status']=='not_due' and report['requests']==0
    assert report['mysql_writes']==0 and report['promotion']['inserted']==1
    assert prices.path.exists()


@pytest.fixture
def failed_receipt(tmp_path):
    import hashlib
    from market.providers.open_data import ProviderFailure
    feeds=ResearchPublicFeedStore(tmp_path/'failed-receipt.sqlite3');feeds.initialize()
    class Failure:
        def fetch(self,*args,**kwargs):raise ProviderFailure('OFFICIAL_SOURCE_FORMAT_CHANGED')
    failed=sync_official_feed(feeds,source_key=KEY,provider=Failure(),clock=lambda:NOW)
    receipt=tmp_path/'v3-tpex-private-response-fixture.csv';body=csv_body();receipt.write_bytes(body)
    evidence=tmp_path/'receipt.json'
    evidence.write_text(json.dumps(dict(result=failed,receipt=receipt.name,
        response_sha256=hashlib.sha256(body).hexdigest(),content_type='application/csv;charset=utf-8')),encoding='utf-8')
    return feeds,receipt,evidence


def test_offline_reparse_is_dry_by_default_and_preserves_actual_late_availability(failed_receipt):
    from market.services.research_receipt_reparse import reprocess_daily_receipt
    feeds,receipt,evidence=failed_receipt;later=NOW+timedelta(minutes=3);before=feeds.path.read_bytes()
    planned=reprocess_daily_receipt(feeds,receipt,evidence,clock=lambda:later)
    assert planned['requests']==0 and planned['rows']==4 and feeds.path.read_bytes()==before
    result=reprocess_daily_receipt(feeds,receipt,evidence,execute=True,clock=lambda:later)
    assert result['status']=='committed' and result['inserted']==4 and result['http_status'] is None
    assert feeds.observations_as_of(source_key=KEY,prediction_at=NOW)==[]
    rows=feeds.observations_as_of(source_key=KEY,prediction_at=later)
    assert len(rows)==4 and all(datetime.fromisoformat(row['available_at'])==later for row in rows)
    assert all(datetime.fromisoformat(row['raw_received_no_later_than'])==NOW for row in rows)
    summary=feeds.last_success_summary(KEY)
    assert summary['acquisition_kind']=='offline_reparse' and summary['requests']==0
    before=feeds.path.read_bytes()
    replay=reprocess_daily_receipt(feeds,receipt,evidence,execute=True,clock=lambda:later+timedelta(minutes=1))
    assert replay['status']=='already_processed' and replay['inserted']==0 and feeds.path.read_bytes()==before


@pytest.mark.parametrize('corruption',['sha','origin_run','mime'])
def test_offline_reparse_rejects_unverified_receipts(failed_receipt,corruption):
    from market.services.research_receipt_reparse import reprocess_daily_receipt
    feeds,receipt,evidence=failed_receipt;report=json.loads(evidence.read_text(encoding='utf-8'))
    if corruption=='sha':report['response_sha256']='0'*64
    elif corruption=='origin_run':report['result']['run_id']='not-an-observed-run'
    else:report['content_type']='text/html'
    evidence.write_text(json.dumps(report),encoding='utf-8');before=feeds.path.read_bytes()
    with pytest.raises(ValueError):reprocess_daily_receipt(feeds,receipt,evidence,execute=True,clock=lambda:NOW+timedelta(minutes=3))
    assert feeds.path.read_bytes()==before


def test_offline_reparse_command_defaults_to_no_write(failed_receipt):
    feeds,receipt,evidence=failed_receipt;before=feeds.path.read_bytes();output=StringIO()
    call_command('reprocess_public_daily_receipt',archive=feeds.path,receipt=receipt,evidence=evidence,stdout=output)
    assert json.loads(output.getvalue())['requests']==0 and feeds.path.read_bytes()==before


def test_old_receipt_cannot_replace_a_newer_source_correction(failed_receipt):
    import hashlib
    from market.services.research_receipt_reparse import reprocess_daily_receipt
    feeds,receipt,evidence=failed_receipt;later=NOW+timedelta(hours=13)
    body=csv_body([('6488','442.00','7605000')])
    class Corrected:
        def fetch(self,key,*,clock):
            return dict(rows=parse_tpex_daily_csv(body,fetched_at=clock()),fetched_at=clock(),
                response_sha256=hashlib.sha256(body).hexdigest(),http_status=200)
    sync_official_feed(feeds,source_key=KEY,provider=Corrected(),clock=lambda:later)
    before=feeds.path.read_bytes()
    with pytest.raises(ValueError):
        reprocess_daily_receipt(feeds,receipt,evidence,execute=True,clock=lambda:later+timedelta(minutes=1))
    assert feeds.path.read_bytes()==before


def test_latest_daily_feed_cannot_roll_back_trade_date(stores):
    import hashlib
    feeds,_,_=stores;later=NOW+timedelta(hours=13);body=csv_body().replace(b'1151120',b'1151119')
    class Older:
        def fetch(self,key,*,clock):
            return dict(rows=parse_tpex_daily_csv(body,fetched_at=clock()),fetched_at=clock(),
                response_sha256=hashlib.sha256(body).hexdigest(),http_status=200)
    with pytest.raises(ValueError):sync_official_feed(feeds,source_key=KEY,provider=Older(),clock=lambda:later)
    assert {row['trade_date'] for row in feeds.observations_as_of(source_key=KEY,prediction_at=later,latest_members_only=True)}=={'2026-11-20'}
