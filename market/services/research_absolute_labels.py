"""Separate absolute cash-return target; does not relax PIT or execution evidence."""
from market.services.research_total_return import ABSOLUTE_SHORT_VERSION, _build_return_label
from market.services.research_target_contracts import cash_target_contract, decode_profile

LABEL_VERSION=ABSOLUTE_SHORT_VERSION


def validate_research_cash_target(contract):
    """Dispatch by explicit schema; never relabel the original full target."""
    if isinstance(contract,dict) and contract.get('schema')=='exact-absolute-cash-target-v1':
        return validate_absolute_cash_target(contract)
    from market.services.research_target_contracts import validate_cash_target
    return validate_cash_target(contract)


def absolute_cash_target_contract(profile,initial_shares=1000):
    contract=cash_target_contract(profile,initial_shares)
    return {**contract,'schema':'exact-absolute-cash-target-v1','label_version':LABEL_VERSION,
            'target_kind':'absolute_net_return','benchmark_policy':'not_used_absolute_target'}


def validate_absolute_cash_target(contract):
    if not isinstance(contract,dict):raise ValueError('Absolute cash target contract is required')
    try:
        expected=absolute_cash_target_contract(decode_profile(contract['cost_profile']),contract['initial_shares'])
    except (KeyError,TypeError,ArithmeticError) as error:
        raise ValueError('Invalid absolute target fields') from error
    if contract!=expected:raise ValueError('Absolute target contract mismatch')
    return contract


def build_absolute_net_return_label(*,exchange,symbol,sessions,signal_date,horizon_sessions,
        stock_bars,action_state,profile,label_as_of,initial_shares=1000):
    """Next open to 3/5-session close, gross distributions and exact cash costs.

    A ready label is an outcome only. It is not an eligible historical feature,
    a broker fill, a training dataset, or an independently validated prediction.
    Benchmark comparisons belong to the unchanged separate excess-return target.
    """
    if type(horizon_sessions) is not int or horizon_sessions not in {3,5}:
        raise ValueError('Absolute labels require separate 3/5-session horizons')
    return _build_return_label(exchange=exchange,symbol=symbol,sessions=sessions,signal_date=signal_date,
        horizon_sessions=horizon_sessions,stock_bars=stock_bars,benchmark_bars=[],action_state=action_state,
        profile=profile,label_as_of=label_as_of,initial_shares=initial_shares,allow_unverified_execution=False,
        label_version=LABEL_VERSION,include_cashflows=True,benchmark_policy='not_used_absolute_target')


def build_absolute_realized_inputs(prices,calendars,actions,evidence,*,exchange,symbol,
        action_source,constraint_source,profile,signal_at,horizon,as_of,initial_shares=1000,price_source=None):
    """Reuse retained-source adapter without reading or manufacturing benchmark data."""
    from market.services.research_settlement_inputs import build_realized_inputs
    return build_realized_inputs(prices,calendars,actions,evidence,exchange=exchange,symbol=symbol,
        action_source=action_source,constraint_source=constraint_source,benchmark_exchange=exchange,
        benchmark_symbol='not_used',benchmark_source='not_used',profile=profile,signal_at=signal_at,
        horizon=horizon,as_of=as_of,initial_shares=initial_shares,price_source=price_source,
        return_target='absolute_net_return')
