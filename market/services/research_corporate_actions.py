"""Versioned corporate actions and explicit coverage evidence in research SQLite."""

from dataclasses import dataclass, fields
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import re

from market.services.research_price_store import ResearchPriceStore, _utc


SCHEMA = """
CREATE TABLE IF NOT EXISTS research_corporate_action (
    id INTEGER PRIMARY KEY, exchange TEXT NOT NULL, symbol TEXT NOT NULL, source TEXT NOT NULL,
    event_id TEXT NOT NULL, effective_date TEXT NOT NULL, kind TEXT NOT NULL,
    share_factor TEXT NOT NULL, cash_per_old_share TEXT NOT NULL,
    announced_at TEXT, first_seen_at TEXT NOT NULL, available_at TEXT NOT NULL, revision TEXT NOT NULL,
    UNIQUE(exchange, symbol, source, event_id, revision)
);
CREATE INDEX IF NOT EXISTS ix_research_action_asof
ON research_corporate_action(exchange, symbol, source, available_at, effective_date);
CREATE TABLE IF NOT EXISTS research_action_coverage (
    id INTEGER PRIMARY KEY, exchange TEXT NOT NULL, symbol TEXT NOT NULL, source TEXT NOT NULL,
    starts_on TEXT NOT NULL, ends_on TEXT NOT NULL, complete INTEGER NOT NULL,
    document_sha256 TEXT NOT NULL, first_seen_at TEXT NOT NULL, available_at TEXT NOT NULL, revision TEXT NOT NULL,
    UNIQUE(exchange, symbol, source, starts_on, ends_on, revision)
);
"""


def _identity(exchange, symbol, source, revision):
    if exchange not in {"TWSE", "TPEX"} or any(not isinstance(value, str) or not value.strip()
                                             for value in (symbol, source, revision)):
        raise ValueError("corporate-action market and source identity are required")


@dataclass(frozen=True)
class CorporateAction:
    exchange: str
    symbol: str
    source: str
    event_id: str
    effective_date: date
    kind: str
    share_factor: Decimal
    cash_per_old_share: Decimal
    announced_at: datetime | None
    first_seen_at: datetime
    available_at: datetime
    revision: str

    def row(self):
        _identity(self.exchange, self.symbol, self.source, self.revision)
        if not isinstance(self.event_id, str) or not self.event_id or type(self.effective_date) is not date:
            raise ValueError("action event and effective date are required")
        if self.kind not in {"cash_dividend", "split", "cash_capital_reduction", "combined", "unmodeled", "issuer_share_count_change"}:
            raise ValueError("unsupported action schema kind")
        for value in (self.share_factor, self.cash_per_old_share):
            if not isinstance(value, Decimal) or not value.is_finite():
                raise ValueError("action amounts must be finite Decimal")
        if not 0 < self.share_factor <= Decimal("1000") or not 0 <= self.cash_per_old_share <= Decimal("1000000"):
            raise ValueError("action exceeds research safety bounds")
        if self.kind == "cash_dividend" and self.share_factor != 1:
            raise ValueError("dividend must preserve share count")
        if self.kind == 'issuer_share_count_change' and (self.share_factor != 1 or self.cash_per_old_share != 0):
            raise ValueError('Issuer-only share changes cannot alter an existing holder cash or quantity')
        if self.kind == "split" and self.cash_per_old_share != 0:
            raise ValueError("pure split cannot include cash")
        if self.kind == "cash_capital_reduction" and self.share_factor > 1:
            raise ValueError("capital reduction cannot increase share count")
        seen, available = _utc(self.first_seen_at), _utc(self.available_at)
        announced = _utc(self.announced_at) if self.announced_at else None
        if available < seen or (announced and available < announced):
            raise ValueError("action availability precedes observation or announcement")
        return (self.exchange, self.symbol, self.source, self.event_id, self.effective_date.isoformat(), self.kind,
                str(self.share_factor), str(self.cash_per_old_share), announced, seen, available, self.revision)


def _action_record(action):
    """Full, canonical JSON evidence, including the original observation clock."""
    return dict(zip((field.name for field in fields(CorporateAction)), action.row()))


def _action_from_record(record):
    if not isinstance(record, dict) or any(not isinstance(record.get(field.name), str)
            for field in fields(CorporateAction) if field.name != "announced_at"):
        raise ValueError("complete corporate-action revision evidence is required")
    announced = record.get("announced_at")
    if announced is not None and not isinstance(announced, str):
        raise ValueError("invalid corporate-action revision announcement")
    action = CorporateAction(record["exchange"], record["symbol"], record["source"], record["event_id"],
        date.fromisoformat(record["effective_date"]), record["kind"], Decimal(record["share_factor"]),
        Decimal(record["cash_per_old_share"]), datetime.fromisoformat(announced) if announced else None,
        datetime.fromisoformat(record["first_seen_at"]), datetime.fromisoformat(record["available_at"]),
        record["revision"])
    action.row()
    return action


@dataclass(frozen=True)
class ActionCoverage:
    exchange: str
    symbol: str
    source: str
    starts_on: date
    ends_on: date
    complete: bool
    document_sha256: str
    first_seen_at: datetime
    available_at: datetime
    revision: str

    def row(self):
        _identity(self.exchange, self.symbol, self.source, self.revision)
        if type(self.starts_on) is not date or type(self.ends_on) is not date or self.starts_on > self.ends_on:
            raise ValueError("invalid action coverage interval")
        if (type(self.complete) is not bool or not isinstance(self.document_sha256,str)
            or re.fullmatch("[a-f0-9]{64}", self.document_sha256) is None):
            raise ValueError("explicit coverage status and evidence digest are required")
        seen, available = _utc(self.first_seen_at), _utc(self.available_at)
        if available < seen:
            raise ValueError("coverage availability precedes observation")
        if self.complete and self.ends_on > self.available_at.astimezone(timezone(timedelta(hours=8))).date():
            raise ValueError("complete action coverage cannot certify future dates")
        return (self.exchange, self.symbol, self.source, self.starts_on.isoformat(), self.ends_on.isoformat(),
                int(self.complete), self.document_sha256, seen, available, self.revision)


class ResearchActionStore(ResearchPriceStore):
    def initialize(self):
        super().initialize()
        with self._connect("rw") as connection:
            connection.executescript(SCHEMA)

    def append_actions(self, actions=(), coverages=()):
        inserted = {"actions": 0, "coverages": 0}
        with self._connect("rw") as connection:
            connection.execute("BEGIN IMMEDIATE")
            for action in actions:
                row = action.row()
                prior = connection.execute("""SELECT effective_date,kind,share_factor,cash_per_old_share,announced_at
                    FROM research_corporate_action WHERE exchange=? AND symbol=? AND source=? AND event_id=? AND revision=?""",
                    (*row[:4], row[-1])).fetchone()
                if prior:
                    if (prior[:2] != row[4:6] or Decimal(prior[2]) != action.share_factor
                            or Decimal(prior[3]) != action.cash_per_old_share or prior[4] != row[8]):
                        raise ValueError("corporate-action revision conflict")
                    continue
                connection.execute("""INSERT INTO research_corporate_action
                    (exchange,symbol,source,event_id,effective_date,kind,share_factor,cash_per_old_share,
                     announced_at,first_seen_at,available_at,revision) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", row)
                inserted["actions"] += 1
            for coverage in coverages:
                row = coverage.row()
                prior = connection.execute("""SELECT complete,document_sha256 FROM research_action_coverage
                    WHERE exchange=? AND symbol=? AND source=? AND starts_on=? AND ends_on=? AND revision=?""",
                    (*row[:5], row[-1])).fetchone()
                if prior:
                    if prior != row[5:7]:
                        raise ValueError("action coverage revision conflict")
                    continue
                connection.execute("""INSERT INTO research_action_coverage
                    (exchange,symbol,source,starts_on,ends_on,complete,document_sha256,first_seen_at,available_at,revision)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""", row)
                inserted["coverages"] += 1
        return inserted

    def actions_as_of(self, *, exchange, symbol, source, starts_on, ends_on, prediction_at):
        cutoff = _utc(prediction_at)
        if type(starts_on) is not date or type(ends_on) is not date or starts_on > ends_on:
            raise ValueError("invalid requested action interval")
        with self._connect("ro") as connection:
            connection.execute("BEGIN")
            coverages = connection.execute("""SELECT starts_on,ends_on,complete,document_sha256,available_at,revision FROM (
                SELECT *, ROW_NUMBER() OVER (PARTITION BY starts_on,ends_on ORDER BY available_at DESC,id DESC) AS rank
                FROM research_action_coverage WHERE exchange=? AND symbol=? AND source=? AND available_at<=?
                ) WHERE rank=1 AND starts_on<=? AND ends_on>=? ORDER BY available_at DESC""",
                (exchange,symbol,source,cutoff,ends_on.isoformat(),starts_on.isoformat())).fetchall()
            covering = next((row for row in coverages if row[0] <= starts_on.isoformat() and row[1] >= ends_on.isoformat()), None)
            status = "missing" if covering is None else "complete" if covering[2] else "incomplete"
            if covering and any(not row[2] and row[4] >= covering[4] for row in coverages):
                status = "incomplete"
            # Select the latest event before filtering dates, and retain the
            # observations that explain why an earlier in-window event moved.
            # Without that evidence a consumer can backdate its changed result.
            rows = connection.execute("""WITH observed AS (
                SELECT *, ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY available_at DESC,id DESC) AS rank
                FROM research_corporate_action WHERE exchange=? AND symbol=? AND source=? AND available_at<=?
                ) SELECT latest.event_id,latest.effective_date,latest.kind,latest.share_factor,latest.cash_per_old_share,
                    latest.announced_at,latest.first_seen_at,latest.available_at,latest.revision,
                    previous.event_id,previous.effective_date,previous.kind,previous.share_factor,previous.cash_per_old_share,
                    previous.announced_at,previous.first_seen_at,previous.available_at,previous.revision
                FROM observed AS latest JOIN observed AS previous ON latest.event_id=previous.event_id
                WHERE latest.rank=1 AND previous.effective_date>=? AND previous.effective_date<=?
                ORDER BY latest.effective_date,latest.event_id,previous.available_at,previous.id""",
                (exchange,symbol,source,cutoff,starts_on.isoformat(),ends_on.isoformat())).fetchall()
        def action_from_row(row):
            return CorporateAction(exchange,symbol,source,row[0],date.fromisoformat(row[1]),row[2],Decimal(row[3]),Decimal(row[4]),
                datetime.fromisoformat(row[5]) if row[5] else None,datetime.fromisoformat(row[6]),
                datetime.fromisoformat(row[7]),row[8])
        events = {}
        for row in rows:
            latest, previous = action_from_row(row[:9]), action_from_row(row[9:])
            _, displaced = events.setdefault(latest.event_id, (latest, []))
            if previous.effective_date != latest.effective_date:
                displaced.append(_action_record(previous))
        actions = [action for action, _ in events.values() if starts_on <= action.effective_date <= ends_on]
        revision_inputs = [{**_action_record(action), "previous_revisions": previous}
                           for action, previous in events.values() if previous]
        coverage_inputs = ([{"starts_on":row[0],"ends_on":row[1],"complete":bool(row[2]),
                             "document_sha256":row[3],"available_at":row[4],"revision":row[5]}
                            for row in coverages])
        return {"exchange":exchange,"symbol":symbol,"source":source,"coverage_status":status,
                "starts_on":starts_on,"ends_on":ends_on,
                "coverage_sha256":covering[3] if covering else None,"coverage_available_at":covering[4] if covering else None,
                "coverage_revision":covering[5] if covering else None,
                "actions":actions,
                **({"coverage_inputs":coverage_inputs} if coverage_inputs else {}),
                **({"action_revision_inputs":revision_inputs} if revision_inputs else {})}
