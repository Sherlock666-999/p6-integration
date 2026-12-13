from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone, date
from io import BytesIO
import json
import subprocess
import sqlite3
import sys
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request
from unittest.mock import patch

from django.test import override_settings
import pytest

from market.providers.intraday import IntradayProviderError
from market.providers.fugle_http import fugle_urlopen
from market.providers.historical import FugleHistoricalProvider
from market.services.fugle_readonly_control import ReadonlyProviderControl, account_id
from market.services.research_sources import shared_daily_fetch


NOW = datetime(2026, 11, 22, 3, tzinfo=timezone.utc)
POLICY = dict(per_minute=45, spacing_seconds=2, active_symbols=50, active_seconds=60, lease_seconds=60)
KEY = 'isolated-no-network-key'


def control(tmp_path, policy=None):
    item = ReadonlyProviderControl(tmp_path/'control.sqlite3', account=account_id(KEY), policy=policy or POLICY)
    item.bootstrap(now=NOW-timedelta(minutes=2), prior_backoff_until=None,
                   prior_next_request_at=None, handoff_sha256='a'*64)
    return item


def test_missing_state_fails_without_creating_a_file_and_bootstrap_never_reseeds(tmp_path):
    item = ReadonlyProviderControl(tmp_path/'missing.sqlite3', account=account_id(KEY), policy=POLICY)
    with pytest.raises(sqlite3.OperationalError):
        item.reserve(symbol='2330', scope='quote', now=NOW)
    assert not item.path.exists()
    item = control(tmp_path)
    before = item.path.read_bytes()
    with pytest.raises(FileExistsError):
        item.bootstrap(now=NOW, prior_backoff_until=None, prior_next_request_at=None, handoff_sha256='b'*64)
    assert before == item.path.read_bytes()


def test_handoff_quarantine_and_prior_cooldown_are_not_shortened(tmp_path):
    item = ReadonlyProviderControl(tmp_path/'control.sqlite3', account=account_id(KEY), policy=POLICY)
    item.bootstrap(now=NOW, prior_backoff_until=NOW+timedelta(hours=2),
                   prior_next_request_at=NOW+timedelta(seconds=5), handoff_sha256='a'*64)
    with pytest.raises(IntradayProviderError, match='SHARED_PROVIDER_COOLDOWN') as error:
        item.reserve(symbol='2330', scope='quote', now=NOW+timedelta(minutes=61))
    assert error.value.retry_after_seconds == 3540
    assert item.reserve(symbol='2330', scope='quote', now=NOW+timedelta(hours=2))


def test_persistent_controls_survive_new_processes_and_do_not_store_credentials(tmp_path):
    item = control(tmp_path)
    token = item.reserve(symbol='2330', scope='quote', now=NOW)
    item.finish(token, now=NOW, error_code='UPSTREAM_HTTP_403', retry_until=NOW+timedelta(hours=1))
    code = '''
from datetime import datetime,timezone
import json,sys
from market.services.fugle_readonly_control import ReadonlyProviderControl
from market.providers.intraday import IntradayProviderError
c=ReadonlyProviderControl(sys.argv[1],account=sys.argv[2],policy=json.loads(sys.argv[3]))
try:c.reserve(symbol='6488',scope='daily',now=datetime(2026,11,22,3,1,tzinfo=timezone.utc))
except IntradayProviderError as e:assert e.code=='SHARED_PROVIDER_COOLDOWN'
else:raise AssertionError('process restart bypassed 403 cooldown')
'''
    result = subprocess.run([sys.executable, '-c', code, str(item.path), account_id(KEY), json.dumps(POLICY)],
                            capture_output=True, timeout=20)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    assert KEY.encode() not in item.path.read_bytes()


def test_shared_lease_spacing_and_concurrent_reservations_are_atomic(tmp_path):
    item = control(tmp_path)
    def attempt(n):
        candidate = ReadonlyProviderControl(item.path, account=account_id(KEY), policy=POLICY)
        try:
            return candidate.reserve(symbol=str(2300+n), scope='daily', now=NOW)
        except IntradayProviderError:
            return None
    with ThreadPoolExecutor(max_workers=8) as pool:
        tokens = list(pool.map(attempt, range(8)))
    assert sum(t is not None for t in tokens) == 1
    item.finish(next(t for t in tokens if t), now=NOW)
    with pytest.raises(IntradayProviderError):
        item.reserve(symbol='6488', scope='daily', now=NOW+timedelta(seconds=1))
    assert item.reserve(symbol='6488', scope='daily', now=NOW+timedelta(seconds=2))


def test_minute_count_and_active_symbol_policy_are_shared_between_quote_and_history(tmp_path):
    policy = dict(POLICY, per_minute=2, active_symbols=1)
    item = control(tmp_path, policy)
    token = item.reserve(symbol='2330', scope='quote', now=NOW)
    item.finish(token, now=NOW)
    with pytest.raises(IntradayProviderError, match='ACTIVE_SYMBOL_LIMIT'):
        item.reserve(symbol='6488', scope='daily', now=NOW+timedelta(seconds=2))
    token = item.reserve(symbol='2330', scope='daily', now=NOW+timedelta(seconds=2))
    item.finish(token, now=NOW+timedelta(seconds=2))
    with pytest.raises(IntradayProviderError, match='UPSTREAM_RATE_LIMITED'):
        item.reserve(symbol='2330', scope='quote', now=NOW+timedelta(seconds=4))
    assert item.reserve(symbol='6488', scope='daily', now=NOW+timedelta(seconds=63))


def test_late_failure_keeps_new_lease_and_longer_cooldown(tmp_path):
    item = control(tmp_path)
    old = item.reserve(symbol='2330', scope='quote', now=NOW)
    new = item.reserve(symbol='6488', scope='daily', now=NOW+timedelta(seconds=61))
    item.finish(old, now=NOW+timedelta(seconds=62), error_code='UPSTREAM_HTTP_429',
                retry_until=NOW+timedelta(days=2))
    item.finish(new, now=NOW+timedelta(seconds=63), error_code='UPSTREAM_TIMEOUT',
                retry_until=NOW+timedelta(minutes=2))
    with pytest.raises(IntradayProviderError) as error:
        item.reserve(symbol='2330', scope='quote', now=NOW+timedelta(days=1))
    assert error.value.retry_after_seconds == 86400
    with pytest.raises(ValueError, match='already finalized'):
        item.finish(old, now=NOW+timedelta(days=1))


def test_policy_account_or_clock_mismatch_cannot_reset_quota(tmp_path):
    item = control(tmp_path)
    for account, policy in [(account_id('another-key'), POLICY), (account_id(KEY), dict(POLICY, per_minute=60))]:
        wrong = ReadonlyProviderControl(item.path, account=account, policy=policy)
        with pytest.raises(ValueError, match='mismatch'):
            wrong.reserve(symbol='2330', scope='quote', now=NOW)
    token = item.reserve(symbol='2330', scope='quote', now=NOW)
    item.finish(token, now=NOW)
    with pytest.raises(IntradayProviderError, match='CLOCK_REVERSED'):
        item.reserve(symbol='2330', scope='quote', now=NOW-timedelta(seconds=1))


def settings_for(item):
    return override_settings(INTRADAY_READ_ONLY_CACHE=True, FUGLE_READONLY_CONTROL_PATH=item.path,
        INTRADAY_MAX_REQUESTS_PER_MINUTE=45, INTRADAY_MIN_REQUEST_INTERVAL_SECONDS=2,
        INTRADAY_MAX_ACTIVE_SYMBOLS=50, INTRADAY_ACTIVE_SYMBOL_SECONDS=60)


def test_reviewed_ir0001_date_uses_one_shared_reservation(tmp_path):
    from market.services.research_return_evidence import fugle_total_return_url
    item = control(tmp_path)
    day = date(2025,9,1)
    permission = tmp_path/'benchmark.json'
    permission.write_text(json.dumps(dict(schema='fugle-ir0001-benchmark-permission-v1',
        account_sha256=account_id(KEY),trade_dates=[day.isoformat()],operator_private_retention_confirmed=True,
        reviewed_at=(NOW-timedelta(minutes=1)).isoformat(),expires_at=(NOW+timedelta(hours=1)).isoformat())),
        encoding='utf-8')

    def request(url):
        value = Request(url,headers={'X-API-KEY':KEY})
        value.fugle_benchmark_minute = True
        return value

    with settings_for(item), override_settings(FUGLE_IR0001_BENCHMARK_PERMISSION_FILE=permission), \
            patch('market.providers.fugle_http.datetime') as clock, \
            patch('market.providers.fugle_http._FUGLE_OPENER.open',return_value=BytesIO(b'{}')) as opener:
        clock.now.return_value = NOW
        for url in (fugle_total_return_url(date(2025,9,2)),
                    fugle_total_return_url(day)+'&sort=asc',
                    fugle_total_return_url(day).replace('IR0001','2330')):
            with pytest.raises(IntradayProviderError,match='BLOCKED_SOURCE_PERMISSION'):
                fugle_urlopen(request(url),timeout=5)
        opener.assert_not_called()
        with fugle_urlopen(request(fugle_total_return_url(day)),timeout=5) as response:
            assert response.read()==b'{}'
        with pytest.raises(IntradayProviderError,match='SHARED_PROVIDER_COOLDOWN'):
            item.reserve(symbol='2330',scope='quote',now=NOW)
        with pytest.raises(IntradayProviderError,match='BENCHMARK_SESSION_ALREADY_ATTEMPTED'):
            with fugle_urlopen(request(fugle_total_return_url(day)),timeout=5):
                pytest.fail('Repeated benchmark reached the network')
        assert opener.call_count==1
    with sqlite3.connect(item.path) as connection:
        assert connection.execute('SELECT symbol,scope,status FROM request_run').fetchall()==[
            ('IR0001','index_minute:2025-09-01','received')]


def test_ir0001_benchmark_denial_remains_persistent_and_separate(tmp_path):
    item = control(tmp_path)
    token=item.reserve(symbol='IR0001',scope='index_minute:2025-09-01',now=NOW,minute_reviewed_at=NOW)
    item.finish(token,now=NOW+timedelta(seconds=1),error_code='UPSTREAM_HTTP_403',
                retry_until=NOW+timedelta(hours=1))
    later=NOW+timedelta(hours=2)
    with pytest.raises(IntradayProviderError,match='BLOCKED_SOURCE_PERMISSION'):
        item.reserve(symbol='IR0001',scope='index_minute:2025-09-02',now=later,minute_reviewed_at=NOW)
    assert item.reserve(symbol='2330',scope='minute',now=later,minute_reviewed_at=NOW)


def test_quote_and_research_use_the_same_transport_reservation_without_orm(tmp_path):
    item = control(tmp_path)
    source = FugleHistoricalProvider(KEY)
    request = Request('https://api.fugle.tw/marketdata/v1.0/stock/intraday/quote/2330', headers={'X-API-KEY':KEY})
    with settings_for(item), patch('market.providers.fugle_http.datetime') as clock, \
            patch('market.providers.fugle_http._FUGLE_OPENER.open', return_value=BytesIO(b'{}')) as opener, \
            patch('market.models.ProviderControl.objects.get_or_create', side_effect=AssertionError('Formal write')):
        clock.now.return_value = NOW
        with fugle_urlopen(request, timeout=5) as response:
            assert response.read() == b'{}'
        fetch = shared_daily_fetch(provider=source)
        with pytest.raises(IntradayProviderError, match='SHARED_PROVIDER_COOLDOWN'):
            fetch('6488', date(2026,11,19), date(2026,11,20))
        assert opener.call_count == 1
        with pytest.raises(IntradayProviderError, match='TRANSPORT_REQUIRED'):
            shared_daily_fetch(provider=source, reserve=lambda now:True)


def test_transport_missing_ledger_or_unapproved_endpoint_never_sends_http(tmp_path):
    item = ReadonlyProviderControl(tmp_path/'missing.sqlite3', account=account_id(KEY), policy=POLICY)
    with settings_for(item), patch('market.providers.fugle_http._FUGLE_OPENER.open') as opener:
        for path in ('intraday/quote/2330', 'historical/dividends/2330'):
            request = Request('https://api.fugle.tw/marketdata/v1.0/stock/'+path, headers={'X-API-KEY':KEY})
            with pytest.raises(IntradayProviderError):
                with fugle_urlopen(request, timeout=5):
                    pytest.fail('network allowed')
        opener.assert_not_called()
    assert not item.path.exists()


def test_non_readonly_settings_cannot_use_a_private_budget_as_extra_quota(tmp_path):
    item = control(tmp_path)
    request = Request('https://api.fugle.tw/marketdata/v1.0/stock/intraday/quote/2330', headers={'X-API-KEY':KEY})
    with settings_for(item), override_settings(INTRADAY_READ_ONLY_CACHE=False), \
            patch('market.providers.fugle_http._FUGLE_OPENER.open') as opener:
        with pytest.raises(IntradayProviderError, match='SHARED_CONTROL_UNAVAILABLE'):
            fugle_urlopen(request, timeout=5)
        opener.assert_not_called()


@pytest.mark.parametrize('readonly,flag,writes', [(False,True,False),(True,True,True),(True,False,True)])
def test_research_command_rejects_unsafe_mode_before_any_lookup(tmp_path,readonly,flag,writes):
    from django.core.management import call_command
    from django.core.management.base import CommandError
    item = control(tmp_path)
    with settings_for(item), override_settings(INTRADAY_READ_ONLY_CACHE=readonly), \
            patch('market.management.commands.sync_research_incremental.research_sessions',
                  side_effect=AssertionError('calendar before safety check')):
        with pytest.raises(CommandError, match='[Rr]ead-only'):
            call_command('sync_research_incremental', archive=tmp_path/'unused.sqlite3', exchange='TWSE',
                symbols=['2330'], since=date(2026,11,19), until=date(2026,11,20), execute=True,
                source_authorized=True, readonly_control=flag, allow_control_writes=writes)
    assert not (tmp_path/'unused.sqlite3').exists()


@pytest.mark.parametrize('status,header,seconds', [(403,None,3600),(429,'172800',172800)])
def test_transport_http_failure_is_persisted_before_provider_converts_it(tmp_path,status,header,seconds):
    item = control(tmp_path)
    source = FugleHistoricalProvider(KEY)
    error = HTTPError(source.base_url+'2330',status,'isolated',{'Retry-After':header} if header else {},None)
    with settings_for(item), patch('market.providers.fugle_http.datetime') as clock, \
            patch('market.providers.fugle_http._FUGLE_OPENER.open',side_effect=error) as opener:
        clock.now.return_value = NOW
        clock.max = datetime.max
        fetch = shared_daily_fetch(provider=source)
        with pytest.raises(IntradayProviderError):
            fetch('2330',date(2026,11,19),date(2026,11,20))
        with pytest.raises(IntradayProviderError) as held:
            item.reserve(symbol='6488',scope='quote',now=NOW+timedelta(seconds=1))
        assert held.value.retry_after_seconds == seconds-1
        assert opener.call_count == 1
