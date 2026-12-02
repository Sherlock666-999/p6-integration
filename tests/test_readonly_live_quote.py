from datetime import datetime,timedelta,timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.db import DatabaseError
from django.test import override_settings
import pytest

from market.models import Instrument
from market.providers.intraday import IntradayQuote,IntradayProviderError
from market.readonly_acceptance import read_only_sql
from market.services.intraday import get_intraday_quote
from market.services import intraday_readonly

NOW=datetime(2026,11,20,5,30,tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def clean_cache():
    intraday_readonly.reset()
    yield
    intraday_readonly.reset()


def provider():
    quote=IntradayQuote('2330',NOW.date(),Decimal('100'),NOW,NOW,False,False,True,False)
    return SimpleNamespace(name='FugleRestProvider',data_mode='realtime',fetch_quote=lambda symbol:quote)


def instrument():
    return Instrument(pk=1,symbol='2330',exchange='TWSE',active=True,asset_type='ordinary_stock')


def test_real_quote_and_cache_do_not_use_any_orm_write():
    source=provider()
    with override_settings(INTRADAY_READ_ONLY_CACHE=True),patch('market.services.intraday.timezone.now',return_value=NOW),\
        patch('market.models.IntradayQuoteCache.save',side_effect=AssertionError('SQL write')):
        first=get_intraday_quote(instrument(),provider=source,now=NOW)
        source.fetch_quote=lambda symbol:(_ for _ in ()).throw(AssertionError('Repeated network request'))
        second=get_intraday_quote(instrument(),provider=source,now=NOW+timedelta(seconds=1))
    assert first.cache.last_trade_price==Decimal('100')
    assert second.status=='cached' and second.source=='FugleRestProvider'
    assert second.data_mode=='realtime' and second.cache.pk is None


def test_failure_has_no_demo_or_fabricated_price():
    source=provider()
    source.fetch_quote=lambda symbol:(_ for _ in ()).throw(IntradayProviderError('UPSTREAM_TIMEOUT',30))
    with override_settings(INTRADAY_READ_ONLY_CACHE=True),patch('market.services.intraday.timezone.now',return_value=NOW):
        result=get_intraday_quote(instrument(),provider=source,now=NOW)
    assert result.cache is None and result.error_code=='UPSTREAM_TIMEOUT'
    assert result.data_mode=='realtime' and result.source=='FugleRestProvider'


def test_timeout_preserves_old_price_as_stale_without_updating_its_time():
    source=provider()
    source.fetch_quote=lambda symbol:IntradayQuote('2330',NOW.date(),Decimal('100'),NOW,NOW,False,True,False,False)
    with override_settings(INTRADAY_READ_ONLY_CACHE=True),patch('market.services.intraday.timezone.now',return_value=NOW):
        first=get_intraday_quote(instrument(),provider=source,now=NOW)
    later=NOW+timedelta(minutes=1)
    source.fetch_quote=lambda symbol:(_ for _ in ()).throw(IntradayProviderError('UPSTREAM_TIMEOUT',30))
    with override_settings(INTRADAY_READ_ONLY_CACHE=True),patch('market.services.intraday.timezone.now',return_value=later):
        failed=get_intraday_quote(instrument(),provider=source,now=later)
    assert failed.cache.last_trade_price==Decimal('100') and failed.cache.fetched_at==NOW
    assert failed.cache.status=='stale' and failed.error_code=='UPSTREAM_TIMEOUT'


def test_long_retry_after_is_not_shortened_to_one_day():
    source=provider()
    source.fetch_quote=lambda symbol:(_ for _ in ()).throw(IntradayProviderError('UPSTREAM_RATE_LIMITED',172800))
    with override_settings(INTRADAY_READ_ONLY_CACHE=True),patch('market.services.intraday.timezone.now',return_value=NOW):
        failed=get_intraday_quote(instrument(),provider=source,now=NOW)
        source.fetch_quote=lambda symbol:(_ for _ in ()).throw(AssertionError('Retry-After bypassed'))
        held=get_intraday_quote(instrument(),provider=source,now=NOW+timedelta(days=1,seconds=1))
    assert failed.retry_after_seconds==172800 and held.status=='cooldown'


def test_acceptance_notice_is_visible_only_in_explicit_readonly_mode():
    from django.test import Client
    with override_settings(INTRADAY_READ_ONLY_CACHE=True):
        assert 'id="readonly-acceptance-notice"' in Client().get('/').content.decode()
    with override_settings(INTRADAY_READ_ONLY_CACHE=False):
        assert 'id="readonly-acceptance-notice"' not in Client().get('/').content.decode()


def test_readonly_history_serves_saved_series_without_claiming_refresh():
    from market.services.historical import get_fugle_history
    source=SimpleNamespace(name='FugleHistoricalProvider')
    saved=SimpleNamespace(pk=1)
    with override_settings(INTRADAY_READ_ONLY_CACHE=True),\
        patch('market.services.historical.HistoricalSeriesCache.objects.filter') as query,\
        patch('market.services.historical._candles',return_value=['saved-bar']),\
        patch('market.services.historical._get_series',side_effect=AssertionError('Write path')):
        query.return_value.first.return_value=saved
        result=get_fugle_history(instrument(),provider=source,now=NOW)
    assert result.series is saved and result.candles==['saved-bar']
    assert result.error_code=='READ_ONLY_ACCEPTANCE' and result.refresh_status=='stale'


def test_readonly_news_does_not_queue_or_recalculate_and_exposes_saved_time():
    from market.models import StockEvaluation
    from market.services.stock_evaluations import cached_evaluation_payload,cached_entry_payload
    saved=StockEvaluation(instrument=instrument(),news_result={'overall_sentiment':'偏多','results':[]},
                          news_evaluated_at=NOW,news_version=1)
    with override_settings(INTRADAY_READ_ONLY_CACHE=True),\
        patch('market.services.stock_evaluations.StockEvaluation.objects.filter') as query,\
        patch('market.services.stock_evaluations.yahoo_articles_for',side_effect=AssertionError('News queue')),\
        patch('market.services.minute_candles.request_minute_refresh',side_effect=AssertionError('Minute queue')):
        query.return_value.first.return_value=saved
        result=cached_evaluation_payload(instrument())
        entry=cached_entry_payload(instrument())
    assert result['evaluation']['news']['stale'] is True
    assert result['evaluation']['news']['evaluated_at']==NOW.isoformat()
    assert entry['evaluation']['result']['level'] is None


@pytest.mark.parametrize('sql',[
    'INSERT INTO market_quote VALUES (1)','UPDATE x SET a=1','DELETE FROM x','CREATE TABLE x(a INT)',
    "SELECT 1 INTO OUTFILE '/tmp/a'",'SELECT 1; DELETE FROM x',
    'SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED; DELETE FROM x',
])
def test_acceptance_sql_guard_blocks_data_changes(sql):
    with pytest.raises(DatabaseError,match='WRITE_BLOCKED'):
        read_only_sql(lambda *args:None,sql,None,False,{})


@pytest.mark.parametrize('sql',['SELECT 1','SELECT * FROM market_instrument WHERE symbol=%s',
    'SET SQL_AUTO_IS_NULL = 0','SET SESSION TRANSACTION READ ONLY',
    'SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED'])
def test_readonly_queries_and_session_setup_are_allowed(sql):
    assert read_only_sql(lambda *args:'read-only',sql,['2330'],False,{})=='read-only'
