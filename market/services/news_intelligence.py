"""Independent local news cache and point-in-time observation journal."""
from contextlib import closing, contextmanager
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
import os
import errno
from pathlib import Path
import sqlite3
import re
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, build_opener

from market.providers.global_news import FeedError, USER_AGENT, parse_feed
from market.providers.open_data import _retry_after_seconds
from market.providers.research_official import decimal_text, source_date
from market.services.company_announcements import _announcement_key, event_time, parse_announcements
from market.services.bls_research_facts import public_series_facts
from market.services.core_research_windows import news_window
from market.services.fed_policy_facts import decisions, parse_statement
from market.services.news_evidence import directional_signals, evidence_topics, outlook_period
from market.services.news_financial_facts import extract_disclosed_facts, monthly_facts
from market.services.news_intelligence_relationships import disclosed_counterparties
from market.services.news_intelligence_sources import POLICY_VERSION, REVENUE_SYMBOLS, REVIEWED_DATE, SOURCES
from market.services.news_release_calendar import earlier_check
from market.services.research_announcements import analysis_version, announcement_observation
from market.services.research_news_capture import NoRedirect
from market.services.research_news_import import canonical_resource
from market.services.research_snapshot_import import _period_end
from market.services.research_total_return import TAIPEI
from market.services.sec_edgar_facts import parse_submissions


SCHEMA = """
CREATE TABLE IF NOT EXISTS source_state (
    source TEXT PRIMARY KEY, next_at TEXT NOT NULL, last_success_at TEXT,
    status TEXT NOT NULL, failures INTEGER NOT NULL DEFAULT 0, http_status INTEGER,
    etag TEXT NOT NULL DEFAULT '', modified TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS source_run (
    id INTEGER PRIMARY KEY, source TEXT NOT NULL, started_at TEXT NOT NULL,
    finished_at TEXT, status TEXT NOT NULL, http_status INTEGER,
    observed INTEGER, new_events INTEGER, research_events INTEGER, input_hash TEXT
);
CREATE TABLE IF NOT EXISTS event_revision (
    id INTEGER PRIMARY KEY, source TEXT NOT NULL, event_id TEXT NOT NULL,
    market TEXT, symbol TEXT, published_at TEXT NOT NULL, received_at TEXT NOT NULL,
    available_at TEXT NOT NULL, input_hash TEXT NOT NULL, payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS news_scope ON event_revision (market,symbol,available_at,event_id);
CREATE INDEX IF NOT EXISTS news_revision ON event_revision (source,event_id,id DESC);
CREATE TABLE IF NOT EXISTS worker (singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    pid INTEGER NOT NULL, heartbeat TEXT NOT NULL, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS source_error (run_id INTEGER PRIMARY KEY, error_code TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS last_analyzed_response (
    source TEXT PRIMARY KEY, body_hash TEXT NOT NULL, analysis_version TEXT NOT NULL, observed INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS publication_receipt (
    revision_id INTEGER PRIMARY KEY REFERENCES event_revision(id), confirmed_at TEXT
);
CREATE TRIGGER IF NOT EXISTS queue_news_publication AFTER INSERT ON event_revision
BEGIN
    INSERT INTO publication_receipt(revision_id) VALUES (NEW.id);
END;
"""
ANALYSIS_REVISION="core-news-announcement-impact-v3"
# Reprocess unchanged market-wide responses after expanding the issuer scope.
# Existing items retain their fingerprints and original first-observation clock.
RESPONSE_SCOPE = ANALYSIS_REVISION + ".five-issuers-v1"


def digest(value):
    if not isinstance(value, bytes):
        value = json.dumps(value,sort_keys=True,ensure_ascii=False).encode()
    return hashlib.sha256(value).hexdigest()


def stamp(value):
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def utc_now():
    return datetime.now(timezone.utc)


def connect(path, *, readonly=False):
    path = Path(path)
    if path.is_symlink():
        raise ValueError("Invalid local cache path")
    connection = sqlite3.connect(path.resolve().as_uri()+("?mode=ro" if readonly else "?mode=rwc"),
                                 uri=True,timeout=5)
    connection.row_factory = sqlite3.Row
    return connection


class WorkerBusy(Exception):
    """Another process owns the collector lock."""


@contextmanager
def worker_lock(path):
    """Single process lease released by the OS on an abnormal exit."""
    with Path(path).open("a+b") as handle:
        if handle.tell() == 0:
            handle.write(b"1")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(handle,fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno not in {errno.EACCES,errno.EAGAIN,errno.EDEADLK}:
                raise
            raise WorkerBusy from error
        yield


def _request(url, headers, *, timeout):
    with build_opener(NoRedirect).open(Request(url,headers=headers),timeout=timeout) as response:
        body=response.read(2_000_001)
        if response.status != 200 or len(body)>2_000_000:
            raise ValueError("invalid_response")
        return response.status, body, response.headers.get("ETag","")[:500], response.headers.get("Last-Modified","")[:200]


def fetch(source, state, *, edgar_agent=None, clock=utc_now):
    formats={"TWSE":"text/csv","TPEX":"text/csv","monthly_revenue":"application/json",
             "bls_public_series":"application/json","edgar_submissions":"application/json"}
    headers = {"User-Agent":USER_AGENT,
               "Accept":formats.get(source.kind,"application/rss+xml,application/xml")}
    if source.kind=="edgar_submissions":
        endpoint=urlsplit(source.feed.feed_url)
        if not edgar_agent or endpoint.scheme!="https" or endpoint.netloc!="data.sec.gov":
            raise ValueError("edgar_identity_not_authorized")
        headers["User-Agent"]=edgar_agent
    for header, key in (("If-None-Match","etag"), ("If-Modified-Since","modified")):
        if source.kind=="fed_fomc" or (source.kind=="mops_reader" and key=="modified"):
            # The Fed may amend a release at the same URL. MOPS can return a
            # Last-Modified time earlier than the entries in the response.
            continue
        if state.get(key):
            headers[header] = state[key]
    try:
        response=_request(source.feed.feed_url,headers,timeout=6 if source.kind=="fed_fomc" else 12)
    except HTTPError as error:
        if error.code == 304:
            return 304,b"",state.get("etag",""),state.get("modified","")
        raise
    if source.kind!="fed_fomc":
        return response
    observed=clock()
    selected=next(decisions(response[1],source.feed,observed),None)
    if selected is None:
        return 200,b"[]","",""
    item,period=selected
    _,article,_,_=_request(item.original_url,{"User-Agent":USER_AGENT,"Accept":"text/html"},timeout=6)
    facts=parse_statement(article)
    evidence=dict(published_at=stamp(item.published_at),period=period,url=item.original_url,
                  statement_hash=digest(article),facts=facts)
    return 200,json.dumps([evidence]).encode(),"",""


def explicit_correction_target(market,symbol,body,published):
    # Link only a single quoted original announcement date AND time. A month
    # or topic mentioned in both announcements does not establish identity.
    dates=re.findall(r"原公告(?:發言)?日期\s*[：:]\s*(\d{7})(?!\d)",body)
    times=re.findall(r"原公告(?:發言)?時間\s*[：:]\s*(\d{2}:?\d{2}:?\d{2})(?!\d)",body)
    if len(set(dates))!=1 or len(set(times))!=1:
        return None
    original=event_time({"發言日期":dates[0],"發言時間":times[0].replace(":","")})
    return _announcement_key(market,symbol,original) if original and original<published else None


def announcement_impact(topics):
    """Map the actual body-supported lexicon categories. Never infer polarity here."""
    if "財報與績效" in topics:
        return "financial_release"
    if {"合約與訂單","資本支出與擴產","供需與成本","不利事件及解除"}.intersection(topics):
        return "material_operations"
    return "official_disclosure"


def direction_requires_review(title,body=""):
    """Disclosures can contain positive facts alongside a contrary statement."""
    title_gate=r"澄清|否認|更正|撤回|補充公告|媒體報導|營收|財務報告|自結損益"
    body_gate=r"低於預期|低於市場預期|高於市場預期|資本支出|below expectations|capital expenditure"
    return bool(re.search(title_gate,title) or re.search(body_gate,body,re.I))


def revenue_records(source,body,received):
    market="TWSE"
    rows=json.loads(body)
    if not isinstance(rows,list) or len(rows)>10_000:
        raise ValueError("invalid_revenue_snapshot")
    records=[]
    for row in rows:
        symbol=row["公司代號"]
        if symbol not in REVENUE_SYMBOLS.get(market,()):
            continue
        period=_period_end(row["資料年月"],False)
        report_date=source_date(row["出表日期"])
        if not period<report_date<=received.astimezone(TAIPEI).date():
            raise ValueError("invalid_revenue_report_date")
        yoy=decimal_text(row["營業收入-去年同月增減(%)"],required=True)
        revenue=decimal_text(row["營業收入-當月營收"],required=True)
        facts,fact_proof=monthly_facts(row,period)
        records.append(dict(event_id=digest([market,symbol,"revenue",period.isoformat()]),
            market=market,symbol=symbol,published_at=None,title=f"{symbol} {period:%Y 年 %m 月}營收",
            url=source.feed.landing_url,relation="direct",claim_status="reported",
            evidence_strength="strong",direction_score=None,topics=["月營收"],event_impact="financial_release",
            impact_horizon=None,surprise=None,freshness=None,relevance_score=None,source_quality="official",
            uncertainty="no_expectation_reference",research_eligible=source.research,analysis_version="revenue-facts-v2",
            reason=f"官方申報營收 {revenue} 仟元，年增率 {yoy}%。市場事前預期未知。",
            evidence_hash=digest(facts),facts=facts,financial_fact_proof=fact_proof))
    if not records:
        raise ValueError("missing_scoped_revenue_rows")
    return records


def reader_records(source, body, received):
    if source.kind=="mops_reader":
        try:
            body=re.sub(r"^<\?xml[^?]*\?>","",body.decode("big5"),count=1).encode("utf-8")
        except UnicodeError as error:
            raise ValueError("invalid_mops_feed_encoding") from error
    items=parse_feed(body,source.feed,include_source_text=False)
    if not items:
        raise ValueError("empty_or_unrecognized_feed")
    for entry in items:
        published=entry.published_at
        if published is None or published>received:
            continue
        market=symbol=None
        title=entry.title
        url=entry.original_url
        if source.kind=="mops_reader":
            parts=urlsplit(url)
            attrs=parse_qs(parts.query,encoding="big5",max_num_fields=40)
            match=re.match(r"^\(([0-9]{4,6})\)",title)
            row=attrs.get("i",[""])[0]
            market={"sii":"TWSE","otc":"TPEX"}.get(attrs.get("TYPEK",[""])[0])
            if not market or not match or parts.path!="/mops/web/t05st02" or not row.isdigit():
                continue
            symbol=match[1]
            if attrs.get(f"h{row}1")!=[symbol]:
                continue
            title=attrs.get(f"h{row}4",[title])[0][:240]
            event_id=_announcement_key(market,symbol,published)
        else:
            aliases=("台積電","臺積電","TSMC","Taiwan Semiconductor Manufacturing")
            if any(re.search(re.escape(alias) if not alias.isascii() else rf"\b{re.escape(alias)}\b",
                             title,re.I) for alias in aliases):
                market,symbol="TWSE","2330"
            event_id=digest(canonical_resource(entry.original_url))
        yield dict(event_id=event_id,market=market,symbol=symbol,published_at=stamp(published),
            title=title,url=url,relation=source.kind if source.kind=="supply_chain" or not symbol else "direct",
            claim_status="reported",
            evidence_strength=None,direction_score=None,topics=[],event_impact=None,
            source_quality="official" if source.kind=="mops_reader" else "publisher",
            uncertainty="reader_metadata_only",impact_horizon=None,surprise=None,
            research_eligible=False,analysis_version="reader-metadata-v1",reason=source.restriction)


def prepare(source, body, received):
    """Store official titles and links; article and bulletin bodies stay transient."""
    records=[]
    if source.retention=="reader-index":
        records=list(reader_records(source,body,received))
    elif source.kind=="edgar_submissions":
        records=[dict(event_id=digest(["edgar",facts["cik"],facts["accession"]]),
                      market="TWSE",symbol="2330",published_at=None,
                      title=f'{facts["issuer"]} · SEC {facts["form"]}',url=facts["url"],
                      relation="direct" if facts["relationship"]=="adr_same_issuer" else "supply_chain",
                      claim_status="amended" if facts["amendment"] else "reported",evidence_strength="strong",
                      direction_score=None,event_impact="filing_metadata",source_quality="official",
                      research_eligible=True,analysis_version="sec-filing-facts-v1",surprise=None,
                      facts=facts,evidence_hash=digest(facts),
                      reason="官方申報分類及公司關係；申報受理時間與實際對外公布時間分離。")
                 for facts in parse_submissions(source.feed.key,body,received)]
    elif source.kind=="fed_fomc":
        records=[dict(event_id=digest([source.feed.key,row["period"]]),market="TWSE",symbol="2330",
                      published_at=row["published_at"],title="Federal Reserve · FOMC target range",url=row["url"],
                      relation="macro",claim_status="reported",evidence_strength="strong",
                      direction_score=None,event_impact="macro_release",source_quality="official",
                      research_eligible=True,analysis_version="fed-fomc-target-v1",surprise=None,
                      facts=dict(row["facts"],reference_period=row["period"]),evidence_hash=digest(row["facts"]),
                      reason="聯準會官方公布目標區間與利率調整，以本機提交確認時間為準。")
                 for row in json.loads(body)]
    elif source.kind=="bls_public_series":
        facts=public_series_facts(source,body,received)
        # A stable reference-period identity prevents repeated market context
        # from becoming a new story. This is not peer/company sentiment.
        records=[dict(event_id=digest([facts["series_id"],facts["reference_period"]]),
            market="TWSE",symbol="2330",published_at=None,title=facts["title"],url=source.feed.feed_url,
            relation="macro",claim_status="reported",evidence_strength="strong",direction_score=None,
            event_impact="macro_release",source_quality="official",research_eligible=True,analysis_version="bls-series-v1",
            surprise=None,facts=facts,evidence_hash=digest(facts),
            reason="美國勞工統計局公開時間序列。以實際取得版本記錄，保留來源端可能修訂的風險。")]
    elif source.kind=="monthly_revenue":
        records=revenue_records(source,body,received)
    elif source.kind in {"TWSE","TPEX"}:
        rows=parse_announcements(body)
        if len(rows)>10_000:
            raise ValueError("invalid_row_count")
        for row in rows:
            market=source.kind
            symbol=(row["公司代號"] or "").strip()
            title=(row["主旨"] or "").strip()
            published=event_time(row)
            if not symbol or not title or published is None or published>received or row["說明"] is None:
                raise ValueError("invalid_bulletin_record")
            event_id=_announcement_key(market,symbol,published)
            announcement=SimpleNamespace(exchange=market,symbol=symbol,event_key=event_id,
                source_url=source.feed.feed_url,published_at=published,title=title,description=row["說明"])
            observation=announcement_observation(announcement,observed_at=received,
                version=analysis_version()+".news-intelligence-v1")
            claim=observation.claim_status
            context_needed=direction_requires_review(title,row["說明"])
            score=observation.baseline_score if not context_needed and claim not in {
                "corrected","retracted","denied","unknown"} else None
            topics=evidence_topics(title,row["說明"])
            disclosed=extract_disclosed_facts(row["說明"]) if claim not in {"rumour","denied","retracted"} else []
            positive,negative=directional_signals(title,row["說明"])
            terms=[rule[3][:36] for rule in (positive+negative)[:3]]
            correction_target=explicit_correction_target(market,symbol,row["說明"],published) if claim in {
                "corrected","retracted","denied"} else None
            impact=announcement_impact(topics)
            item=dict(event_id=event_id,market=market,symbol=symbol,title=title,
                url=source.feed.feed_url,published_at=stamp(published),relation="direct",
                claim_status=claim,evidence_strength=observation.evidence_level,
                direction_score=score/2 if score is not None else None,
                topics=list(topics), event_impact=impact,
                freshness="published_within_24h_of_receipt" if received-published<=timedelta(days=1) else "previous_publication",
                source_quality="official",uncertainty="context_review" if context_needed else
                "unrated" if score is None else "rule_estimate",
                impact_horizon=outlook_period(row["說明"]) if claim=="outlook" else None,
                surprise=None, relevance_score=None, research_eligible=source.research,
                analysis_version=observation.analysis_version+"."+ANALYSIS_REVISION,
                reason="以官方公告市場與公司代碼配對；方向以公告內文證據評估。",
                evidence_hash=observation.evidence_sha256, evidence_terms=terms, financial_facts=disclosed,
                correction_target=correction_target)
            records.append(item)
            if claim not in {"rumour","denied","retracted","corrected","unknown"}:
                for related_market,related_symbol,mechanism in disclosed_counterparties(market,symbol,row["說明"]):
                    records.append(dict(item,event_id=digest([event_id,related_market,related_symbol]),
                        story_id=event_id,market=related_market,symbol=related_symbol,relation="supply_chain",
                        origin_market=market,origin_symbol=symbol,
                        direction_score=None,correction_target=None,uncertainty="direction_not_inferred",
                        reason=f"{market} {symbol} 官方公告於同一子句提到本股與「{mechanism}」。方向待確認。"))
    else:
        items=parse_feed(body,source.feed)
        if not items:
            raise ValueError("empty_or_unrecognized_feed")
        for item in items:
            if item.published_at is None or item.published_at>received:
                continue
            url=canonical_resource(item.original_url)
            if source.feed.key=="ecb" and "/press/pr/date/" not in url:
                continue
            records.append(dict(event_id=digest(url),market=None,symbol=None,title=item.title,
                url=url,published_at=stamp(item.published_at),relation=source.kind,
                claim_status="reported", evidence_strength=None,direction_score=None,
                topics=[],event_impact=None,freshness=None,source_quality="official",
                uncertainty="metadata_only",impact_horizon=None,surprise=None,relevance_score=None,
                research_eligible=False,analysis_version="metadata-v1",
                reason="官方發布標題與連結；個股傳導及方向尚無足夠證據。"))
    by_key={}
    for item in records:
        old=by_key.get(item["event_id"])
        if old is not None and source.analysis and old!=item:
            raise ValueError("conflicting_records_for_official_identity")
        by_key.setdefault(item["event_id"],item)
    return by_key.values()


def _revenue_source_changed(old,item):
    """A parser upgrade adding columns is not an issuer correction."""
    before,after=old.get("facts",{}),item.get("facts",{})
    required=("period_end","revenue_thousand_twd","month_yoy_pct")
    if any(before.get(k) is None or after.get(k) is None for k in required):
        return True
    if before["period_end"]!=after["period_end"]:
        return True
    for field in before.keys() & after.keys():
        if field in {"period_end","month_yoy_change_pp"} or before[field] is None:
            continue
        if after[field] is None or Decimal(str(before[field]))!=Decimal(str(after[field])):
            return True
    return False


def persist_event(connection,key,item,received,available,*,corrected=False):
    source_policy=POLICY_VERSION if key=="fed-fomc-target" or key.startswith("edgar-") else "news-intelligence-rights-v3"
    item=dict(item,source_policy_version=source_policy)
    if item.get("analysis_version")=="revenue-facts-v2":
        facts=item["facts"]
        period=datetime.fromisoformat(facts["period_end"]).date()
        prior_end=period.replace(day=1)-timedelta(days=1)
        earlier=connection.execute("""SELECT payload FROM event_revision JOIN publication_receipt ON revision_id=id
            WHERE source=? AND market=? AND symbol=? AND confirmed_at BETWEEN available_at AND ?
            AND json_extract(payload,'$.facts.period_end')=? AND json_extract(payload,'$.analysis_version')=?
            ORDER BY id DESC LIMIT 1""",(key,item["market"],item["symbol"],stamp(received),prior_end.isoformat(),
                                         item["analysis_version"])).fetchone()
        if earlier and facts.get("month_yoy_pct") is not None:
            previous=json.loads(earlier[0])
            before=previous["facts"].get("month_yoy_pct")
            if before is not None:
                facts=dict(facts,month_yoy_change_pp=format(Decimal(facts["month_yoy_pct"])-Decimal(before),"f"))
                proof=dict(item["financial_fact_proof"],month_yoy_change_pp={"unit":"percentage_point",
                           "calculation":"current_month_yoy_pct_minus_prior_month_yoy_pct",
                           "prior_input_hash":previous["input_hash"],"prior_period_end":prior_end.isoformat()})
                item.update(facts=facts,financial_fact_proof=proof)
    # MOPS reindexes identical notices as new entries arrive at the head.
    fingerprint=digest({k:v for k,v in item.items() if k!="url"} if key=="mops-live-rss" else item)
    previous=connection.execute("""SELECT input_hash,payload FROM event_revision
        WHERE source=? AND event_id=? ORDER BY id DESC LIMIT 1""",(key,item["event_id"])).fetchone()
    old=json.loads(previous["payload"]) if previous else {}
    if previous and (previous["input_hash"]==fingerprint or (not corrected and old.get("superseded_by"))):
        return False,False
    # Rewording a headline does not change a verified body. Preserve a genuine
    # correction across later re-analysis of exactly the same evidence.
    changed=old.get("evidence_hash")!=item.get("evidence_hash")
    if previous and key=="twse-monthly-revenue" and item.get("analysis_version")=="revenue-facts-v2":
        changed=_revenue_source_changed(old,item)
    provider_changed=previous and (changed or old.get("published_at")!=item.get("published_at")
        or (not item.get("evidence_hash") and old.get("title")!=item.get("title")))
    if corrected or provider_changed:
        item["corrected_at"]=stamp(available)
    elif old.get("corrected_at"):
        item["corrected_at"]=old["corrected_at"]
    item.update(first_seen_at=old.get("first_seen_at",old.get("received_at",stamp(received))),
                received_at=stamp(received),available_at=stamp(available),analyzed_at=stamp(available),
                input_hash=fingerprint)
    connection.execute("""INSERT INTO event_revision
        (source,event_id,market,symbol,published_at,received_at,available_at,input_hash,payload)
        VALUES(?,?,?,?,?,?,?,?,?)""",(key,item["event_id"],item["market"],item["symbol"],
            item["published_at"] or "",item["received_at"],item["available_at"],fingerprint,
            json.dumps(item,ensure_ascii=False)))
    return previous is None,bool(item["research_eligible"])


def withdraw_referenced_event(connection,key,event,received,available):
    if not event.get("correction_target"):
        return
    previous=connection.execute("""SELECT payload FROM (
        SELECT payload,ROW_NUMBER() OVER(PARTITION BY event_id ORDER BY id DESC) AS rank
        FROM event_revision WHERE source=? AND ((event_id=? AND market=? AND symbol=?)
        OR json_extract(payload,'$.story_id')=?)
    ) WHERE rank=1""",(key,event["correction_target"],event["market"],event["symbol"],
                        event["correction_target"])).fetchall()
    for row in previous:
        item=json.loads(row["payload"])
        if item.get("superseded_by")==event["event_id"]:
            continue
        for field in ("input_hash","first_seen_at","received_at","available_at","analyzed_at","corrected_at"):
            item.pop(field,None)
        item.update(direction_score=None,claim_status="retracted",superseded_by=event["event_id"],
                    reason="後續官方公告明確指向這則舊公告，原方向評估已撤回。")
        persist_event(connection,key,item,received,available,corrected=True)


def quarantine_legacy_directions(connection,now):
    """Append the stricter rule without changing previously visible records."""
    rows=connection.execute("""SELECT source,payload FROM (
        SELECT source,payload,ROW_NUMBER() OVER(PARTITION BY source,event_id ORDER BY id DESC) AS rank
        FROM event_revision WHERE market IS NOT NULL
    ) WHERE rank=1 AND json_type(payload,'$.direction_score') IN ('integer','real')""").fetchall()
    revised=0
    with connection:
        for row in rows:
            item=json.loads(row["payload"])
            if not direction_requires_review(item["title"]):
                continue
            received=datetime.fromisoformat(item["received_at"])
            for field in ("input_hash","first_seen_at","received_at","available_at","analyzed_at","corrected_at"):
                item.pop(field,None)
            item.update(direction_score=None,uncertainty="context_review",
                analysis_version=item["analysis_version"]+".context-gate-v1",
                reason="公告涉及媒體澄清、修正或定期財務資訊；缺少足夠的方向證據，列為待確認。")
            _,eligible=persist_event(connection,row["source"],item,received,now)
            revised+=eligible
    return revised


def heartbeat(connection,status,now):
    with connection:
        connection.execute("INSERT OR REPLACE INTO worker VALUES (1,?,?,?)",
                           (os.getpid(),stamp(now),status))


def confirm_publications(connection, *, clock=utc_now):
    """Observe durable revisions after their write transaction has committed."""
    if connection.in_transaction:
        raise ValueError("Publication requires a committed event transaction")
    rows=connection.execute("SELECT revision_id FROM publication_receipt WHERE confirmed_at IS NULL").fetchall()
    if rows:
        confirmed=stamp(clock())
        with connection:
            connection.executemany("UPDATE publication_receipt SET confirmed_at=? WHERE revision_id=? "
                                   "AND confirmed_at IS NULL",[(confirmed,row[0]) for row in rows])


def sync_source(connection,source,*,clock=utc_now,transport=fetch,scheduled=()):
    now=clock()
    key=source.feed.key
    state=dict(connection.execute("SELECT * FROM source_state WHERE source=?",(key,)).fetchone() or {})
    if (not source.enabled or state.get("status")=="permission_blocked"
            or (state.get("next_at","")>stamp(now) and not earlier_check(state,scheduled,now))):
        return None
    with connection:
        # A crash after dispatch consumes this attempt's minimum interval.
        connection.execute("""INSERT INTO source_state(source,next_at,status) VALUES(?,?,'checking')
            ON CONFLICT(source) DO UPDATE SET next_at=excluded.next_at,status='checking'""",
            (key,stamp(now+timedelta(seconds=source.feed.interval_seconds))))
        run=connection.execute("INSERT INTO source_run(source,started_at,status) VALUES(?,?,'checking')",
                               (key,stamp(now))).lastrowid
    http=None
    retry=None
    try:
        http,body,etag,modified=transport(source,state)
        received=clock()
        if http not in (200,304):
            raise ValueError("unexpected_status")
        body_hash=digest(body) if http==200 else None
        previous=connection.execute("SELECT observed FROM last_analyzed_response WHERE source=? AND body_hash=? "
                                    "AND analysis_version=?",(key,body_hash,RESPONSE_SCOPE)).fetchone()
        events=list(prepare(source,body,received)) if http==200 and previous is None else []
        observed=previous[0] if previous else len(events)
    except (FeedError,OSError,ValueError,TypeError,KeyError) as error:
        if isinstance(error,HTTPError):
            http=error.code
            retry=_retry_after_seconds(error.headers.get("Retry-After"),now=now) if error.headers else None
        failures=state.get("failures",0)+1
        status="permission_blocked" if http in (401,403) else "failed"
        next_at=now+timedelta(seconds=max(source.feed.interval_seconds,min(86400,300*2**min(failures,8))))
        if retry:
            next_at=max(next_at,now+timedelta(seconds=retry))
        with connection:
            connection.execute("UPDATE source_state SET next_at=?,status=?,failures=?,http_status=? WHERE source=?",
                               (stamp(next_at),status,failures,http,key))
            connection.execute("UPDATE source_run SET finished_at=?,status=?,http_status=? WHERE id=?",
                               (stamp(clock()),status,http,run))
            code=error.code if isinstance(error,FeedError) else str(error) if (
                isinstance(error,ValueError) and re.fullmatch(r"[a-z_]{2,80}",str(error))) else type(error).__name__
            connection.execute("INSERT INTO source_error VALUES(?,?)",(run,code))
        return dict(source=key,status=status,http_status=http)

    added=0
    research=0
    available=clock()
    with connection:
        for item in sorted(events,key=lambda event:event["published_at"] or ""):
            new,research_revision=persist_event(connection,key,item,received,available)
            added+=bool(new and not item.get("story_id"))
            research+=research_revision
            withdraw_referenced_event(connection,key,item,received,available)
        status="not_modified" if http==304 else "new_events" if added else "checked"
        connection.execute("""UPDATE source_state SET next_at=?,last_success_at=?,status=?,failures=0,http_status=?,
            etag=?,modified=? WHERE source=?""",
            (stamp(now+timedelta(seconds=source.feed.interval_seconds)),stamp(available),status,http,etag,modified,key))
        connection.execute("""UPDATE source_run SET finished_at=?,status=?,http_status=?,observed=?,new_events=?,
            research_events=?,input_hash=? WHERE id=?""",
            (stamp(available),status,http,observed,added,research,body_hash,run))
        if body_hash and previous is None:
            connection.execute("INSERT OR REPLACE INTO last_analyzed_response VALUES(?,?,?,?)",
                               (key,body_hash,RESPONSE_SCOPE,observed))
    confirm_publications(connection,clock=clock)
    return dict(source=key,status=status,http_status=http,observed=observed,new_events=added,research_events=research)


def current_events(connection, market, symbol, *, as_of, limit, research_only=False):
    filters="market=? AND symbol=?" if research_only else "(market IS NULL OR (market=? AND symbol=?))"
    rows=connection.execute(f"""WITH active AS (
        SELECT source,payload,published_at,id,market,event_id,
               ROW_NUMBER() OVER(PARTITION BY source,event_id ORDER BY id DESC) AS rank
        FROM event_revision WHERE {filters} AND available_at<=?
    ), displayed AS (
        SELECT *, ROW_NUMBER() OVER(PARTITION BY event_id ORDER BY
            source IN ('mops-live-rss','cna-finance','cna-technology'), id DESC) AS display_rank
        FROM active WHERE rank=1
    )
    SELECT source,payload FROM displayed WHERE display_rank=1
    ORDER BY market IS NULL,COALESCE(NULLIF(published_at,''),json_extract(payload,'$.received_at')) DESC,id DESC LIMIT ?""",
        (market,symbol,stamp(as_of),limit))
    result=[]
    for row in rows:
        event=dict(json.loads(row["payload"]),source_key=row["source"])
        identity=(event.get("market"),event.get("symbol"))
        if identity==(market,symbol) or (not research_only and identity==(None,None)
                                        and event.get("research_eligible") is False):
            result.append(event)
    return result


def chart_events(connection,path,market,symbol,now):
    if symbol not in REVENUE_SYMBOLS.get(market,()) or not connection.execute(
        "SELECT 1 FROM sqlite_master WHERE name='publication_receipt'"
    ).fetchone():
        return []
    day=now.astimezone(TAIPEI).date()
    start=datetime.combine(day,datetime.min.time(),TAIPEI)
    items=connection.execute("""SELECT source,payload,confirmed_at FROM (
        SELECT source,payload,confirmed_at,ROW_NUMBER() OVER(PARTITION BY source,event_id ORDER BY id DESC) AS rank
        FROM event_revision JOIN publication_receipt ON id=revision_id
        WHERE market=? AND symbol=? AND confirmed_at BETWEEN ? AND ? AND confirmed_at>=available_at
    ) WHERE rank=1 AND json_extract(payload,'$.relation')='direct'
      AND json_extract(payload,'$.claim_status') IN ('confirmed','reported')
      AND json_extract(payload,'$.event_impact') IN ('material_operations','financial_release')
      AND json_extract(payload,'$.evidence_strength')='strong'
    ORDER BY confirmed_at DESC LIMIT 20""",(market,symbol,stamp(start),stamp(now))).fetchall()
    if not items:
        return []
    # The current reaction file has no instrument field: only the original
    # 2330 adapter may consume it. Other issuers still get confirmed markers.
    report=Path(path).parent/"core-v2"/"news-reactions"/f"{day.isoformat()}-observed.json"
    try:
        reactions=({row["input_hash"]:row for row in json.loads(report.read_bytes())["events"] if "input_hash" in row}
                   if (market,symbol)==("TWSE","2330") else {})
    except (OSError,ValueError,TypeError,KeyError):
        reactions={}
    fields=("event_id","title","url","relation","event_impact","direction_score","received_at","published_at",
            "financial_facts","facts","input_hash")
    result=[]
    for item in items:
        event=json.loads(item["payload"])
        received=datetime.fromisoformat(event["received_at"])
        if ((event.get("market"),event.get("symbol"))!=(market,symbol)
                or event.get("research_eligible") is not True
                or received.astimezone(TAIPEI).date()!=day or news_window(received)!="intraday"):
            continue
        if not received<=datetime.fromisoformat(event["available_at"])<=datetime.fromisoformat(item["confirmed_at"])<=now:
            continue
        reaction=reactions.get(event["input_hash"],{})
        result.append(dict({field:event.get(field) for field in fields},source_key=item["source"],
                           commit_observed_at=item["confirmed_at"],reactions=reaction.get("labels")))
    return result


def read_snapshot(path,market,symbol,limit,*,now=None):
    now=now or utc_now()
    if not Path(path).is_file():
        return {"status":"not_started","events":[]}
    with closing(connect(path,readonly=True)) as connection, connection:
        connection.execute("BEGIN")
        worker=connection.execute("SELECT heartbeat,status FROM worker WHERE singleton=1").fetchone()
        states={row["source"]:dict(row) for row in connection.execute("SELECT * FROM source_state")}
        runs={row["source"]:dict(row) for row in connection.execute("""
            SELECT source,finished_at,observed,new_events,research_events,error_code FROM source_run
            LEFT JOIN source_error ON source_run.id=source_error.run_id
            WHERE source_run.id IN (SELECT max(id) FROM source_run GROUP BY source)""")}
        sources=[]
        for source in SOURCES:
            public=asdict(source)
            state=states.get(source.feed.key,{})
            public.update({key:state.get(key) for key in ("last_success_at","next_at","status","http_status")})
            public["latest_run"]=runs.get(source.feed.key)
            public["stale"]=bool(state.get("last_success_at") and
                now-datetime.fromisoformat(state["last_success_at"])>timedelta(seconds=source.feed.interval_seconds*2))
            if not source.enabled:
                public["status"]="rights_limited"
            elif not state:
                public["status"]="not_observed"
            sources.append(public)
        worker_ok=worker and worker["status"]=="running" and now-datetime.fromisoformat(worker["heartbeat"])<timedelta(seconds=120)
        events=current_events(connection,market,symbol,as_of=now,limit=limit)
        research=connection.execute("""SELECT count(DISTINCT event_id),max(available_at)
            FROM event_revision WHERE market=? AND symbol=? AND available_at<=?
            AND json_extract(payload,'$.research_eligible')=1""",(market,symbol,stamp(now))).fetchone()
        status="running" if worker_ok else "scheduled_idle" if not news_window(now) else "stopped"
        return dict(status=status,events=events,chart_events=chart_events(connection,path,market,symbol,now),
                    sources=sources,research_events=research[0],latest_research_at=research[1],
                    heartbeat=worker["heartbeat"] if worker else None,policy_version=POLICY_VERSION,
                    policy_reviewed_date=REVIEWED_DATE)


def research_snapshot(path,market,symbol,as_of,*,days=7,confirmed=False):
    """Read a bounded PIT window. Lack of observations remains unknown."""
    if as_of.utcoffset() is None or days not in {1,3,7,14,30}:
        raise ValueError("Invalid research clock or window")
    since=as_of-timedelta(days=days)
    with closing(connect(path,readonly=True)) as connection, connection:
        connection.execute("BEGIN")
        has_receipts=connection.execute("SELECT 1 FROM sqlite_master WHERE name='publication_receipt'").fetchone()
        receipt_join="LEFT JOIN publication_receipt ON revision_id=id" if confirmed and has_receipts else ""
        receipt_field="confirmed_at" if receipt_join else "NULL AS confirmed_at"
        receipt_filter="AND confirmed_at BETWEEN available_at AND ?" if receipt_join else "AND 0" if confirmed else ""
        args=[market,symbol,stamp(as_of)]
        if receipt_join:
            args.append(stamp(as_of))
        args.append(stamp(since))
        rows=connection.execute(f"""SELECT source,payload,confirmed_at FROM (
            SELECT source,payload,published_at,received_at,id,{receipt_field},
                ROW_NUMBER() OVER(PARTITION BY source,event_id ORDER BY id DESC) AS rank
            FROM event_revision {receipt_join} WHERE market=? AND symbol=? AND available_at<=? {receipt_filter}
        ) WHERE rank=1 AND COALESCE(NULLIF(published_at,''),received_at)>=?
          AND json_extract(payload,'$.research_eligible')=1
        ORDER BY COALESCE(NULLIF(published_at,''),received_at),id""",
            args).fetchall()
        checks=[dict(row) for row in connection.execute("""SELECT source,started_at,finished_at,
            status,http_status,observed,new_events FROM source_run
            WHERE started_at>=? AND finished_at<=? ORDER BY id""",
            (stamp(since),stamp(as_of)))]
    evidence=[]
    for row in rows:
        event=dict(json.loads(row["payload"]),source_key=row["source"])
        if (event.get("market"),event.get("symbol"))!=(market,symbol):
            raise ValueError("Cross-instrument news payload")
        if confirmed:
            receipt=row["confirmed_at"]
            event.update(analyzed_at=event["available_at"],available_at=receipt,commit_observed_at=receipt)
            anchor=datetime.fromisoformat(event["published_at"] or event["first_seen_at"])
            age=max(0,(as_of-anchor).total_seconds()/3600)
            event.update(age_hours=age,recency_windows={str(m):age*60<=m for m in (5,15,30,60,1440)})
        evidence.append(event)
    directions=[row["direction_score"] for row in evidence if row["direction_score"] is not None]
    expected={source.feed.key for source in SOURCES if source.enabled and source.research and
              (source.kind==market or (symbol in REVENUE_SYMBOLS.get(market,()) and source.kind=="monthly_revenue"))}
    successful={row["source"] for row in checks if row["status"] in {"checked","new_events","not_modified"}}
    by_day={}
    for check in checks:
        if check["source"] in expected:
            day=datetime.fromisoformat(check["finished_at"]).astimezone(TAIPEI).date().isoformat()
            by_day.setdefault(day,{}).setdefault(check["source"],[]).append(check["status"])
    final_day=as_of.astimezone(TAIPEI).date()
    daily_coverage=[]
    for offset in range(days-1,-1,-1):
        day=(final_day-timedelta(days=offset)).isoformat()
        daily_coverage.append({"date":day,"source_statuses":{source:by_day.get(day,{}).get(source,["unobserved"])
                                                           for source in sorted(expected)}})
    return dict(schema="news-intelligence-confirmed-v2" if confirmed else "news-intelligence-pit-v1",
                market=market,symbol=symbol,as_of=stamp(as_of),
                window_days=days,events=evidence,source_attempts=checks,
                daily_coverage=daily_coverage,
                coverage="partially_observed" if expected & successful else "unobserved",
                expected_research_sources=sorted(expected),observed_research_sources=sorted(expected & successful),
                eligible_events=len(evidence) if evidence or (not confirmed and expected & successful) else None,
                directional_event_count=len(directions) if evidence else None,
                direction_mean=sum(directions)/len(directions) if directions else None,
                weighting="unweighted mean of observed directional events only; research assumption")
