"""Bind confirmed V2 news to immutable CORE forecasts in a private study ledger."""
from collections import defaultdict
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sqlite3

from market.services.company_announcements import _announcement_key
from market.services.bls_research_facts import SERIES
from market.services.core_research_windows import TAIPEI
from market.services.fed_policy_facts import METRIC as FED_METRIC, SOURCE_KEY as FOMC_KEY
from market.services.news_intelligence import digest as news_digest, research_snapshot
from market.services.news_intelligence_sources import SOURCES
from market.services.news_probability_adjustment import (
    STRUCTURED_FEATURE_CONTRACT, TSMC_REVENUE_METRIC, Signal, clock, evaluate, evidence_scope,
    finite, fingerprint, matched_pair, news_signal, probability, research_preview,
)
from market.services.probabilistic_registry import ForecastRegistry, canonical, verified_payload
from market.services.research_calendar import ResearchCalendarStore, validate_calendar_supplements
from market.services.npa_prospective import fit_once, sample_counts, score_forward
from market.services import npa_historical_shadow as shadow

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
CREATE TABLE IF NOT EXISTS prospective_freeze (
  scope_key TEXT PRIMARY KEY, payload TEXT NOT NULL, sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS prospective_validation (
  scope_key TEXT PRIMARY KEY REFERENCES prospective_freeze(scope_key), payload TEXT NOT NULL, sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS historical_shadow_match (
  forecast_id TEXT NOT NULL REFERENCES capture(forecast_id), horizon TEXT NOT NULL,
  session TEXT NOT NULL, won INTEGER NOT NULL CHECK(won IN (0,1)),
  PRIMARY KEY(forecast_id,horizon)
);
CREATE TRIGGER IF NOT EXISTS historical_shadow_no_update BEFORE UPDATE ON historical_shadow_match
BEGIN SELECT RAISE(ABORT,'immutable historical shadow match'); END;
CREATE TRIGGER IF NOT EXISTS historical_shadow_no_delete BEFORE DELETE ON historical_shadow_match
BEGIN SELECT RAISE(ABORT,'immutable historical shadow match'); END;
CREATE TRIGGER IF NOT EXISTS npa_freeze_no_update BEFORE UPDATE ON prospective_freeze
BEGIN SELECT RAISE(ABORT,'immutable NPA freeze'); END;
CREATE TRIGGER IF NOT EXISTS npa_freeze_no_delete BEFORE DELETE ON prospective_freeze
BEGIN SELECT RAISE(ABORT,'immutable NPA freeze'); END;
CREATE TRIGGER IF NOT EXISTS npa_validation_no_update BEFORE UPDATE ON prospective_validation
BEGIN SELECT RAISE(ABORT,'immutable NPA validation'); END;
CREATE TRIGGER IF NOT EXISTS npa_validation_no_delete BEFORE DELETE ON prospective_validation
BEGIN SELECT RAISE(ABORT,'immutable NPA validation'); END;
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
    base=dict(schema="npa-evidence-v1",feature_contract=STRUCTURED_FEATURE_CONTRACT,
              market=market,symbol=symbol,as_of=cutoff.isoformat(),
              coverage="unavailable",events=[],macro=[],source_health={})
    if not path.is_file() or (market,symbol)!=("TWSE","2330"):
        return base
    permitted={key for key,source in SOURCE_BY_KEY.items()
               if source.enabled and source.research and source.kind in {
                   "TWSE","TPEX","bls_public_series","fed_fomc","monthly_revenue"}}
    try:
        source=research_snapshot(path,market,symbol,cutoff,days=7,confirmed=True)
        if source["schema"]!="news-intelligence-confirmed-v2":
            return base
        health=_source_health(permitted,source["source_attempts"],cutoff)
        base["source_health"]=health
        events=[item for event in source["events"] if (item:=_npa_event(event,cutoff,health)) is not None]
        macro=[]
        for event in source["events"]:
            key=event["source_key"]
            if key=="twse-monthly-revenue" and health.get(key):
                facts=event.get("facts") or {}
                proof=event.get("financial_fact_proof") or {}
                period=facts.get("period_end")
                raw=facts.get("month_yoy_pct")
                if raw is None or not period or event.get("corrected_at") or event.get("superseded_by"):
                    continue
                observed=clock(event["first_seen_at"])
                analyzed=clock(event["analyzed_at"])
                confirmed=clock(event["commit_observed_at"])
                value=float(raw)
                if (event.get("published_at") is None and (event["market"],event["symbol"])==("TWSE","2330")
                        and event.get("claim_status")=="reported" and event["research_eligible"] is True
                        and proof.get("month_yoy_pct")=={
                            "source_field":"營業收入-去年同月增減(%)","unit":"percent_yoy"}
                        and event["event_id"]==news_digest([market,symbol,"revenue",period])
                        and 0<(observed.astimezone(TAIPEI).date()-date.fromisoformat(period)).days<=15
                        and observed<=analyzed<=confirmed<=cutoff and finite(value) and -100<=value<=500):
                    macro.append(dict(metric=TSMC_REVENUE_METRIC,value=value,reference_period=period,
                        story_id=event["event_id"],received_at=observed.isoformat(),confirmed_at=confirmed.isoformat(),
                        input_hash=event["input_hash"],source_key=key))
                continue
            if key==FOMC_KEY and health.get(key):
                facts=event.get("facts") or {}
                period=facts.get("reference_period")
                released=clock(event["published_at"])
                received=clock(event["received_at"])
                analyzed=clock(event["analyzed_at"])
                confirmed=clock(event["commit_observed_at"])
                if (facts.get("metric")==FED_METRIC and facts.get("source")==FOMC_KEY
                        and period==released.strftime("%Y%m%d") and finite(facts.get("value"))
                        and -200<=facts["value"]<=200 and event["research_eligible"] is True
                        and released<=received<=analyzed<=confirmed<=cutoff
                        and event["event_id"]==news_digest([key,period])
                        and event.get("claim_status")=="reported" and not event.get("corrected_at")):
                    macro.append(dict(metric=FED_METRIC,value=facts["value"],reference_period=period,
                        story_id=event["event_id"],published_at=released.isoformat(),received_at=received.isoformat(),
                        confirmed_at=confirmed.isoformat(),input_hash=event["input_hash"],source_key=key))
                continue
            if key not in SERIES or not health.get(key):
                continue
            facts=event.get("facts") or {}
            series,metric,_=SERIES[key]
            confirmed=clock(event["commit_observed_at"])
            received=clock(event["received_at"])
            if (facts.get("series_id")!=series or facts.get("metric")!=metric
                    or event["event_id"]!=news_digest([series,facts["reference_period"]])
                    or facts.get("release_clock")!="not_provided_by_series_api"
                    or not received<=confirmed<=cutoff):
                continue
            macro.append(dict(metric=metric,value=facts["value"],reference_period=facts["reference_period"],
                story_id=event["event_id"],received_at=received.isoformat(),confirmed_at=confirmed.isoformat(),
                input_hash=event["input_hash"],source_key=key))
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        return base
    # Preserve the baseline fallback when there is no trustworthy source.
    # An unrelated outage must not erase a confirmed observation from another
    # rights-reviewed source in this research-only snapshot.
    if not health.get("twse-announcements") and not (events or macro):
        return base
    return dict(base,coverage="usable",events=events,macro=macro)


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
            key=fingerprint(evidence_scope(normalized,h,snapshot))
            fitted=db.execute("SELECT payload,sha256 FROM prospective_freeze WHERE scope_key=?",(key,)).fetchone()
            try:
                report=_checked(*fitted) if fitted else None
            except (ValueError,TypeError):
                report=None
            previews[h]=research_preview(normalized,snapshot,h,report=report)
        try:
            signal=news_signal(normalized,snapshot)
            features={"positive":signal.positive,"negative":signal.negative,"stories":signal.stories,"macro":signal.macro}
        except (ValueError, KeyError, TypeError, OverflowError):
            features=None
            signal=None
        try:
            historical=shadow.capture(work,ledger,normalized,signal,captured)
        except (ValueError,KeyError,TypeError,OverflowError):
            historical={}
        payload=dict(evidence=snapshot,evidence_sha256=fingerprint(snapshot),features=features,previews=previews,
                     forecast_id=original["forecast_id"],target_session=original["target_session"],
                     scopes={h:evidence_scope(normalized,h,snapshot) for h in HORIZONS},captured_at=captured.isoformat())
        if historical:
            payload["historical_shadow"]=historical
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


def _calendar_sessions(work,first,last,now):
    path=Path(work)/"v3-calendar-observations.sqlite3"
    if not path.is_file() or path.is_symlink():
        return {},[]
    store=ResearchCalendarStore(path)
    days={}
    segment=index=0
    evidence=[]
    try:
        while first<=last:
            end=min(last,first.replace(month=12,day=31))
            result=store.sessions_as_of(exchange="TWSE",since=first,until=end,prediction_at=now)
            if result["status"]!="available":
                segment+=1
                index=0
            else:
                for source in result["sources"]:
                    validate_calendar_supplements(source,as_of=now)
                for day in result["sessions"]:
                    days[day]=(segment,index)
                    index+=1
                evidence.extend(result["sources"])
            first=end+timedelta(days=1)
    except (OSError,ValueError,sqlite3.Error):
        return {},[]
    return days,evidence


def _calendar_matched(pairs,calendar):
    rows=[]
    for row in pairs:
        start,end=calendar.get(row.session),calendar.get(row.exit_session)
        if start and end and start[0]==end[0] and end[1]-start[1]==int(row.scope[4])-1:
            rows.append(row)
    return rows


def reconcile(work, *, now, fitted_clock=None):
    """Join only already captured forecasts to authoritative immutable outcomes."""
    path=store_path(work)
    if not path.is_file():
        return dict(status="waiting_for_forecasts",captured=0,pairs=0,fitted=0)
    fitted_clock=fitted_clock or (lambda:datetime.now(timezone.utc))
    with closing(_open(path,writable=True)) as db, db:
        db.executescript(SCHEMA)
        rows=db.execute("""SELECT forecast_id,ledger,payload,sha256 FROM capture
            WHERE json_type(payload,'$.previews."3".win_probability') IN ('real','integer')
               OR json_type(payload,'$.previews."5".win_probability') IN ('real','integer')
            ORDER BY captured_at,forecast_id""").fetchall()
        existing={(r[0],r[1]):r[2:] for r in db.execute("SELECT forecast_id,horizon,payload,sha256 FROM outcome")}
        fitted={key:_checked(body,sha) for key,body,sha in db.execute("SELECT scope_key,payload,sha256 FROM prospective_freeze")}
        completed={r[0] for r in db.execute("SELECT scope_key FROM prospective_validation")}
        shadow_existing=set(db.execute("SELECT forecast_id,horizon FROM historical_shadow_match"))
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
    previews=defaultdict(dict)
    scope_labels={}
    new=[]
    rejected=0
    historical_pairs={}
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
            scoped=evidence_scope(record,h,snapshot)
            key=fingerprint(scoped)
            if base!=capture["previews"][h]["win_probability"] or tuple(capture["scopes"][h])!=scoped:
                raise ValueError("Original probability or scope changed")
            if base is None or record["data_quality_status"]!="inputs_verified":
                continue
            sessions[key].add(date.fromisoformat(record["target_session"]))
            scope_labels[key]=scoped
            if h not in observed or not _mature_outcome(observed[h],now):
                continue
            if (ident,h) not in shadow_existing and any(
                entry.get(h,{}).get("core")==base for entry in capture.get("historical_shadow",{}).values()
            ):
                try:
                    neutral=Signal(0.0,0.0,(),capture["evidence_sha256"])
                    historical_pairs[ident,h]=matched_pair(record,snapshot,h,as_of=now,verified_signal=neutral)
                except (ValueError,TypeError,KeyError):
                    pass
            try:
                pairs[key].append(matched_pair(record,snapshot,h,as_of=now))
                previews[key][ident]=capture["previews"][h]
            except (ValueError,TypeError,KeyError):
                rejected+=1

    reports=[]
    freezes=[]
    validations=[]
    all_pairs=[row for group in pairs.values() for row in group]
    calendar_pairs=[*all_pairs,*historical_pairs.values()]
    calendar,evidence=(_calendar_sessions(work,min(row.session for row in calendar_pairs),
                                        max(row.exit_session for row in calendar_pairs),now) if calendar_pairs else ({},[]))
    shadow_matched=[(row.forecast_id,row.scope[4],row.session.isoformat(),row.outcome)
                    for row in _calendar_matched(historical_pairs.values(),calendar)]
    for key, dates in sessions.items():
        if key in completed:
            continue
        accepted=_calendar_matched(pairs[key],calendar)
        if key in fitted:
            result=score_forward(fitted[key],accepted,previews[key])
            result["train_counts"]=fitted[key]["train_counts"]
            if result["status"]!="waiting_for_forward_validation":
                validations.append((key,canonical(result),fingerprint(result)))
        else:
            freeze=fit_once(accepted,as_of=now,fitted_clock=fitted_clock,calendar_proof=evidence)
            if freeze:
                freezes.append((key,canonical(freeze),fingerprint(freeze)))
            result=dict(status="waiting_for_forward_validation" if freeze else "insufficient_pairs",
                        pairs=len(accepted),counts={"days":0,"news_days":0,"both_outcomes":False},
                        train_counts=sample_counts(accepted),
                        calendar_excluded=len(pairs[key])-len(accepted),
                        frozen_at=freeze["as_of"] if freeze else None)
        result.update(scope=scope_labels[key],observed_days=len(dates),reviewed_at=now.isoformat())
        reports.append((key,canonical(result),fingerprint(result),0))
    with closing(_open(path,writable=True)) as db, db:
        db.executemany("INSERT OR IGNORE INTO outcome VALUES(?,?,?,?)",new)
        db.executemany("INSERT OR IGNORE INTO prospective_freeze VALUES(?,?,?)",freezes)
        db.executemany("INSERT OR IGNORE INTO prospective_validation VALUES(?,?,?)",validations)
        db.executemany("INSERT OR IGNORE INTO historical_shadow_match VALUES(?,?,?,?)",shadow_matched)
        db.executemany("INSERT OR IGNORE INTO report(scope_key,payload,sha256,fitted) VALUES(?,?,?,?)",reports)
    return dict(status="reconciled",captured=len(rows),new_outcomes=len(new),pairs=len(_calendar_matched(all_pairs,calendar)),
                rejected_labels=rejected,fitted=len(freezes),validated=len(validations),historical_shadow_matched=len(shadow_matched))


def study_status(path):
    """Allowlisted aggregate portal payload; no private titles, raw rows or IDs."""
    work=path.parent.parent
    if not path.is_file():
        return dict(status="waiting_for_forecasts",forecasts=0,settled_3=0,settled_5=0,models=[],
                    historical_shadow=shadow.status(work))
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
        reports=db.execute("""SELECT r.payload,r.sha256 FROM report r WHERE r.fitted=0
            AND r.id IN (SELECT max(id) FROM report WHERE fitted=0 GROUP BY scope_key) ORDER BY scope_key""")
        for row in reports:
            result=_checked(*row)
            fields=("scope","status","pairs","counts","train_counts","calendar_excluded","frozen_at",
                    "observed_days","validation_start",
                    "active_news_validation","all_validation","coefficients")
            details={field:result.get(field) for field in fields}
            # Research page needs cohort labels, not internal model fingerprints.
            details["scope"]=details["scope"][2:5]
            models.append(details)
        historical=shadow.status(work,db)
    return dict(status="collecting" if total else "waiting_for_forecasts",forecasts=total,
                settled_3=counts.get("3",0),settled_5=counts.get("5",0),models=models,candidate=candidate,
                historical_shadow=historical,
                latest={"session":live[0],"captured_at":live[1],"coverage":live[2]} if live else None)
