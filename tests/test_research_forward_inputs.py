"""Synthetic source-join and post-event calendar contracts only."""
from datetime import datetime,date,time,timedelta
from decimal import Decimal
from dataclasses import replace
from copy import deepcopy
import pytest
from market.services.research_price_store import ResearchPriceStore,PriceObservation
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_shadow_inputs import build_shadow_input,validate_shadow_input,OFFICIAL_RAW_BACKFILL,TAIPEI


def setup(tmp_path):
    signal=datetime(2026,11,23,20,tzinfo=TAIPEI);seen=signal-timedelta(hours=1)
    calendar=ResearchCalendarStore(tmp_path/'calendar.sqlite3');calendar.initialize()
    calendar.append_calendar(dict(exchange='TWSE',year=2026,source_url='https://www.twse.com.tw/isolated-test',closed_dates=[],
        fetched_at=(signal-timedelta(days=1)).isoformat()),observed_at=signal-timedelta(days=1))
    days=[];day=signal.date()
    while len(days)<21:
        if day.weekday()<5:days.append(day)
        day-=timedelta(days=1)
    days.sort()
    bars=[PriceObservation('TWSE','2330','D',OFFICIAL_RAW_BACKFILL,datetime.combine(d,time(9),TAIPEI),
        datetime.combine(d,time(13,30),TAIPEI),seen,seen,'isolated-'+str(i),Decimal(100),Decimal(103),Decimal(99),Decimal(101),10000) for i,d in enumerate(days)]
    primary=replace(bars[-1],source='TWSEOfficialDailyOpenData')
    prices=ResearchPriceStore(tmp_path/'prices.sqlite3');prices.initialize();prices.append([*bars,primary])
    return prices,calendar,signal,bars


def test_actual_observation_clock_and_original_source_are_retained(tmp_path):
    prices,calendar,signal,bars=setup(tmp_path)
    options=dict(exchange='TWSE',symbol='2330',source='TWSEOfficialDailyOpenData',signal_at=signal)
    assert build_shadow_input(prices,calendar,**options)['status']=='blocked_data'
    result=build_shadow_input(prices,calendar,**options,supplemental_source=OFFICIAL_RAW_BACKFILL)
    assert result['status']=='ready';validate_shadow_input(result)
    assert {r[3] for r in result['provenance']['price_rows']}=={'TWSEOfficialDailyOpenData',OFFICIAL_RAW_BACKFILL}
    assert all(datetime.fromisoformat(r[7])<=signal for r in result['provenance']['price_rows'])
    forged=deepcopy(result);forged['provenance']['supplemental_price_source']='FugleHistoricalProvider'
    with pytest.raises(ValueError):validate_shadow_input(forged)


def test_conflicting_primary_and_backfill_do_not_silently_choose_price(tmp_path):
    prices,calendar,signal,bars=setup(tmp_path)
    prices.append([replace(bars[-1],close=Decimal(102),revision='conflict',available_at=signal-timedelta(minutes=1))])
    with pytest.raises(ValueError,match='conflict'):
        build_shadow_input(prices,calendar,exchange='TWSE',symbol='2330',source='TWSEOfficialDailyOpenData',signal_at=signal,supplemental_source=OFFICIAL_RAW_BACKFILL)


def test_post_event_calendar_is_visible_only_after_real_acquisition(tmp_path):
    calendar=ResearchCalendarStore(tmp_path/'calendar.sqlite3');calendar.initialize()
    acquired=datetime(2026,11,23,3,tzinfo=TAIPEI);prior=acquired-timedelta(days=1)
    annual=dict(exchange='TWSE',year=2026,source_url='https://www.twse.com.tw/isolated-annual',closed_dates=[],fetched_at=prior.isoformat())
    calendar.append_calendar(annual,observed_at=prior)
    corrected=dict(annual,closed_dates=['2026-10-23'],fetched_at=acquired.isoformat(),supplemental_closures=[dict(exchange='TWSE',closed_date='2026-10-23',
        source_url='https://www.twsa.org.tw/F01/F011.html',body_sha256='a'*64,retrieved_at=acquired.isoformat(),source_published_on='2026-10-28',
        closure_scope='full_session',verification_version='market-association-post-event-reviewed-v1')])
    calendar.append_calendar(corrected,observed_at=acquired)
    assert calendar.sessions_as_of(exchange='TWSE',since=date(2026,10,23),until=date(2026,10,23),prediction_at=prior)['sessions']==[date(2026,10,23)]
    assert calendar.sessions_as_of(exchange='TWSE',since=date(2026,10,23),until=date(2026,10,23),prediction_at=acquired)['sessions']==[]
    assert calendar.calendar_as_of(exchange='TWSE',year=2026,prediction_at=acquired)['available_at']!=datetime(2026,10,28,tzinfo=TAIPEI).isoformat()
