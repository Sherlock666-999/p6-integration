from flask import Blueprint, render_template, request, jsonify, abort
from ..db import check
from .market import validate

bp = Blueprint("main",__name__)


@bp.get("/research/")
@bp.get("/")
def home():
    symbol = request.args.get("symbol","2330").strip()
    market = validate(symbol)
    return render_template("research.html" if request.path=="/research/" else "home.html",
                           selected_symbol=symbol,selected_market=market)


@bp.get("/healthz")
def health():
    return jsonify(status="ok")


@bp.get("/readyz")
def ready():
    try:
        check()
    except ValueError:
        abort(503,description=("NOT_READY","請核對展示庫與兩份 SQL。"))
    return jsonify(status="ready",database="ok",mode="snapshot")


@bp.get("/local/ci-status/")
def local_ci():
    if request.remote_addr not in ("127.0.0.1","::1"):
        abort(404)
    return jsonify(state="disabled",runs=[],checked_at=None,local_results=[])
