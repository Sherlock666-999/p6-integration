"""One official bulletin snapshot per Taipei date for TWSE 2330 research."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import hashlib
import json
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from market.management.commands.sync_company_profiles import roc_date
from market.providers.open_data import _retry_after_seconds
from market.services.company_announcements import SOURCES, _announcement_key, event_time, parse_announcements
from market.services.news_evidence import evidence_topics
from market.services.research_announcements import analysis_version, announcement_observation
from market.services.research_news_import import evidence_identity, revision_against_prior
from market.services.research_price_store import _utc
from market.services.research_total_return import TAIPEI

JOB = "p4-twse-2330-official-announcement-v1"
URL = SOURCES["TWSE"][2]
LIMIT = 2_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Unexpected announcement redirect")


def fetch_body():
    with build_opener(NoRedirect).open(Request(URL, headers={
        "Accept": "text/csv", "User-Agent": "TaiwanMarketObserver/1.0",
    }), timeout=12) as response:
        if response.status != 200:
            raise ValueError("Unexpected official response status")
        return response.read(LIMIT + 1)


def prepare(body, received, available):
    if not isinstance(body, bytes) or len(body) > LIMIT:
        raise ValueError("Official bulletin exceeds byte budget")
    rows = parse_announcements(body)
    if len(rows) > 10_000:
        raise ValueError("Official bulletin exceeds row budget")
    day = received.astimezone(TAIPEI).date()
    report_dates = {roc_date(row.get("出表日期") or "") for row in rows}
    if report_dates != {day}:
        raise ValueError("Official bulletin report date does not match the acquisition date")
    summaries = {}
    rule_version = analysis_version()+".structured-topics-v1"
    for row in rows:
        if (row["公司代號"] or "").strip() != "2330":
            continue
        published = event_time(row)
        title, body_text = row["主旨"], row["說明"]
        if published is None or published > received or not title or body_text is None:
            raise ValueError("Invalid scoped announcement time or body")
        key = _announcement_key("TWSE", "2330", published)
        announcement = SimpleNamespace(exchange="TWSE", symbol="2330", event_key=key,
            source_url=URL, published_at=published, title=title, description=body_text)
        item = replace(announcement_observation(announcement, observed_at=available, version=rule_version),
                       first_seen_at=received, event_topics=tuple(evidence_topics(title, body_text)))
        identity = evidence_identity(item, title, body_text, observed_at=available)
        if key in summaries and summaries[key] != (item, identity):
            raise ValueError("Conflicting official revisions within the same response")
        summaries[key] = item, identity
    return summaries, len(rows)


def capture(store, *, execute=False, fetch=fetch_body, clock=lambda: datetime.now(timezone.utc)):
    now = clock()
    _utc(now)
    base = dict(scope="TWSE:2330", source_url=URL, requests=0, inserted=0, mysql_writes=0,
                article_text_persisted=False, full_news_coverage_verified=False, research_only=True)
    if not execute:
        return dict(base, status="dry_run", request_budget=1)
    store.initialize()
    token = store.claim_job(JOB, now=now, seconds=120)
    if token is None:
        return dict(base, status="busy")
    run_id = None
    try:
        with store._connect("ro") as connection:
            previous = connection.execute(
                "SELECT started_at,result_json FROM research_job_run WHERE job_key=? ORDER BY rowid DESC LIMIT 1", (JOB,)
            ).fetchone()
        day = now.astimezone(TAIPEI).date()
        if previous:
            prior = json.loads(previous[1]) if previous[1] else {}
            retry = prior.get("retry_not_before")
            if prior.get("authorization_review_required"):
                return dict(base, status="blocked_permission")
            if retry and datetime.fromisoformat(retry) > now:
                return dict(base, status="cooldown", retry_not_before=retry)
            if datetime.fromisoformat(previous[0]).astimezone(TAIPEI).date() == day:
                return dict(base, status="already_attempted_today", previous_status=prior.get("status"))
        run_id = store.start_run(JOB, dict(symbol="2330", source_url=URL, request_budget=1),
                                 now=now, lease_token=token)
        base["requests"] = 1
        body = fetch()
        received = clock()
        # Take the publication cutoff from the actual response. A post-parse
        # commit clock separately governs coverage and availability to a signal.
        items, count = prepare(body, received, received)
        available = clock()
        if not now <= received <= available:
            raise ValueError("Announcement acquisition clock moved backwards")
        prior = {r["event_id"]: r for r in store.news_as_of(
            exchange="TWSE", symbol="2330", prediction_at=available, resolve_stories=False
        ) if r["source"] == "official-company-announcement"}
        available = clock()
        observations = [revision_against_prior(replace(item, available_at=available), prior.get(key))
                        for key, (item, _) in items.items()]
        identities = [replace(identity, available_at=available) for _, identity in items.values() if identity]
        report = dict(base, status="committed", response_sha256=hashlib.sha256(body).hexdigest(),
            received_at=_utc(received), available_at=_utc(available), report_date=received.astimezone(TAIPEI).date().isoformat(),
            market_rows=count, scoped_events=len(items),
            directional_events=sum(item.baseline_score is not None for item in observations),
            observation_scope="published_official_bulletin_snapshot_only")
        inserted = store.append_news(observations, identities=identities,
                                     receipt=(run_id, JOB, token, available, report))
        run_id = None
        return dict(report, inserted=inserted)
    except (OSError, ValueError, TypeError, KeyError) as error:
        failed = clock()
        code = error.code if isinstance(error, HTTPError) else None
        delay = _retry_after_seconds(error.headers.get("Retry-After"), now=failed) if code == 429 else None
        result = dict(base, status="blocked_source", http_status=code, error_type=type(error).__name__,
            reason=str(error) if type(error) is ValueError else None,
            authorization_review_required=code in (401, 403),
            retry_not_before=_utc(failed + timedelta(seconds=delay)) if delay else None)
        if run_id is not None:
            store.finish_run(run_id, now=failed, result=result)
        return result
    finally:
        store.release_job(JOB, token)
