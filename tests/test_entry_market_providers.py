from datetime import date
from decimal import Decimal

import pytest

from market.providers.intraday import IntradayProviderError
from market.providers.institutional_flows import _parse_tpex_payload, _twse_column_indexes, _signed_int
from market.providers.market_index import parse_index_minute_payload
from market.services.entry_market_data import (
    _complete_daily_share_volume_basis,
    _complete_historical_share_volume_basis,
)


def test_index_minute_volume_is_big_integer_turnover_and_average_is_optional():
    payload = {
        "symbol": "IX0001", "timeframe": "1", "data": [{
            "date": "2026-11-19T09:00:00.000+08:00", "open": 100, "high": 101,
            "low": 99, "close": Decimal("100.5"), "volume": 3_400_000_000,
        }],
    }
    rows = parse_index_minute_payload(payload, "IX0001")
    assert rows[0].turnover_amount == 3_400_000_000
    assert rows[0].open == Decimal("100")
    with pytest.raises(IntradayProviderError):
        parse_index_minute_payload({**payload, "symbol": "IX0043"}, "IX0001")
    payload["data"][0]["volume"] = 9_223_372_036_854_775_808
    with pytest.raises(IntradayProviderError):
        parse_index_minute_payload(payload, "IX0001")


def test_twse_fields_choose_foreign_excluding_dealers_and_disjoint_dealer_rows():
    fields = [
        "證券代號", "證券名稱", "外陸資買賣超股數(不含外資自營商)",
        "投信買賣超股數", "外資自營商買賣超股數", "自營商買賣超股數(自行買賣)",
        "自營商買賣超股數(避險)", "三大法人買賣超股數",
    ]
    columns = _twse_column_indexes(fields)
    assert columns == {"foreign": 2, "trust": 3, "dealer": [5, 6]}
    assert _signed_int("-15,452,905") == -15_452_905


def test_tpex_historical_table_parses_foreign_trust_and_dealer_total_groups():
    row = ["6488", "環球晶"] + ["0"] * 22
    row[4] = "-434,263"
    row[13] = "-560,338"
    row[22] = "279,159"
    payload = {"stat": "ok", "tables": [{"date": "115/11/18", "data": [row]}]}
    parsed = _parse_tpex_payload(payload, date(2026, 11, 18), "https://www.tpex.org.tw/test")
    assert parsed[0].symbol == "6488"
    assert parsed[0].foreign_net_shares == -434_263
    assert parsed[0].trust_net_shares == -560_338
    assert parsed[0].dealer_net_shares == 279_159
    assert parsed[0].trade_date == date(2026, 11, 18)


def test_institutional_denominator_requires_all_days_and_one_daily_source():
    days = [date(2026, 11, day) for day in (12, 13, 16, 17, 18)]
    complete = [(day, 1_000_000 + index, "OpenDataProvider") for index, day in enumerate(days)]
    volumes, source = _complete_daily_share_volume_basis(days, complete)
    assert volumes == {day: value for day, value, _source in complete}
    assert source == "OpenDataProvider"

    missing_one = complete[:-1]
    assert _complete_daily_share_volume_basis(days, missing_one) == ({}, None)
    mixed_sources = [(day, value, "OpenDataProvider" if index < 4 else "Other")
                     for index, (day, value, _source) in enumerate(complete)]
    assert _complete_daily_share_volume_basis(days, mixed_sources) == ({}, None)


def test_historical_daily_k_fallback_is_complete_and_keeps_share_units():
    days = [date(2026, 11, day) for day in (12, 13, 16, 17, 18)]
    records = [(day, 3_000_000 + index) for index, day in enumerate(days)]
    volumes, source = _complete_historical_share_volume_basis(days, records)
    assert volumes == {day: value for day, value in records}
    assert source == "FugleHistoricalProvider"
    assert _complete_historical_share_volume_basis(days, records[:-1]) == ({}, None)
