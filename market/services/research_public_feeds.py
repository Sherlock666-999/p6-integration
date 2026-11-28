"""Atomic public-feed revisions, bounded source scheduling and existing research job leases."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
import sqlite3

from market.providers.open_data import ProviderFailure
from market.providers.research_official import SOURCES
from market.services.research_price_store import ResearchPriceStore, _utc


SCHEMA = """
CREATE TABLE IF NOT EXISTS research_public_observation (
    id INTEGER PRIMARY KEY,source_key TEXT NOT NULL,event_key TEXT NOT NULL,
    revision TEXT NOT NULL,available_at TEXT NOT NULL,payload_json TEXT NOT NULL,payload_sha256 TEXT NOT NULL,
    UNIQUE(source_key,event_key,revision)
);
CREATE TABLE IF NOT EXISTS research_public_feed (
    id INTEGER PRIMARY KEY,source_key TEXT NOT NULL,fetched_at TEXT NOT NULL,
    response_sha256 TEXT NOT NULL,members_json TEXT NOT NULL,members_sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS research_public_feed_state (
    source_key TEXT PRIMARY KEY,next_attempt_at TEXT NOT NULL,last_success_at TEXT,
    error_code TEXT,failure_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_public_observation_asof
ON research_public_observation(source_key,event_key,available_at);
"""


def encoded(value):
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return text, hashlib.sha256(text.encode()).hexdigest()


class ResearchPublicFeedStore(ResearchPriceStore):
    def initialize(self):
        super().initialize()
        with self._connect("rw") as connection:
            connection.executescript(SCHEMA)

    @staticmethod
    def _lease(connection, source_key, token, now):
        row = connection.execute("SELECT token,expires_at FROM research_job_lease WHERE job_key=?",
                                 ("official-feed:"+source_key,)).fetchone()
        if row is None or row[0] != token or row[1] <= _utc(now):
            raise ValueError("official feed lease expired or changed")

    def reserve(self, source_key, *, token, now):
        with self._connect("rw") as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._lease(connection, source_key, token, now)
            prior = connection.execute("SELECT next_attempt_at FROM research_public_feed_state WHERE source_key=?", (source_key,)).fetchone()
            if prior and prior[0] > _utc(now):
                return prior[0]
            connection.execute("""INSERT INTO research_public_feed_state(source_key,next_attempt_at) VALUES(?,?)
                ON CONFLICT(source_key) DO UPDATE SET next_attempt_at=excluded.next_attempt_at""",
                (source_key, _utc(now+timedelta(hours=12))))
        return None

    def commit_feed(self, source_key, result, *, token, committed_at=None, run_id=None, request_count=1):
        now = result["fetched_at"]
        committed_at = committed_at or now
        if committed_at < now:
            raise ValueError("official commit precedes observation")
        if re.fullmatch("[a-f0-9]{64}", result["response_sha256"]) is None:
            raise ValueError("official response SHA-256 is required")
        if type(request_count) is not int or request_count not in {0,1}:
            raise ValueError('Official request count must be exact')
        if request_count==0 and (source_key!='tpex_daily_quotes' or result.get('acquisition_kind')!='offline_reparse'
                or result.get('receipt_sha256')!=result['response_sha256'] or result.get('http_status') is not None):
            raise ValueError('Zero-request commits require an explicit retained receipt')
        inserted, members = 0, []
        with self._connect("rw") as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._lease(connection, source_key, token, committed_at)
            if SOURCES[source_key]['kind']=='daily_security_quotes':
                latest_day=connection.execute("SELECT MAX(json_extract(payload_json,'$.trade_date')) FROM research_public_observation WHERE source_key=?",(source_key,)).fetchone()[0]
                if latest_day and any(payload.get('trade_date','')<latest_day for payload in result['rows']):
                    raise ValueError('Official latest feed cannot roll back its trading date')
            if request_count==0:
                original=connection.execute('SELECT job_key,status,finished_at,result_json FROM research_job_run WHERE run_id=?',
                    (result.get('original_failed_run_id'),)).fetchone()
                if (original is None or original[0]!='official-feed:'+source_key or original[1]!='failed'
                        or original[2] is None or original[2]>_utc(now)
                        or json.loads(original[3]).get('error_code')!='OFFICIAL_SOURCE_FORMAT_CHANGED'):
                    raise ValueError('Original format-failed acquisition run required')
            for payload in result["rows"]:
                if payload["source_key"] != source_key or payload["source"] != SOURCES[source_key]["url"]:
                    raise ValueError("official observation source mismatch")
                text, digest = encoded(payload)
                prior = connection.execute("""SELECT id,revision,payload_sha256 FROM research_public_observation
                    WHERE source_key=? AND event_key=? ORDER BY available_at DESC,id DESC LIMIT 1""",
                    (source_key, payload["event_key"])).fetchone()
                if prior and prior[2] == digest:
                    members.append(prior[0])
                    continue
                revision = digest+("."+hashlib.sha256(prior[1].encode()).hexdigest() if prior else "")
                cursor = connection.execute("""INSERT INTO research_public_observation
                    (source_key,event_key,revision,available_at,payload_json,payload_sha256) VALUES(?,?,?,?,?,?)""",
                    (source_key, payload["event_key"], revision, _utc(now), text, digest))
                members.append(cursor.lastrowid)
                inserted += 1
            member_text, member_sha = encoded(members)
            connection.execute("""INSERT INTO research_public_feed
                (source_key,fetched_at,response_sha256,members_json,members_sha256) VALUES(?,?,?,?,?)""",
                (source_key, _utc(now), result["response_sha256"], member_text, member_sha))
            next_attempt=_utc(now+timedelta(hours=12))
            if request_count==0:
                prior_due=connection.execute('SELECT next_attempt_at FROM research_public_feed_state WHERE source_key=?',(source_key,)).fetchone()
                if prior_due:next_attempt=max(next_attempt,prior_due[0])
            connection.execute("""UPDATE research_public_feed_state SET last_success_at=?,error_code=NULL,
                failure_count=0,next_attempt_at=? WHERE source_key=?""",
                (_utc(now), next_attempt, source_key))
            if run_id is not None:
                outcome={
                    "source_key": source_key, "status": "committed", "requests": request_count,
                    "inserted": inserted, "rows": len(result["rows"]), "response_sha256": result["response_sha256"],
                    "http_status": result["http_status"], "fetched_at": _utc(now)}
                if request_count==0:
                    outcome.update(acquisition_kind='offline_reparse',receipt_sha256=result['receipt_sha256'],
                        original_failed_run_id=result['original_failed_run_id'],parser_version=result['parser_version'])
                self._finish_run(connection, run_id, committed_at, outcome)
        return inserted

    def failure(self, source_key, error, *, token, now, run_id=None):
        with self._connect("rw") as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._lease(connection, source_key, token, now)
            count = connection.execute("SELECT failure_count FROM research_public_feed_state WHERE source_key=?", (source_key,)).fetchone()[0]+1
            delay = max(min(1800*2**min(count-1,6), 86400), error.retry_after_seconds or 0)
            connection.execute("""UPDATE research_public_feed_state SET failure_count=?,error_code=?,next_attempt_at=?
                WHERE source_key=?""", (count, error.code, _utc(now+timedelta(seconds=delay)), source_key))
            if run_id is not None:
                self._finish_run(connection, run_id, now, {"source_key": source_key, "status": "failed",
                                 "requests": 1, "error_code": error.code})

    def observations_as_of(self, *, source_key, prediction_at, latest_members_only=False):
        cutoff = _utc(prediction_at)
        with self._connect("ro") as connection:
            connection.execute("BEGIN")
            members = None
            if latest_members_only:
                batch = connection.execute("""SELECT members_json,members_sha256 FROM research_public_feed
                    WHERE source_key=? AND fetched_at<=? ORDER BY fetched_at DESC,id DESC LIMIT 1""", (source_key,cutoff)).fetchone()
                if batch is None:
                    return []
                if hashlib.sha256(batch[0].encode()).hexdigest() != batch[1]:
                    raise ValueError("official feed membership integrity failure")
                members = set(json.loads(batch[0]))
            rows = connection.execute("""SELECT id,available_at,revision,payload_json,payload_sha256 FROM (
                SELECT *,ROW_NUMBER() OVER(PARTITION BY event_key ORDER BY available_at DESC,id DESC) AS rank
                FROM research_public_observation WHERE source_key=? AND available_at<=?
                ) WHERE rank=1 ORDER BY event_key""",(source_key,cutoff)).fetchall()
        output = []
        for row in rows:
            if members is not None and row[0] not in members:
                continue
            if hashlib.sha256(row[3].encode()).hexdigest() != row[4]:
                raise ValueError("official observation integrity failure")
            output.append({**json.loads(row[3]), "available_at": row[1], "first_seen_at": row[1], "revision": row[2]})
        return output

    def observations_for_events(self, *, source_key, event_keys, prediction_at, require_committed=False):
        """Bounded exact-event lookup, including older retained daily batches.

        This does not fetch, reparse or change the latest-feed cursor.
        """
        if (source_key not in SOURCES or not isinstance(event_keys,(tuple,list))
                or not 1<=len(event_keys)<=21 or len(set(event_keys))!=len(event_keys)
                or any(not isinstance(key,str) or len(key)>64 or not key for key in event_keys)):
            raise ValueError('At most 21 distinct official event keys required')
        placeholders=','.join('?' for _ in event_keys)
        results = []
        cutoff = _utc(prediction_at)
        proof_columns = proof_joins = proof_order = ''
        proof_args = ()
        if require_committed:
            # A later receipt must not hide a revision already known at cutoff.
            proof_columns = ',f.response_sha256,j.finished_at,f.members_json,f.members_sha256'
            proof_joins = """JOIN research_public_feed f ON f.source_key=o.source_key AND f.fetched_at=o.available_at
                JOIN research_job_run j ON j.job_key='official-feed:'||f.source_key AND j.status='committed'
                AND j.finished_at BETWEEN f.fetched_at AND ?
                AND json_extract(j.result_json,'$.response_sha256')=f.response_sha256
                AND json_extract(j.result_json,'$.fetched_at')=f.fetched_at
                AND json_extract(j.result_json,'$.requests')=1 AND json_extract(j.result_json,'$.http_status')=200"""
            proof_order = ',j.finished_at,j.rowid'
            proof_args = (cutoff,)
        with self._connect('ro') as connection:
            rows=connection.execute(f"""SELECT * FROM (
                SELECT o.id,o.event_key,o.available_at,o.revision,o.payload_json,o.payload_sha256{proof_columns},
                    ROW_NUMBER() OVER(PARTITION BY o.event_key ORDER BY o.available_at DESC,o.id DESC{proof_order}) AS pick
                FROM research_public_observation o {proof_joins} WHERE o.source_key=? AND o.available_at<=?
                AND o.event_key IN ({placeholders})
                ) WHERE pick=1 ORDER BY event_key""",(*proof_args,source_key,cutoff,*event_keys)).fetchall()
            for row_id,event,available,revision,raw,digest,*proof_and_rank in rows:
                if hashlib.sha256(raw.encode()).hexdigest()!=digest:
                    raise ValueError('Official event integrity failure')
                payload=json.loads(raw)
                if payload['event_key']!=event or payload['source_key']!=source_key or payload['source']!=SOURCES[source_key]['url']:
                    raise ValueError('Official event identity mismatch')
                if require_committed:
                    response_sha, committed, members, member_sha, _ = proof_and_rank
                    if (re.fullmatch('[a-f0-9]{64}',response_sha) is None
                            or hashlib.sha256(members.encode()).hexdigest()!=member_sha
                            or row_id not in json.loads(members)):
                        raise ValueError('Official event does not match its response receipt')
                    payload.update(response_sha256=response_sha,committed_at=committed)
                results.append(dict(payload,available_at=available,first_seen_at=available,revision=revision))
        return results

    def status(self):
        with self._connect("ro") as connection:
            connection.row_factory = sqlite3.Row
            return [dict(row) for row in connection.execute("SELECT * FROM research_public_feed_state ORDER BY source_key")]

    def last_success_summary(self,source_key):
        with self._connect('ro') as connection:
            row=connection.execute("SELECT result_json FROM research_job_run WHERE job_key=? AND status='committed' ORDER BY finished_at DESC,rowid DESC LIMIT 1",
                ('official-feed:'+source_key,)).fetchone()
        if row is None:return None
        result=json.loads(row[0])
        return dict(acquisition_kind=result.get('acquisition_kind','network_fetch'),
            requests=result['requests'],available_at=result['fetched_at'],response_sha256=result['response_sha256'])


def sync_official_feed(store, *, source_key, provider, clock=lambda: datetime.now(timezone.utc)):
    if source_key not in SOURCES:
        raise ValueError("official feed source is not reviewed")
    job = "official-feed:"+source_key
    token = store.claim_job(job, now=clock(), seconds=120)
    if token is None:
        return {"source_key": source_key, "status": "busy", "requests": 0}
    run = None
    try:
        deferred = store.reserve(source_key, token=token, now=clock())
        if deferred:
            return {"source_key": source_key, "status": "not_due", "requests": 0, "next_attempt_at": deferred}
        run = store.start_run(job, {"source_key": source_key, **SOURCES[source_key], "request_budget": 1}, now=clock(), lease_token=token)
        try:
            started = clock()
            result = provider.fetch(source_key, clock=clock)
            if not started <= result["fetched_at"] <= clock():
                raise ValueError("official source observation time is outside this attempt")
            inserted = store.commit_feed(source_key, result, token=token, committed_at=clock(), run_id=run)
            outcome = {"source_key": source_key, "status": "committed", "requests": 1,
                       "inserted": inserted, "rows": len(result["rows"]), "response_sha256": result["response_sha256"],
                       "http_status": result["http_status"], "fetched_at": _utc(result["fetched_at"])}
        except ProviderFailure as error:
            store.failure(source_key, error, token=token, now=clock(), run_id=run)
            outcome = {"source_key": source_key, "status": "failed", "requests": 1, "error_code": error.code}
        except Exception:
            store.finish_run(run, now=clock(), result={"status": "failed", "error_code": "OFFICIAL_PROCESSING_FAILED"})
            raise
        return {**outcome, "run_id": run}
    finally:
        store.release_job(job, token)


def official_input_readiness(store, *, prediction_at):
    """Read current evidence without treating notices or close-only indices as labels."""
    output = []
    for key, source in SOURCES.items():
        benchmark = source["kind"] == "benchmark_close"
        daily = source["kind"] == "daily_security_quotes"
        rows = store.observations_as_of(source_key=key, prediction_at=prediction_at,
                                        latest_members_only=not benchmark)
        monthly = source["kind"] == "monthly_revenue_yoy"
        date_field = "trade_date" if benchmark or daily else "period_end" if monthly else "effective_date"
        dates = [row[date_field] for row in rows]
        output.append({"source_key": key, "exchange": source["exchange"], "kind": source["kind"],
            "known_rows": len(rows), "first_date": min(dates, default=None), "last_date": max(dates, default=None),
            "source_cutoff": max((row["available_at"] for row in rows), default=None),
            "label_input_status": "blocked_data", "usable_for_labels": False,
            "missing_reason": ("daily_quotes_require_ordinary_filter_actions_execution_and_benchmark_evidence" if daily else
                (("official_benchmark_has_no_open_levels" if rows else "no_known_benchmark_rows")
                if benchmark else "monthly_revenue_feature_only" if monthly
                else "forecast_or_reference_is_not_complete_corporate_action_history")),
            "dataset": source["dataset"], "source": source["url"]})
    return {"as_of": _utc(prediction_at), "feeds": output,
            "tpex_benchmark_status": "blocked_license_verification",
            "note": "No missing opening level, completed action, or coverage certificate is synthesized."}
