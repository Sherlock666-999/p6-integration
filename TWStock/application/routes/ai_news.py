from datetime import datetime, timedelta
import os
import subprocess
import sys

from flask import Blueprint, abort, request

from ai_news.config import CREDIT_END, ROOT, credentials, next_slot, now
from ai_news.repository import Ledger

bp = Blueprint("ai_news", __name__, url_prefix="/api/v1/ai-news")


def ledger():
    return Ledger()


def local_only():
    if request.remote_addr not in ("127.0.0.1", "::1"):
        abort(404)


@bp.get("/status/")
def status():
    store = ledger()
    at = now()
    latest = store.reports(1)
    report = latest[0] if latest else {}
    job = store.job() or {}
    dated = report.get("generated_at")
    stale = bool(dated and at - datetime.fromisoformat(dated) > timedelta(hours=8))
    if not credentials()[0]:
        state = "NO_API_KEY"
    elif at.date().isoformat() > CREDIT_END or store.usage()["remaining_local_usd"] <= 0:
        state = "BUDGET_EXHAUSTED"
    elif job.get("state") == "UPDATING" and at - datetime.fromisoformat(job["started"]) >= timedelta(minutes=15):
        state = "API_ERROR"
    else:
        state = "INSUFFICIENT_DATA" if job.get("state") == "NO_API_KEY" else job.get("state", "INSUFFICIENT_DATA")
        if state == "READY" and stale:
            state = "STALE"
    return dict(status=state, generated_at=dated, stale=stale, next_slot=next_slot(at),
                model=report.get("model"), sources=report.get("source_coverage", {}).get("accepted", 0))


@bp.get("/latest/")
def latest():
    entries = ledger().reports(1, kind="deep" if request.args.get("kind") == "deep" else None)
    return dict(report=entries[0] if entries else None)


@bp.get("/history/")
def history():
    report_id = request.args.get("id")
    if report_id is not None:
        entries = ledger().reports(1, report_id=report_id)
        if not entries:
            abort(404)
        return dict(report=entries[0])
    entries = ledger().reports(40, kind="deep" if request.args.get("kind") == "deep" else None)
    return dict(reports=[dict(report_id=r["report_id"], generated_at=r["generated_at"],
                              kind=r["kind"], global_sentiment=r["global_sentiment"]["direction"],
                              us_sentiment=r.get("us_sentiment", {}).get("direction"),
                              taiwan_sentiment=r["taiwan_sentiment"]["direction"],
                              semiconductor_sentiment=r["semiconductor_sentiment"]["direction"])
                         for r in entries])


@bp.get("/usage/")
def usage():
    local_only()
    return ledger().usage()


@bp.post("/refresh/")
def refresh():
    local_only()
    expected = {request.host_url.rstrip("/")}
    if (request.headers.get("Origin") not in expected or
        request.headers.get("Sec-Fetch-Site") != "same-origin" or
        request.headers.get("X-TWStock-Refresh") != "1"):
        abort(403)
    result = status()["status"]
    if result in {"NO_API_KEY", "BUDGET_EXHAUSTED", "UPDATING"}:
        return dict(status=result), 409
    job = ledger().job() or {}
    if job.get("kind") == "manual" and now() - datetime.fromisoformat(job["started"]) < timedelta(minutes=30):
        return dict(status="RATE_LIMITED"), 429
    subprocess.Popen([sys.executable, "-X", "utf8", "-m", "ai_news.scheduler", "--manual"], cwd=ROOT,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    return dict(status="UPDATING"), 202
