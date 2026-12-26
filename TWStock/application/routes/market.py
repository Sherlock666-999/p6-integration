from datetime import datetime, time, timedelta
import re
from flask import Blueprint, request, abort
from ..db import query
from .. import TAIPEI
from ..services.labels import bar, indicators

bp = Blueprint("market", __name__, url_prefix="/api/v1")
SOURCE = "FinMind · TWSE / TPEx"
EXCHANGE = {"上市": "TWSE", "上櫃": "TPEX"}


def validate(symbol):
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,12}", symbol):
        abort(400, description=("INVALID_SYMBOL", "請輸入有效的股票代號。"))
    market = request.args.get("market", "").strip().upper() or (
        "TPEX" if symbol == "5347" else "TWSE"
    )
    if market not in EXCHANGE.values():
        abort(400, description=("INVALID_MARKET", "市場僅接受 TWSE 或 TPEX。"))
    return market


def lookup(symbol):
    market = validate(symbol)
    rows = query("SELECT * FROM stocks WHERE stock_id=%s", (symbol,))
    if not rows or EXCHANGE.get(rows[0]["market"]) != market:
        abort(404, description=("INSTRUMENT_NOT_FOUND", "追蹤清單沒有這檔股票。"))
    return dict(symbol=symbol, market=market, instrument_name=rows[0]["name"]), rows[0]


def limit(default, maximum):
    v = request.args.get("limit", str(default))
    if not re.fullmatch("[0-9]{1,3}", v) or not 1 <= int(v) <= maximum:
        abort(400, description=("INVALID_LIMIT", f"筆數須介於 1 至 {maximum}。"))
    return int(v)


@bp.before_request
def check_args():
    if any(len(v) > 1 for _, v in request.args.lists()):
        abort(400, description=("INVALID_QUERY", "請勿重複提供同一參數。"))


@bp.get("/instruments/")
def instruments():
    text = request.args.get("q", "")
    if len(text) > 50:
        abort(400, description=("INVALID_QUERY", "最多輸入 50 字。"))
    q = text.strip()
    rows = (
        query(
            """SELECT stock_id AS symbol,name,market FROM stocks
        WHERE LOCATE(%s,stock_id)=1 OR LOCATE(%s,name)>0 OR LOCATE(%s,full_name)>0
        ORDER BY stock_id=%s DESC,stock_id LIMIT 20""",
            (q, q, q, q),
        )
        if q
        else []
    )
    for row in rows:
        row.update(exchange=EXCHANGE[row.pop("market")], asset_type="ordinary_stock")
    return dict(results=rows, count=len(rows))


@bp.get("/intraday/hot/")
def hot():
    rows = query("""SELECT stock_id AS symbol, name,market, trade_date, volume AS volume_shares,
        close_price AS close FROM daily_prices JOIN stocks USING(stock_id)
        WHERE trade_date=(SELECT MAX(trade_date) FROM daily_prices)
        ORDER BY volume DESC,stock_id LIMIT 5""")
    for row in rows:
        row["exchange"] = EXCHANGE[row.pop("market")]
    return dict(
        results=rows,
        count=len(rows),
        rank_date=rows[0]["trade_date"] if rows else None,
        source=SOURCE,
        ranking_basis="volume_shares",
        refresh_status="scheduled",
        retry_after_seconds=None,
        refresh_error_code=None,
    )


def daily(symbol, n):
    rows = query(
        """SELECT trade_date,open_price,high_price,low_price,close_price,volume
        FROM daily_prices WHERE stock_id=%s ORDER BY trade_date DESC LIMIT %s""",
        (symbol, n),
    )
    return rows[::-1]


@bp.get("/quotes/<symbol>/")
@bp.get("/intraday/quotes/<symbol>/")
def quote(symbol):
    info, _ = lookup(symbol)
    rows = daily(symbol, 2)
    row = rows[-1] if rows else {}
    day = row.get("trade_date")
    stamp = datetime.combine(day, time(13, 30)) if day else None
    minute = query(
        "SELECT bar_time,close_price,volume FROM minute_prices WHERE stock_id=%s ORDER BY bar_time DESC LIMIT 1",
        (symbol,),
    )
    recent = minute[0] if minute else None
    today = datetime.now(TAIPEI).replace(tzinfo=None)
    if recent and recent["bar_time"].date() == day and recent["bar_time"].time() == time(13, 33):
        stamp = recent["bar_time"]
    intra = bool(recent and day and recent["bar_time"].date() > day)
    if intra:
        stamp = recent["bar_time"]
        day = stamp.date()
        volume = query(
            "SELECT SUM(volume) AS n FROM minute_prices WHERE stock_id=%s AND bar_time>=%s",
            (symbol, day),
        )[0]["n"]
    fresh = bool(intra and 0 <= (today - stamp).total_seconds() < 180)
    stale = False
    try:
        from sources import sessions

        calendar = sessions()
        date = today.date().isoformat()
        expected = max(
            d for d in calendar if d < date or (d == date and today.hour >= 14)
        )
        stale = (
            not day
            or str(day) < expected
            or (
                date in calendar
                and "09:02" <= today.strftime("%H:%M") <= "13:30"
                and not fresh
            )
        )
    except (ValueError, OSError, KeyError):
        stale = True
    return dict(
        **info,
        stale=stale,
        price=recent["close_price"] if intra else row.get("close_price"),
        trade_date=day,
        previous_close=row.get("close_price")
        if intra
        else rows[0]["close_price"]
        if len(rows) > 1
        else None,
        volume_shares=volume if intra else row.get("volume"),
        last_trade_at=stamp,
        provider_asof=stamp,
        source="Fugle" if intra else info["market"],
        data_mode="minute" if intra else "close",
        status="ok" if day else "no_data",
        live=fresh,
    )


@bp.get("/history/<symbol>/")
def history(symbol):
    info, _ = lookup(symbol)
    rows = daily(symbol, limit(60, 500))
    counts = query(
        """SELECT COUNT(*) AS available_count,MIN(trade_date) AS available_start_date,
        MAX(trade_date) AS available_end_date FROM daily_prices WHERE stock_id=%s""",
        (symbol,),
    )[0]
    result = [
        dict(
            **bar(r),
            trade_date=r["trade_date"],
            volume_shares=r["volume"],
            volume=r["volume"],
            source=SOURCE,
        )
        for r in rows
    ]
    return dict(
        **info,
        **counts,
        count=len(rows),
        results=result,
        start_date=rows[0]["trade_date"] if rows else None,
        end_date=rows[-1]["trade_date"] if rows else None,
        source=SOURCE,
        data_mode="historical",
        status="ok" if rows else "no_data",
        refresh_status="scheduled",
        last_error_code=None,
        retry_after_seconds=None,
        fetched_at=None,
        expires_at=None,
    )


def institution(symbol):
    rows = query(
        """SELECT trade_date,foreign_net,trust_net,dealer_net FROM institutional
                 WHERE stock_id=%s ORDER BY trade_date DESC LIMIT 5""",
        (symbol,),
    )
    result = dict(
        status="ready" if rows else "unavailable",
        source="FinMind",
        days_available=len(rows),
        data_date=rows[0]["trade_date"] if rows else None,
        rows=rows,
    )
    for key in ("foreign_net", "trust_net", "dealer_net"):
        result[key + "_shares"] = rows[0][key] if rows else None
        result["five_day_" + key + "_shares"] = (
            sum(r[key] for r in rows) if len(rows) == 5 else None
        )
    return result


@bp.get("/intraday/candles/<symbol>/")
def candles(symbol):
    info, _ = lookup(symbol)
    rows = query(
        """SELECT * FROM minute_prices WHERE stock_id=%s
        AND bar_time >= DATE((SELECT MAX(bar_time) FROM minute_prices WHERE stock_id=%s))
        ORDER BY bar_time LIMIT 300""",
        (symbol, symbol),
    )
    result = [
        dict(
            **bar(r),
            started_at=r["bar_time"],
            ended_at=min(
                r["bar_time"] + timedelta(minutes=1),
                datetime.combine(r["bar_time"].date(), time(13, 33) if r["bar_time"].time() == time(13, 33) else time(13, 30)),
            ),
            volume_lots=r["volume"] / 1000,
            gap=False,
        )
        for r in rows
    ]
    stamp = rows[-1]["bar_time"] if rows else None
    return dict(
        **info,
        status="latest_saved_session" if rows else "no_data",
        trade_date=stamp.date() if stamp else None,
        data_as_of=stamp,
        source=rows[0]["source"] if rows else None,
        fetched_at=None,
        age_seconds=None,
        volume_unit="張",
        rows=result,
        sync={"status": "cached"},
        market_context=None,
        market_index_sync=None,
        institutional_flow=institution(symbol),
        message="來源時間戳，缺列不合成價格。",
    )


@bp.get("/holdings/<symbol>/")
def holdings(symbol):
    info, stock = lookup(symbol)
    bars = daily(symbol, 60)
    stats = indicators(bars)
    reports = query(
        "SELECT * FROM fundamentals WHERE stock_id=%s ORDER BY period_end DESC LIMIT 8",
        (symbol,),
    )
    revenue = query(
        "SELECT * FROM monthly_revenues WHERE stock_id=%s ORDER BY revenue_month DESC LIMIT 24",
        (symbol,),
    )
    last = bars[-1]["trade_date"] if bars else None
    return dict(
        **info,
        exchange=info["market"],
        data_mode=SOURCE,
        company=stock,
        reports=reports,
        revenues=revenue,
        institutional_flow=institution(symbol),
        short_term=dict(
            **stats,
            status="歷史指標" if bars else "資料不足",
            data_as_of=last,
            source=SOURCE,
        ),
        long_term=dict(
            status="已公布財務" if reports else "資料不足",
            data_as_of=reports[0]["period_end"] if reports else None,
        ),
        dip_buy=dict(
            drawdown_pct=stats["drawdown_pct"], data_as_of=last, status="歷史描述"
        ),
        fundamental_sync=dict(status="scheduled", last_success_at=None),
    )


@bp.get("/news/")
def news():
    symbol = request.args.get("symbol", "")
    if request.args.get("scope") == "market" and not symbol:
        info = {"scope": "market"}
        where, params = "1=1", ()
    else:
        info, _ = lookup(symbol)
        where, params = "(stock_id IS NULL OR stock_id=%s)", (symbol,)
    rows = query(
        """SELECT id,stock_id,category,title,summary,link,published_at,source FROM news
        WHERE """ + where + " ORDER BY published_at DESC,id DESC LIMIT %s",
        (*params, limit(30, 60)),
    )
    for row in rows:
        row.update(
            url=row["link"],
            sentiment=None,
            score=None,
            sources=[row["source"]],
            reason=row["summary"],
        )
    total = sum(r["stock_id"] is None for r in rows)
    return dict(
        **info,
        results=rows,
        count=len(rows),
        global_count=total,
        direct_count=len(rows) - total,
        feeds=query(
            "SELECT feed,MAX(result) AS acquired FROM update_log WHERE feed IN ('mops','mopsotc','fed') GROUP BY feed"
        ),
        news_applied=False,
    )
