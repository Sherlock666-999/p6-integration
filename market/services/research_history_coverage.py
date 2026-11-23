"""Read-only, streaming inventory; absence alone never proves a source failure.

Annual calendars are scheduled sessions, not certified emergency-closure or
security-lifecycle evidence. Consequently no full-market coverage percentage is
invented from the currently searchable universe.
"""
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from itertools import groupby
from pathlib import Path
import sqlite3


def audit_history(path, calendars, *, since, until, now=None):
    if type(since) is not date or type(until) is not date or since > until:
        raise ValueError('Ordered explicit date window required')
    now = now or datetime.now(timezone.utc)
    if now.utcoffset() is None:
        raise ValueError('Aware observation time required')
    path = Path(path).resolve()
    sessions = {}
    for exchange in ('TWSE', 'TPEX'):
        for year in range(since.year, until.year + 1):
            result = calendars.sessions_as_of(exchange=exchange,
                since=max(since, date(year, 1, 1)), until=min(until, date(year, 12, 31)),
                prediction_at=now)
            sessions[exchange, year] = (set(result['sessions'])
                if result['status'] == 'available' else None)
    groups = []
    with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as connection:
        cursor = connection.execute("""
            SELECT exchange,symbol,source,strftime('%Y',bar_start_at,'+8 hours'),
                   date(bar_start_at,'+8 hours'),open,high,low,close,volume_shares,
                   first_seen_at,available_at
            FROM research_price_bar WHERE timeframe='D'
              AND date(bar_start_at,'+8 hours') BETWEEN ? AND ?
            ORDER BY exchange,symbol,source,4,5,first_seen_at,id
        """, (since.isoformat(), until.isoformat()))
        # Memory is bounded by a single stock/source/year (at most 366 dates).
        for key, rows in groupby(cursor, key=lambda row: row[:4]):
            exchange, symbol, source, year_text = key
            year = int(year_text)
            days, observed, anomalies, zero, missing_volume = set(), 0, 0, 0, 0
            historical_asof = 0
            for row in rows:
                observed += 1
                days.add(date.fromisoformat(row[4]))
                try:
                    opened, high, low, close = map(Decimal, row[5:9])
                    valid = (all(v.is_finite() and v > 0 for v in (opened, high, low, close))
                        and low <= min(opened, close) <= max(opened, close) <= high)
                except (InvalidOperation, TypeError):
                    valid = False
                volume = row[9]
                anomalies += not valid or (volume is not None and (type(volume) is not int or volume < 0))
                zero += volume == 0
                missing_volume += volume is None
                # Descriptive only: same-day timestamps alone are NOT PIT proof.
                historical_asof += bool(row[11] and row[11][:10] <= row[4])
            expected = sessions[exchange, year]
            groups.append(dict(exchange=exchange, symbol=symbol, source=source, year=year,
                observations=observed, distinct_dates=len(days),
                additional_versions=observed-len(days), first_date=min(days).isoformat(),
                last_date=max(days).isoformat(), anomalous_rows=anomalies,
                zero_volume_rows=zero, missing_volume_rows=missing_volume,
                same_date_availability_rows_not_pit_certificate=historical_asof,
                scheduled_sessions=None if expected is None else len(expected),
                unclassified_scheduled_absences=None if expected is None else
                    [d.isoformat() for d in sorted(expected-days)],
                outside_annual_schedule=None if expected is None else
                    [d.isoformat() for d in sorted(days-expected)],
                lifecycle_and_emergency_closure_verified=False,
                qualified_pit_count=None))
        years = [dict(year=int(y), exchange=m, observations=n, stocks=stocks,
                      distinct_stock_dates=distinct_days)
            for y,m,n,stocks,distinct_days in connection.execute("""
                SELECT strftime('%Y',bar_start_at,'+8 hours'),exchange,COUNT(*),
                  COUNT(DISTINCT symbol),COUNT(DISTINCT symbol||':'||date(bar_start_at,'+8 hours'))
                FROM research_price_bar WHERE timeframe='D'
                  AND date(bar_start_at,'+8 hours') BETWEEN ? AND ? GROUP BY 1,2 ORDER BY 1,2
            """,(since.isoformat(),until.isoformat()))]
    return dict(version='history-coverage-v1', checked_at=now.isoformat(),
        since=since.isoformat(), until=until.isoformat(), by_market_year=years,
        by_stock_year_source=groups, observations=sum(g['observations'] for g in groups),
        additional_source_versions=sum(g['additional_versions'] for g in groups),
        anomalous_rows=sum(g['anomalous_rows'] for g in groups),
        historical_universe_verified=False, full_market_coverage_percent=None,
        delisted_coverage_verified=False,
        absence_policy='unclassified_until_calendar_lifecycle_halt_and_no_trade_evidence',
        formal_mysql_writes=0, actual_http_requests=0)
