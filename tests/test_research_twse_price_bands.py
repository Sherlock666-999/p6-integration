from dataclasses import replace
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
import hashlib
import json

import pytest

from market.services.research_2330_tradability import SOURCE,ReviewedCashEvidence,reviewed_twse_price_bands
from market.services.research_return_evidence import twse_price_bands_url


def test_retained_official_bounds_keep_tradability_unknown_and_acquisition_clock(tmp_path):
    day=date(2026,11,24)
    seen=datetime(2026,11,27,16,tzinfo=timezone.utc)
    target=tmp_path/'20261124-TWT84U.json'
    payload=dict(stat='OK',date='20261124',fields=[
        '證券代號','證券名稱','漲停價','開盤競價基準','跌停價','開盤競價基準',
        '收盤價','買進揭示價','賣出揭示價','最近成交日','可否零股交易'],
        data=[['2330','fixture','2,230.00','2,030.00','1,830.00','2,000.00','2,030.00',
               '2,030.00','2,035.00','115.11.23','可']])
    body=json.dumps(payload).encode()
    target.write_bytes(body)
    receipt=dict(date='20261124',http_status=200,source_url=twse_price_bands_url(day),
                 body_file=target.name,sha256=hashlib.sha256(body).hexdigest(),received_at=seen.isoformat())
    item=reviewed_twse_price_bands(receipt,tmp_path,now=seen)
    assert (item.limit_down,item.limit_up,item.tradable)==(Decimal('1830'),Decimal('2230'),None)
    with pytest.raises(ValueError,match='price bands only'):
        replace(item,tradable=True).payload()
    store=ReviewedCashEvidence(tmp_path/'evidence.sqlite3')
    store.initialize()
    assert store.append_evidence([item])==1
    assert store.append_evidence([item])==0
    args=dict(kind='session_constraint',exchange='TWSE',symbol='2330',source=SOURCE,starts_on=day,ends_on=day)
    assert store.as_of(**args,as_of=seen-timedelta(seconds=1))==[]
    assert store.as_of(**args,as_of=seen)==[item]
    target.write_bytes(body+b' ')
    with pytest.raises(ValueError,match='SHA'):
        reviewed_twse_price_bands(receipt,tmp_path,now=seen)
