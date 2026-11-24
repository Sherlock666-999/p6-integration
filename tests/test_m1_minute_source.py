"""Isolated source/receipt engineering tests, never real-market observations."""
from datetime import datetime,timedelta,timezone
from io import BytesIO
from pathlib import Path
from urllib.request import Request
from unittest.mock import patch
import hashlib,json,sqlite3
import pytest
from django.test import override_settings
from market.providers.fugle_http import fugle_urlopen
from market.providers.intraday import IntradayProviderError
from market.services.fugle_minute_permission import MINUTE_URL,reviewed_minute_permission
from tests.test_fugle_readonly_control import control,settings_for,NOW,KEY
from tests.test_research_intraday_inputs import inputs
from market.providers.minute_candles import FugleMinuteCandleProvider,MinuteSourceResponse
from market.services.research_minute_source import ResearchMinuteSourceStore,receipt_state,validate_packet


def permission(tmp_path,now=NOW):
    from market.services.fugle_readonly_control import account_id
    evidence=tmp_path/'synthetic-authorization.txt';evidence.write_text('ISOLATED TEST: not a real account grant')
    doc=dict(schema='fugle-2330-minute-permission-v1',source_id='FugleMinuteCandleProvider',exchange='TWSE',
        symbol='2330',timeframe='1',endpoint=MINUTE_URL,account_sha256=account_id(KEY),api_access_confirmed=True,
        operator_probe_authorized=True,raw_retention_confirmed=True,private_research_confirmed=True,reviewed_at=(now-timedelta(days=1)).isoformat(),
        expires_at=(now+timedelta(days=1)).isoformat(),evidence=[dict(file=evidence.name,sha256=hashlib.sha256(evidence.read_bytes()).hexdigest())])
    path=tmp_path/'permission.json';path.write_text(json.dumps(doc));return path


def test_approved_minute_passes_guard_and_records_minute_in_same_account(tmp_path):
    item=control(tmp_path);grant=permission(tmp_path)
    request=Request(MINUTE_URL,headers={'X-API-KEY':KEY})
    with settings_for(item),override_settings(FUGLE_M1_MINUTE_PERMISSION_FILE=grant),\
        patch('market.providers.fugle_http.datetime') as clock,\
        patch('market.providers.fugle_http._FUGLE_OPENER.open',return_value=BytesIO(b'{}')) as http:
        clock.now.return_value=NOW
        with fugle_urlopen(request,timeout=5) as response:assert response.read()==b'{}'
        assert http.call_count==1
    with sqlite3.connect(item.path) as c:
        assert c.execute('SELECT symbol,scope,status FROM request_run').fetchall()==[('2330','minute','received')]
        assert c.execute('SELECT requests_in_window FROM control').fetchone()[0]==1


@pytest.mark.parametrize('url',[
    MINUTE_URL.replace('2330','6488'),MINUTE_URL.replace('timeframe=1','timeframe=5'),
    MINUTE_URL+'&timeframe=1',MINUTE_URL+'&type=oddlot',MINUTE_URL+'&unknown=1',
    MINUTE_URL.replace('https:','http:'),MINUTE_URL.replace('api.fugle.tw','other.invalid'),
    MINUTE_URL+'#fragment',MINUTE_URL.replace('api.fugle.tw','api.fugle.tw:443'),
    MINUTE_URL.replace('/intraday/','/historical/'),MINUTE_URL.replace('sort=asc','sort=desc')])
def test_unreviewed_path_query_host_never_reserves_or_connects(tmp_path,url):
    item=control(tmp_path);grant=permission(tmp_path)
    with settings_for(item),override_settings(FUGLE_M1_MINUTE_PERMISSION_FILE=grant),\
            patch('market.providers.fugle_http._FUGLE_OPENER.open') as http,patch.object(item,'reserve') as reserve:
        with pytest.raises(IntradayProviderError):
            with fugle_urlopen(Request(url,headers={'X-API-KEY':KEY}),timeout=5):pass
        http.assert_not_called()
    with sqlite3.connect(item.path) as c:assert c.execute('SELECT COUNT(*) FROM request_run').fetchone()[0]==0


def test_unknown_grant_or_missing_control_is_not_an_unmetered_fallback(tmp_path):
    item=control(tmp_path)
    with settings_for(item),override_settings(FUGLE_M1_MINUTE_PERMISSION_FILE=None),\
        patch('market.providers.fugle_http._FUGLE_OPENER.open') as http:
        with pytest.raises(IntradayProviderError,match='BLOCKED_SOURCE_PERMISSION'):
            with fugle_urlopen(Request(MINUTE_URL,headers={'X-API-KEY':KEY}),timeout=5):pass
        http.assert_not_called()
    grant=permission(tmp_path)
    with settings_for(item),override_settings(FUGLE_M1_MINUTE_PERMISSION_FILE=grant,FUGLE_READONLY_CONTROL_PATH=None),\
        patch('market.providers.fugle_http.datetime') as clock,patch('market.providers.fugle_http._FUGLE_OPENER.open') as http:
        clock.now.return_value=NOW
        with pytest.raises(IntradayProviderError,match='SHARED_CONTROL_REQUIRED'):
            with fugle_urlopen(Request(MINUTE_URL,headers={'X-API-KEY':KEY}),timeout=5):pass
        http.assert_not_called()


@pytest.mark.parametrize('field,value',[('raw_retention_confirmed',False),('api_access_confirmed',False),
    ('private_research_confirmed',False),('symbol','6488'),('expires_at',NOW.isoformat()),('account_sha256','0'*64)])
def test_grant_is_account_scope_time_and_retention_bound(tmp_path,field,value):
    path=permission(tmp_path);doc=json.loads(path.read_text());doc[field]=value;path.write_text(json.dumps(doc))
    with pytest.raises(ValueError):reviewed_minute_permission(KEY,path,now=NOW)


def test_quote_daily_minute_share_one_budget_and_survive_restart(tmp_path):
    from market.services.fugle_readonly_control import ReadonlyProviderControl,account_id
    item=control(tmp_path,dict(per_minute=2,spacing_seconds=1,active_symbols=50,active_seconds=60,lease_seconds=60))
    for index,scope in enumerate(('minute','quote')):
        at=NOW+timedelta(seconds=index*2);token=item.reserve(symbol='2330',scope=scope,now=at);item.finish(token,now=at)
    restarted=ReadonlyProviderControl(item.path,account=account_id(KEY),policy=item.options)
    with pytest.raises(IntradayProviderError,match='RATE_LIMITED'):
        restarted.reserve(symbol='2330',scope='daily',now=NOW+timedelta(seconds=5))
    with sqlite3.connect(item.path) as c:assert c.execute('SELECT COUNT(*) FROM request_run').fetchone()[0]==2


@pytest.mark.parametrize('status,header,expected',[(403,None,3600),(429,'172800',172800),(302,None,30)])
def test_minute_http_denial_and_retry_after_are_persisted_once(tmp_path,status,header,expected):
    from urllib.error import HTTPError
    item=control(tmp_path);grant=permission(tmp_path)
    error=HTTPError(MINUTE_URL,status,'synthetic',{'Retry-After':header} if header else {},None)
    with settings_for(item),override_settings(FUGLE_M1_MINUTE_PERMISSION_FILE=grant),\
        patch('market.providers.fugle_http.datetime') as clock,\
        patch('market.providers.fugle_http._FUGLE_OPENER.open',side_effect=error) as http:
        clock.now.return_value=NOW;clock.max=datetime.max
        with pytest.raises(IntradayProviderError) as caught:FugleMinuteCandleProvider(KEY).fetch_intraday_receipt()
        assert caught.value.http_status==status and caught.value.retry_after_seconds==expected
        assert http.call_count==1
    with pytest.raises(IntradayProviderError):item.reserve(symbol='2330',scope='quote',now=NOW+timedelta(seconds=1))
    if status==403:
        with pytest.raises(IntradayProviderError,match='BLOCKED_SOURCE_PERMISSION'):
            item.reserve(symbol='2330',scope='minute',now=NOW+timedelta(hours=2),minute_reviewed_at=NOW)
    with sqlite3.connect(item.path) as c:assert c.execute('SELECT scope,error_code FROM request_run').fetchall()==[('minute','UPSTREAM_HTTP_'+str(status))]


def packet(received=NOW,**changes):
    # Explicit single-session source fixture; no real-provider request.
    local=received.astimezone(__import__('zoneinfo').ZoneInfo('Asia/Taipei'))
    start=local.replace(hour=9,minute=0,second=0,microsecond=0)
    doc=dict(date=local.date().isoformat(),symbol='2330',exchange='TWSE',market='TSE',type='EQUITY',timeframe='1',
        data=[dict(date=start.isoformat(),open=100,high=101,low=99,close=100,volume=3)])
    doc.update(changes)
    return MinuteSourceResponse(json.dumps(doc).encode(),MINUTE_URL,received,200)


def test_original_bytes_arrival_volume_idempotency_and_withdraw_restore(tmp_path):
    store=ResearchMinuteSourceStore(tmp_path/'v3-cached-minute-observations.sqlite3');raw=packet()
    first=store.ingest(raw,permission_sha256='a'*64,now=NOW)
    again=store.ingest(raw,permission_sha256='a'*64,now=NOW+timedelta(seconds=2))
    assert first['inserted']==1 and again['inserted']==again['state_revisions_added']==0
    digest=first['response_sha256'];body=tmp_path/'v3-intraday-original-receipts'/(digest+'.body')
    assert body.read_bytes()==raw.body and hashlib.sha256(body.read_bytes()).hexdigest()==digest
    with sqlite3.connect(store.path) as c:
        assert c.execute('SELECT source,volume_shares,first_seen_at FROM research_price_bar').fetchone()==('FugleMinuteCandleProvider',3000,NOW.isoformat(timespec='microseconds'))
    withdrawn=NOW+timedelta(seconds=3);restored=NOW+timedelta(seconds=4)
    assert store.set_receipt_status(digest,'withdrawn',observed_at=withdrawn,reason='test_correction')==1
    assert receipt_state(tmp_path,digest,as_of=NOW)['status']=='active'
    assert receipt_state(tmp_path,digest,as_of=withdrawn)['status']=='withdrawn'
    with pytest.raises(ValueError,match='Withdrawn'):store.ingest(raw,permission_sha256='a'*64,now=restored)
    assert store.set_receipt_status(digest,'active',observed_at=restored,reason='reviewed_restore')==1
    assert store.set_receipt_status(digest,'active',observed_at=restored+timedelta(seconds=1),reason='same')==0
    assert store.ingest(raw,permission_sha256='a'*64,now=restored+timedelta(seconds=2))['inserted']==0


@pytest.mark.parametrize('changes',[{'exchange':'TPEx'},{'symbol':'6488'},{'type':'INDEX'},{'market':'OTC'},{'timeframe':'5'},{'date':'2030-01-01'}])
def test_market_type_date_rejected_without_promoting_price(tmp_path,changes):
    store=ResearchMinuteSourceStore(tmp_path/'v3-cached-minute-observations.sqlite3');raw=packet(**changes)
    with pytest.raises(ValueError):store.ingest(raw,permission_sha256='a'*64,now=NOW)
    assert not store.path.exists()
    assert (tmp_path/'v3-intraday-original-receipts'/(hashlib.sha256(raw.body).hexdigest()+'.body')).exists()


def test_forming_bar_never_becomes_completed_by_replaying_the_same_body(tmp_path):
    received=NOW.replace(hour=1,minute=0,second=30) # 09:00:30 Taipei
    store=ResearchMinuteSourceStore(tmp_path/'v3-cached-minute-observations.sqlite3');raw=packet(received)
    one=store.ingest(raw,permission_sha256='a'*64,now=received)
    two=store.ingest(raw,permission_sha256='a'*64,now=received+timedelta(minutes=2))
    assert one['forming_bars']==two['forming_bars']==1 and one['inserted']==two['inserted']==0


def test_command_without_permission_is_zero_network_and_zero_archive(tmp_path):
    from django.core.management import call_command
    from io import StringIO
    out=StringIO()
    with override_settings(INTRADAY_READ_ONLY_CACHE=True),patch('market.providers.fugle_http._FUGLE_OPENER.open') as http:
        call_command('sync_m1_minute_source',root=tmp_path,execute=True,stdout=out)
        http.assert_not_called()
    result=json.loads(out.getvalue());assert result['status']=='BLOCKED_SOURCE_PERMISSION' and result['requests']==0
    assert not list(tmp_path.iterdir())


def test_mixed_scope_concurrency_cannot_overspend_one_account(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    item=control(tmp_path)
    def reserve(scope):
        try:return item.reserve(symbol='2330',scope=scope,now=NOW)
        except IntradayProviderError:return None
    with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(reserve,('minute','quote','daily')))
    assert sum(r is not None for r in results)==1
    with sqlite3.connect(item.path) as c:assert c.execute('SELECT requests_in_window FROM control').fetchone()[0]==1


def test_direct_receipts_feed_existing_pit_builder_and_withdrawal_revokes_qualification(inputs,tmp_path):
    from market.services.research_intraday_inputs import build_intraday_input,validate_intraday_input
    from tests.test_research_intraday_inputs import SIGNAL
    store=ResearchMinuteSourceStore(tmp_path/'v3-cached-minute-observations.sqlite3')
    # Reuse the old engineering cohort, adding required explicit source date;
    # this remains synthetic, never counted as an actual PIT observation.
    metas=list((tmp_path/'v3-intraday-original-receipts').glob('*.meta.json'))
    latest=None
    for meta_path in metas:
        meta=json.loads(meta_path.read_text());body=(meta_path.parent/(meta['document_sha256']+'.body')).read_bytes()
        doc=json.loads(body);doc['date']=datetime.fromisoformat(doc['data'][0]['date']).date().isoformat()
        received=datetime.fromisoformat(meta['received_at'])
        receipt=MinuteSourceResponse(json.dumps(doc).encode(),MINUTE_URL,received,200)
        result=store.ingest(receipt,permission_sha256='a'*64,now=received)
        if received<=SIGNAL and doc['date']==SIGNAL.date().isoformat():latest=result['response_sha256']
    row=build_intraday_input(store,inputs[1],signal_at=SIGNAL,receipt_root=tmp_path,source='FugleMinuteCandleProvider')
    assert row['status']=='ready_intraday_input' and validate_intraday_input(row,receipt_root=tmp_path)
    assert row['MODEL_TRAINABLE'] is False and row['target_contract_status']=='separate_intraday_3d_5d_execution_and_cash_labels_required'
    from market.services.research_features import ResearchFeatureStore
    from market.services.research_intraday_inputs import FEATURE_VERSION
    from market.services.research_intraday_settlement import assemble_intraday_cash_inputs
    # The settlement entry uses the canonical archive layout, while the old
    # input-builder fixture intentionally uses a shorter isolated filename.
    with sqlite3.connect(inputs[1].path) as original,sqlite3.connect(tmp_path/'v3-calendar-observations.sqlite3') as target:
        original.backup(target)
    features=ResearchFeatureStore(tmp_path/'v3-intraday-feature-observations.sqlite3');features.initialize()
    features.save_feature(exchange='TWSE',symbol='2330',prediction_at=SIGNAL,feature_version=FEATURE_VERSION,
        input_sha256=row['input_sha256'],source_cutoff=datetime.fromisoformat(row['source_cutoff']),features=row)
    for horizon in (3,5):
        evaluation=assemble_intraday_cash_inputs(tmp_path,signal_at=SIGNAL,horizon=horizon,
            as_of=SIGNAL+timedelta(hours=1),profile=None)
        assert evaluation['input_status']=='ready_intraday_input'
        assert evaluation['status']=='pending_maturity_and_missing_inputs'
        assert evaluation['holding_period_mature'] is False and 'holding_period_not_matured' in evaluation['missing']
        assert 'explicit_cost_profile_missing' in evaluation['missing'] and evaluation['fit_calls']==0
    correction_at=datetime.now(timezone.utc)-timedelta(seconds=2)
    store.set_receipt_status(latest,'withdrawn',observed_at=correction_at,reason='synthetic correction')
    with pytest.raises(ValueError,match='withdrawn'):validate_intraday_input(row,receipt_root=tmp_path)
    # An exact body SHA cannot be replaced by an unrelated cache checksum.
    store.set_receipt_status(latest,'active',observed_at=correction_at+timedelta(seconds=1),reason='reviewed restore')
    body_path=tmp_path/'v3-intraday-original-receipts'/(latest+'.body');body_path.write_bytes(b'{}')
    with pytest.raises(ValueError,match='SHA'):validate_intraday_input(row,receipt_root=tmp_path)


def test_probe_only_can_verify_access_without_claiming_retention_or_saving_body(tmp_path):
    from django.core.management import call_command
    from io import StringIO
    item=control(tmp_path);grant=permission(tmp_path,now=datetime.now(timezone.utc))
    doc=json.loads(grant.read_text());doc['raw_retention_confirmed']=False;grant.write_text(json.dumps(doc))
    out=StringIO();root=tmp_path/'isolated';root.mkdir()
    with settings_for(item),override_settings(FUGLE_API_KEY=KEY),\
            patch.object(FugleMinuteCandleProvider,'fetch_intraday_receipt',return_value=packet()):
        call_command('sync_m1_minute_source',root=root,permission_file=grant,probe_only=True,execute=True,stdout=out)
    result=json.loads(out.getvalue())
    assert result['requests']==1 and result['raw_retained'] is False and result['raw_retention_confirmed'] is False
    assert result['fit_calls']==0 and not list(root.iterdir())


def test_operator_authorized_probe_is_one_shot_across_restart_without_retention_upgrade(tmp_path):
    from market.services.fugle_readonly_control import ReadonlyProviderControl,account_id
    item=control(tmp_path);grant=permission(tmp_path)
    doc=json.loads(grant.read_text());doc.update(api_access_confirmed=False,raw_retention_confirmed=False)
    grant.write_text(json.dumps(doc))
    with pytest.raises(ValueError):reviewed_minute_permission(KEY,grant,now=NOW)
    reviewed=reviewed_minute_permission(KEY,grant,now=NOW,require_retention=False,allow_probe=True)
    token=item.reserve(symbol='2330',scope='minute',now=NOW,minute_reviewed_at=reviewed['reviewed_at'],minute_probe_only=True)
    item.finish(token,now=NOW)
    restarted=ReadonlyProviderControl(item.path,account=account_id(KEY),policy=item.options)
    with pytest.raises(IntradayProviderError,match='MINUTE_PROBE_ALREADY_ATTEMPTED'):
        restarted.reserve(symbol='2330',scope='minute',now=NOW+timedelta(minutes=1),
            minute_reviewed_at=reviewed['reviewed_at'],minute_probe_only=True)
    assert json.loads(grant.read_text())['raw_retention_confirmed'] is False


def test_source_status_metadata_cannot_disagree_with_its_checksummed_record(tmp_path):
    store=ResearchMinuteSourceStore(tmp_path/'v3-cached-minute-observations.sqlite3')
    receipt=store.ingest(packet(),permission_sha256='a'*64,now=NOW)
    with sqlite3.connect(store.path) as c:c.execute("UPDATE research_minute_receipt_state SET status='withdrawn'")
    with pytest.raises(ValueError,match='identity'):receipt_state(tmp_path,receipt['response_sha256'])


@pytest.mark.parametrize('body',[b'[]',b'{"date":"2026-11-22","symbol":"2330","exchange":"TWSE","market":"TSE","type":"EQUITY","timeframe":"1","data":[{}]}'])
def test_bad_envelope_or_rows_are_offline_receipt_errors(body):
    with pytest.raises(ValueError):validate_packet(MinuteSourceResponse(body,MINUTE_URL,NOW,200),now=NOW)


def test_http_200_invalid_rows_keep_the_actual_request_and_http_status(tmp_path):
    from django.core.management import call_command
    from io import StringIO
    item=control(tmp_path);grant=permission(tmp_path,now=datetime.now(timezone.utc))
    out=StringIO();root=tmp_path/'isolated';root.mkdir()
    bad=packet(data=[{}])
    with settings_for(item),override_settings(FUGLE_API_KEY=KEY),patch.object(FugleMinuteCandleProvider,'fetch_intraday_receipt',return_value=bad):
        call_command('sync_m1_minute_source',root=root,permission_file=grant,probe_only=True,execute=True,stdout=out)
    result=json.loads(out.getvalue())
    assert result['status']=='probe_response_not_qualified' and result['requests']==1 and result['http_status']==200
    assert result['missing']==['BLOCKED_RECEIPT'] and not list(root.iterdir())


def test_new_source_verification_code_is_in_the_m1_calculation_version(monkeypatch):
    from market.services.research_intraday_observations import calculation_fingerprint
    original=Path.read_bytes;before=calculation_fingerprint()
    def revised(path):
        body=original(path)
        return body+b'\n# isolated version fingerprint check' if path.name=='research_minute_source.py' else body
    monkeypatch.setattr(Path,'read_bytes',revised)
    assert calculation_fingerprint()!=before

def test_nonprobe_minute_cannot_use_probe_only_retention_grant(tmp_path):
    item=control(tmp_path);grant=permission(tmp_path)
    doc=json.loads(grant.read_text());doc['raw_retention_confirmed']=False
    grant.write_text(json.dumps(doc))
    with settings_for(item),override_settings(FUGLE_M1_MINUTE_PERMISSION_FILE=grant),\
        patch('market.providers.fugle_http.datetime') as clock,\
        patch('market.providers.fugle_http._FUGLE_OPENER.open') as http:
        clock.now.return_value=NOW
        with pytest.raises(IntradayProviderError,match='BLOCKED_SOURCE_PERMISSION'):
            FugleMinuteCandleProvider(KEY).fetch_intraday_receipt()
        http.assert_not_called()
    with sqlite3.connect(item.path) as c:
        assert c.execute('SELECT COUNT(*) FROM request_run').fetchone()[0]==0


def test_legacy_nonreadonly_minute_path_is_not_replaced_by_m1_guard():
    url='https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/6488?timeframe=1'
    with override_settings(INTRADAY_READ_ONLY_CACHE=False,FUGLE_READONLY_CONTROL_PATH=None,
                           FUGLE_M1_MINUTE_PERMISSION_FILE=None),\
        patch('market.providers.fugle_http._FUGLE_OPENER.open',return_value=BytesIO(b'{}')) as http:
        with fugle_urlopen(Request(url,headers={'X-API-KEY':KEY}),timeout=5) as response:
            assert response.read()==b'{}'
        assert http.call_count==1


def test_new_m1_receipt_never_uses_legacy_nonreadonly_fallback(tmp_path):
    grant=permission(tmp_path)
    with override_settings(INTRADAY_READ_ONLY_CACHE=False,FUGLE_READONLY_CONTROL_PATH=None,
                           FUGLE_M1_MINUTE_PERMISSION_FILE=grant),\
        patch('market.providers.fugle_http.datetime') as clock,\
        patch('market.providers.fugle_http._FUGLE_OPENER.open') as http:
        clock.now.return_value=NOW
        with pytest.raises(IntradayProviderError,match='SHARED_CONTROL_REQUIRED'):
            FugleMinuteCandleProvider(KEY).fetch_intraday_receipt()
        http.assert_not_called()
