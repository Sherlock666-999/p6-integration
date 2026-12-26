"""Same-symbol predictions only. No fallback to archived issuer-specific models."""

from flask import Blueprint, request
import json
from pathlib import Path
from .market import lookup
from ..db import query

bp = Blueprint("forecasts", __name__)


def snapshot(row):
    data = json.loads(row["payload"])
    kind = "opening" if row["session_type"] == "overnight" else "intraday"
    return dict(
        symbol=row["stock_id"],
        market="TPEX" if row["stock_id"] == "5347" else "TWSE",
        data_cutoff=row["as_of"],
        forecast_id=data["forecast_hash"],
        target_session=row["target_date"],
        forecast_type=kind,
        as_of=row["as_of"],
        generated_at=row["generated_at"],
        track="core_live",
        forecast=data,
        model_version=row["source"],
        note=row["summary"],
        settlements=[],
        settlement_status="pending",
    )


@bp.get("/api/v4/forecasts/<symbol>/")
def forecasts(symbol):
    info, _ = lookup(symbol)
    summary = request.args.get("view") == "summary"
    rows = query(
        "SELECT * FROM predictions WHERE stock_id=%s ORDER BY as_of DESC LIMIT 160",
        (symbol,),
    )
    history = [snapshot(r) for r in rows]
    indexed = {r["as_of"]: r for r in history}
    if rows:
        for x in query(
            "SELECT as_of,horizon,outcome,settled_at FROM settlements WHERE stock_id=%s AND as_of>=%s ORDER BY horizon",
            (symbol, rows[-1]["as_of"]),
        ):
            rec = indexed[x["as_of"]]
            rec["settlements"].append(
                dict(h=x["horizon"], at=x["settled_at"], **json.loads(x["outcome"]))
            )
            rec["settlement_status"] = (
                "settled" if len(rec["settlements"]) == 2 else "partial"
            )
    latest = {
        k: next((r for r in history if r["forecast_type"] == k), None)
        for k in ["opening", "intraday"]
    }
    data = dict(
        **info,
        forecasts=latest,
        history=history[:55] if summary else history,
        status="available" if history else "unavailable",
        daily_comparison_available=True,
        news_status={
            h: dict(applied=False, reason="insufficient_increment") for h in ("3", "5")
        },
    )
    if latest["opening"]:
        from ..services.opportunities import review
        data["decision_review"] = review(symbol, latest["opening"])
    from shadow_ledger import stats as shadow_stats
    data["paper_ledger"] = shadow_stats(symbol)
    if not summary:
        path = (
            Path(__file__).resolve().parents[2] / ".private" / (symbol + "-audit.json")
        )
        if path.exists():
            audit = json.loads(path.read_bytes())
            if audit["stock"] == symbol:
                data["audit"] = audit
        from ..services.price_review import evidence
        data["review"] = evidence(symbol, latest["opening"])
        data["has_archive"] = symbol == "2330" and (path.parent / "review-archive.json").is_file()
        data["counts"] = query(
            """SELECT COUNT(*) AS issued,
            (SELECT COUNT(*) FROM settlements WHERE stock_id=%s) AS settled_labels
            FROM predictions WHERE stock_id=%s""",
            (symbol, symbol),
        )[0]
    return data


@bp.get("/api/v3/data-coverage/")
def coverage():
    counts = {
        table: query("SELECT COUNT(*) AS n FROM " + table)[0]["n"]
        for table in (
            "daily_prices",
            "minute_prices",
            "predictions",
            "settlements",
            "news",
        )
    }
    return dict(
        counts=counts,
        feeds=query("SELECT * FROM update_log ORDER BY received DESC LIMIT 22"),
    )

@bp.get("/api/v4/forecasts/<symbol>/archive/")
def research_archive(symbol):
    from flask import abort

    lookup(symbol)
    path = Path(__file__).resolve().parents[2] / ".private" / "review-archive.json"
    if symbol != "2330" or not path.is_file():
        abort(404)
    archive = json.loads(path.read_bytes())
    frozen = archive["study"]
    if (frozen["symbol"] != symbol or frozen["production"] is not False
            or frozen["track"] != "historical_reconstructed_development"
            or frozen["target"] != frozen["quant"]["target"]
            or frozen["quant"]["symbol"] != symbol
            or archive["summary"]["historical_validation"]["symbol"] != symbol):
        abort(404)
    return archive
