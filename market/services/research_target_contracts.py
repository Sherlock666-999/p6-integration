"""Versioned target definitions; matching targets are not statistical validation."""
from datetime import date

from market.services.research_shadow_outcomes import _json_value, _sha
from market.services.research_short_labels import LABEL_VERSION
from market.services.trading_costs import CostProfile

EXACT_SCHEMA='daily-prospective-shadow-cash-v1'
EXACT_COST_VERSION='tw-stock-cash-order-v1'


def decode_profile(value):
    values=dict(value)
    from decimal import Decimal
    for key in ('commission_rate','discount_tenths','minimum_fee','sell_tax_rate','slippage_bps'):
        if not isinstance(values[key],str):
            raise ValueError('Cash target amounts require Decimal text')
        values[key]=Decimal(values[key])
    for key in ('valid_from','valid_through'):
        values[key]=date.fromisoformat(values[key])
    return CostProfile(**values)


def cash_target_contract(profile,initial_shares=1000):
    if (not isinstance(profile,CostProfile) or profile.trade_type!='ordinary'
            or type(initial_shares) is not int or not 1000<=initial_shares<=10_000_000 or initial_shares%1000):
        raise ValueError('Cash target requires ordinary board-lot costs and quantity')
    encoded=_json_value(profile)
    return dict(schema='exact-cash-target-v1',product='post_close_next_open',label_version=LABEL_VERSION,
        cost_model_version=EXACT_COST_VERSION,cost_profile=encoded,cost_profile_sha256=_sha(encoded),
        initial_shares=initial_shares,execution_policy='verified_session_constraints_assumed_open_close',
        distribution_policy='gross_cash_entitlement_on_ex_date_not_reinvested_personal_tax_unmodeled',
        risk_target='daily_low_wealth_bound_including_terminal_net_return')


def validate_cash_target(contract):
    if not isinstance(contract,dict):
        raise ValueError('Cash target contract is required')
    try:
        profile=decode_profile(contract['cost_profile'])
        expected=cash_target_contract(profile,contract['initial_shares'])
    except (KeyError,TypeError,ArithmeticError) as error:
        raise ValueError('Invalid cash target fields') from error
    if contract!=expected:
        raise ValueError('Cash target contract mismatch')
    return contract
