"""Selloff history and a rule-based 20-session watch level for tracked stocks."""

from datetime import datetime, time, timedelta
from sqlite3 import Error as SQLiteError

import numpy as np

from ai_news.repository import Ledger
from sources import data, now, sessions, verified

DAILY_DROP = 0.07
THREE_DAY_DROP = 0.12
MERGE_SESSIONS = 5
ELEVATED_DOWNSIDE_RANK = .75
WEAK_RELATIVE_RANK = .25


def selloffs(dates, returns):
    events = []
    last_trigger = -MERGE_SESSIONS - 1
    for i in range(1, len(dates)):
        day_hit = returns[i] <= -DAILY_DROP + 1e-12
        three_days = float(np.prod(1 + returns[i - 2:i + 1]) - 1) if i >= 3 else 0
        three_hit = three_days <= -THREE_DAY_DROP + 1e-12
        if not (day_hit or three_hit):
            continue
        if i - last_trigger > MERGE_SESSIONS:
            events.append(dict(first_trigger=dates[i], last_trigger=dates[i],
                               worst_day=None, worst_three_days=None))
        event = events[-1]
        event["last_trigger"] = dates[i]
        for key, hit, value in (("worst_day", day_hit, float(returns[i])),
                                ("worst_three_days", three_hit, three_days)):
            if hit and (event[key] is None or value < event[key]):
                event[key] = value
        last_trigger = i
    return events


def cached_news(at, symbol):
    try:
        reports = Ledger().reports(1)
    except (SQLiteError, OSError, ValueError):
        reports = []
    if not reports:
        return dict(note="暫無可用的 AI 新聞報告。")
    report = reports[0]
    generated = datetime.fromisoformat(report["generated_at"])
    window = timedelta(hours=72)
    if not at - window <= generated <= at:
        return dict(note="現有 AI 新聞報告已超出 72 小時參考範圍。")
    cited = set()
    for factor in report.get("stock_analysis", {}).get(symbol, {}).get("negative", []):
        cited.update(factor.get("source_ids", []))
    sources = []
    for source in report.get("sources", []):
        if (source.get("id") not in cited or source.get("stock") != symbol
                or source.get("freshness") not in {"24h", "72h"}
                or not source.get("published_at")):
            continue
        published = datetime.fromisoformat(source["published_at"])
        if published.tzinfo and generated - window <= published <= generated and at - window <= published:
            sources.append(source)
    if not sources:
        return dict(note="近 72 小時的 AI 報告未附本股近期利空的可核實發布時間。",
                    report_at=report["generated_at"])
    source = max(sources, key=lambda s: datetime.fromisoformat(s["published_at"]))
    return dict(note="AI 報告引用的近期個股風險來源：" + source["title"],
                report_at=report["generated_at"])


def risk_tier(downside_rank, relative_rank, stock_return, excess_return):
    elevated = downside_rank >= ELEVATED_DOWNSIDE_RANK
    weak = relative_rank <= WEAK_RELATIVE_RANK and stock_return < 0 and excess_return < 0
    if elevated and weak:
        return "高"
    if elevated or weak:
        return "偏高"
    if downside_rank < .50 and relative_rank >= .50:
        return "低"
    return "一般"


def snapshot(symbol, name):
    at = now()
    bars = data("bars", symbol)
    dates = [r["date"] for r in bars]
    as_of = verified(symbol)
    calendar = sessions()
    if dates != [d for d in calendar if dates[0] <= d <= as_of]:
        raise ValueError("incomplete stock history")
    cash = {}
    excluded = set()
    date_positions = {date: index for index, date in enumerate(dates)}
    for row in data("actions", symbol):
        date = row["date"]
        if date not in date_positions:
            continue
        if row["stock_or_cache_dividend"] not in {"息", "除息"} or date in cash:
            excluded.add(date)
            continue
        cash[date] = row["stock_and_cache_dividend"]
    closes = np.array([r["close"] for r in bars], dtype=float)
    dividends = np.array([cash.get(d, 0) for d in dates])
    valid_closes = np.isfinite(closes) & (closes > 0)
    close_gaps = [date for date, valid in zip(dates, valid_closes) if not valid]
    factors = np.divide(closes[1:] + dividends[1:], closes[:-1],
                        out=np.full(len(closes) - 1, np.nan),
                        where=valid_closes[1:] & valid_closes[:-1])
    returns = np.r_[np.nan, factors - 1]
    # Unresolved corporate actions invalidate the affected return and windows crossing it.
    for date in excluded:
        returns[date_positions[date]] = np.nan
    events = selloffs(dates, returns)
    result = dict(symbol=symbol, as_of=as_of, start=dates[0], sessions=len(dates), events=events,
                  event_count=len(events), excluded_action_dates=sorted(excluded), close_gaps=close_gaps,
                  news=cached_news(at, symbol))
    current_day = at.date().isoformat()
    expected = max(d for d in calendar if d < current_day
                   or (d == current_day and at.time() >= time(20, 15)))
    market = {r["date"]: r["close"] for r in data("index")}
    index_closes = np.array([market.get(date, np.nan) for date in dates], dtype=float)
    index_closes[~np.isfinite(index_closes) | (index_closes <= 0)] = np.nan
    if (as_of < expected or not np.isfinite(index_closes[-6:]).all() or len(dates) < 121
            or not np.isfinite(returns[-20:]).all()):
        return dict(result, level="資料不足", reason="最新交易日行情或波動基準尚未齊備。")
    windows = np.lib.stride_tricks.sliding_window_view
    # Separate the severity of down moves from volatility caused by price gains.
    downside_20d = np.sqrt(np.mean(np.minimum(windows(returns, 20), 0) ** 2, axis=1))
    stock_5d = np.prod(1 + windows(returns[1:], 5), axis=1) - 1
    market_5d = index_closes[5:] / index_closes[:-5] - 1
    relative_5d = stock_5d - market_5d
    past_downside = downside_20d[:-1][np.isfinite(downside_20d[:-1])]
    past_relative = relative_5d[:-1][np.isfinite(relative_5d[:-1])]
    if min(len(past_downside), len(past_relative)) < 100:
        return dict(result, level="資料不足", reason="可核對的歷史下行波動或相對強弱樣本不足。")
    downside_rank = float(np.mean(past_downside <= downside_20d[-1]))
    relative_rank = float(np.mean(past_relative <= relative_5d[-1]))
    excess = float(relative_5d[-1])
    level = risk_tier(downside_rank, relative_rank, stock_5d[-1], excess)
    direction = "領先" if excess >= 0 else "落後"
    reason = (f"近 20 日下行波動在歷史第 {downside_rank * 100:.0f} 百分位，"
              f"近 5 日{name}{direction}大盤 {abs(excess) * 100:.2f} 個百分點"
              f"（相對表現第 {relative_rank * 100:.0f} 百分位）。")
    return dict(result, level=level, reason=reason)
