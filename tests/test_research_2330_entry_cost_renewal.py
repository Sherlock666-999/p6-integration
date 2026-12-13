"""Synthetic renewal evidence tests; no live legal or broker verification."""
from copy import deepcopy
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
import hashlib
import json

import pytest
from market.services import research_2330_entry_cost_renewal as renewal
from market.services import research_2330_entry_policy as policy
from market.services import research_2330_entry_settlement as settlement
from market.services.research_shadow_models import sha
from market.services.trading_costs import compute_roundtrip_net_return,validate_cost_date

FIRST=date(2026,12,30)
LAST=date(2027,1,4)
SIGNAL=datetime(2026,12,29,12,tzinfo=timezone.utc)


@pytest.fixture
def reviewed(tmp_path,monkeypatch):
    sources={}
    for key in renewal.SOURCE_SHA:
        path=tmp_path/(key+'.body')
        path.write_bytes(('synthetic '+key).encode())
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        monkeypatch.setitem(renewal.SOURCE_SHA,key,digest)
        sources[key]=dict(url=renewal.SOURCE_URL[key],status=200,sha256=digest,
            local_path=str(path),received_at='2026-12-20T00:00:00+00:00')
    return dict(version=renewal.VERSION,scope='TWSE ordinary 1000-share cash holdings',
        reviewed_at='2026-12-21T00:00:00+00:00',review_window=['2026-12-01','2027-03-01'],
        announced_high_price_tick_change_on='2027-07-05',broker_scenario_certified_actual=False,
        operator_current_rule_review_confirmed=True,operator_equivalent_economics_confirmed=True,
        cost_economics=dict(renewal.ECONOMICS),sources=sources)


def save(root,document):
    digest=sha(document)
    path=root/(renewal.PREFIX+digest+'.json')
    path.write_text(json.dumps(document),encoding='utf-8')
    return digest,path


def test_missing_review_stays_blocked(tmp_path):
    assert renewal.select_renewal(tmp_path,signal=SIGNAL,first=FIRST,last=LAST) is None


def test_renewal_must_bind_original_signal_and_digest(tmp_path,reviewed):
    digest,path=save(tmp_path,reviewed)
    selected=renewal.select_renewal(tmp_path,signal=SIGNAL,first=FIRST,last=LAST)
    assert selected==reviewed
    assert renewal.select_renewal(tmp_path,signal=SIGNAL-timedelta(days=10),first=FIRST,last=LAST) is None
    assert renewal.select_renewal(tmp_path,signal=SIGNAL,first=FIRST,last=date(2027,7,5)) is None
    record=dict(signal_at=SIGNAL.isoformat(),context=dict(cost_review_sha256=digest))
    sell,buy,proof=settlement._profiles(tmp_path,record,[FIRST,LAST])
    assert proof==digest and (sell.version,buy.version)==renewal.RENEWED_PAIR
    assert renewal.economic_pair((sell.version,buy.version))==renewal.LEGACY_PAIR
    result=compute_roundtrip_net_return(Decimal(1000),Decimal(1030),1000,entry_date=FIRST,
        exit_date=LAST,unit='board',buy_profile=buy,sell_profile=sell)
    assert result['net_return']>0 and result['fill_status']=='assumed_not_observed'
    with pytest.raises(ValueError):validate_cost_date(date(2027,3,2),sell)
    newer=deepcopy(reviewed)
    newer['reviewed_at']='2026-12-22T00:00:00+00:00'
    new_digest,_=save(tmp_path,newer)
    assert sha(renewal.select_renewal(tmp_path,signal=SIGNAL,first=FIRST,last=LAST))==new_digest
    assert settlement._profiles(tmp_path,record,[FIRST,LAST])[2]==digest
    path.write_text(json.dumps(newer))
    with pytest.raises(ValueError):settlement._profiles(tmp_path,record,[FIRST,LAST])


@pytest.mark.parametrize('key,value',[('operator_current_rule_review_confirmed',False),
    ('operator_equivalent_economics_confirmed',False),('broker_scenario_certified_actual',True),
    ('review_window',['2026-12-01','2027-07-05']),('reviewed_at','2026-12-31T00:00:00+00:00')])
def test_renewal_rejects_unreviewed_or_future_evidence(tmp_path,reviewed,key,value):
    reviewed[key]=value
    save(tmp_path,reviewed)
    assert renewal.select_renewal(tmp_path,signal=SIGNAL,first=FIRST,last=LAST) is None


def test_changed_economics_or_stale_receipt_does_not_qualify(tmp_path,reviewed):
    altered=deepcopy(reviewed);altered['cost_economics']['sell_tax_rate']='0.0015'
    save(tmp_path,altered)
    altered=deepcopy(reviewed);altered['sources']['stock_transaction_tax']['received_at']='2026-11-22T00:00:00+00:00'
    save(tmp_path,altered)
    assert renewal.select_renewal(tmp_path,signal=SIGNAL,first=FIRST,last=LAST) is None
