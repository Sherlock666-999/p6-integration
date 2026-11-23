from copy import deepcopy
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
import hashlib,json
import pytest
from market.services.research_forward_costs import extend_absolute_target,validate_review,REVIEW_VERSION,SOURCE_SHA,SOURCE_URL
from market.services.research_absolute_labels import absolute_cash_target_contract
from market.services.research_target_contracts import decode_profile
from market.services.trading_costs import validate_cost_date,compute_buy_cash
from tests.test_research_historical_qualification import profile


@pytest.fixture
def review(tmp_path,monkeypatch):
    sources={}
    for key in SOURCE_SHA:
        path=tmp_path/(key+'.txt');path.write_bytes(('isolated-'+key).encode())
        digest=hashlib.sha256(path.read_bytes()).hexdigest();monkeypatch.setitem(SOURCE_SHA,key,digest)
        sources[key]=dict(url=SOURCE_URL[key],status=200,sha256=digest,local_path=str(path),received_at='2026-11-22T00:00:00+00:00')
    return dict(version=REVIEW_VERSION,scope='TWSE ordinary 1000-share cash holdings',reviewed_at='2026-11-23T00:00:00+00:00',
        review_window=['2026-11-23','2026-12-31'],announced_high_price_tick_change_on='2027-07-05',broker_scenario_certified_actual=False,sources=sources)


def test_new_target_keeps_training_economics_and_original_immutable(review):
    old=absolute_cash_target_contract(profile());before=deepcopy(old)
    new=extend_absolute_target(old,review)
    assert old==before and old['cost_profile_sha256']!=new['cost_profile_sha256']
    assert all(new['cost_profile'][key]==old['cost_profile'][key] for key in ('commission_rate','discount_tenths','minimum_fee','sell_tax_rate','slippage_bps'))
    cfg=decode_profile(new['cost_profile'])
    validate_cost_date(__import__('datetime').date(2026,11,24),cfg)
    assert compute_buy_cash(Decimal(2000),1000,trade_date=__import__('datetime').date(2026,11,24),unit='board',profile=cfg)['fee']==Decimal(2850)
    with pytest.raises(ValueError):validate_cost_date(__import__('datetime').date(2027,1,1),cfg)


def test_modified_source_or_false_actual_fee_claim_is_rejected(review):
    review['broker_scenario_certified_actual']=True
    with pytest.raises(ValueError):validate_review(review)
    review['broker_scenario_certified_actual']=False
    Path(review['sources']['future_tick_change']['local_path']).write_text('changed')
    with pytest.raises(ValueError):validate_review(review)


def test_frozen_wrapper_allows_only_reviewed_equivalent_future_target(review):
    from tests.test_research_frozen_runtime import runtime
    from market.services.research_frozen_runtime import validate_frozen_runtime,predict_frozen_runtime
    artifact=runtime();artifact['valid_from']='2026-11-23T00:00:00+00:00'
    artifact['target_contract']=extend_absolute_target(artifact['parent']['target_contract'],review)
    artifact['forward_cost_review']=review
    validate_frozen_runtime(artifact)
    from market.services.daily_forecast_research import FEATURE_NAMES
    result=predict_frozen_runtime(artifact,features=dict.fromkeys(FEATURE_NAMES,0),prediction_at=datetime(2026,11,24,12,tzinfo=timezone.utc))
    assert result['calibrated_probability'] is None and result['servable'] is False
    artifact['target_contract']['cost_profile']['slippage_bps']='1'
    with pytest.raises(ValueError):validate_frozen_runtime(artifact)
