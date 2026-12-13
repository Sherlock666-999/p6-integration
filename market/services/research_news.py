"""Versioned news metadata without persisting article text."""

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime

from market.services.research_price_store import ResearchPriceStore, _utc


SCHEMA = """
CREATE TABLE IF NOT EXISTS research_news_event (
    id INTEGER PRIMARY KEY,
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    event_id TEXT NOT NULL,
    source TEXT NOT NULL,
    revision TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    available_at TEXT,
    metadata_json TEXT NOT NULL,
    UNIQUE(exchange, symbol, event_id, source, revision)
);
CREATE INDEX IF NOT EXISTS ix_research_news_asof
ON research_news_event(exchange, symbol, available_at, event_id);
"""


@dataclass(frozen=True)
class NewsObservation:
    exchange: str
    symbol: str
    event_id: str
    story_id: str
    source: str
    revision: str
    source_url_sha256: str
    evidence_sha256: str
    published_at: datetime | None
    first_seen_at: datetime
    available_at: datetime | None
    relation: str
    claim_status: str
    evidence_level: str
    baseline_score: int | None
    analysis_version: str
    event_topics: tuple[str, ...] | None = None

    def metadata(self):
        if self.exchange not in {"TWSE", "TPEX"}:
            raise ValueError("Invalid news market")
        for value in (self.symbol, self.event_id, self.story_id, self.source,
                      self.revision, self.analysis_version):
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Missing news identity or analysis version")
        for digest in (self.source_url_sha256, self.evidence_sha256):
            if not isinstance(digest, str) or re.fullmatch("[a-f0-9]{64}", digest) is None:
                raise ValueError("News digests must be SHA-256 hexadecimal")
        if self.relation not in {"direct", "industry", "background", "insufficient"}:
            raise ValueError("Invalid news relationship")
        if self.claim_status not in {
            "confirmed", "reported", "outlook", "negotiating", "rumour",
            "denied", "corrected", "retracted", "unknown",
        }:
            raise ValueError("Invalid news claim status")
        if self.evidence_level not in {"strong", "medium", "weak", "insufficient"}:
            raise ValueError("Invalid news evidence level")
        if self.baseline_score is not None:
            if type(self.baseline_score) is not int or self.baseline_score not in {-2, -1, 0, 1, 2}:
                raise ValueError("Invalid legacy rule score")
            if (self.claim_status in {"denied", "retracted", "rumour", "unknown", "negotiating"}
                    or self.relation in {"background", "insufficient"}
                    or self.evidence_level == "insufficient"):
                raise ValueError("Unconfirmed or withdrawn evidence cannot carry a direction score")
        payload = asdict(self)
        if self.event_topics is None:
            del payload["event_topics"]
        elif (not isinstance(self.event_topics, tuple) or len(self.event_topics) > 4
              or any(not isinstance(topic, str) or not topic or len(topic) > 80 for topic in self.event_topics)
              or len(set(self.event_topics)) != len(self.event_topics)):
            raise ValueError("Invalid structured news topics")
        else:
            payload["event_topics"] = list(self.event_topics)
        for key in ("published_at", "first_seen_at", "available_at"):
            payload[key] = _utc(payload[key]) if payload[key] is not None else None
        if payload["first_seen_at"] is None:
            raise ValueError("News observation time is required")
        available = payload["available_at"]
        if available and (
            available < payload["first_seen_at"]
            or (payload["published_at"] and available < payload["published_at"])
        ):
            raise ValueError("News availability precedes observation or publication")
        return payload


class ResearchNewsStore(ResearchPriceStore):
    def initialize(self):
        from market.services.research_news_links import LINK_SCHEMA
        super().initialize()
        with self._connect("rw") as connection:
            connection.executescript(SCHEMA)
            connection.executescript(LINK_SCHEMA)

    def append_news(self, observations, *, identities=(), receipt=None):
        inserted = 0
        with self._connect("rw") as connection:
            connection.execute("BEGIN IMMEDIATE")
            if receipt is not None:
                run_id, job_key, lease_token, now, result = receipt
                lease = connection.execute(
                    "SELECT token,expires_at FROM research_job_lease WHERE job_key=?", (job_key,)
                ).fetchone()
                if lease is None or lease[0] != lease_token or lease[1] <= _utc(now):
                    raise ValueError("News acquisition lease expired")
            for observation in observations:
                metadata = observation.metadata()
                key = (observation.exchange, observation.symbol, observation.event_id,
                       observation.source, observation.revision)
                saved = connection.execute("""
                    SELECT metadata_json FROM research_news_event
                    WHERE exchange=? AND symbol=? AND event_id=? AND source=? AND revision=?
                """, key).fetchone()
                if saved:
                    old = json.loads(saved[0])
                    # Retries retain the first observed version and availability.
                    comparable = {key: value for key, value in metadata.items()
                                  if key not in {"first_seen_at", "available_at"}}
                    previous = {key: value for key, value in old.items()
                                if key not in {"first_seen_at", "available_at"}}
                    if previous != comparable:
                        raise ValueError("News revision conflicts with a saved event")
                    continue
                connection.execute("""
                    INSERT INTO research_news_event (
                        exchange, symbol, event_id, source, revision,
                        first_seen_at, available_at, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (*key, metadata["first_seen_at"], metadata["available_at"],
                      json.dumps(metadata, sort_keys=True)))
                inserted += 1
            from market.services.research_news_links import append_identities
            append_identities(connection, identities)
            if receipt is not None:
                self._finish_run(connection, run_id, now, dict(result, inserted=inserted))
        return inserted

    def news_as_of(self, *, exchange, symbol, prediction_at, resolve_stories=True):
        with self._connect("ro") as connection:
            connection.execute("BEGIN")
            rows = connection.execute("""
                SELECT metadata_json FROM (
                    SELECT *, ROW_NUMBER() OVER (
                        PARTITION BY event_id, source ORDER BY available_at DESC, id DESC
                    ) AS rank
                    FROM research_news_event
                    WHERE exchange=? AND symbol=? AND available_at<=?
                ) WHERE rank=1 ORDER BY event_id, source
            """, (exchange, symbol, _utc(prediction_at))).fetchall()
            decoded = [json.loads(row[0]) for row in rows]
            if resolve_stories:
                from market.services.research_news_links import resolve_story_rows
                return resolve_story_rows(connection, decoded, exchange=exchange, symbol=symbol, prediction_at=prediction_at)
            return decoded
