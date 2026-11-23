"""Isolated cached-minute cases; synthetic values are never market evidence."""
from datetime import datetime,date,timedelta,timezone
from decimal import Decimal as D
from copy import deepcopy
import pytest
from market.services.research_minute_cache import minute_observations,preserve_minute_batch,SOURCE
from market.services.research_price_store import ResearchPriceStore
from market.services.research_total_return import TAIPEI

NOW=datetime(2026,11,23,9,2,tzinfo=TAIPEI)

def row(**kwargs):
    value=dict(started_at=NOW-timedelta(minutes=2),trade_date=NOW.date(),source='FugleMinuteCandleProvider',completed=True,
        open=D('100'),high=D('102'),low=D('99'),close=D('101'),volume_lots=12)
    value.update(kwargs);return value

def test_complete_bar_clocks_and_lot_conversion_are_explicit():
    observations,skipped=minute_observations([row(),row(started_at=NOW),row(completed=False)],exchange='TWSE',symbol='2330',observed_at=NOW)
    assert len(observations)==1 and observations[0].volume_shares==12000
    assert observations[0].first_seen_at==observations[0].available_at==NOW
    assert observations[0].bar_end_at==NOW-timedelta(minutes=1)
    assert observations[0].source==SOURCE and skipped==dict(minute_not_yet_complete=1,not_marked_complete=1)

@pytest.mark.parametrize('change',[
    dict(volume_lots=True),dict(volume_lots=-1),dict(source='unverified'),dict(open=100.0),
    dict(low=D('103')),dict(trade_date=date(2026,11,22)),dict(started_at=NOW.replace(second=1)),
    dict(started_at=NOW.replace(hour=13,minute=27))])
def test_invalid_cached_units_identity_or_ohlc_rejected(change):
    with pytest.raises(ValueError):minute_observations([row(**change)],exchange='TWSE',symbol='2330',observed_at=NOW)

def test_dryrun_then_commit_and_rerun_preserves_original_observation(tmp_path):
    store=ResearchPriceStore(tmp_path/'research.sqlite3');rows=[row()]
    options=dict(exchange='TWSE',symbol='2330',since=NOW.date(),until=NOW.date(),clock=lambda:NOW)
    assert preserve_minute_batch(store,rows,**options)['status']=='dry_run'
    assert not store.path.exists()
    first=preserve_minute_batch(store,rows,execute=True,**options);assert first['inserted']==1
    original=store.as_of(exchange='TWSE',symbol='2330',source=SOURCE,timeframe='1m',start_at=NOW-timedelta(days=1),prediction_at=NOW)
    repeat=preserve_minute_batch(store,rows,execute=True,**dict(options,clock=lambda:NOW+timedelta(days=1)))
    assert repeat['status']=='unchanged_inputs' and repeat['inserted']==0
    assert store.as_of(exchange='TWSE',symbol='2330',source=SOURCE,timeframe='1m',start_at=NOW-timedelta(days=1),prediction_at=NOW)==original
    assert original[0].first_seen_at==NOW and first['historical_pit_certified'] is False

def test_busy_lease_and_source_revision_use_existing_cursor(tmp_path):
    store=ResearchPriceStore(tmp_path/'research.sqlite3');store.initialize()
    options=dict(exchange='TWSE',symbol='2330',since=NOW.date(),until=NOW.date(),clock=lambda:NOW)
    planned=preserve_minute_batch(store,[row()],**options);token=store.claim_job(planned['job_key'],now=NOW,seconds=180)
    assert preserve_minute_batch(store,[row()],execute=True,**options)['status']=='busy'
    store.release_job(planned['job_key'],token)
    first=preserve_minute_batch(store,[row()],execute=True,**options)
    second=preserve_minute_batch(store,[row(close=D('102'))],execute=True,**dict(options,clock=lambda:NOW+timedelta(seconds=1)))
    assert first['inserted']==second['inserted']==1
    with store._connect('ro') as c:assert c.execute('SELECT COUNT(*) FROM research_price_bar').fetchone()[0]==2
    assert store.checkpoint(planned['job_key'])==second['input_sha256']

def test_duplicate_and_out_of_scope_rows_cannot_be_promoted(tmp_path):
    store=ResearchPriceStore(tmp_path/'r.sqlite3')
    with pytest.raises(ValueError):minute_observations([row(),row()],exchange='TWSE',symbol='2330',observed_at=NOW)
    with pytest.raises(ValueError):minute_observations([row()],exchange='TWSE',symbol='2881',observed_at=NOW)
    with pytest.raises(ValueError):preserve_minute_batch(store,[row()],exchange='TWSE',symbol='2330',since=NOW.date()-timedelta(days=40),until=NOW.date())
    assert not store.path.exists()


def test_coverage_counts_actual_acquisition_not_original_market_time(tmp_path):
    from market.services.v3_status import archive_coverage
    store=ResearchPriceStore(tmp_path/'v3-cached-minute-observations.sqlite3')
    preserve_minute_batch(store,[row()],exchange='TWSE',symbol='2330',since=NOW.date(),until=NOW.date(),execute=True,clock=lambda:NOW)
    assert archive_coverage(tmp_path,as_of=NOW-timedelta(seconds=1))['minute_prices']['known_version_rows']==0
    data=archive_coverage(tmp_path,as_of=NOW)['minute_prices']
    assert data['known_version_rows']==1 and data['historical_pit_certified'] is False


def test_management_default_no_archive_or_provider_call(tmp_path):
    from unittest.mock import patch,Mock
    from django.core.management import call_command
    from io import StringIO
    instrument=Mock();query=Mock();query.__getitem__=Mock(return_value=query);query.iterator.return_value=[row()]
    output=StringIO()
    with patch('market.management.commands.archive_research_minute_cache.Instrument.objects') as instruments,patch('market.management.commands.archive_research_minute_cache.MinuteCandle.objects') as candles:
        instruments.filter.return_value.first.return_value=instrument
        candles.filter.return_value.order_by.return_value.values.return_value=query
        call_command('archive_research_minute_cache',archive=tmp_path/'r.sqlite3',since=NOW.date(),until=NOW.date(),stdout=output)
    assert not (tmp_path/'r.sqlite3').exists()
    assert '"requests": 0' in output.getvalue()


def test_source_database_failure_is_sanitized(tmp_path):
    from unittest.mock import patch
    from django.core.management import call_command
    from django.core.management.base import CommandError
    from django.db import DatabaseError
    with patch('market.management.commands.archive_research_minute_cache.Instrument.objects.filter',side_effect=DatabaseError('private-marker')):
        with pytest.raises(CommandError) as captured:
            call_command('archive_research_minute_cache',archive=tmp_path/'r.sqlite3',since=NOW.date(),until=NOW.date())
    assert 'private-marker' not in str(captured.value) and not (tmp_path/'r.sqlite3').exists()
