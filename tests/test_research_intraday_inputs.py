"""Synthetic engineering cohort only; never a real intraday model evaluation."""
from dataclasses import replace
from datetime import date,datetime,time,timedelta
from decimal import Decimal as D,localcontext
from io import StringIO
import json
import pytest
from django.core.management import call_command
from market.services.research_price_store import ResearchPriceStore,PriceObservation,_utc
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_intraday_inputs import build_intraday_input,FEATURE_VERSION
from market.services.research_minute_cache import SOURCE
from market.services.research_total_return import TAIPEI

SIGNAL=datetime(2026,11,23,10,30,tzinfo=TAIPEI)

@pytest.fixture
def inputs(tmp_path):
    prices=ResearchPriceStore(tmp_path/'minutes.sqlite3');prices.initialize()
    calendar=ResearchCalendarStore(tmp_path/'calendar.sqlite3');calendar.initialize()
    first=SIGNAL-timedelta(days=100)
    calendar.append_calendar(dict(exchange='TWSE',year=2026,closed_dates=[],
        source_url='https://www.twse.com.tw/isolated-calendar',fetched_at=_utc(first)),observed_at=first)
    days=[date(2026,11,9)+timedelta(days=i) for i in range(15) if (date(2026,11,9)+timedelta(days=i)).weekday()<5]
    rows=[]
    for day in days:
        raw=[]
        for i in range(91):
            start=datetime.combine(day,time(9),TAIPEI)+timedelta(minutes=i)
            price=D('100')+D('.5')*i
            raw.append(dict(date=start.isoformat(),open=price,high=price+D(1),low=price-D('.5'),close=price+D('.5'),volume=100))
        packets=[(raw,datetime.combine(day,time(10,31,5),TAIPEI))]
        if day==SIGNAL.date():packets.insert(0,(raw[:89],datetime.combine(day,time(10,29,5),TAIPEI)))
        from tests.intraday_receipt_helpers import archive_packet
        for packet,received in packets:
            digest=archive_packet(tmp_path,packet,received)
            for item in packet:
                start=datetime.fromisoformat(item['date'])
                rows.append(PriceObservation('TWSE','2330','1m',SOURCE,start,start+timedelta(minutes=1),received,received,digest,
                    *[item[k] for k in ('open','high','low','close')],item['volume']*1000))
    prices.append(rows)
    return prices,calendar,rows


def test_completed_and_arrived_minutes_only_with_independent_ratios(inputs):
    prices,calendar,rows=inputs
    result=build_intraday_input(prices,calendar,signal_at=SIGNAL)
    assert result['status']=='ready_intraday_input' and result['data_as_of']==_utc(SIGNAL-timedelta(minutes=1))
    # 10:29 arrives at10:30:05; 10:30 has not finished. Last usable minute10:28.
    today=[r for r in result['provenance']['minute_rows'] if r[4].startswith('2026-11-23')]
    assert len(today)==89 and today[-1][4]==_utc(SIGNAL-timedelta(minutes=2))
    assert all(r[5]<=_utc(SIGNAL) and r[7]<=_utc(SIGNAL) for r in result['provenance']['minute_rows'])
    with localcontext() as c:
        c.prec=34
        assert D(result['features']['day_return'])==D('144.5')/D('100')-1
        assert D(result['features']['short_trend'])==D('144.5')/D('135')-1
        # The baseline compares the same latest observed clock minute (10:28),
        # so both numerator and historical cumulative denominator have89 bars.
        assert D(result['features']['volume_ratio'])==D(89)/D(89)
        assert D(result['features']['minute_volume_ratio'])==1
    assert result['MODEL_TRAINABLE'] is False and result['BACKTEST_ELIGIBLE'] is False
    assert result['legacy_rule_observation']['not_a_probability']
    # Same clock content from source still unavailable in an earlier historical as-of.
    old=build_intraday_input(prices,calendar,signal_at=SIGNAL-timedelta(days=3))
    assert old['prediction_at']!=result['prediction_at']


def test_retrieved_later_cannot_be_backdated_to_historical_signal(inputs,tmp_path):
    _,calendar,rows=inputs
    later=SIGNAL+timedelta(days=1)
    prices=ResearchPriceStore(tmp_path/'late.sqlite3');prices.initialize()
    prices.append([replace(r,first_seen_at=later,available_at=later) for r in rows])
    result=build_intraday_input(prices,calendar,signal_at=SIGNAL)
    assert result['status']=='blocked_data' and result['features'] is None
    assert all(count==0 for count in result['observed_minutes_by_session'].values())


def test_future_revision_does_not_rewrite_signal_and_illegal_units_rejected(inputs):
    prices,calendar,rows=inputs
    original=build_intraday_input(prices,calendar,signal_at=SIGNAL)
    row=rows[-3];future=SIGNAL+timedelta(minutes=1)
    prices.append([replace(row,revision='late-v2',first_seen_at=future,available_at=future,volume_shares=500000)])
    assert build_intraday_input(prices,calendar,signal_at=SIGNAL)==original
    bad=replace(rows[-4],revision='bad-unit',first_seen_at=SIGNAL,available_at=SIGNAL,volume_shares=1001)
    prices.append([bad])
    with pytest.raises(ValueError,match='board-lot'):build_intraday_input(prices,calendar,signal_at=SIGNAL)


def test_unknown_calendar_or_opening_and_current_data_not_assumed_valid(inputs,tmp_path):
    prices,calendar,rows=inputs
    absent=ResearchCalendarStore(tmp_path/'absent.sqlite3')
    assert build_intraday_input(prices,absent,signal_at=SIGNAL)['missing_reasons']==['missing_calendar_archive']
    partial=ResearchPriceStore(tmp_path/'partial.sqlite3');partial.initialize()
    partial.append([r for r in rows if r.bar_start_at.astimezone(TAIPEI).time()!=time(9)])
    value=build_intraday_input(partial,calendar,signal_at=SIGNAL)
    assert value['status']=='blocked_data' and 'opening_minute_not_observed_in_each_session' in value['missing_reasons']
    with pytest.raises(ValueError):build_intraday_input(prices,calendar,signal_at=SIGNAL.replace(minute=31))
    with pytest.raises(ValueError):build_intraday_input(prices,calendar,signal_at=SIGNAL,symbol='6488')


def test_command_default_no_write_ready_snapshot_reuses_and_daily_namespace_rejected(inputs,tmp_path,monkeypatch):
    prices,calendar,rows=inputs
    monkeypatch.setattr('market.management.commands.build_intraday_research_inputs.timezone.now',lambda:SIGNAL+timedelta(minutes=2))
    output=tmp_path/'v3-intraday-feature-observations.sqlite3'
    def run(**extra):
        stream=StringIO();call_command('build_intraday_research_inputs',prices=prices.path,calendars=calendar.path,
            features=output,signal_at=SIGNAL,stdout=stream,**extra)
        return json.loads(stream.getvalue())
    assert run()['input']['status']=='ready_intraday_input' and not output.exists()
    first=run(execute=True);retained=output.read_bytes()
    assert first['inserted']==1 and run(execute=True)['inserted']==0
    assert output.read_bytes()==retained and first['fit_calls']==0 and first['requests']==0
    from django.core.management.base import CommandError
    with pytest.raises(CommandError):
        call_command('build_intraday_research_inputs',prices=prices.path,calendars=calendar.path,
            features=tmp_path/'v3-daily-feature-observations.sqlite3',signal_at=SIGNAL,stdout=StringIO())
