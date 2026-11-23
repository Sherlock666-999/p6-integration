"""Reviewed forward cost scenario, economically equal to the old training target.

The date window is a bounded project review policy, not a legal expiry claim.
No historical target/label is edited. Broker fees and zero slippage stay explicit
scenario assumptions; only official tick/tax facts have source verification.
"""
from dataclasses import replace
from datetime import date,datetime
from pathlib import Path
import hashlib
from market.services.trading_costs import FORWARD_TWSE_TICK_VERSION,validate_cost_date
from market.services.research_target_contracts import decode_profile
from market.services.research_absolute_labels import absolute_cash_target_contract,validate_absolute_cash_target

REVIEW_VERSION='twse-ordinary-forward-cost-review-20261123-v1'
SOURCE_SHA={
 'future_tick_change':'7ca465d2d126d1528c100d09b9f6f9fe11c441a088fe705453e992e7a29dac15',
 'stock_transaction_tax':'e2fa3589a33b4419466bc73467524c1ac6a84fc42aa45dfa2cf17c4e30b34f4a'}
SOURCE_URL={
 'future_tick_change':'https://www.twse.com.tw/staticFiles/news/news/tsecnews/8a8216d6a19afd9c01a1edd070c8053b.pdf',
 'stock_transaction_tax':'https://www.etax.nat.gov.tw/etwmain/tax-info/understanding/tax-knowledge/rwG2M1N'}
ECONOMIC_FIELDS=('commission_rate','discount_tenths','minimum_fee','sell_tax_rate','slippage_bps','trade_type')


def validate_review(review):
    if (review.get('version')!=REVIEW_VERSION or review.get('scope')!='TWSE ordinary 1000-share cash holdings'
        or review.get('review_window')!=['2026-11-23','2026-12-31']
        or review.get('announced_high_price_tick_change_on')!='2027-07-05'
        or review.get('broker_scenario_certified_actual') is not False):
        raise ValueError('Unsupported forward cost source-review scope')
    checked=datetime.fromisoformat(review['reviewed_at'])
    if checked.utcoffset() is None:raise ValueError('Actual review timestamp required')
    for key in SOURCE_SHA:
        source=review['sources'][key];body=Path(source['local_path']).read_bytes()
        if (source['url']!=SOURCE_URL[key] or source['status']!=200 or source['sha256']!=SOURCE_SHA[key]
            or hashlib.sha256(body).hexdigest()!=SOURCE_SHA[key]
            or datetime.fromisoformat(source['received_at'])>checked):
            raise ValueError('Retained official cost source changed or was unavailable at review')
    return review


def extend_absolute_target(original,review):
    validate_absolute_cash_target(original);validate_review(review)
    old=decode_profile(original['cost_profile'])
    if old.trade_type!='ordinary' or original['initial_shares']!=1000:
        raise ValueError('Reviewed extension covers ordinary 1000-share holdings only')
    # This review does not authorize changes to numeric trading assumptions.
    if str(old.sell_tax_rate)!='0.003':raise ValueError('Ordinary share tax scenario mismatch')
    new=replace(old,version='2330-forward-fixed-research-cost-20261123-v1',
        valid_from=date(2026,11,23),valid_through=date(2026,12,31),tick_rule_version=FORWARD_TWSE_TICK_VERSION,
        source_reference='TWSE 2026-11-18 announcement: high-price tick change 2027-07-05; MOF ordinary sale tax .003; commission/minimum/zero slippage retained research scenario')
    for key in ECONOMIC_FIELDS:
        if getattr(old,key)!=getattr(new,key):raise ValueError('Changing cost economics requires a separate experiment')
    validate_cost_date(new.valid_from,new);validate_cost_date(new.valid_through,new)
    return absolute_cash_target_contract(new,original['initial_shares'])
