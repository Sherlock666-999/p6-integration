"""Explicit, immutable renewal evidence for the 2330 entry-price experiment.

This module supplies an opt-in validation path, not a new official review or
an extension of the existing private authorization. A source change requires
a separate code/evidence review. No network access or document creation.
"""
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
import hashlib
import json
import re
from pathlib import Path

from market.services.research_forward_costs import SOURCE_SHA, SOURCE_URL
from market.services.research_shadow_models import sha
from market.services.research_total_return import TAIPEI
from market.services.trading_costs import ENTRY_RENEWAL_TWSE_TICK_VERSION, validate_cost_date

VERSION = 'twse-ordinary-entry-cost-renewal-v1'
PREFIX = 'v3-forward-entry-cost-review-'
LEGACY_START = date(2026,11,23)
LEGACY_END = date(2026,12,31)
MAX_SUPPORTED_END = date(2027,7,4)
ECONOMICS = dict(commission_rate='0.001425',discount_tenths='10',minimum_fee='20',
                 sell_tax_rate='0.003',sell_slippage_bps='5',limit_buy_slippage_bps='0',
                 trade_type='ordinary',shares=1000)
LEGACY_PAIR = ('entry-forward-fullfee-5bps-v1','entry-forward-limit-zero-slip-v1')
RENEWED_PAIR = ('entry-forward-fullfee-5bps-renewal-v1','entry-forward-limit-zero-slip-renewal-v1')


def _instant(value):
    result=datetime.fromisoformat(value)
    if result.utcoffset() is None:
        raise ValueError('Offset-aware review time required')
    return result


def _read_source(root,source,key,checked):
    if set(source)!={'url','status','sha256','local_path','received_at'}:
        raise ValueError('Exact retained official source metadata required')
    received=_instant(source['received_at'])
    if (source['url']!=SOURCE_URL[key] or source['status']!=200 or source['sha256']!=SOURCE_SHA[key]
            or not checked-timedelta(days=7)<=received<=checked
            or received.astimezone(TAIPEI).date()<=LEGACY_START):
        raise ValueError('Newly checked, previously approved official source bytes required')
    path=Path(source['local_path'])
    if not path.is_absolute():
        path=root/path
    resolved=path.resolve()
    if (path.is_symlink() or not resolved.is_relative_to(root.resolve())
            or not resolved.is_file() or resolved.stat().st_size>5_000_000
            or hashlib.sha256(resolved.read_bytes()).hexdigest()!=SOURCE_SHA[key]):
        raise ValueError('Invalid retained renewal source')


def validate_renewal(root, review, *, signal, first, last):
    required={'version','scope','reviewed_at','review_window','announced_high_price_tick_change_on',
        'broker_scenario_certified_actual','operator_current_rule_review_confirmed',
        'operator_equivalent_economics_confirmed','cost_economics','sources'}
    if (set(review)!=required or review['version']!=VERSION
            or review['scope']!='TWSE ordinary 1000-share cash holdings'
            or review['announced_high_price_tick_change_on']!='2027-07-05'
            or review['broker_scenario_certified_actual'] is not False
            or review['operator_current_rule_review_confirmed'] is not True
            or review['operator_equivalent_economics_confirmed'] is not True
            or review['cost_economics']!=ECONOMICS
            or set(review['sources'])!=set(SOURCE_SHA)):
        raise ValueError('Explicit equivalent-cost renewal review required')
    checked=_instant(review['reviewed_at'])
    if not isinstance(review['review_window'],list) or len(review['review_window'])!=2:
        raise ValueError('Explicit renewal validity window required')
    start,end=map(date.fromisoformat,review['review_window'])
    if (signal.utcoffset() is None or checked>signal
            or checked.astimezone(TAIPEI).date()<=LEGACY_START
            or not date(2026,12,1)<=start<=first<=last<=end<=MAX_SUPPORTED_END
            or end<=LEGACY_END or end>checked.astimezone(TAIPEI).date()+timedelta(days=93)):
        raise ValueError('Review does not cover the original signal and entire holding window')
    for key in SOURCE_SHA:
        _read_source(Path(root),review['sources'][key],key,checked)
    return review


def select_renewal(root, *, signal, first, last, expected_sha=None):
    """Choose only reviewed versions available at the original signal.

    On settlement resolve by frozen digest, never by a newer review.
    """
    root=Path(root)
    if expected_sha is not None:
        if not re.fullmatch('[a-f0-9]{64}',expected_sha):
            raise ValueError('Invalid frozen renewal identity')
        files=[root/(PREFIX+expected_sha+'.json')]
    else:
        files=sorted(root.glob(PREFIX+'*.json'))
        if len(files)>32:
            raise ValueError('Renewal review count exceeds bounded scope')
    choices=[]
    for path in files:
        try:
            if (not path.is_file() or path.is_symlink() or path.stat().st_size>32_000
                    or not re.fullmatch(PREFIX+r'[a-f0-9]{64}\.json',path.name)):
                raise ValueError('Invalid immutable renewal document')
            review=json.loads(path.read_text(encoding='utf-8-sig'))
            digest=sha(review)
            if path.name!=PREFIX+digest+'.json' or expected_sha is not None and digest!=expected_sha:
                raise ValueError('Renewal document hash mismatch')
            validate_renewal(root,review,signal=signal,first=first,last=last)
            choices.append((_instant(review['reviewed_at']),digest,review))
        except (OSError,ValueError,KeyError,TypeError,ArithmeticError):
            if expected_sha is not None:
                raise ValueError('Frozen cost renewal unavailable or changed') from None
            continue
    if not choices:
        return None
    choices.sort(key=lambda item:(item[0],item[1]),reverse=True)
    if len(choices)>1 and choices[0][0]==choices[1][0]:
        raise ValueError('Ambiguous simultaneous renewal reviews')
    return choices[0][2]


def renewal_profiles(review, base):
    expected=dict(commission_rate=str(base.commission_rate),discount_tenths=str(base.discount_tenths),
        minimum_fee=str(base.minimum_fee),sell_tax_rate=str(base.sell_tax_rate),
        sell_slippage_bps=str(base.slippage_bps),limit_buy_slippage_bps='0',trade_type=base.trade_type,shares=1000)
    if expected!=ECONOMICS or review['cost_economics']!=ECONOMICS:
        raise ValueError('Economics changed; separate research target required')
    start,end=map(date.fromisoformat,review['review_window'])
    sell=replace(base,version=RENEWED_PAIR[0],valid_from=start,valid_through=end,
        tick_rule_version=ENTRY_RENEWAL_TWSE_TICK_VERSION,
        source_reference='Separately reviewed equivalent ordinary-stock research cost scenario')
    buy=replace(sell,version=RENEWED_PAIR[1],slippage_bps=Decimal(0))
    validate_cost_date(start,sell);validate_cost_date(end,sell)
    return sell,buy


def economic_pair(pair):
    """Only the explicitly equivalent renewal may share the old learning target."""
    return LEGACY_PAIR if tuple(pair)==RENEWED_PAIR else tuple(pair)
