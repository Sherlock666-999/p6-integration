from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

from market.services.company_fundamentals import (
    _dividend_metric, _monthly_metric, _profit_metric, _urls, _valuation_metric,
)
from market.services.holding_analysis import _dip_buy
from market.models import Instrument


def _daily_bars(count=25, *, latest_close="95", previous_close="95", latest_low="94", previous_low="94"):
    rows = []
    start = date(2026, 1, 1)
    for index in range(count):
        trade_date = start + timedelta(days=index)
        rows.append({
            "date": trade_date,
            "open": Decimal("95"), "high": Decimal("100"), "low": Decimal("90"),
            "close": Decimal("95"), "volume": 1000,
        })
    rows[-2]["close"] = Decimal(previous_close)
    rows[-2]["low"] = Decimal(previous_low)
    rows[-1]["close"] = Decimal(latest_close)
    rows[-1]["low"] = Decimal(latest_low)
    return rows


def test_official_monthly_revenue_and_quarterly_financial_metrics_are_normalized_as_text():
    revenue = _monthly_metric({
        "資料年月": "11510", "出表日期": "1151117", "營業收入-當月營收": "58,689,031",
        "營業收入-去年同月增減(%)": "59.7097", "營業收入-上月比較增減(%)": "14.6589",
    })
    assert revenue == {
        "period": "11510", "revenue_thousand_twd": "58689031",
        "year_over_year_pct": "59.7097", "month_over_month_pct": "14.6589",
        "source_date": "2026-11-17",
    }

    income = _profit_metric("fh", [{
        "年度": "115", "季別": "3", "基本每股盈餘（元）": "2.21",
        "繼續營業單位本期淨利（淨損）": "32848286.00", "出表日期": "1151119",
    }])
    assert income == {"accounting_type": "fh", "period_basis": "year_to_date", "periods": [{
        "period": "115Q3", "period_basis": "year_to_date", "revenue_thousand_twd": None,
        "net_income_thousand_twd": "32848286.00", "eps_twd": "2.21",
        "source_date": "2026-11-19",
    }]}


def test_exchange_valuation_dividend_and_source_routes_remain_market_scoped():
    valuation = _valuation_metric({
        "Date": "1151118", "PriceEarningRatio": "30.63", "PriceBookRatio": "1.97",
        "YieldRatio": "1.42", "DividendPerShare": "7.70000000",
    }, Instrument.Exchange.TPEX)
    assert valuation == {
        "date": "2026-11-18", "pe": "30.63", "pb": "1.97",
        "dividend_yield_pct": "1.42", "dividend_per_share_twd": "7.70",
        "source": "TPEx OpenAPI",
    }
    dividend = _dividend_metric({
        "股利年度": "114", "出表日期": "1151118", "決議（擬議）進度": "股東會確認",
        "股東配發-盈餘分配之現金股利(元/股)": "3.50000000",
        "股東配發-法定盈餘公積發放之現金(元/股)": "0",
        "股東配發-資本公積發放之現金(元/股)": "0",
    })
    assert dividend["cash_dividend_twd_per_share"] == "3.50"
    assert dividend["source_date"] == "2026-11-18"
    assert _valuation_metric({"Date": "1151118", "DividendPerShare": "7.00000137"}, Instrument.Exchange.TWSE)["dividend_per_share_twd"] == "7.00"
    assert "t187ap05_L" in _urls(Instrument.Exchange.TWSE)["monthly_revenue"]
    assert "mopsfin_t187ap05_O" in _urls(Instrument.Exchange.TPEX)["monthly_revenue"]
    assert "tpex_mainboard_peratio_analysis" in _urls(Instrument.Exchange.TPEX)["valuation"]


def test_dip_observation_separates_not_oversold_falling_and_stabilizing_scenarios():
    now = SimpleNamespace(isoformat=lambda: "2026-11-19T12:00:00+08:00")
    instrument = SimpleNamespace(exchange="TWSE", symbol="9001")
    snapshot = SimpleNamespace(metrics={
        "valuation": {"pe": "12.00", "pb": "1.20", "date": "2026-11-18"},
        "profit": {"periods": [{"period": "115Q3", "period_basis": "year_to_date", "net_income_thousand_twd": "1000"}]},
    })

    not_oversold = _daily_bars(latest_close="95", previous_close="96", latest_low="94", previous_low="95")
    assert _dip_buy(instrument, not_oversold, snapshot, now)["status"] == "尚未跌深"

    still_falling = _daily_bars(latest_close="86", previous_close="88", latest_low="85", previous_low="87")
    falling = _dip_buy(instrument, still_falling, snapshot, now)
    assert falling["status"] == "跌深但仍下跌／風險偏高"
    assert falling["drawdown_pct"] == "-14.00"

    stabilized = _daily_bars(latest_close="88", previous_close="87", latest_low="86", previous_low="85")
    stable = _dip_buy(instrument, stabilized, snapshot, now)
    assert stable["status"] == "符合觀察條件"
    assert stable["drawdown_pct"] == "-12.00"
    assert any("僅符合觀察條件" in item for item in stable["reasons"])
    assert any("最近申報期 115Q3（年初至今累計）" in item for item in stable["reasons"])


def test_dip_observation_marks_insufficient_history_instead_of_guessing():
    now = SimpleNamespace(isoformat=lambda: "2026-11-19T12:00:00+08:00")
    result = _dip_buy(SimpleNamespace(exchange="TPEX", symbol="9002"), _daily_bars(12), None, now)
    assert result["status"] == "資料不足"
    assert result["drawdown_pct"] is None
    assert result["missing"]
