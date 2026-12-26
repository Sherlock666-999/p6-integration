"""One invocation per scheduled slot, or via a local manual request."""

import argparse

from .config import SLOTS, now
from .market_analyzer import run_report
from .openai_client import Blocked
from .repository import Ledger


def scheduled_slot(at):
    slot = at.strftime("%H:%M")
    return slot if slot in SLOTS else None


def execute(ledger, manual=False):
    at = now()
    slot = scheduled_slot(at)
    if not manual and slot is None:
        return "OUTSIDE_SLOT"
    kind = "manual" if manual else "deep" if slot == "20:15" else "daily"
    job = ("manual-" + at.isoformat()) if manual else f"{at.date()}T{slot}"
    if not ledger.claim(job, kind):
        return "RATE_LIMITED"
    try:
        state = run_report(ledger, kind)
    except Blocked as exc:
        state = str(exc) if str(exc) in {"RATE_LIMITED", "BUDGET_EXHAUSTED"} else "API_ERROR"
    except Exception as exc:
        # Never include provider exception content or request bodies.
        print("AI news worker error", type(exc).__name__, flush=True)
        state = "API_ERROR"
    ledger.finish(job, state)
    return state


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--manual", action="store_true")
    print(execute(Ledger(), cli.parse_args().manual), flush=True)
