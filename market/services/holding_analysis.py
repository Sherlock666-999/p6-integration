"""Rule-based holding and pullback summaries from already persisted official data."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.utils import timezone

from market.models import (
    CompanyFundamentalSnapshot, DailyPrice, HistoricalCandle, HistoricalSeriesCache,
    InstitutionalFlowDaily, Instrument, StockEvaluation,
)


TAIPEI = ZoneInfo("Asia/Taipei")
RULES_VERSION = "holding-observation-v1"
DIP_RULES_VERSION = "dip-observation-v1"


def _daily_history(instrument):
    series = HistoricalSeriesCache.objects.filter(
        instrument=instrument, timeframe="D", adjusted=False, row_count__gt=0,
    ).order_by("-fetched_at", "-pk").first()
    if series:
        rows = list(series.candles.order_by("trade_date"))
        return [{
            "date": row.trade_date,
            "open": row.open, "high": row.high, "low": row.low, "close": row.close,
            "volume": row.volume_shares,
        } for row in rows if row.close is not None], series.source, series.fetched_at
    rows = list(DailyPrice.objects.filter(instrument=instrument).order_by("trade_date"))
    return [{
        "date": row.trade_date,
        "open": row.open, "high": row.high, "low": row.low, "close": row.close,
        "volume": row.volume_shares,
    } for row in rows if row.close is not None], (rows[-1].source if rows else None), (rows[-1].fetched_at if rows else None)


def _fmt(value, places=2):
    return format(Decimal(value).quantize(Decimal(1).scaleb(-places)), f".{places}f") if value is not None else None


def _percent(numerator, denominator):
    if denominator in (None, Decimal(0)):
        return None
    return _fmt((Decimal(numerator) / Decimal(denominator) - 1) * 100, 2)


def _source_date(value):
    return value.isoformat() if value else None


def _short_term(instrument, bars, source, fetched_at, now):
    selected = bars[-21:]
    missing = []
    if len(selected) < 6:
        missing.append("至少 6 根已完成日線 OHLCV（目前不足）")
    if selected and selected[-1]["volume"] is None:
        missing.append("最新日成交量")
    data_as_of = selected[-1]["date"] if selected else None
    if data_as_of and (now.astimezone(TAIPEI).date() - data_as_of).days > 7:
        missing.append("日線資料超過 7 日；可能尚未同步")
    evaluation = StockEvaluation.objects.filter(instrument=instrument).values("news_result", "news_evaluated_at", "news_status").first()
    news = evaluation["news_result"] if evaluation else {}
    recent_flows = list(InstitutionalFlowDaily.objects.filter(
        exchange=instrument.exchange, symbol=instrument.symbol,
    ).order_by("-trade_date")[:5])
    reasons, risks = [], []
    if len(selected) >= 6:
        close = Decimal(selected[-1]["close"])
        base = Decimal(selected[-6]["close"])
        five_day_return = _percent(close, base)
        recent = selected[-5:]
        support = min((Decimal(row["low"]) for row in recent if row["low"] is not None), default=None)
        volume = selected[-1]["volume"]
        baseline_volumes = sorted(row["volume"] for row in selected[-21:-1] if row["volume"] is not None)
        median_volume = baseline_volumes[len(baseline_volumes) // 2] if baseline_volumes else None
        volume_ratio = _fmt(Decimal(volume) / Decimal(median_volume), 2) if volume is not None and median_volume else None
        prior_support = min((Decimal(row["low"]) for row in selected[-21:-1] if row["low"] is not None), default=None)
        breaking = bool(prior_support is not None and close < prior_support and volume_ratio and Decimal(volume_ratio) >= Decimal("1.5"))
        falling = breaking or (five_day_return is not None and Decimal(five_day_return) <= Decimal("-8"))
        status = "風險升高" if falling else "維持觀察"
        reasons.append(f"近 5 個交易日收盤變化 {five_day_return}%" if five_day_return is not None else "近 5 日價格變化不可計算")
        if volume_ratio is not None:
            reasons.append(f"最新日成交量為前 20 日中位數的 {volume_ratio} 倍")
        if breaking:
            reasons.append("最新收盤跌破前 20 日低點且成交量至少為 1.5 倍，續跌風險升高")
        elif not falling:
            reasons.append("目前保存日線未同時觸發放量破低或 5 日跌幅達 8% 的風險條件")
        invalidation = f"日收盤低於近 5 日支撐 {support} 元時重新評估" if support is not None else "日線支撐資料不足，無法設定價格失效條件"
        if falling:
            risks.append("價格已觸發規則風險條件；此摘要不代表應加碼或攤平")
    else:
        status = "資料不足"
        five_day_return = volume_ratio = None
        invalidation = "取得至少 6 根有效日線後再評估"
        reasons.append("有效已完成日線不足，未產生短期狀態判斷")

    if news:
        news_summary = news.get("sentiment") or news.get("overall_sentiment") or "待確認"
        news_count = news.get("independent_event_count", news.get("event_count", news.get("count", 0)))
        reasons.append(f"已保存新聞判讀：{news_summary}；{news_count} 件（不以轉載數加權）")
    else:
        news_summary = "尚無保存的新聞評估"
        risks.append("個股新聞評估尚未建立")
    if not recent_flows:
        institutional_summary = "官方法人資料尚無保存紀錄"
        risks.append("缺少已公布法人實績")
    else:
        newest = recent_flows[0]
        flow5 = recent_flows[:5]
        net = sum(row.foreign_net_shares + row.trust_net_shares + row.dealer_net_shares for row in flow5)
        institutional_summary = f"截至 {newest.trade_date.isoformat()} 最近 {len(flow5)} 日三大法人合計 {net:+,} 股"
    return {
        "status": status if not missing else "資料部分不足" if status != "資料不足" else status,
        "period": "未來 1–5 個交易日",
        "rules_version": RULES_VERSION,
        "data_as_of": _source_date(data_as_of), "source": source,
        "source_fetched_at": fetched_at.isoformat() if fetched_at else None,
        "five_day_return_pct": five_day_return,
        "same_day_volume_ratio": volume_ratio,
        "news": news_summary,
        "institutional": institutional_summary,
        "reasons": reasons,
        "risks": risks,
        "invalidation": invalidation,
        "missing": missing,
        "evaluated_at": now.isoformat(),
        "baseline_date": _source_date(data_as_of),
    }


def _long_term(instrument, now):
    snapshot = CompanyFundamentalSnapshot.objects.filter(instrument=instrument).first()
    metrics = snapshot.metrics if snapshot else {}
    monthly = metrics.get("monthly_revenue") or {}
    profit = metrics.get("profit") or {}
    periods = profit.get("periods") or []
    valuation = metrics.get("valuation") or {}
    dividend = metrics.get("dividend") or {}
    missing = []
    if not monthly.get("revenue_thousand_twd"):
        missing.append("最新月營收")
    if not periods:
        missing.append("最新申報損益")
    elif len(periods) < 4:
        missing.append("至少 4 期可比較損益；目前僅有最新申報期")
    if valuation.get("pe") is None and valuation.get("pb") is None:
        missing.append("最新估值（本益比／股價淨值比）")
    if not dividend.get("cash_dividend_twd_per_share"):
        missing.append("已公告現金股利")
    status = "資料待補齊" if missing else "基本面資料已保存；長期投資模型尚未驗證"
    revenue_yoy = monthly.get("year_over_year_pct")
    latest_profit = periods[0] if periods else {}
    reasons = []
    if monthly.get("period"):
        revenue_yoy_label = _fmt(revenue_yoy, 2) if revenue_yoy is not None else "未提供"
        reasons.append(f"月營收 {monthly['period']}：{monthly.get('revenue_thousand_twd') or '未提供'} 千元，年增率 {revenue_yoy_label}%")
    if latest_profit:
        period_label = "年度累計" if latest_profit.get("period_basis") == "year_to_date" else "單期"
        net_income = latest_profit.get("net_income_thousand_twd")
        eps = latest_profit.get("eps_twd")
        reasons.append(
            f"財報 {latest_profit.get('period')}（{period_label}）："
            f"淨利 {net_income or '未提供'} 千元，EPS {eps or '未提供'} 元"
        )
    if latest_profit:
        reasons.append("損益為該期別年初至今累計；目前未取得足夠前期作同基準比較")
    else:
        reasons.append("尚未取得最新申報損益；缺值不視為零或獲利惡化")
    reasons.append("已保存資料尚不足以預測 6–12 個月報酬或產生目標價")
    return {
        "status": status,
        "period": "未來 6–12 個月",
        "target": "觀察目標：追蹤後續月營收、申報損益與估值更新；不提供未經驗證的目標價",
        "reasons": reasons,
        "risks": ["單一申報期的營收／累計損益不能代表未來趨勢", "估值資料僅為交易所當日指標；股利仍以公司決議為準"],
        "invalidation": "下一期官方月營收或財報公布、估值資料更新，或重大風險事件出現時重新評估",
        "missing": missing,
        "monthly_revenue": monthly,
        "profit": profit,
        "valuation": valuation,
        "dividend": dividend,
        "source_urls": snapshot.source_urls if snapshot else {},
        "source_dates": snapshot.source_dates if snapshot else {},
        "data_as_of": max((str(value) for value in (snapshot.source_dates.values() if snapshot else []) if value), default=None),
        "fetched_at": snapshot.fetched_at.isoformat() if snapshot and snapshot.fetched_at else None,
        "evaluated_at": now.isoformat(),
        "accounting_type": profit.get("accounting_type") or "尚未取得；按市場報表類型分開處理",
    }


def _dip_buy(instrument, bars, snapshot, now):
    rows = bars[-60:]
    missing = []
    if len(rows) < 20:
        missing.append("至少 20 根已完成日線 OHLC；目前不足")
    if not snapshot:
        missing.append("估值／獲利資料尚未同步；僅能判讀價格型態")
    if len(rows) < 20:
        return {
            "status": "資料不足", "period": "每日收盤後更新", "rules_version": DIP_RULES_VERSION,
            "drawdown_pct": None, "data_as_of": _source_date(rows[-1]["date"] if rows else None),
            "reasons": ["已完成日線少於 20 根，無法判斷相對高點回檔與止跌條件"],
            "risks": ["缺少足夠的歷史 OHLC"], "missing": missing,
            "invalidation": "至少累積 20 根有效日線與可用的財務指標後再評估",
            "evaluated_at": now.isoformat(),
        }
    recent = rows[-60:]
    highest = max(Decimal(row["high"]) for row in recent if row["high"] is not None)
    latest = recent[-1]
    close = Decimal(latest["close"])
    drawdown = (close / highest - 1) * 100 if highest else Decimal(0)
    prior5 = recent[-6:-1]
    prior5_low = min((Decimal(row["low"]) for row in prior5 if row["low"] is not None), default=None)
    previous = recent[-2]
    breaking = bool(prior5_low is not None and latest["low"] is not None and Decimal(latest["low"]) < prior5_low
                    and close < Decimal(previous["close"]))
    stabilized = bool(latest["close"] >= previous["close"] and latest["low"] is not None
                      and previous["low"] is not None and Decimal(latest["low"]) >= Decimal(previous["low"]))
    if drawdown > Decimal("-10"):
        status = "尚未跌深"
        reasons = [f"相對近 60 個交易日最高價回檔 {drawdown:.2f}%，未達規則門檻 10%"]
    elif breaking or not stabilized:
        status = "跌深但仍下跌／風險偏高"
        reasons = [f"相對近 60 個交易日最高價回檔 {drawdown:.2f}%", "最新低點／收盤尚未確認止跌，暫不列入低接觀察"]
    else:
        status = "符合觀察條件"
        reasons = [f"相對近 60 個交易日最高價回檔 {drawdown:.2f}%（門檻 10%）", "最新收盤與低點均未低於前一交易日，僅符合觀察條件"]
    metrics = snapshot.metrics if snapshot else {}
    valuation = metrics.get("valuation") or {}
    profit = metrics.get("profit") or {}
    if valuation.get("pe") is not None or valuation.get("pb") is not None:
        reasons.append(f"估值快照 {valuation.get('date') or '日期缺漏'}：本益比 {valuation.get('pe') or '未提供'}、股價淨值比 {valuation.get('pb') or '未提供'}")
    else:
        missing.append("估值資料缺漏，不以價格回檔推定低估")
    latest_profit = (profit.get("periods") or [{}])[0]
    if latest_profit.get("net_income_thousand_twd") is not None:
        basis = "年初至今累計" if latest_profit.get("period_basis") == "year_to_date" else "單期"
        reasons.append(f"最近申報期 {latest_profit.get('period')}（{basis}）稅後損益 {latest_profit['net_income_thousand_twd']} 千元；需再與前期比較")
    else:
        missing.append("近期獲利資料缺漏，無法確認基本面承受力")
    return {
        "status": status, "period": "每日收盤後評估；不取代盤中進場規則",
        "rules_version": DIP_RULES_VERSION, "drawdown_pct": _fmt(drawdown, 2),
        "lookback_sessions": len(recent), "data_as_of": _source_date(latest["date"]),
        "reasons": reasons, "risks": ["跌幅不代表估值便宜或即將反彈", "盤中續跌時仍以即時風險判斷為準"],
        "missing": missing,
        "invalidation": f"若收盤跌破前 5 日低點 {prior5_low} 元，撤回止穩觀察狀態" if prior5_low is not None else "缺少支撐資料",
        "evaluated_at": now.isoformat(),
    }


def holding_payload(instrument, *, now=None):
    current = now or timezone.now()
    bars, source, fetched_at = _daily_history(instrument)
    snapshot = CompanyFundamentalSnapshot.objects.filter(instrument=instrument).first()
    return {
        "exchange": instrument.exchange,
        "symbol": instrument.symbol,
        "instrument_name": instrument.name,
        "data_mode": "已保存資料；此 API 不呼叫外部來源",
        "short_term": _short_term(instrument, bars, source, fetched_at, current),
        "long_term": _long_term(instrument, current),
        "dip_buy": _dip_buy(instrument, bars, snapshot, current),
    }
