"""Isolated accounting examples; never evidence of real market training."""
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal as D, localcontext

import pytest

from market.services.research_absolute_labels import (
    LABEL_VERSION, absolute_cash_target_contract, build_absolute_net_return_label, build_absolute_realized_inputs,
    validate_absolute_cash_target,
)
from market.services.research_short_labels import build_short_return_label
from market.services.research_shadow_outcomes import _sha
from market.services.research_target_contracts import cash_target_contract, validate_cash_target
from tests.test_research_short_labels import inputs
from tests.test_research_settlement_inputs import archive_set


def absolute_inputs(horizon=3):
    data=inputs(horizon)
    del data['benchmark_bars']
    return data


@pytest.mark.parametrize('horizon',[3,5])
def test_absolute_cash_does_not_require_or_fabricate_a_benchmark(horizon):
    result=build_absolute_net_return_label(**absolute_inputs(horizon))
    assert result['status']=='ready_research_label'
    assert result['label_version']==LABEL_VERSION
    assert result['target_kind']=='absolute_net_return'
    assert result['benchmark_total_return'] is None
    assert result['net_excess_vs_frictionless_total_return_index'] is None
    with localcontext() as context:
        context.prec=34
        assert D(result['absolute_net_return'])==D('410')/D('100143')
        assert D(result['max_adverse_wealth_bound'])==-D('2143')/D('100143')
    assert D(result['execution_cashflows']['buy']['cash'])==D('100143')
    assert result['research_only'] is True and result['servable'] is False


@pytest.mark.parametrize('horizon,old_hash',[
    (3,'f3db1322f2dccdac35a53fd486aef66d983d71e312cce5d6475714e66e49f7d3'),
    (5,'1ffc238329649d25cbac981a59e868c516e01f628f7c61a8d8bb2faef0acda9d'),
])
def test_existing_full_label_and_hash_are_unchanged(horizon,old_hash):
    # Captured before the refactor, not generated from the absolute implementation.
    assert _sha(build_short_return_label(**inputs(horizon)))==old_hash
    result=build_short_return_label(**dict(inputs(horizon),benchmark_bars=[]))
    assert result['missing_reason']=='total_return_benchmark_missing'


@pytest.mark.parametrize('problem,reason',[
    ('actions','corporate_action_coverage_missing'),('limits','limits_unknown'),
    ('locked','locked_limit'),('volume','zero_volume'),('immature','not_matured_at_cutoff'),
])
def test_absolute_target_keeps_non_benchmark_safety_requirements(problem,reason):
    data=absolute_inputs()
    if problem=='actions':data['action_state']['coverage_status']='missing'
    elif problem=='limits':data['stock_bars'][0]=replace(data['stock_bars'][0],tradable=None)
    elif problem=='locked':
        data['stock_bars'][0]=replace(data['stock_bars'][0],open=D('90'),high=D('90'),low=D('90'),close=D('90'))
    elif problem=='volume':data['stock_bars'][0]=replace(data['stock_bars'][0],volume_shares=0)
    elif problem=='immature':data['label_as_of']=data['stock_bars'][0].available_at
    result=build_absolute_net_return_label(**data)
    assert result['status']=='blocked_data' and reason in result['missing_reason']
    assert result['absolute_net_return'] is None


def test_distinct_target_contracts_cannot_be_mixed_or_mutated():
    profile=absolute_inputs()['profile']
    old=cash_target_contract(profile)
    new=absolute_cash_target_contract(profile)
    assert old!=new and old['label_version']!=new['label_version']
    assert validate_absolute_cash_target(new)==new
    with pytest.raises(ValueError):validate_cash_target(new)
    with pytest.raises(ValueError):validate_absolute_cash_target(old)
    modified=deepcopy(new);modified['benchmark_policy']='required_total_return'
    with pytest.raises(ValueError):validate_absolute_cash_target(modified)


@pytest.mark.parametrize('horizon',[True,0,4,126,'3'])
def test_absolute_horizon_is_explicit(horizon):
    with pytest.raises(ValueError,match='3/5'):
        build_absolute_net_return_label(**dict(absolute_inputs(),horizon_sessions=horizon))


def test_absolute_api_does_not_silently_ignore_supplied_benchmark_or_relax_execution():
    with pytest.raises(TypeError):
        build_absolute_net_return_label(**dict(absolute_inputs(),benchmark_bars=inputs()['benchmark_bars']))
    with pytest.raises(TypeError):
        build_absolute_net_return_label(**dict(absolute_inputs(),allow_unverified_execution=True))


@pytest.mark.parametrize('missing_constraints',[False,True])
def test_absolute_retained_adapter_reuses_real_checks_without_benchmark(archive_set,missing_constraints):
    stores,args=archive_set
    with stores[3]._connect('rw') as connection:
        connection.execute("DELETE FROM research_return_evidence WHERE kind='total_return_benchmark'")
        if missing_constraints:
            connection.execute("DELETE FROM research_return_evidence WHERE kind='session_constraint'")
    options={key:value for key,value in args.items() if not key.startswith('benchmark_')}
    result=build_absolute_realized_inputs(*stores,**options)
    assert result['target_contract']['label_version']==LABEL_VERSION
    assert not any('benchmark' in reason for reason in result['missing'])
    assert result['provenance']['benchmarks']==[]
    label=build_absolute_net_return_label(**result['label_options'],label_as_of=args['as_of'])
    assert result['status']==('blocked_data' if missing_constraints else 'ready_inputs')
    assert label['status']==('blocked_data' if missing_constraints else 'ready_research_label')
    # The old adapter still requires the missing benchmark under its original target.
    from market.services.research_settlement_inputs import build_realized_inputs
    assert 'total_return_benchmark_endpoints_incomplete' in build_realized_inputs(*stores,**args)['missing']
