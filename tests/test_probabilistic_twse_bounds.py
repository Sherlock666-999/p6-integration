import hashlib
import json
from datetime import date, datetime

import pytest

from market.services.probabilistic_twse_bounds import validate_twse_dated_bounds
from market.services.trading_costs import ordinary_stock_tick


def test_advance_report_requires_matching_date_and_actual_receipt():
    document = dict(stat="OK", date="20261207",
                    fields=["證券代號", "證券名稱", "漲停價", "開盤競價基準", "跌停價"],
                    data=[["2330", "台積電", "2,485.00", "2,260.00", "2,035.00"]])
    raw = json.dumps(document).encode()
    receipt = dict(source_url="https://www.twse.com.tw/rwd/zh/variation/TWT84U?response=json",
                   status=200, received_at="2026-12-05T07:38:38+08:00",
                   sha256=hashlib.sha256(raw).hexdigest())
    options = dict(symbol="2330", trade_date=date(2026, 12, 7),
                   cutoff=datetime.fromisoformat("2026-12-07T10:30:00+08:00"), tick=ordinary_stock_tick)
    assert validate_twse_dated_bounds(raw, receipt, **options) == (2035, 2260, 2485)
    for change in (dict(symbol="2303"), dict(trade_date=date(2026, 12, 4)),
                   dict(cutoff=datetime.fromisoformat("2026-12-05T07:38:37+08:00"))):
        with pytest.raises(ValueError):
            validate_twse_dated_bounds(raw, receipt, **dict(options, **change))
    with pytest.raises(ValueError):
        validate_twse_dated_bounds(raw+b" ", receipt, **options)
    for invalid in ([], dict(fields=[], data={}), dict(fields=["Code"], data=[{}])):
        malformed=json.dumps(invalid).encode()
        with pytest.raises(ValueError):
            validate_twse_dated_bounds(malformed, dict(receipt,sha256=hashlib.sha256(malformed).hexdigest()), **options)
