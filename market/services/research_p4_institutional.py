"""One FinMind TWSE 2330 report for private non-commercial research."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from market.providers.open_data import _retry_after_seconds
from market.services.research_fundamentals import FundamentalRelease
from market.services.research_price_store import _utc
from market.services.research_total_return import TAIPEI


URL = "https://api.finmindtrade.com/api/v4/data"
DATASET = "TaiwanStockInstitutionalInvestorsBuySell"
SOURCE = "FinMind."+DATASET
JOB = "p4-finmind-2330-institutional-v1"
METRICS = ("institutional.foreign_net_shares", "institutional.trust_net_shares",
           "institutional.dealer_net_shares")
CLASSES = {"Foreign_Investor", "Foreign_Dealer_Self", "Investment_Trust",
           "Dealer_self", "Dealer_Hedging"}
LIMIT = 64_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch_body(url):
    with build_opener(NoRedirect).open(Request(url, headers={
        "Accept": "application/json", "User-Agent": "TaiwanMarketObserver/1.0",
    }), timeout=12) as response:
        if response.status != 200:
            raise ValueError("Unexpected FinMind response status")
        return response.read(LIMIT + 1)


def net_shares(body, session):
    if not isinstance(body, bytes) or len(body) > LIMIT:
        raise ValueError("FinMind report exceeds byte budget")
    report = json.loads(body)
    rows = report.get("data") if isinstance(report, dict) and report.get("status") == 200 else None
    if not isinstance(rows, list) or len(rows) != len(CLASSES):
        raise ValueError("FinMind report missing or institution classes incomplete")
    nets = {}
    for row in rows:
        name = row["name"]
        if (name not in CLASSES or name in nets or row["stock_id"] != "2330"
                or row["date"] != session.isoformat()
                or any(type(row[side]) is not int or not 0 <= row[side] <= 10_000_000_000
                       for side in ("buy", "sell"))):
            raise ValueError("FinMind report identity or share count invalid")
        nets[name] = row["buy"]-row["sell"]
    return (nets["Foreign_Investor"], nets["Investment_Trust"],
            nets["Dealer_self"]+nets["Dealer_Hedging"])


def capture_prior_flow(store, *, session, fetch=fetch_body, clock=lambda: datetime.now(timezone.utc)):
    now = clock()
    day = now.astimezone(TAIPEI).date()
    if type(session) is not date or not 0 < (day-session).days <= 14:
        raise ValueError("A recent prior official session is required")
    base = dict(scope="TWSE:2330", provider="FinMind", upstream="TWSE", dataset=DATASET,
                session=session.isoformat(), requests=0, inserted=0)
    store.initialize()
    token = store.claim_job(JOB, now=now, seconds=120)
    if token is None:
        return dict(base, status="busy")
    try:
        with store._connect("ro") as connection:
            previous = connection.execute("""SELECT started_at,result_json FROM research_job_run
                WHERE job_key=? ORDER BY rowid DESC LIMIT 1""", (JOB,)).fetchone()
        if previous:
            prior = json.loads(previous[1]) if previous[1] else {}
            retry = prior.get("retry_not_before")
            if prior.get("authorization_review_required"):
                return dict(base, status="blocked_permission")
            if retry and datetime.fromisoformat(retry) > now:
                return dict(base, status="cooldown", retry_not_before=retry)
            if datetime.fromisoformat(previous[0]).astimezone(TAIPEI).date() == day:
                return dict(base, status="already_attempted_today",
                            previous_status=prior.get("status") if prior.get("session") == session.isoformat() else None)
        params = urlencode(dict(dataset=DATASET, data_id="2330", start_date=session, end_date=session))
        url = URL+"?"+params
        run = store.start_run(JOB, dict(base, url=url, request_budget=1), now=now, lease_token=token)
        base["requests"] = 1
        http_status = None
        try:
            body = fetch(url)
            http_status = 200
            received = clock()
            values = net_shares(body, session)
            available = clock()
            if not now <= received <= available:
                raise ValueError("FinMind acquisition clock moved backwards")
            digest = hashlib.sha256(body).hexdigest()
            releases = [FundamentalRelease("TWSE", "2330", SOURCE, session, metric, "shares",
                        "instant", Decimal(value), None, received, available, digest)
                        for metric, value in zip(METRICS, values)]
            report = dict(base, status="committed", http_status=http_status, request_url=url,
                          received_at=_utc(received), available_at=_utc(available), response_sha256=digest)
            inserted = store.append_releases(releases, receipt=(run, JOB, token, available, report))
        except (OSError, ValueError, TypeError, KeyError) as error:
            failed = clock()
            if isinstance(error, HTTPError):
                http_status = error.code
            delay = _retry_after_seconds(error.headers.get("Retry-After"), now=failed) if http_status == 429 else None
            result = dict(base, status="blocked_source", http_status=http_status, error_type=type(error).__name__,
                          reason=str(error) if type(error) is ValueError else None,
                          authorization_review_required=http_status in (401, 403),
                          retry_not_before=_utc(failed + timedelta(seconds=delay)) if delay else None)
            store.finish_run(run, now=failed, result=result)
            return result
        return dict(report, inserted=inserted)
    finally:
        store.release_job(JOB, token)
