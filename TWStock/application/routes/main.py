from flask import Blueprint, render_template, request, jsonify, abort
from ..db import check, query
from .market import validate

bp = Blueprint("main", __name__)


@bp.get("/research/")
@bp.get("/")
def home():
    symbol = request.args.get("symbol", "2330").strip()
    market = validate(symbol)
    return render_template(
        "research.html" if request.path == "/research/" else "home.html",
        selected_symbol=symbol,
        selected_market=market,
    )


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
