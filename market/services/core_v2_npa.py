"""Bind confirmed V2 news to immutable CORE forecasts in a private study ledger."""
from collections import defaultdict
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sqlite3

from market.services.company_announcements import _announcement_key
from market.services.core_research_windows import TAIPEI
from market.services.news_intelligence import digest as news_digest, research_snapshot
from market.services.news_intelligence_sources import SOURCES
from market.services.news_probability_adjustment import (
    clock, evaluate, fingerprint, matched_pair, news_signal, probability, research_preview, scope,
)
from market.services.probabilistic_registry import ForecastRegistry, canonical, verified_payload

HORIZONS=("3","5")
SUCCESS={"checked","new_events","not_modified"}
MATERIALITY={"official_disclosure":"medium","material_operations":"high","financial_release":"high"}
SOURCE_BY_KEY={item.feed.key:item for item in SOURCES}
SHA=re.compile(r"[a-f0-9]{64}")
SCHEMA="""
CREATE TABLE IF NOT EXISTS capture (
  forecast_id TEXT PRIMARY KEY, ledger TEXT NOT NULL, captured_at TEXT NOT NULL,
  payload TEXT NOT NULL, sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outcome (
  forecast_id TEXT NOT NULL REFERENCES capture(forecast_id), horizon TEXT NOT NULL,
  payload TEXT NOT NULL, sha256 TEXT NOT NULL, PRIMARY KEY(forecast_id,horizon)
);
CREATE TABLE IF NOT EXISTS report (
  id INTEGER PRIMARY KEY, scope_key TEXT NOT NULL, payload TEXT NOT NULL,
  sha256 TEXT NOT NULL UNIQUE, fitted INTEGER NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_fit_per_scope ON report(scope_key) WHERE fitted=1;
CREATE INDEX IF NOT EXISTS npa_report_scope ON report(scope_key,id DESC);
CREATE TRIGGER IF NOT EXISTS npa_capture_no_update BEFORE UPDATE ON capture
BEGIN SELECT RAISE(ABORT,'immutable NPA capture'); END;
CREATE TRIGGER IF NOT EXISTS npa_capture_no_delete BEFORE DELETE ON capture
BEGIN SELECT RAISE(ABORT,'immutable NPA capture'); END;
CREATE TRIGGER IF NOT EXISTS npa_outcome_no_update BEFORE UPDATE ON outcome
BEGIN SELECT RAISE(ABORT,'immutable NPA outcome'); END;
CREATE TRIGGER IF NOT EXISTS npa_outcome_no_delete BEFORE DELETE ON outcome
BEGIN SELECT RAISE(ABORT,'immutable NPA outcome'); END;
CREATE TRIGGER IF NOT EXISTS npa_report_no_update BEFORE UPDATE ON report
BEGIN SELECT RAISE(ABORT,'immutable NPA report'); END;
CREATE TRIGGER IF NOT EXISTS npa_report_no_delete BEFORE DELETE ON report
BEGIN SELECT RAISE(ABORT,'immutable NPA report'); END;
"""


def store_path(work):
    return Path(work)/"core-v2"/"npa-study.sqlite3"


def ledger_paths(work):
    root=Path(work)
    return {
        "core":root/"probabilistic-core-v1"/"forecasts.sqlite3",
        "preopen":root/"core-v2"/"preopen.sqlite3",
        "five_minute":root/"core-v2"/"intraday-live"/"forecasts.sqlite3",
    }


def _open(path, *, writable=False):
    if path.is_symlink():
        raise ValueError("Research ledger aliases are unavailable")
    connection=sqlite3.connect(path.resolve().as_uri()+("?mode=rwc" if writable else "?mode=ro"),uri=True,timeout=.5)
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


def _checked(body, sha):
    value=json.loads(body)
    if fingerprint(value)!=sha:
        raise ValueError("NPA evidence integrity mismatch")
    return value


def _scope_record(record):
    if record["forecast_type"]=="intraday" and not record.get("publication_mode"):
        local=clock(record["data_cutoff"]).astimezone(TAIPEI)
        return dict(record,publication_mode="scheduled_"+local.strftime("%H:%M"))
    return record


def _source_health(source_keys, checks, cutoff):
    latest={}
    for check in checks:
        key=check["source"]
        ended=clock(check["finished_at"])
        if key in source_keys and ended<=cutoff and (key not in latest or ended>=latest[key][0]):
            latest[key]=ended,check["status"]
    # Government daily datasets may drift across windows slightly. Weekend
    # coverage is recovered from the next observed successful source check.
    return {key:key in latest and latest[key][1] in SUCCESS and
            cutoff-latest[key][0]<=timedelta(seconds=SOURCE_BY_KEY[key].feed.interval_seconds,hours=2)
            for key in sorted(source_keys)}


def _npa_event(event, cutoff, health):
    key=event["source_key"]
    if not health.get(key) or event["research_eligible"] is not True or not event.get("published_at"):
        return None
    source=SOURCE_BY_KEY[key]
    relation=event.get("relation")
    market,symbol=event["market"],event["symbol"]
    pub=clock(event["published_at"])
    if relation=="direct":
        origin_market,origin_symbol=market,symbol
    elif relation=="supply_chain":
        origin_market,origin_symbol=event.get("origin_market"),event.get("origin_symbol")
    else:
        return None
    if source.kind!=origin_market or not origin_symbol:
        return None
    story=_announcement_key(origin_market,origin_symbol,pub)
    identity=(event["event_id"]==story if relation=="direct" else
              event.get("story_id")==story and event["event_id"]==news_digest([story,market,symbol]))
    received=clock(event["received_at"])
    analyzed=clock(event["analyzed_at"])
    confirmed=clock(event["commit_observed_at"])
    if not identity or not pub<=received<=analyzed<=confirmed<=cutoff:
        return None
    return dict(market=market,symbol=symbol,source_key=key,event_id=event["event_id"],story_id=story,
        received_at=received.isoformat(),available_at=analyzed.isoformat(),confirmed_at=confirmed.isoformat(),
        published_at=pub.isoformat(),research_eligible=True,identity_verified=True,
        novel_information=not event.get("corrected_at") and not event.get("superseded_by"),
        evidence_strength=event.get("evidence_strength"),relation=relation,
        materiality=MATERIALITY.get(event.get("event_impact")),claim_status=event.get("claim_status"),
        direction_score=event.get("direction_score"),input_hash=event.get("input_hash"))


def evidence_snapshot(path,record):
    cutoff=clock(record["data_cutoff"])
    market,symbol=record["market"],record["symbol"]
    base=dict(schema="npa-evidence-v1",market=market,symbol=symbol,as_of=cutoff.isoformat(),
              coverage="unavailable",events=[],source_health={})
    if not path.is_file() or (market,symbol)!=("TWSE","2330"):
        return base
    permitted={key for key,source in SOURCE_BY_KEY.items()
               if source.enabled and source.research and source.kind in {"TWSE","TPEX"}}
    try:
        source=research_snapshot(path,market,symbol,cutoff,days=7,confirmed=True)
        if source["schema"]!="news-intelligence-confirmed-v2":
            return base
        health=_source_health(permitted,source["source_attempts"],cutoff)
        base["source_health"]=health
        if not health.get("twse-announcements"):
            return base
        events=[item for event in source["events"] if (item:=_npa_event(event,cutoff,health)) is not None]
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        return base
    return dict(base,coverage="usable",events=events)


def capture_forecast(work,ledger,record,*,now=None):
    """Run only after CORE's durable write. Importing or settling never backfills."""
    supplied_clock=now
    now=now or datetime.now(timezone.utc)
    original=verified_payload(record["forecast_id"],canonical(record))
    if (ledger not in ledger_paths(work) or original["track"]!="prospective" or
            (original["market"],original["symbol"])!=("TWSE","2330") or
            original.get("publication_mode")=="launch_preopen"):
        return "outside_npa_scope"
    cutoff=clock(original["data_cutoff"])
    generated=clock(original["generated_at"])
    if not cutoff<=generated<=now<cutoff+timedelta(minutes=1):
        return "npa_capture_window_elapsed"
    normalized=_scope_record(original)
    snapshot=evidence_snapshot(Path(work)/"news-intelligence-v1.sqlite3",normalized)
    captured=supplied_clock or datetime.now(timezone.utc)
    # Verify the deadline again after reading the news store.
    if captured>=cutoff+timedelta(minutes=1):
        return "npa_capture_window_elapsed"
    path=store_path(work)
    path.parent.mkdir(parents=True,exist_ok=True)
    with closing(_open(path,writable=True)) as db, db:
        db.executescript(SCHEMA)
        previews={}
        for h in HORIZONS:
            key=fingerprint(scope(normalized,h))
            fitted=db.execute("SELECT payload,sha256 FROM report WHERE scope_key=? AND fitted=1",(key,)).fetchone()
            try:
                report=_checked(*fitted) if fitted else None
            except (ValueError,TypeError):
                report=None
            previews[h]=research_preview(normalized,snapshot,h,report=report)
        try:
            signal=news_signal(normalized,snapshot)
            features={"positive":signal.positive,"negative":signal.negative,"stories":signal.stories}
        except (ValueError, KeyError, TypeError, OverflowError):
            features=None
        payload=dict(evidence=snapshot,evidence_sha256=fingerprint(snapshot),features=features,previews=previews,
                     forecast_id=original["forecast_id"],target_session=original["target_session"],
                     scopes={h:scope(normalized,h) for h in HORIZONS},captured_at=captured.isoformat())
        db.execute("INSERT OR IGNORE INTO capture VALUES(?,?,?,?,?)",
                   (original["forecast_id"],ledger,captured.isoformat(),canonical(payload),fingerprint(payload)))
    return "npa_recorded"


def try_capture_forecast(work,ledger,record):
    """Failure or lack of news never changes the forecast returned to its caller."""
    try:
        return capture_forecast(work,ledger,record)
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, OverflowError):
        return "npa_record_unavailable"


def _mature_outcome(result, now):
    seen=result.get("settled_at")
    if not seen or not clock(seen)<=now:
        return False
    return bool(SHA.fullmatch(result.get("sources_sha256") or ""))


def reconcile(work, *, now):
    """Join only already captured forecasts to authoritative immutable outcomes."""
    path=store_path(work)
    if not path.is_file():
        return dict(status="waiting_for_forecasts",captured=0,pairs=0,fitted=0)
    with closing(_open(path)) as db, db:
        db.execute("BEGIN")
        rows=db.execute("""SELECT forecast_id,ledger,payload,sha256 FROM capture
            WHERE json_type(payload,'$.previews."3".win_probability') IN ('real','integer')
               OR json_type(payload,'$.previews."5".win_probability') IN ('real','integer')
            ORDER BY captured_at,forecast_id""").fetchall()
        existing={(r[0],r[1]):r[2:] for r in db.execute("SELECT forecast_id,horizon,payload,sha256 FROM outcome")}
        fitted={r[0] for r in db.execute("SELECT scope_key FROM report WHERE fitted=1")}
    ids=defaultdict(list)
    for ident,ledger,*_ in rows:
        if ledger in ledger_paths(work):
            ids[ledger].append(ident)
    by_id={}
    for ledger, identifiers in ids.items():
        source=ForecastRegistry(ledger_paths(work)[ledger])
        by_id.update({(ledger,row["forecast_id"]):row for row in source.by_ids(identifiers)})

    pairs=defaultdict(list)
    sessions=defaultdict(set)
    new=[]
    rejected=0
    for ident,ledger,body,sha in rows:
        source=by_id.get((ledger,ident))
        if not source:
            continue
        record=_scope_record(source)
        capture=_checked(body,sha)
        snapshot=capture["evidence"]
        if (capture["forecast_id"]!=ident or capture["evidence_sha256"]!=fingerprint(snapshot)
                or clock(capture["captured_at"])>=clock(record["data_cutoff"])+timedelta(minutes=1)
                or clock(capture["captured_at"])<clock(record["generated_at"])):
            raise ValueError("NPA evidence no longer matches authoritative forecast")
        observed=record.get("settlements",{})
        for h,result in observed.items():
            if not _mature_outcome(result,now):
                continue
            if (ident,h) not in existing:
                new.append((ident,h,canonical(result),fingerprint(result)))
            elif _checked(*existing[(ident,h)])!=result:
                raise ValueError("NPA settlement evidence mismatch")
        for h in HORIZONS:
            base=probability(record,h)
            key=fingerprint(scope(record,h))
            if base!=capture["previews"][h]["win_probability"] or tuple(capture["scopes"][h])!=scope(record,h):
                raise ValueError("Original probability or scope changed")
            if base is None or record["data_quality_status"]!="inputs_verified":
                continue
            sessions[key].add(date.fromisoformat(record["target_session"]))
            if h not in observed or not _mature_outcome(observed[h],now):
                continue
            try:
                pairs[key].append(matched_pair(record,snapshot,h,as_of=now))
            except (ValueError,TypeError,KeyError):
                rejected+=1

    reports=[]
    scope_labels={fingerprint(tuple(value)):value for _,_,body,_ in rows
                  for value in json.loads(body)["scopes"].values()}
    for key, dates in sessions.items():
        if key in fitted:
            continue
        observed_days=sorted(dates)
        # Freeze the split rule on forecast observations, independent of labels.
        validation_start=observed_days[70] if len(observed_days)>70 else None
        if validation_start is None:
            result={"status":"insufficient_pairs","coefficients":None,"pairs":len(pairs[key]),
                    "validation_start":None}
        else:
            result=evaluate(pairs[key],validation_start=validation_start,as_of=now)
        result.update(scope=scope_labels[key],observed_days=len(observed_days),
                      validation_start=validation_start.isoformat() if validation_start else None,
                      reviewed_at=now.isoformat())
        reports.append((key,canonical(result),fingerprint(result),int(result["status"]=="research_only")))
    with closing(_open(path,writable=True)) as db, db:
        db.executemany("INSERT OR IGNORE INTO outcome VALUES(?,?,?,?)",new)
        db.executemany("INSERT OR IGNORE INTO report(scope_key,payload,sha256,fitted) VALUES(?,?,?,?)",reports)
    return dict(status="reconciled",captured=len(rows),new_outcomes=len(new),pairs=sum(map(len,pairs.values())),
                rejected_labels=rejected,fitted=sum(row[3] for row in reports))


def study_status(path):
    """Allowlisted aggregate portal payload; no private titles, raw rows or IDs."""
    if not path.is_file():
        return dict(status="waiting_for_forecasts",forecasts=0,settled_3=0,settled_5=0,models=[])
    with closing(_open(path)) as db, db:
        db.execute("BEGIN")
        counts=dict(db.execute("SELECT horizon,count(*) FROM outcome WHERE horizon IN ('3','5') GROUP BY horizon"))
        total=db.execute("SELECT count(*) FROM capture").fetchone()[0]
        live=db.execute("""SELECT json_extract(payload,'$.target_session'), captured_at,
                    json_extract(payload,'$.evidence.coverage') FROM capture ORDER BY captured_at DESC LIMIT 1""").fetchone()
        preview=db.execute("""SELECT payload,sha256 FROM capture WHERE
            json_type(payload,'$.previews."3".candidate_win_probability') IN ('real','integer')
            OR json_type(payload,'$.previews."5".candidate_win_probability') IN ('real','integer')
            ORDER BY captured_at DESC LIMIT 1""").fetchone()
        candidate=None
        if preview:
            item=_checked(*preview)
            candidate=dict(session=item["target_session"],captured_at=item["captured_at"],
                           probabilities={h:item["previews"][h]["candidate_win_probability"] for h in HORIZONS})
        models=[]
        reports=db.execute("""SELECT r.payload,r.sha256 FROM report r
            WHERE r.id IN (SELECT coalesce(max(CASE WHEN fitted=1 THEN id END),max(id))
                           FROM report GROUP BY scope_key) ORDER BY scope_key""")
        for row in reports:
            result=_checked(*row)
            fields=("scope","status","pairs","counts","observed_days","validation_start",
                    "active_news_validation","all_validation","coefficients")
            details={field:result.get(field) for field in fields}
            # Research page needs cohort labels, not internal model fingerprints.
            details["scope"]=details["scope"][2:5]
            models.append(details)
    return dict(status="collecting" if total else "waiting_for_forecasts",forecasts=total,
                settled_3=counts.get("3",0),settled_5=counts.get("5",0),models=models,candidate=candidate,
                latest={"session":live[0],"captured_at":live[1],"coverage":live[2]} if live else None)
