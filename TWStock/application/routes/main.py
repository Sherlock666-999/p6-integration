from flask import Blueprint, render_template, request, jsonify, abort
from ..market_stress import snapshot as market_stress_snapshot
from ..db import check, query
from .market import validate

bp = Blueprint("main", __name__)
NEWS_STOCKS = {
    "2330": ("台積電", "TWSE"),
    "2303": ("聯電", "TWSE"),
    "5347": ("世界先進", "TPEX"),
    "6770": ("力積電", "TWSE"),
}


@bp.get("/research/")
@bp.get("/")
def home():
    symbol = request.args.get("symbol", "2330").strip()
    market = validate(symbol)
    return render_template(
        "research.html" if request.path == "/research/" else "home.html",
        selected_symbol=symbol,
        selected_market=market,
        news_stocks=NEWS_STOCKS,
        news_symbol=None,
        default_tab="overview",
    )


@bp.get("/news/")
@bp.get("/news/<symbol>/")
def news_page(symbol=None):
    if symbol is not None and symbol not in NEWS_STOCKS:
        abort(404)
    selected = symbol or "2330"
    return render_template(
        "home.html",
        selected_symbol=selected,
        selected_market=NEWS_STOCKS[selected][1],
        news_stocks=NEWS_STOCKS,
        news_symbol=symbol,
        default_tab="news",
    )


@bp.get("/api/v1/market-stress/<symbol>/")
def market_stress(symbol):
    if symbol not in NEWS_STOCKS:
        abort(404)
    try:
        return jsonify(market_stress_snapshot(symbol, NEWS_STOCKS[symbol][0]))
    except (OSError, ValueError, KeyError, IndexError, StopIteration):
        abort(503, description=("STRESS_DATA_UNAVAILABLE", "暫時無法核對本股急跌研究資料。"))


@bp.get("/healthz")
def health():
    return jsonify(status="ok")


@bp.get("/readyz")
def ready():
    try:
        check()
    except ValueError:
        abort(503, description=("NOT_READY", "請核對CORE 庫與資料來源。"))
    stocks = query("""SELECT s.stock_id,
          (SELECT MAX(trade_date) FROM daily_prices d WHERE d.stock_id=s.stock_id) AS daily,
          (SELECT MAX(bar_time) FROM minute_prices m WHERE m.stock_id=s.stock_id) AS minute,
          (SELECT MAX(target_date) FROM predictions p WHERE p.stock_id=s.stock_id) AS forecast
          FROM stocks s ORDER BY s.stock_id""")
    return jsonify(status="ready", database="ok", mode="core_live", stocks=stocks)


@bp.get("/local/ci-status/")
def local_ci():
    if request.remote_addr not in ("127.0.0.1", "::1"):
        abort(404)
    return jsonify(state="disabled", runs=[], checked_at=None, local_results=[])
