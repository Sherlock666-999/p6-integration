"""Append-only, point-in-time associations between retained news identifiers."""

from dataclasses import dataclass
from datetime import datetime
import re

from market.services.research_price_store import _utc


LINK_SCHEMA = """
CREATE TABLE IF NOT EXISTS research_news_identity (
    exchange TEXT NOT NULL, symbol TEXT NOT NULL, event_id TEXT NOT NULL, source TEXT NOT NULL,
    kind TEXT NOT NULL, digest TEXT NOT NULL, available_at TEXT NOT NULL,
    UNIQUE(exchange, symbol, event_id, source, kind, digest)
);
CREATE INDEX IF NOT EXISTS ix_news_identity_digest
ON research_news_identity(exchange, symbol, kind, digest);
CREATE TABLE IF NOT EXISTS research_news_story_link (
    exchange TEXT NOT NULL, symbol TEXT NOT NULL,
    left_event TEXT NOT NULL, left_source TEXT NOT NULL,
    right_event TEXT NOT NULL, right_source TEXT NOT NULL,
    reason TEXT NOT NULL, basis_sha256 TEXT NOT NULL, available_at TEXT NOT NULL,
    UNIQUE(exchange, symbol, left_event, left_source, right_event, right_source, reason, basis_sha256)
);
CREATE INDEX IF NOT EXISTS ix_news_story_link_asof
ON research_news_story_link(exchange, symbol, available_at);
"""


@dataclass(frozen=True)
class NewsIdentity:
    exchange: str
    symbol: str
    event_id: str
    source: str
    kind: str
    digest: str
    available_at: datetime

    def validate(self):
        if self.exchange not in {"TWSE", "TPEX"} or any(
            not isinstance(value, str) or not value.strip() for value in (self.symbol, self.event_id, self.source)
        ):
            raise ValueError("news identity requires market, stock, event and source")
        if self.kind not in {"substantive_evidence", "original_resource"}:
            raise ValueError("unsupported news association basis")
        if not isinstance(self.digest, str) or re.fullmatch("[a-f0-9]{64}", self.digest) is None:
            raise ValueError("news identity basis must be SHA-256")
        return _utc(self.available_at)


def append_identities(connection, identities):
    """Participate in the enclosing news transaction; no silent partial links."""
    for identity in identities:
        available = identity.validate()
        endpoint = connection.execute("""
            SELECT MIN(available_at) FROM research_news_event
            WHERE exchange=? AND symbol=? AND event_id=? AND source=? AND available_at IS NOT NULL
        """, (identity.exchange, identity.symbol, identity.event_id, identity.source)).fetchone()[0]
        if endpoint is None or endpoint > available:
            raise ValueError("association cannot precede a known news endpoint")
        connection.execute("""
            INSERT OR IGNORE INTO research_news_identity VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (identity.exchange, identity.symbol, identity.event_id, identity.source,
              identity.kind, identity.digest, available))
        anchor = connection.execute("""
            SELECT event_id, source, available_at FROM research_news_identity
            WHERE exchange=? AND symbol=? AND kind=? AND digest=?
            ORDER BY rowid LIMIT 1
        """, (identity.exchange, identity.symbol, identity.kind, identity.digest)).fetchone()
        current = identity.event_id, identity.source
        if anchor:
            event, source, seen = anchor
            other = event, source
            if other == current:
                continue
            left, right = sorted((current, other))
            # This association is newly learned now, even when old articles match.
            known_at = max(available, seen)
            connection.execute("""
                INSERT OR IGNORE INTO research_news_story_link VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (identity.exchange, identity.symbol, *left, *right, identity.kind, identity.digest, known_at))


def resolve_story_rows(connection, rows, *, exchange, symbol, prediction_at):
    if not rows or not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_news_story_link'").fetchone():
        return rows
    edges = connection.execute("""
        SELECT left_event, left_source, right_event, right_source, reason, available_at
        FROM research_news_story_link WHERE exchange=? AND symbol=? AND available_at<=?
    """, (exchange, symbol, _utc(prediction_at))).fetchall()
    if not edges:
        return rows
    parents = {}
    def root(node):
        parents.setdefault(node, node)
        while parents[node] != node:
            parents[node] = parents[parents[node]]
            node = parents[node]
        return node
    def union(left, right):
        left, right = root(left), root(right)
        if left != right:
            parents[max(left, right)] = min(left, right)
    existing = {}
    for row in rows:
        node = row["event_id"], row["source"]
        if row["story_id"] in existing:
            union(node, existing[row["story_id"]])
        existing[row["story_id"]] = node
    for left, ls, right, rs, _reason, _seen in edges:
        union((left, ls), (right, rs))
    stories = {}
    for row in rows:
        component = root((row["event_id"], row["source"]))
        stories[component] = min(stories.get(component, row["story_id"]), row["story_id"])
    association_times = {}
    reasons = {}
    for left, ls, _right, _rs, reason, seen in edges:
        component = root((left, ls))
        association_times[component] = max(association_times.get(component, seen), seen)
        reasons.setdefault(component, set()).add(reason)
    resolved = []
    for row in rows:
        component = root((row["event_id"], row["source"]))
        if component in association_times:
            row = {**row, "original_story_id": row["story_id"], "story_id": stories[component],
                   "association_available_at": association_times[component],
                   "association_bases": sorted(reasons[component])}
        resolved.append(row)
    return resolved
