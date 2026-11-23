"""Append-only research price history in an independent SQLite database."""

import sqlite3
import json
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4


_SCHEMA = """
CREATE TABLE IF NOT EXISTS research_price_bar (
    id INTEGER PRIMARY KEY,
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    source TEXT NOT NULL,
    bar_start_at TEXT NOT NULL,
    bar_end_at TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    available_at TEXT,
    revision TEXT NOT NULL,
    open TEXT NOT NULL,
    high TEXT NOT NULL,
    low TEXT NOT NULL,
    close TEXT NOT NULL,
    volume_shares INTEGER,
    UNIQUE (exchange, symbol, timeframe, source, bar_start_at, revision)
);
CREATE INDEX IF NOT EXISTS ix_research_price_as_of
ON research_price_bar (exchange, symbol, timeframe, source, bar_start_at, available_at);
CREATE TABLE IF NOT EXISTS research_sync_cursor (
    job_key TEXT PRIMARY KEY,
    checkpoint TEXT NOT NULL,
    committed_batches INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS research_job_lease (
    job_key TEXT PRIMARY KEY,
    token TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS research_job_run (
    run_id TEXT PRIMARY KEY,
    job_key TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    plan_json TEXT NOT NULL,
    result_json TEXT
);
"""


def _utc(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("Research timestamps must include a timezone")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


@dataclass(frozen=True)
class PriceObservation:
    exchange: str
    symbol: str
    timeframe: str
    source: str
    bar_start_at: datetime
    bar_end_at: datetime
    first_seen_at: datetime
    available_at: datetime | None
    revision: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume_shares: int | None

    def row(self):
        if self.exchange not in {"TWSE", "TPEX"} or self.timeframe not in {"D", "1m"}:
            raise ValueError("Unsupported market or timeframe")
        if any(not isinstance(value, str) or not value.strip() for value in
               (self.symbol, self.source, self.revision)):
            raise ValueError("Missing stock, source or revision identifier")
        start, end, seen = map(_utc, (self.bar_start_at, self.bar_end_at, self.first_seen_at))
        available = None if self.available_at is None else _utc(self.available_at)
        if end <= start or (self.timeframe == "1m" and
                            self.bar_end_at - self.bar_start_at != timedelta(minutes=1)):
            raise ValueError("Invalid bar time window")
        if seen < end or (available is not None and available < seen):
            raise ValueError("Availability cannot precede bar completion or observation")
        prices = (self.open, self.high, self.low, self.close)
        if any(not isinstance(value, Decimal) or not value.is_finite() or value <= 0
               for value in prices):
            raise ValueError("Prices must be finite positive Decimal values")
        if not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise ValueError("Invalid OHLC bounds")
        volume = self.volume_shares
        if volume is not None and (type(volume) is not int or not 0 <= volume < 2**63):
            raise ValueError("Volume must be a nonnegative integer in shares")
        return (
            self.exchange, self.symbol, self.timeframe, self.source, start, end, seen,
            available, self.revision, *map(str, prices), volume,
        )


class ResearchPriceStore:
    def __init__(self, path):
        self.path = Path(path).resolve()

    @contextmanager
    def _connect(self, mode):
        connection = sqlite3.connect(f"{self.path.as_uri()}?mode={mode}", uri=True)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self):
        with self._connect("rwc") as connection:
            connection.executescript(_SCHEMA)

    def append(self, observations, *, job_key=None, expected_checkpoint=None, checkpoint=None,
               lease_token=None, now=None, run_id=None, run_result=None,
               expected_revisions=None):
        """Commit a batch atomically. A repeated revision must carry the same data."""
        if job_key is None and (expected_checkpoint is not None or checkpoint is not None):
            raise ValueError("Checkpoint changes require a job key")
        if job_key is not None:
            if not isinstance(job_key, str) or not job_key.strip():
                raise ValueError("A nonempty job key is required")
            if not isinstance(checkpoint, str) or not checkpoint.strip():
                raise ValueError("A nonempty next checkpoint is required")
            if checkpoint == expected_checkpoint:
                raise ValueError("A committed batch must advance its checkpoint")
        inserted = 0
        with self._connect("rw") as connection:
            # Serialize competing writers before checking the resume token.
            connection.execute("BEGIN IMMEDIATE")
            if lease_token is not None:
                lease = connection.execute(
                    "SELECT token, expires_at FROM research_job_lease WHERE job_key=?", (job_key,),
                ).fetchone()
                checked_at = _utc(now or datetime.now(timezone.utc))
                if lease is None or lease[0] != lease_token or lease[1] <= checked_at:
                    raise ValueError("Research job lease expired or changed")
            if job_key is not None:
                saved_cursor = connection.execute(
                    "SELECT checkpoint FROM research_sync_cursor WHERE job_key=?", (job_key,),
                ).fetchone()
                actual = saved_cursor[0] if saved_cursor else None
                if actual != expected_checkpoint:
                    raise ValueError("Sync checkpoint changed; reload before resuming")
            checked = 0
            for observation in observations:
                row = observation.row()
                if expected_revisions is not None:
                    latest = connection.execute("""
                        SELECT revision FROM research_price_bar
                        WHERE exchange=? AND symbol=? AND timeframe=? AND source=?
                          AND bar_start_at=? AND available_at IS NOT NULL
                        ORDER BY available_at DESC, id DESC LIMIT 1
                    """, row[:5]).fetchone()
                    if (checked >= len(expected_revisions)
                            or (latest[0] if latest else None) != expected_revisions[checked]):
                        raise ValueError("Price revision changed; reload before resuming")
                checked += 1
                result = connection.execute("""
                    INSERT INTO research_price_bar (
                        exchange, symbol, timeframe, source, bar_start_at, bar_end_at,
                        first_seen_at, available_at, revision, open, high, low, close, volume_shares
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (exchange, symbol, timeframe, source, bar_start_at, revision)
                    DO NOTHING
                """, row)
                if result.rowcount:
                    inserted += 1
                    continue
                saved = connection.execute("""
                    SELECT bar_end_at, open, high, low, close, volume_shares
                    FROM research_price_bar
                    WHERE exchange=? AND symbol=? AND timeframe=? AND source=?
                      AND bar_start_at=? AND revision=?
                """, (*row[:5], observation.revision)).fetchone()
                if (saved[0] != row[5] or
                    tuple(map(Decimal, saved[1:5])) != (observation.open, observation.high,
                                                        observation.low, observation.close) or
                    saved[5] != observation.volume_shares):
                    raise ValueError("Source revision conflicts with a saved observation")
            if expected_revisions is not None and checked != len(expected_revisions):
                raise ValueError("Revision expectations must match the batch")
            if job_key is not None:
                connection.execute("""
                    INSERT INTO research_sync_cursor (job_key, checkpoint, committed_batches)
                    VALUES (?, ?, 1)
                    ON CONFLICT (job_key) DO UPDATE
                    SET checkpoint=excluded.checkpoint,
                        committed_batches=committed_batches+1
                """, (job_key, checkpoint))
            if run_id is not None:
                self._finish_run(connection, run_id, now, {
                    **run_result, "inserted": inserted, "checkpoint": checkpoint,
                    "status": "committed",
                })
        return inserted

    def start_run(self, job_key, plan, *, now, lease_token=None):
        run_id = uuid4().hex
        with self._connect("rw") as connection:
            connection.execute("BEGIN IMMEDIATE")
            if lease_token is not None:
                lease = connection.execute(
                    "SELECT token, expires_at FROM research_job_lease WHERE job_key=?", (job_key,),
                ).fetchone()
                if lease is None or lease[0] != lease_token or lease[1] <= _utc(now):
                    raise ValueError("Research job lease expired or changed")
            connection.execute("""
                INSERT INTO research_job_run
                (run_id, job_key, started_at, status, plan_json) VALUES (?, ?, ?, 'running', ?)
            """, (run_id, job_key, _utc(now), json.dumps(plan, sort_keys=True)))
        return run_id

    @staticmethod
    def _finish_run(connection, run_id, now, result):
        changed = connection.execute("""
            UPDATE research_job_run SET finished_at=?, status=?, result_json=?
            WHERE run_id=? AND status='running'
        """, (_utc(now), result["status"], json.dumps(result, sort_keys=True), run_id))
        if changed.rowcount != 1:
            raise ValueError("Research run is missing or already finished")

    def finish_run(self, run_id, *, now, result):
        with self._connect("rw") as connection:
            self._finish_run(connection, run_id, now, result)

    def runs(self, limit=20):
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("Run limit must be 1..1000")
        with self._connect("ro") as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute("""
                SELECT * FROM research_job_run ORDER BY started_at DESC, rowid DESC LIMIT ?
            """, (limit,)).fetchall()
        results = []
        for row in rows:
            item = dict(row)
            item["plan"] = json.loads(item.pop("plan_json"))
            raw_result = item.pop("result_json")
            item["result"] = json.loads(raw_result) if raw_result else None
            results.append(item)
        return results

    def claim_job(self, job_key, *, now, seconds=120):
        if not isinstance(job_key, str) or not job_key.strip():
            raise ValueError("A job key is required")
        if type(seconds) is not int or not 1 <= seconds <= 7200:
            raise ValueError("Invalid job lease duration")
        current = _utc(now)
        expiry = _utc(now + timedelta(seconds=seconds))
        token = uuid4().hex
        with self._connect("rw") as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT expires_at FROM research_job_lease WHERE job_key=?", (job_key,),
            ).fetchone()
            if row and row[0] > current:
                return None
            connection.execute("""
                UPDATE research_job_run
                SET status='interrupted', finished_at=?, result_json=?
                WHERE job_key=? AND status='running'
            """, (current, json.dumps({
                "status": "interrupted", "error_code": "LEASE_RECLAIMED",
            }), job_key))
            connection.execute("""
                INSERT INTO research_job_lease (job_key, token, expires_at) VALUES (?, ?, ?)
                ON CONFLICT (job_key) DO UPDATE
                SET token=excluded.token, expires_at=excluded.expires_at
            """, (job_key, token, expiry))
        return token

    def release_job(self, job_key, token):
        with self._connect("rw") as connection:
            connection.execute(
                "DELETE FROM research_job_lease WHERE job_key=? AND token=?", (job_key, token),
            )

    def checkpoint(self, job_key):
        with self._connect("ro") as connection:
            row = connection.execute(
                "SELECT checkpoint FROM research_sync_cursor WHERE job_key=?", (job_key,),
            ).fetchone()
        return row[0] if row else None

    def jobs(self):
        with self._connect("ro") as connection:
            connection.row_factory = sqlite3.Row
            return [dict(row) for row in connection.execute(
                "SELECT job_key, checkpoint, committed_batches FROM research_sync_cursor ORDER BY job_key"
            )]

    def coverage(self):
        """Summarize retained versions and distinct bars eligible for replay."""
        with self._connect("ro") as connection:
            connection.row_factory = sqlite3.Row
            return [dict(row) for row in connection.execute("""
                SELECT exchange, symbol, timeframe, source,
                       COUNT(*) AS revisions,
                       COUNT(DISTINCT bar_start_at) AS observed_bars,
                       COUNT(DISTINCT CASE WHEN available_at IS NOT NULL
                                           THEN bar_start_at END) AS replayable_bars,
                       COUNT(*) - COUNT(available_at) AS unknown_availability_revisions,
                       MIN(bar_start_at) AS first_bar_start_at,
                       MAX(bar_end_at) AS last_bar_end_at
                FROM research_price_bar
                GROUP BY exchange, symbol, timeframe, source
                ORDER BY exchange, symbol, timeframe, source
            """)]

    def as_of(self, *, exchange, symbol, timeframe, source, start_at, prediction_at, end_at=None):
        cutoff = _utc(prediction_at)
        end = _utc(end_at) if end_at is not None else None
        if end is not None and end <= _utc(start_at):
            raise ValueError("Research price window must have a positive exclusive end")
        with self._connect("ro") as connection:
            rows = connection.execute("""
                SELECT exchange, symbol, timeframe, source, bar_start_at, bar_end_at,
                       first_seen_at, available_at, revision, open, high, low, close, volume_shares
                FROM (
                    SELECT *, ROW_NUMBER() OVER (
                        PARTITION BY bar_start_at ORDER BY available_at DESC, id DESC
                    ) AS rank
                    FROM research_price_bar
                    WHERE exchange=? AND symbol=? AND timeframe=? AND source=?
                      AND bar_start_at>=? AND bar_end_at<=? AND available_at<=?
                      AND (? IS NULL OR bar_start_at<?)
                )
                WHERE rank=1
                ORDER BY bar_start_at
            """, (exchange, symbol, timeframe, source, _utc(start_at), cutoff, cutoff, end, end)).fetchall()
        return [
            PriceObservation(*row[:4], *map(datetime.fromisoformat, row[4:8]),
                             row[8], *map(Decimal, row[9:13]), row[13])
            for row in rows
        ]
