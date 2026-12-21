"""Small read-only decision layer for an offline, date-bound teaching snapshot."""
from datetime import datetime
from hashlib import sha256
import json
from math import exp, isfinite, log
from pathlib import Path

FROZEN = Path(__file__).with_suffix(".json")
DIGEST = "b103aaa0f296577ff5741b6bab547236f54a25401c870b32b34e48b7c5c0ab26"
SLOTS = ("evening", "preopen", "09:05", "10:30", "12:00", "13:00", "5m")
TRACK = "historical_reconstructed_development"


def contribution(p, factors, weights):
    """No intercept in the news component. Bound one change on the log odds scale."""
    if not isfinite(p) or not 0 < p < 1 or len(factors) != 5 or len(weights) != 5:
        raise ValueError("invalid feature contract")
    if not all(isfinite(a) and abs(a) <= 3 for a in factors):
        raise ValueError("non-finite observation")
    if not all(isfinite(a) for a in weights):
        raise ValueError("invalid coefficient")
    correction = sum(x * w for x, w in zip(factors, weights))
    if not correction:
        return p
    return 1 / (1 + exp(-log(p / (1 - p)) - max(-.25, min(.25, correction))))


def evaluate_evidence(row):
    """Recheck the pre-registered statistical gates, even for a signed-off historical record."""
    passed = [s for s in row["folds"] if s["qualified"]]
    if any(f["training"] < 60 or f["train_news"] < 20 or f["train_events"] < 12
           or f["test"] < 30 or f["news"] < 10 or f["stories"] < 6 for f in passed):
        return False
    for metrics in (row["scores"], row["all"]):
        if not all(metrics["N"][m] < metrics[b][m]
                   for m in ("brier", "logloss") for b in ("A", "B")):
            return False
    stable = sum(f["improved"] for f in passed)
    if len(passed) < 2 or stable < 2 or not row["folds"][-1]["improved"]:
        return False
    if not row["delay_robust"]:
        return False
    for pair in ("allA", "allB", "newsA", "newsB"):
        value = row["bounds"][pair]
        if (value["low"] <= 0 or value["refit_low"] <= 0 or value["adjusted"] >= .05
                or not all(isfinite(x) for x in value.values())):
            return False
    return True


def replay(group):
    """Calculate a real historical example separate from the stored CORE prediction."""
    item = group["example"]
    if item["train_until"] >= item["cutoff"][:10]:
        raise ValueError("model not available at decision")
    weighted = contribution(item["p0"], item["x"], item["coefs"])
    if abs(item["candidate"] - weighted) > 1e-10:
        raise ValueError("replay does not match build")
    return {"session": item["session"], "prior": item["p0"], "adjusted": weighted}


def read_report(symbol, opening):
    if symbol != "2330" or not opening:
        return None
    try:
        raw = FROZEN.read_bytes().replace(b"\r\n", b"\n")
        if sha256(raw).hexdigest() != DIGEST:
            return None
        data = json.loads(raw)
        checked = datetime.fromisoformat(data["as_of"])
        if (data["track"] != TRACK or data["symbol"] != symbol or not checked.tzinfo
                or data["target"] != str(opening["target_session"])
                or data["reference"] != opening["forecast"]["reference"]
                or checked.date().isoformat() != str(opening["as_of"])[:10]
                or checked > datetime.now().astimezone()):
            return None
        if datetime.fromisoformat(data["sources"]["checked"]) > checked:
            return None
        if "at_close" in data:
            snap = data["at_close"]
            cutoff = datetime.fromisoformat(snap["cutoff"])
            if not (cutoff <= datetime.fromisoformat(snap["completed"]) <= checked
                    and cutoff.date() == checked.date()):
                return None
        rows = data["groups"]
        keys = {f"{slot}/H{h}" for slot in SLOTS for h in (3, 5)}
        if set(rows) != keys:
            return None
        for key, row in rows.items():
            if key != row["scope"] or len(row["folds"]) != 3:
                return None
            row["passed"] = evaluate_evidence(row)
            row["example"] = replay(row)
        data["total_passed"] = sum(r["passed"] for r in rows.values())
        json.dumps(data, allow_nan=False)
        return data
    except (OSError, KeyError, TypeError, ValueError, OverflowError, IndexError):
        return None


def status(report, term):
    """Historical results never rewrite issued forecasts. Fail closed on every missing approval."""
    if not report:
        return {"mode": "fallback", "reason": "review_missing", "applied": False}
    row = report["groups"]["evening/H" + term]
    if not row["passed"]:
        reason = "insufficient_increment"
    elif report["ledger"]["outcome"] == 0 or not report["ledger"]["prospective_validation"]:
        reason = "pending_forward"
    elif not report["sources"]["active"]:
        reason = "no_eligible_signal"
    else:
        reason = "historical_snapshot"
    return {"mode": "reviewed", "reason": reason, "applied": False}
