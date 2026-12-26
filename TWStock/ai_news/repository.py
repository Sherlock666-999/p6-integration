"""SQLite transactions isolate the job queue and budget from CORE MySQL."""

from contextlib import contextmanager
from datetime import datetime, timedelta
import json
import sqlite3

from .config import STORE, now

LIMITS = {"daily": 22_000_000, "deep": 6_000_000, "manual": 7_000_000}
TOTAL = 35_000_000
DAILY_LIMIT = 1_750_000
MAX_REQUESTS = 20
MANUAL_COOLDOWN = timedelta(minutes=30)
ACTIVE_TIMEOUT = timedelta(minutes=15)


class Ledger:
    def __init__(self, path=STORE):
        self.path = path

    @contextmanager
    def db(self, write=False):
        if not write and not self.path.exists():
            with sqlite3.connect(":memory:") as conn:
                conn.row_factory = sqlite3.Row
                self.schema(conn)
                yield conn
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        uri = self.path.as_uri() + ("?mode=rwc" if write else "?mode=ro")
        conn = sqlite3.connect(uri, uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            if write:
                self.schema(conn)
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            if write:
                conn.commit()
        finally:
            conn.close()

    @staticmethod
    def schema(conn):
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS jobs(slot TEXT PRIMARY KEY, kind TEXT,
            started TEXT, state TEXT, finished TEXT);
        CREATE TABLE IF NOT EXISTS usage(id INTEGER PRIMARY KEY, at TEXT,
            kind TEXT, model TEXT, reserved INTEGER, charged INTEGER,
            status TEXT, request_id TEXT, input_tokens INTEGER, output_tokens INTEGER, searches INTEGER);
        CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY, at TEXT, kind TEXT,
            fingerprint TEXT, payload TEXT, UNIQUE(kind, fingerprint));
        """)

    def claim(self, slot, kind):
        at = now()
        with self.db(True) as db:
            db.execute("UPDATE jobs SET state='API_ERROR', finished=? WHERE state='UPDATING' AND started<?",
                       (at.isoformat(), (at - ACTIVE_TIMEOUT).isoformat()))
            active = db.execute("SELECT 1 FROM jobs WHERE state='UPDATING'").fetchone()
            recent = db.execute("SELECT 1 FROM jobs WHERE kind='manual' AND started>?",
                                ((at - MANUAL_COOLDOWN).isoformat(),)).fetchone()
            if active or (kind == "manual" and recent):
                return False
            return bool(db.execute("INSERT OR IGNORE INTO jobs VALUES(?,?,?,'UPDATING',NULL)",
                                   (slot, kind, at.isoformat())).rowcount)

    def finish(self, slot, state):
        with self.db(True) as db:
            db.execute("UPDATE jobs SET state=?,finished=? WHERE slot=?", (state, now().isoformat(), slot))

    def reserve(self, kind, model, amount):
        at = now().isoformat()
        with self.db(True) as db:
            rows = db.execute("SELECT kind,at,COALESCE(charged,reserved) AS cost FROM usage").fetchall()
            today = [r for r in rows if r["at"][:10] == at[:10]]
            if len(today) >= MAX_REQUESTS:
                return None, "RATE_LIMITED"
            if (sum(r["cost"] for r in rows) + amount > TOTAL or
                sum(r["cost"] for r in rows if r["kind"] == kind) + amount > LIMITS[kind] or
                sum(r["cost"] for r in today) + amount > DAILY_LIMIT):
                return None, "BUDGET_EXHAUSTED"
            row = db.execute("INSERT INTO usage(at,kind,model,reserved,status) VALUES(?,?,?,?,'RESERVED')",
                             (at, kind, model, amount))
            return row.lastrowid, None

    def settle(self, key, status, *, charged=None, request_id=None, tokens_in=None,
               tokens_out=None, searches=None):
        with self.db(True) as db:
            db.execute("""UPDATE usage SET charged=?,status=?,request_id=?,input_tokens=?,
                          output_tokens=?,searches=? WHERE id=?""",
                       (charged, status, request_id, tokens_in, tokens_out, searches, key))

    def usage(self):
        with self.db() as db:
            totals = db.execute("""SELECT COUNT(*),COALESCE(SUM(COALESCE(charged,reserved)),0),
                                  COALESCE(SUM(CASE WHEN charged IS NULL THEN reserved ELSE 0 END),0)
                                  FROM usage""").fetchone()
        return dict(requests=totals[0], estimated_usd=totals[1] / 1e6,
                    unconfirmed_reservations_usd=totals[2] / 1e6,
                    remaining_local_usd=max(0, TOTAL - totals[1]) / 1e6,
                    local_cap_usd=TOTAL / 1e6, official_balance=None)

    def save(self, report, fingerprint):
        with self.db(True) as db:
            return bool(db.execute("INSERT OR IGNORE INTO reports VALUES(?,?,?,?,?)",
                                   (report["report_id"], report["generated_at"], report["kind"],
                                    fingerprint, json.dumps(report, ensure_ascii=False))).rowcount)

    def reports(self, limit=30, *, report_id=None, kind=None):
        with self.db() as db:
            rows = db.execute("""SELECT payload FROM reports WHERE (? IS NULL OR id=?)
                                 AND (? IS NULL OR kind=?) ORDER BY at DESC LIMIT ?""",
                              (report_id, report_id, kind, kind, limit))
            return [json.loads(r[0]) for r in rows]

    def job(self):
        with self.db() as db:
            row = db.execute("SELECT * FROM jobs ORDER BY started DESC LIMIT 1").fetchone()
        return dict(row) if row else None

    def manual_availability(self, at):
        midnight = (at + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        with self.db() as db:
            active, manual = db.execute("""SELECT
                MAX(CASE WHEN state='UPDATING' AND started>=? THEN started END),
                MAX(CASE WHEN kind='manual' THEN started END) FROM jobs""",
                ((at - ACTIVE_TIMEOUT).isoformat(),)).fetchone()
            total, reserved_manual, today, today_cost = db.execute("""SELECT
                COALESCE(SUM(cost), 0), COALESCE(SUM(CASE WHEN kind='manual' THEN cost END), 0),
                COUNT(CASE WHEN substr(at,1,10)=? THEN 1 END),
                COALESCE(SUM(CASE WHEN substr(at,1,10)=? THEN cost END), 0)
                FROM (SELECT at,kind,COALESCE(charged,reserved) AS cost FROM usage)""",
                (at.date().isoformat(), at.date().isoformat())).fetchone()
        if total >= TOTAL or reserved_manual >= LIMITS["manual"]:
            return "BUDGET_EXHAUSTED", None
        if today >= MAX_REQUESTS or today_cost >= DAILY_LIMIT:
            return "DAILY_LIMIT", midnight
        if active:
            return "UPDATING", None
        if manual:
            retry_at = datetime.fromisoformat(manual) + MANUAL_COOLDOWN
            if retry_at > at:
                return "COOLDOWN", retry_at
        return "AVAILABLE", None
