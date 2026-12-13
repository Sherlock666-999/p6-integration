"""Synthetic data wiring checks, not evidence of historical strategy performance."""
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal
import pytest

from market.services.research_price_store import ResearchPriceStore, PriceObservation
from market.services.research_shadow_inputs import TAIPEI
from market.services.research_return_evidence import ResearchReturnEvidenceStore, SessionConstraint, BenchmarkObservation
from market.services.research_settlement_inputs import build_realized_inputs
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_corporate_actions import ResearchActionStore, ActionCoverage
from market.services.research_features import ResearchFeatureStore
from market.services.research_observed_labels import ResearchObservedLabelStore
from market.services.research_shadow_inputs import build_shadow_input, FEATURE_VERSION
from market.services.research_price_store import _utc
from market.services.trading_costs import CostProfile

SIGNAL=datetime(2026,11,2,20,tzinfo=TAIPEI)
ASOF=datetime(2026,11,5,16,tzinfo=TAIPEI)
SOURCE='TWSEOfficialDailyOpenData'


def constraint(day=date(2026,11,3), **changes):
    base=SessionConstraint('TWSE','2330','synthetic-limits',day,'v1',ASOF,ASOF,
        'https://www.twse.com.tw/isolated-evidence','a'*64,'Isolated synthetic evidence',
        True,Decimal('90'),Decimal('110'))
    return replace(base,**changes)


def benchmark(day=date(2026,11,3), **changes):
    base=BenchmarkObservation('TWSE','TAIEX_TR','synthetic-tr',day,'v1',ASOF,ASOF,
        'https://www.twse.com.tw/isolated-tr','b'*64,'Isolated synthetic TR evidence',
        Decimal('100'),Decimal('100'),'TWSE')
    return replace(base,**changes)


def test_evidence_versions_preserve_receipts_and_withdrawals(tmp_path):
    store=ResearchReturnEvidenceStore(tmp_path/'evidence.sqlite3');store.initialize()
    first=constraint();unknown=replace(first,revision='v2',first_seen_at=ASOF+timedelta(hours=1),
        available_at=ASOF+timedelta(hours=1),tradable=None,limit_down=None,limit_up=None)
    assert store.append_evidence([first,unknown])==2
    assert store.append_evidence([first])==0
    args=dict(kind='session_constraint',exchange='TWSE',symbol='2330',source='synthetic-limits',
              starts_on=first.trade_date,ends_on=first.trade_date)
    assert store.as_of(**args,as_of=ASOF-timedelta(seconds=1))==[]
    assert store.as_of(**args,as_of=ASOF)==[first]
    assert store.as_of(**args,as_of=unknown.available_at)==[unknown]
    with pytest.raises(ValueError,match='conflict'):
        store.append_evidence([replace(first,tradable=False)])


@pytest.mark.parametrize('change',[dict(tradable=1),dict(limit_down=100.0),dict(limit_up=None),
    dict(source_url='https://user:password@www.twse.com.tw/x'),dict(document_sha256='x'),
    dict(first_seen_at=ASOF+timedelta(seconds=1))])
def test_invalid_evidence_is_rejected_before_writing(tmp_path,change):
    store=ResearchReturnEvidenceStore(tmp_path/'evidence.sqlite3');store.initialize()
    with pytest.raises(ValueError):store.append_evidence([constraint(**change)])
    assert store.as_of(kind='session_constraint',exchange='TWSE',symbol='2330',source='synthetic-limits',
        starts_on=date(2026,11,3),ends_on=date(2026,11,3),as_of=ASOF)==[]


def test_close_only_benchmark_is_preserved_as_unknown_open(tmp_path):
    store=ResearchReturnEvidenceStore(tmp_path/'evidence.sqlite3');store.initialize()
    item=benchmark(open=None)
    store.append_evidence([item])
    assert store.as_of(kind='total_return_benchmark',exchange='TWSE',symbol='TAIEX_TR',source='synthetic-tr',
        starts_on=item.trade_date,ends_on=item.trade_date,as_of=ASOF)==[item]
    with pytest.raises(ValueError):replace(item,return_basis='price_index').payload()


def test_evidence_tampering_and_foreign_archive_are_rejected(tmp_path):
    path=tmp_path/'evidence.sqlite3';store=ResearchReturnEvidenceStore(path);store.initialize()
    store.append_evidence([constraint()])
    with store._connect('rw') as connection:connection.execute("UPDATE research_return_evidence SET payload_json='{}'")
    with pytest.raises(ValueError,match='integrity'):
        store.as_of(kind='session_constraint',exchange='TWSE',symbol='2330',source='synthetic-limits',
            starts_on=date(2026,11,3),ends_on=date(2026,11,3),as_of=ASOF)
    other=ResearchPriceStore(tmp_path/'prices.sqlite3');other.initialize()
    with pytest.raises(ValueError,match='separate'):ResearchReturnEvidenceStore(other.path).initialize()


@pytest.fixture
def archive_set(tmp_path):
    prices=ResearchPriceStore(tmp_path/'prices.sqlite3');prices.initialize()
    calendars=ResearchCalendarStore(tmp_path/'calendar.sqlite3');calendars.initialize()
    first=datetime(2026,8,1,16,tzinfo=TAIPEI)
    calendars.append_calendar(dict(exchange='TWSE',year=2026,closed_dates=[],
        source_url='https://www.twse.com.tw/isolated-calendar',fetched_at=_utc(first)),observed_at=first)
    actions=ResearchActionStore(tmp_path/'actions.sqlite3');actions.initialize()
    actions.append_actions(coverages=[ActionCoverage('TWSE','2330','synthetic-actions',date(2026,11,3),
        date(2026,11,5),True,'c'*64,ASOF,ASOF,'v1')])
    evidence=ResearchReturnEvidenceStore(tmp_path/'evidence.sqlite3');evidence.initialize()
    holding=[date(2026,11,3)+timedelta(days=i) for i in range(3)]
    evidence.append_evidence([constraint(day) for day in holding]+[benchmark(holding[0]),benchmark(holding[-1])])
    days=[SIGNAL.date()-timedelta(days=i) for i in range(60)]
    days=sorted(day for day in days if day.weekday()<5)[-21:]+holding
    prices.append([PriceObservation('TWSE','2330','D',SOURCE,datetime.combine(day,time(0),TAIPEI),
        datetime.combine(day,time(13,30),TAIPEI),datetime.combine(day,time(14),TAIPEI),
        datetime.combine(day,time(14),TAIPEI),'v1',Decimal('100'),Decimal('102'),Decimal('98'),Decimal('101'),100000)
        for day in days])
    profile=CostProfile('synthetic',date(2025,1,1),date(2026,12,31),Decimal('.001425'),Decimal('10'),
        Decimal('20'),Decimal('.003'),Decimal('0'),'Isolated research assumptions')
    return (prices,calendars,actions,evidence),dict(exchange='TWSE',symbol='2330',action_source='synthetic-actions',
        constraint_source='synthetic-limits',benchmark_exchange='TWSE',benchmark_symbol='TAIEX_TR',
        benchmark_source='synthetic-tr',profile=profile,signal_at=SIGNAL,horizon=3,as_of=ASOF)


def test_complete_typed_inputs_make_exact_cash_observed_label(archive_set,tmp_path):
    stores,args=archive_set
    built=build_realized_inputs(*stores,**args)
    assert built['status']=='ready_inputs' and built['missing']==[]
    from market.services.research_short_labels import build_short_return_label
    label=build_short_return_label(**built['label_options'],label_as_of=ASOF)
    assert label['status']=='ready_research_label'
    assert Decimal(label['execution_cashflows']['buy']['cash'])==Decimal('100143')
    assert Decimal(label['execution_cashflows']['sell']['cash'])==Decimal('100553')
    assert label['available_at']==_utc(ASOF)  # late constraint/coverage receipt retained
    features=ResearchFeatureStore(tmp_path/'features.sqlite3');features.initialize()
    payload=build_shadow_input(stores[0],stores[1],exchange='TWSE',symbol='2330',source=SOURCE,signal_at=SIGNAL)
    features.save_feature(exchange='TWSE',symbol='2330',prediction_at=SIGNAL,feature_version=FEATURE_VERSION,
        input_sha256=payload['input_sha256'],source_cutoff=datetime.fromisoformat(payload['source_cutoff']),features=payload)
    labels=ResearchObservedLabelStore(tmp_path/'labels.sqlite3')
    result=labels.observe(features,stores[1],exchange='TWSE',symbol='2330',signal_at=SIGNAL,horizon=3,
        label_options=built['label_options'],as_of=ASOF,execute=True)
    assert result['status']=='ready_research_label' and result['record']['label_win']==1
    assert result['record']['history_kind']=='reconstructed_asof_input'
    assert labels.observe(features,stores[1],exchange='TWSE',symbol='2330',signal_at=SIGNAL,horizon=3,
        label_options=built['label_options'],as_of=ASOF,execute=True)['changed'] is False


def test_missing_and_close_only_evidence_cannot_fabricate_ready_result(archive_set):
    stores,args=archive_set
    with stores[3]._connect('rw') as connection:
        connection.execute("DELETE FROM research_return_evidence WHERE kind='session_constraint'")
    later=ASOF+timedelta(hours=1)
    stores[3].append_evidence([benchmark(open=None,revision='v2',first_seen_at=later,available_at=later)])
    result=build_realized_inputs(*stores,**dict(args,as_of=later))
    assert result['status']=='blocked_data'
    assert any(reason.startswith('missing_execution_constraints') for reason in result['missing'])
    assert 'benchmark_open_or_close_unknown:2026-11-03' in result['missing']
    assert all(bar.tradable is None for bar in result['label_options']['stock_bars'])


def test_pending_horizon_does_not_consume_future_receipts(archive_set):
    stores,args=archive_set
    built=build_realized_inputs(*stores,**dict(args,as_of=SIGNAL+timedelta(hours=1)))
    assert built['status']=='pending_maturity'
    assert built['label_options']['stock_bars']==[]
    assert built['label_options']['benchmark_bars']==[]


def test_explicit_session_limits_do_not_roll_back_to_previous_date(archive_set):
    stores,args=archive_set
    with stores[3]._connect('rw') as connection:
        connection.execute("DELETE FROM research_return_evidence WHERE kind='session_constraint' AND trade_date='2026-11-03'")
    built=build_realized_inputs(*stores,**args)
    assert 'missing_execution_constraints:2026-11-03' in built['missing']
    assert built['label_options']['stock_bars'][0].limit_down is None


def test_price_window_bounds_event_dates_without_backdating_receipt(tmp_path):
    store=ResearchPriceStore(tmp_path/'prices.sqlite3');store.initialize()
    seen=datetime(2026,11,20,18,tzinfo=TAIPEI)
    rows=[]
    for offset in range(3):
        start=datetime(2026,11,16+offset,tzinfo=TAIPEI)
        rows.append(PriceObservation('TWSE','2330','D','synthetic',start,start+timedelta(hours=13,minutes=30),
            seen,seen,'v1',Decimal('100'),Decimal('101'),Decimal('99'),Decimal('100'),10000))
    store.append(rows)
    result=store.as_of(exchange='TWSE',symbol='2330',timeframe='D',source='synthetic',
        start_at=rows[0].bar_start_at,end_at=rows[1].bar_start_at,prediction_at=seen)
    assert [row.bar_start_at for row in result]==[rows[0].bar_start_at]
    assert not store.as_of(exchange='TWSE',symbol='2330',timeframe='D',source='synthetic',
        start_at=rows[0].bar_start_at,end_at=rows[1].bar_start_at,prediction_at=seen-timedelta(seconds=1))


def test_explicit_fugle_price_path_does_not_splice_official_fallback(archive_set):
    stores,args=archive_set
    original=stores[0].as_of(exchange='TWSE',symbol='2330',timeframe='D',source=SOURCE,
        start_at=SIGNAL-timedelta(days=70),prediction_at=ASOF)
    # Copy only two of the three holding days into this isolated provider path.
    stores[0].append([replace(row,source='FugleHistoricalProvider',
        bar_start_at=row.bar_start_at.astimezone(TAIPEI).replace(hour=9)) for row in original
        if row.bar_start_at.astimezone(TAIPEI).date() in {date(2026,11,3),date(2026,11,4)}])
    built=build_realized_inputs(*stores,**args,price_source='FugleHistoricalProvider')
    assert built['provenance']['price_source']=='FugleHistoricalProvider'
    assert built['status']=='blocked_data'
    assert 'missing_price_dates:2026-11-05' in built['missing']
    assert len(built['label_options']['stock_bars'])==2
    assert {bar.source for bar in built['label_options']['stock_bars']}=={'FugleHistoricalProvider'}


@pytest.mark.parametrize('conflict', [False, True])
def test_default_2330_uses_only_a_complete_consistent_official_alternate(archive_set, conflict):
    stores, args = archive_set
    prices = stores[0]
    alternate = 'TWSE_MI_INDEX_ALLBUT0999'
    original = prices.as_of(exchange='TWSE', symbol='2330', timeframe='D', source=SOURCE,
        start_at=datetime(2026, 11, 3, tzinfo=TAIPEI), prediction_at=ASOF)
    prices.append([replace(row, source=alternate, close=Decimal('102') if conflict else row.close)
                   for row in original])
    with prices._connect('rw') as connection:
        connection.execute('DELETE FROM research_price_bar WHERE source=? AND bar_start_at=?',
                           (SOURCE, _utc(original[1].bar_start_at)))

    built = build_realized_inputs(*stores, **args)
    if conflict:
        assert built['status'] == 'blocked_data'
        assert 'official_settlement_price_sources_disagree' in built['missing']
        assert {bar.source for bar in built['label_options']['stock_bars']} == {SOURCE}
    else:
        assert built['status'] == 'ready_inputs'
        assert built['provenance']['price_source'] == alternate
        assert {bar.source for bar in built['label_options']['stock_bars']} == {alternate}
        assert len(built['label_options']['stock_bars']) == 3
    pinned = build_realized_inputs(*stores, **args, price_source=SOURCE)
    assert pinned['status'] == 'blocked_data'
    assert pinned['missing'] == ['missing_price_dates:2026-11-04']


@pytest.mark.parametrize('source',['FixtureHistoricalProvider','TPEXOfficialDailyOpenData','adjusted:FugleHistoricalProvider'])
def test_unreviewed_or_wrong_market_settlement_source_is_rejected(archive_set,source):
    stores,args=archive_set
    with pytest.raises(ValueError,match='reviewed raw daily source'):
        build_realized_inputs(*stores,**args,price_source=source)
