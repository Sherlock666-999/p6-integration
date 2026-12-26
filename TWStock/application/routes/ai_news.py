from datetime import datetime, timedelta
import os
import subprocess
import sys

from flask import Blueprint, abort, current_app, request

from ai_news.config import CREDIT_END, ROOT, credentials, next_slot, now
from ai_news.repository import ACTIVE_TIMEOUT, Ledger

bp = Blueprint("ai_news", __name__, url_prefix="/api/v1/ai-news")


def ledger():
    return Ledger()


def local_only():
    if request.remote_addr not in ("127.0.0.1", "::1"):
        abort(404)


def manual_refresh(store, at):
    if not credentials()[0]:
        return dict(state="NO_API_KEY", available_at=None)
    if at.date().isoformat() > CREDIT_END:
        return dict(state="BUDGET_EXHAUSTED", available_at=None)
    state, available_at = store.manual_availability(at)
    if available_at and available_at.date().isoformat() > CREDIT_END:
        state, available_at = "BUDGET_EXHAUSTED", None
    return dict(state=state, available_at=available_at.isoformat() if available_at else None)


@bp.get("/status/")
def status():
    store = ledger()
    at = now()
    manual = manual_refresh(store, at)
    latest = store.reports(1)
    report = latest[0] if latest else {}
    job = store.job() or {}
    dated = report.get("generated_at")
    stale = bool(dated and at - datetime.fromisoformat(dated) > timedelta(hours=8))
    if manual["state"] == "NO_API_KEY" or at.date().isoformat() > CREDIT_END:
        state = manual["state"]
    elif job.get("state") == "UPDATING" and at - datetime.fromisoformat(job["started"]) > ACTIVE_TIMEOUT:
        state = "API_ERROR"
    else:
        state = "INSUFFICIENT_DATA" if job.get("state") == "NO_API_KEY" else job.get("state", "INSUFFICIENT_DATA")
        if state == "READY" and stale:
            state = "STALE"
    return dict(status=state, generated_at=dated, stale=stale, next_slot=next_slot(at), manual_refresh=manual,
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
    demo_host = current_app.config.get("DEMO_HOST")
    if demo_host:
        expected = "https://" + demo_host
    else:
        local_only()
        expected = request.host_url.rstrip("/")
    if (request.headers.get("Origin") != expected or
        request.headers.get("Sec-Fetch-Site") != "same-origin" or
        request.headers.get("X-TWStock-Refresh") != "1"):
        abort(403)
    manual = manual_refresh(ledger(), now())
    if manual["state"] != "AVAILABLE":
        limited = manual["state"] in {"COOLDOWN", "DAILY_LIMIT"}
        state = "RATE_LIMITED" if limited else manual["state"]
        return dict(status=state, manual_refresh=manual), 429 if limited else 409
    subprocess.Popen([sys.executable, "-X", "utf8", "-m", "ai_news.scheduler", "--manual"], cwd=ROOT,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    return dict(status="UPDATING"), 202
