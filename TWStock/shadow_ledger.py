"""Append-only local prospective decision ledger; never writes to production MySQL."""

import hashlib
import json
import sqlite3
from pathlib import Path

from sources import DATA


def _db_path(data=DATA):
    return Path(data) / "paper-shadow.sqlite3"


def _open(data=DATA, create=False):
    path = _db_path(data)
    if not create and not path.is_file():
        return None
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(path, timeout=10)
        db.execute("PRAGMA busy_timeout=10000")
        db.execute(
            """CREATE TABLE IF NOT EXISTS shadow_decisions (
                symbol TEXT NOT NULL,
                forecast_hash TEXT NOT NULL,
                horizon INTEGER NOT NULL,
                target_session TEXT NOT NULL,
                stage TEXT NOT NULL,
                status TEXT NOT NULL,
                action TEXT NOT NULL,
                payload TEXT NOT NULL,
                payload_hash TEXT NOT NULL,
                PRIMARY KEY(symbol, forecast_hash, horizon)
            )"""
        )
        db.commit()
        return db
    uri = "file:" + path.resolve().as_posix() + "?mode=ro"
    db = sqlite3.connect(uri, uri=True, timeout=5)
    db.execute("PRAGMA query_only=ON")
    return db


def append(records, data=DATA):
    """Write only newly generated official-time decisions. Duplicate keys are ignored."""
    if not records:
        return 0
    db = _open(data, create=True)
    added = 0
    try:
        for row in records:
            body = json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False)
            checksum = hashlib.sha256(body.encode("utf-8")).hexdigest()
            cur = db.execute(
                """INSERT OR IGNORE INTO shadow_decisions
                   (symbol,forecast_hash,horizon,target_session,stage,status,action,payload,payload_hash)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    row["symbol"],
                    row["forecast_hash"],
                    int(row["horizon"]),
                    row["target_session"],
                    row["stage"],
                    row["status"],
                    row["action"],
                    body,
                    checksum,
                ),
            )
            added += cur.rowcount
        db.commit()
    finally:
        db.close()
    return added


def contains(symbol, forecast_hash, horizon, data=DATA):
    if not forecast_hash:
        return False
    db = _open(data, create=False)
    if db is None:
        return False
    try:
        return db.execute(
            "SELECT 1 FROM shadow_decisions WHERE symbol=? AND forecast_hash=? AND horizon=?",
            (symbol, forecast_hash, int(horizon)),
        ).fetchone() is not None
    finally:
        db.close()


def stats(symbol=None, data=DATA):
    db = _open(data, create=False)
    if db is None:
        return {"count": 0, "latest_target": None, "latest_stage": None}
    try:
        where = " WHERE symbol=?" if symbol else ""
        args = (symbol,) if symbol else ()
        row = db.execute(
            "SELECT COUNT(*), MAX(target_session) FROM shadow_decisions" + where,
            args,
        ).fetchone()
        latest = db.execute(
            "SELECT stage FROM shadow_decisions" + where + " ORDER BY target_session DESC, rowid DESC LIMIT 1",
            args,
        ).fetchone()
        return {
            "count": int(row[0]),
            "latest_target": row[1],
            "latest_stage": latest[0] if latest else None,
        }
    finally:
        db.close()
