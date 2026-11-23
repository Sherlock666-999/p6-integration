from dataclasses import replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal as D, localcontext

import pytest

from market.services.research_corporate_actions import CorporateAction, ActionCoverage, ResearchActionStore
from market.services.research_total_return import ReturnBar, TotalReturnBenchmark, TAIPEI, build_total_return_label
from market.services.research_long_labels import ResearchLongLabelStore
from market.services.trading_costs import CostProfile


def inputs(tmp_path, horizon=126, *, factor="1", cash="0", action_kind="cash_dividend", ex_index=20):
    sessions=[]
    current=date(2025,1,2)
    while len(sessions)<270:
        if current.weekday()<5:
            sessions.append(current)
        current+=timedelta(days=1)
    cutoff=datetime.combine(sessions[-1],time(20),TAIPEI)
    seen=datetime.combine(sessions[-1],time(16),TAIPEI)
    store=ResearchActionStore(tmp_path / "actions.sqlite3")
    store.initialize()
    action=CorporateAction("TWSE","2330","fixture","distribution",sessions[ex_index],action_kind,D(factor),D(cash),
        datetime.combine(sessions[ex_index-1],time(16),TAIPEI),seen,seen,"v1")
    coverage=ActionCoverage("TWSE","2330","fixture",sessions[0],sessions[-1],True,"a"*64,seen,seen,"v1")
    store.append_actions([action],[coverage])
    after=(D("100")-D(cash))/D(factor)
    if factor=="1.5":
        after=D("66.6")  # Legal post-split quote; fractional cash adjustments are not invented.
    bars=[]
    for index,day in enumerate(sessions):
        price=after if index>=ex_index else D("100")
        bars.append(ReturnBar("TWSE","2330",day,price,price,price,price,100_000,
            datetime.combine(day,time(15),TAIPEI),"fixture","v1",tradable=True,limit_down=D("1"),limit_up=max(D("1000"),price+D("5"))))
    benchmarks=[TotalReturnBenchmark(day,D("100"),D("100"),datetime.combine(day,time(15),TAIPEI),"fixture-tr-index","v1") for day in sessions]
    state=store.actions_as_of(exchange="TWSE",symbol="2330",source="fixture",starts_on=sessions[1],
        ends_on=sessions[horizon],prediction_at=cutoff)
    profile=CostProfile("zero-cost-fixture",date(2025,1,1),date(2026,12,31),D("0"),D("10"),D("0"),D("0"),D("0"),"isolated fixture")
    return dict(exchange="TWSE",symbol="2330",sessions=sessions,signal_date=sessions[0],horizon_sessions=horizon,
        stock_bars=bars,benchmark_bars=benchmarks,action_state=state,profile=profile,label_as_of=cutoff),store,action,coverage


@pytest.mark.parametrize("factor,cash,kind",[("1","4","cash_dividend"),("2","0","split"),("2","2","combined")])
def test_cash_and_split_total_wealth_do_not_create_false_returns(tmp_path,factor,cash,kind):
    data,_,_,_=inputs(tmp_path,factor=factor,cash=cash,action_kind=kind)
    result=build_total_return_label(**data)
    assert result["status"]=="ready_research_label"
    assert D(result["gross_total_return"])==0
    assert D(result["net_total_return"])==0
    assert result["final_shares"]==int(1000*D(factor))
    assert D(result["cash_entitlements"])==1000*D(cash)
    assert result["servable"] is False


def test_entry_on_ex_date_has_no_prior_holder_cash_entitlement(tmp_path):
    data,_,_,_=inputs(tmp_path,cash="4",ex_index=1)
    result=build_total_return_label(**data)
    assert D(result["cash_entitlements"])==0
    assert D(result["gross_total_return"])==0


def test_trading_fees_and_tax_use_changed_share_cash_flows_without_float(tmp_path):
    data,_,_,_=inputs(tmp_path,cash="4")
    data["profile"]=replace(data["profile"],commission_rate=D("0.001425"),minimum_fee=D("20"),sell_tax_rate=D("0.003"))
    result=build_total_return_label(**data)
    # 100000+143 paid; 96000-137-288+4000=99575 received.
    with localcontext() as context:
        context.prec=34
        expected=-D("568")/D("100143")
    assert D(result["net_total_return"])==expected


@pytest.mark.parametrize("horizon",[126,252])
def test_horizons_and_label_maturity_are_separate(tmp_path,horizon):
    data,_,_,_=inputs(tmp_path,horizon=horizon)
    result=build_total_return_label(**data)
    assert result["exit_date"]==data["sessions"][horizon].isoformat()
    assert result["horizon_sessions"]==horizon
    assert result["horizon_calendar_months"] is None
    unavailable=build_total_return_label(**dict(data,label_as_of=datetime.combine(data["sessions"][horizon],time(12),TAIPEI)))
    assert unavailable["missing_reason"]=="holding_period_not_matured_at_cutoff"
    with pytest.raises(ValueError,match="126/252"):
        build_total_return_label(**dict(data,horizon_sessions=5))


def test_adjusted_prices_and_price_only_benchmark_cannot_masquerade_as_total_returns(tmp_path):
    data,_,_,_=inputs(tmp_path,cash="4")
    bars=list(data["stock_bars"])
    bars[20]=replace(bars[20],price_basis="adjusted")
    with pytest.raises(ValueError,match="adjusted"):
        build_total_return_label(**dict(data,stock_bars=bars))
    benchmark=list(data["benchmark_bars"])
    benchmark[1]=replace(benchmark[1],return_basis="price_index")
    with pytest.raises(ValueError,match="price-only"):
        build_total_return_label(**dict(data,benchmark_bars=benchmark))
    benchmark=list(data["benchmark_bars"])
    benchmark[1]=replace(benchmark[1],currency="USD")
    with pytest.raises(ValueError,match="TWD"):
        build_total_return_label(**dict(data,benchmark_bars=benchmark))


@pytest.mark.parametrize("problem,reason",[("missing","missing_price_path"),("zero","zero_volume"),
    ("unknown","availability_unknown"),("future","not_available"),("locked","locked_limit"),("limits","limits_unknown")])
def test_non_executable_or_unavailable_paths_never_make_valid_labels(tmp_path,problem,reason):
    data,_,_,_=inputs(tmp_path)
    bars=list(data["stock_bars"])
    if problem=="missing":
        del bars[20]
    elif problem=="zero":
        bars[20]=replace(bars[20],volume_shares=0)
    elif problem=="unknown":
        bars[20]=replace(bars[20],available_at=None)
    elif problem=="future":
        bars[20]=replace(bars[20],available_at=data["label_as_of"]+timedelta(hours=1))
    elif problem=="locked":
        bars[1]=replace(bars[1],limit_down=D("90"),limit_up=D("100"))
    else:
        bars[1]=replace(bars[1],tradable=None,limit_down=None,limit_up=None)
    result=build_total_return_label(**dict(data,stock_bars=bars))
    assert result["status"]=="blocked_data"
    assert reason in result["missing_reason"]
    assert result["net_total_return"] is None


@pytest.mark.parametrize("factor,kind,reason",[("1.5","split","odd_lot"),("0.0005","combined","fractional"),("1","unmodeled","unmodeled_action")])
def test_unsupported_entitlements_are_explicit_not_silently_rounded(tmp_path,factor,kind,reason):
    data,_,_,_=inputs(tmp_path,factor=factor,action_kind=kind)
    result=build_total_return_label(**data)
    assert reason in result["missing_reason"]
    assert result["net_total_return"] is None


def test_coverage_is_not_inferred_from_an_empty_action_list_or_backdated(tmp_path):
    data,store,_,coverage=inputs(tmp_path)
    before=store.actions_as_of(exchange="TWSE",symbol="2330",source="fixture",starts_on=data["sessions"][1],
        ends_on=data["sessions"][126],prediction_at=coverage.available_at-timedelta(seconds=1))
    assert before["coverage_status"]=="missing"
    assert "coverage_missing" in build_total_return_label(**dict(data,action_state=before))["missing_reason"]
    with pytest.raises(ValueError,match="future dates"):
        store.append_actions(coverages=[replace(coverage,ends_on=coverage.ends_on+timedelta(days=10),revision="bad")])


def test_corporate_action_revisions_respect_asof_and_moved_dates_do_not_revive_old_rows(tmp_path):
    data,store,action,coverage=inputs(tmp_path)
    later=data["label_as_of"]+timedelta(hours=1)
    moved=replace(action,effective_date=data["sessions"][40],first_seen_at=later,available_at=later,revision="v2")
    store.append_actions([moved])
    query=dict(exchange="TWSE",symbol="2330",source="fixture",starts_on=data["sessions"][1],ends_on=data["sessions"][30])
    assert len(store.actions_as_of(**query,prediction_at=data["label_as_of"])["actions"])==1
    assert store.actions_as_of(**query,prediction_at=later)["actions"]==[]
    with pytest.raises(ValueError,match="conflict"):
        store.append_actions([replace(moved,cash_per_old_share=D("9"))])
    assert store.append_actions([moved], [coverage])=={"actions":0,"coverages":0}
    revoked=replace(coverage,starts_on=data["sessions"][10],ends_on=data["sessions"][25],complete=False,
                    available_at=later,first_seen_at=later,revision="revoked")
    store.append_actions(coverages=[revoked])
    assert store.actions_as_of(**query,prediction_at=later)["coverage_status"]=="incomplete"


def test_label_store_is_immutable_filters_unmatured_labels_and_detects_tampering(tmp_path):
    data,_,_,_=inputs(tmp_path)
    label=build_total_return_label(**data)
    store=ResearchLongLabelStore(tmp_path / "labels.sqlite3")
    store.initialize()
    assert store.append_label(label,computed_at=data["label_as_of"]) is True
    assert store.append_label(label,computed_at=data["label_as_of"]+timedelta(hours=1)) is False
    query=dict(exchange="TWSE",symbol="2330",horizon_sessions=126,label_version=label["label_version"])
    assert store.labels_as_of(**query,prediction_at=datetime(2025,1,3,tzinfo=TAIPEI))==[]
    assert store.labels_as_of(**query,prediction_at=data["label_as_of"])[0]==label
    with pytest.raises(ValueError,match="conflicting"):
        store.append_label(dict(label,net_total_return="0.9"),computed_at=data["label_as_of"])
    with store._connect("rw") as connection:
        connection.execute("UPDATE research_long_label SET payload_json='{}'")
    with pytest.raises(ValueError,match="integrity"):
        store.labels_as_of(**query,prediction_at=data["label_as_of"])


def test_unrelated_future_bars_cannot_change_already_matured_label_or_manifest(tmp_path):
    data,_,_,_=inputs(tmp_path)
    first=build_total_return_label(**data)
    stock=list(data["stock_bars"])
    benchmark=list(data["benchmark_bars"])
    stock[-1]=replace(stock[-1],high=D("1"))
    benchmark[-1]=replace(benchmark[-1],return_basis="price_index")
    second=build_total_return_label(**dict(data,stock_bars=stock,benchmark_bars=benchmark))
    assert first==second
