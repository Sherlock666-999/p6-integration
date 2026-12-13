"""Point-in-time financial release history in the independent research archive."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from market.services.research_price_store import ResearchPriceStore, _utc


SCHEMA = """
CREATE TABLE IF NOT EXISTS research_fundamental_release (
    id INTEGER PRIMARY KEY,
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    source TEXT NOT NULL,
    period_end TEXT NOT NULL,
    metric TEXT NOT NULL,
    unit TEXT NOT NULL,
    period_basis TEXT NOT NULL,
    value TEXT,
    announced_at TEXT,
    first_seen_at TEXT NOT NULL,
    available_at TEXT,
    revision TEXT NOT NULL,
    UNIQUE(exchange, symbol, source, period_end, metric, period_basis, revision)
);
CREATE INDEX IF NOT EXISTS ix_research_fundamental_asof
ON research_fundamental_release(exchange, symbol, source, available_at, period_end);
"""


@dataclass(frozen=True)
class FundamentalRelease:
    exchange: str
    symbol: str
    source: str
    period_end: date
    metric: str
    unit: str
    period_basis: str
    value: Decimal | None
    announced_at: datetime | None
    first_seen_at: datetime
    available_at: datetime | None
    revision: str

    def row(self):
        if self.exchange not in {"TWSE", "TPEX"} or type(self.period_end) is not date:
            raise ValueError("Invalid financial market or period")
        if self.period_basis not in {"single_period", "year_to_date", "instant"}:
            raise ValueError("Financial period basis must be explicit")
        if any(not isinstance(item, str) or not item.strip()
               for item in (self.symbol, self.source, self.metric, self.unit, self.revision)):
            raise ValueError("Missing financial identifier or unit")
        if self.value is not None and (
                not isinstance(self.value, Decimal) or not self.value.is_finite()):
            raise ValueError("Financial values must be finite Decimal or null")
        announced = _utc(self.announced_at) if self.announced_at is not None else None
        seen = _utc(self.first_seen_at)
        available = _utc(self.available_at) if self.available_at is not None else None
        if available is not None and (available < seen or (announced and available < announced)):
            raise ValueError("Financial availability precedes observation or announcement")
        return (
            self.exchange, self.symbol, self.source, self.period_end.isoformat(), self.metric,
            self.unit, self.period_basis, str(self.value) if self.value is not None else None,
            announced, seen, available, self.revision,
        )


class ResearchFundamentalStore(ResearchPriceStore):
    def initialize(self):
        super().initialize()
        with self._connect("rw") as connection:
            connection.executescript(SCHEMA)

    def append_releases(self, releases, *, receipt=None):
        inserted = 0
        with self._connect("rw") as connection:
            connection.execute("BEGIN IMMEDIATE")
            if receipt is not None:
                run_id, job, token, available, report = receipt
                lease = connection.execute(
                    "SELECT token,expires_at FROM research_job_lease WHERE job_key=?", (job,)
                ).fetchone()
                if lease is None or lease[0] != token or lease[1] <= _utc(available):
                    raise ValueError("Research financial source lease expired or changed")
            for release in releases:
                row = release.row()
                previous = connection.execute("""
                    SELECT unit, value, announced_at FROM research_fundamental_release
                    WHERE exchange=? AND symbol=? AND source=? AND period_end=?
                      AND metric=? AND period_basis=? AND revision=?
                """, (*row[:5], row[6], row[11])).fetchone()
                if previous is not None:
                    old_value = Decimal(previous[1]) if previous[1] is not None else None
                    if (previous[0] != release.unit or old_value != release.value
                            or previous[2] != row[8]):
                        raise ValueError("Financial revision conflicts with saved release")
                    continue
                connection.execute("""
                    INSERT INTO research_fundamental_release (
                        exchange, symbol, source, period_end, metric, unit, period_basis,
                        value, announced_at, first_seen_at, available_at, revision
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, row)
                inserted += 1
            if receipt is not None:
                self._finish_run(connection, run_id, available, dict(report, inserted=inserted))
        return inserted

    def release_coverage(self):
        with self._connect("ro") as connection:
            rows = connection.execute("""
                SELECT exchange, symbol, source, COUNT(*), COUNT(DISTINCT period_end),
                       COUNT(*)-COUNT(available_at), MIN(period_end), MAX(period_end)
                FROM research_fundamental_release
                GROUP BY exchange, symbol, source ORDER BY exchange, symbol, source
            """).fetchall()
        return [dict(zip(
            ("exchange", "symbol", "source", "revisions", "periods",
             "unknown_availability", "first_period", "last_period"), row,
        )) for row in rows]

    def releases_as_of(self, *, exchange, symbol, prediction_at, source=None, period_end=None):
        with self._connect("ro") as connection:
            rows = connection.execute("""
                SELECT exchange, symbol, source, period_end, metric, unit, period_basis,
                       value, announced_at, first_seen_at, available_at, revision
                FROM (
                    SELECT *, ROW_NUMBER() OVER (
                        PARTITION BY source, period_end, metric, period_basis
                        ORDER BY available_at DESC, id DESC
                    ) AS rank
                    FROM research_fundamental_release
                    WHERE exchange=? AND symbol=? AND (? IS NULL OR source=?) AND available_at<=?
                          AND (? IS NULL OR period_end=?)
                ) WHERE rank=1 ORDER BY source, period_end, metric, period_basis
            """, (exchange, symbol, source, source, _utc(prediction_at), period_end, period_end)).fetchall()
        return [
            FundamentalRelease(
                *row[:3], date.fromisoformat(row[3]), *row[4:7],
                Decimal(row[7]) if row[7] is not None else None,
                datetime.fromisoformat(row[8]) if row[8] else None,
                datetime.fromisoformat(row[9]), datetime.fromisoformat(row[10]), row[11],
            ) for row in rows
        ]
