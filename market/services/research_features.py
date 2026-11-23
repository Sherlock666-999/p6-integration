"""Immutable feature snapshots with explicit point-in-time input boundaries."""

import hashlib
import json
import re
from datetime import datetime, timezone

from market.services.research_price_store import ResearchPriceStore, _utc


SCHEMA = """
CREATE TABLE IF NOT EXISTS research_feature_snapshot (
    id INTEGER PRIMARY KEY,
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    prediction_at TEXT NOT NULL,
    feature_version TEXT NOT NULL,
    input_sha256 TEXT NOT NULL,
    source_cutoff TEXT,
    feature_json TEXT NOT NULL,
    feature_sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(exchange, symbol, prediction_at, feature_version)
);
"""


class ResearchFeatureStore(ResearchPriceStore):
    def initialize(self):
        super().initialize()
        with self._connect("rw") as connection:
            connection.executescript(SCHEMA)

    def save_feature(self, *, exchange, symbol, prediction_at, feature_version,
                     input_sha256, source_cutoff, features):
        prediction = _utc(prediction_at)
        cutoff = _utc(source_cutoff) if source_cutoff is not None else None
        if cutoff and cutoff > prediction:
            raise ValueError("Feature input is newer than prediction time")
        if exchange not in {"TWSE", "TPEX"} or not symbol or not feature_version:
            raise ValueError("Feature identity is incomplete")
        if re.fullmatch("[a-f0-9]{64}", input_sha256) is None:
            raise ValueError("Feature input digest must be SHA-256")
        encoded = json.dumps(features, sort_keys=True, separators=(",", ":"), allow_nan=False)
        digest = hashlib.sha256(encoded.encode()).hexdigest()
        identity = (exchange, symbol, prediction, feature_version)
        with self._connect("rw") as connection:
            connection.execute("BEGIN IMMEDIATE")
            previous = connection.execute("""
                SELECT input_sha256, source_cutoff, feature_json, feature_sha256
                FROM research_feature_snapshot
                WHERE exchange=? AND symbol=? AND prediction_at=? AND feature_version=?
            """, identity).fetchone()
            values = (input_sha256, cutoff, encoded, digest)
            if previous:
                if previous != values:
                    raise ValueError("Immutable feature snapshot conflicts with saved input")
                return False
            connection.execute("""
                INSERT INTO research_feature_snapshot (
                    exchange, symbol, prediction_at, feature_version, input_sha256,
                    source_cutoff, feature_json, feature_sha256, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (*identity, *values, _utc(datetime.now(timezone.utc))))
        return True

    def load_feature(self, *, exchange, symbol, prediction_at, feature_version):
        with self._connect("ro") as connection:
            row = connection.execute("""
                SELECT input_sha256, source_cutoff, feature_json, feature_sha256, created_at
                FROM research_feature_snapshot
                WHERE exchange=? AND symbol=? AND prediction_at=? AND feature_version=?
            """, (exchange, symbol, _utc(prediction_at), feature_version)).fetchone()
        if row is None:
            return None
        if hashlib.sha256(row[2].encode()).hexdigest() != row[3]:
            raise ValueError("Stored feature checksum does not match")
        return {"input_sha256": row[0], "source_cutoff": row[1],
                "features": json.loads(row[2]), "feature_sha256": row[3], "created_at": row[4]}
