"""Use previously observed official release plans to prioritize a single check."""
from datetime import datetime, timedelta
import json
from urllib.parse import urlsplit

from market.services.fed_policy_facts import SOURCE_KEY as FED_SOURCE


_EVENTS = {
    ("monthly_revenue","2330"): ("twse-monthly-revenue","investor.tsmc.com"),
    ("policy_rate","US"): (FED_SOURCE,"www.federalreserve.gov"),
    ("cpi","US"): ("bls-cpi-research","www.bls.gov"),
    ("nonfarm_payrolls","US"): ("bls-payroll-research","www.bls.gov"),
}


def release_plan(path, observed):
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size>50_000:
            return {}
        data=json.loads(path.read_text(encoding="utf-8-sig"))
        known=datetime.fromisoformat(data["observed_no_later_than"])
        if (data["schema"]!="core-v2-financial-calendar-v1" or data["release_actuals"] is not None
                or known.utcoffset() is None or known>observed):
            return {}
        events={}
        for item in data["entries"]:
            mapping=_EVENTS.get((item["type"],item["scope"]))
            if not mapping:
                continue
            key,host=mapping
            url=urlsplit(item["source"])
            at=datetime.fromisoformat(item["scheduled_at"])
            if url.scheme=="https" and url.netloc==host and at.utcoffset() is not None and known<at:
                events.setdefault(key,[]).append(at)
        return events
    except (OSError,ValueError,KeyError,TypeError):
        return {}


def earlier_check(state, scheduled, now):
    if state.get("status") not in {"checked","not_modified","new_events"} or not state.get("last_success_at"):
        return False
    latest=datetime.fromisoformat(state["last_success_at"])
    return any(latest<at<=now and now-at<=timedelta(days=3) for at in scheduled)
