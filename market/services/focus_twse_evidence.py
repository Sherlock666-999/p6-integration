"""Read-only TWSE evidence audit, not a writer, data entitlement or forecast.

Run: python -m market.services.focus_twse_evidence --root <private research dir>
       --since YYYY-MM-DD --until YYYY-MM-DD [--as-of <ISO timestamp with offset>]
Only existing, committed public-feed records and an official calendar are read.
The source's latest-day feed is not a historical API. A notice is not an action.
"""
import argparse
from datetime import date, datetime, time, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import sqlite3

from django.conf import settings

from market.providers.research_official import LICENSE_URL, PARSER_VERSION, SOURCES
from market.services.research_calendar import ResearchCalendarStore, validate_calendar_supplements
from market.services.research_price_store import _utc
from market.services.research_public_feeds import ResearchPublicFeedStore
from market.services.research_total_return import ReturnBar, TAIPEI
from market.services.stock_universe import FOCUS_STOCKS, stock_choices


DAILY, NOTICES = "twse_daily_quotes", "twse_exright_forecast"
FEED, CALENDAR = "v3-public-official-feeds.sqlite3", "v3-calendar-observations.sqlite3"
PRICES = ("open", "high", "low", "close")


def _symbols(requested):
    # The standalone CLI needs no credentials or Django bootstrap.
    if settings.configured:
        allowed = tuple(s["symbol"] for s in stock_choices() if s["market"] == "TWSE")
    else:
        allowed = tuple(symbol for symbol, market, _ in FOCUS_STOCKS if market == "TWSE")
    values = allowed if requested is None else requested
    if (not isinstance(values, (tuple, list)) or not 1 <= len(values) <= 5
            or any(symbol not in allowed for symbol in values) or len(set(values)) != len(values)):
        raise ValueError("Expected unique TWSE focus symbols")
    return tuple(values)


def _evidence(row, key, cutoff):
    field = "trade_date" if key == DAILY else "effective_date"
    day = date.fromisoformat(row[field])
    received = datetime.fromisoformat(row["first_seen_at"])
    committed = datetime.fromisoformat(row["committed_at"])
    expected_parser = "twse-official-daily-csv-v1" if key == DAILY else PARSER_VERSION
    if (row["exchange"] != "TWSE" or row["source_key"] != key
            or row["source"] != SOURCES[key]["url"] or row["dataset"] != SOURCES[key]["dataset"]
            or row["license_url"] != LICENSE_URL or row["parser_version"] != expected_parser
            or row["event_key"] != f"{row['symbol']}:{day.isoformat()}"
            or _utc(received) != _utc(datetime.fromisoformat(row["available_at"]))
            or not _utc(received) <= _utc(committed) <= _utc(cutoff)
            or not re.fullmatch("[a-f0-9]{64}", row["response_sha256"])):
        raise ValueError("Unverified official row identity, receipt or chronology")
    proof = dict(received_at=_utc(received), committed_at=_utc(committed),
                 response_sha256=row["response_sha256"], revision=row["revision"])
    if key == NOTICES:
        if (row["usable_for_total_return"] is not False or row["notice_kind"] != "exright_forecast"
                or row["status"] != "scheduled_notice_not_proof_of_execution"):
            raise ValueError("Expected a non-executable TWSE notice")
        return dict(proof, effective_date=day.isoformat(), cash_per_share=row["cash_per_share"],
                    category=row["exright_type_raw"], usable_for_total_return=False)
    if received < datetime.combine(day, time(13, 30), TAIPEI):
        raise ValueError("Daily receipt predates close")
    if row["ohlcv_complete"] is not True:
        return dict(proof, trade_date=day.isoformat(), reason="incomplete_or_zero_volume")
    if (type(row["volume_shares"]) is not int or not 0 < row["volume_shares"] < 2**63
            or any(not isinstance(row[k], str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", row[k])
                   for k in PRICES)):
        raise ValueError("Expected exact, positive daily OHLCV")
    ReturnBar("TWSE", row["symbol"], day, *(Decimal(row[k]) for k in PRICES),
              row["volume_shares"], committed, key, row["revision"]).validate()
    return dict(proof, trade_date=day.isoformat(), **{k: row[k] for k in PRICES},
                volume_shares=row["volume_shares"],
                committed_after_2000=committed > datetime.combine(day, time(20), TAIPEI))


def _rows(store, source, events, cutoff):
    for offset in range(0, len(events), 21):
        keys = events[offset:offset + 21]
        rows = store.observations_for_events(source_key=source, event_keys=keys,
                                             prediction_at=cutoff, require_committed=True)
        seen = set()
        for row in rows:
            if row["event_key"] not in keys or row["event_key"] in seen:
                raise ValueError("Unexpected or repeated event")
            seen.add(row["event_key"])
            yield row["symbol"], _evidence(row, source, cutoff)


def audit(root, *, since, until, as_of=None, symbols=None):
    """Inventory retained revisions only. Never substitutes another stock or marks PIT readiness."""
    now = datetime.now(timezone.utc)
    cutoff = now if as_of is None else as_of
    if (_utc(cutoff) > _utc(now) or type(since) is not date or type(until) is not date
            or not 0 <= (until - since).days < 93
            or datetime.combine(until, time(13, 30), TAIPEI) > cutoff):
        raise ValueError("Expected up to 93 completed calendar days and a non-future cutoff")
    scope = _symbols(symbols)
    years = str(since.year) if since.year == until.year else f"{since.year}–{until.year}"
    result = dict(schema="twse-focus-audit-v1", status="blocked_data", as_of=_utc(cutoff),
                  since=since.isoformat(), until=until.isoformat(), exchange="TWSE", symbols=list(scope),
                  requests=0, writes=0, fit_calls=0, historical_pit_certified=False,
                  corporate_action_coverage="unknown", production_predictions_enabled=False,
                  notice_scope="retained_notices_by_effective_session_not_execution_or_absence_proof",
                  datasets={k: SOURCES[k]["dataset"] for k in (DAILY, NOTICES)}, license_url=LICENSE_URL,
                  attribution=(f"金融監督管理委員會證券期貨局／臺灣證券交易所 {years} "
                               "上市個股日成交資訊、上市股票除權除息預告表；政府資料開放授權條款第1版"))
    root = Path(root)
    if root.is_symlink():
        raise ValueError("Research root cannot be a symlink")
    missing = []
    for filename in (FEED, CALENDAR):
        path = root / filename
        for suffix in ("", "-wal", "-shm", "-journal"):
            item = root / (filename + suffix)
            if item.is_symlink() or (item.exists() and not item.is_file()):
                raise ValueError("Invalid archive or journal file")
        if not path.is_file():
            missing.append(filename)
            continue
        # SQLite mode=ro can still create missing sidecars for a WAL database.
        with path.open("rb") as stream:
            wal_mode = stream.read(20)[18:20] == b"\x02\x02"
        if wal_mode and not all((root / (filename + suffix)).is_file() for suffix in ("-wal", "-shm")):
            raise ValueError("Audit requires a complete read-only WAL snapshot")
    if missing:
        return dict(result, reason="missing_archives", missing_archives=missing)
    if (root / FEED).samefile(root / CALENDAR):
        raise ValueError("Independent archives required")
    calendar = ResearchCalendarStore(root / CALENDAR).sessions_as_of(
        exchange="TWSE", since=since, until=until, prediction_at=cutoff)
    if calendar["status"] != "available":
        return dict(result, reason="official_calendar_unavailable")
    for source in calendar["sources"]:
        validate_calendar_supplements(source, as_of=cutoff)
    days = [day.isoformat() for day in calendar["sessions"]]
    if not days:
        return dict(result, reason="no_scheduled_sessions", sessions=[])
    result.update(sessions=days, calendar_revisions=[s["revision"] for s in calendar["sources"]],
                  calendar_available_at=calendar["available_at"])
    store = ResearchPublicFeedStore(root / FEED)
    keys = [f"{symbol}:{day}" for symbol in scope for day in days]
    stocks = {symbol: dict(bars=[], excluded=[], retained_notices=[]) for symbol in scope}
    for symbol, bar in _rows(store, DAILY, keys, cutoff):
        stocks[symbol]["excluded" if "reason" in bar else "bars"].append(bar)
    for symbol, notice in _rows(store, NOTICES, keys, cutoff):
        stocks[symbol]["retained_notices"].append(notice)
    for item in stocks.values():
        present = {entry["trade_date"] for entry in item["bars"]}
        item["missing_ohlcv"] = [day for day in days if day not in present]
    return dict(result, status="inventory_only", stocks=stocks)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--since", type=date.fromisoformat, required=True)
    parser.add_argument("--until", type=date.fromisoformat, required=True)
    parser.add_argument("--as-of", type=datetime.fromisoformat)
    args = parser.parse_args(argv)
    try:
        report = audit(args.root, since=args.since, until=args.until, as_of=args.as_of)
    except (ValueError, InvalidOperation, KeyError, TypeError, OSError, sqlite3.Error):
        parser.error("Audit rejected invalid dates, archives or receipt evidence")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["status"] == "inventory_only" else 2


if __name__ == "__main__":
    raise SystemExit(main())
