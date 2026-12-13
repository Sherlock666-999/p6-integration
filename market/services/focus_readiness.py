"""Local evidence inventory, never a forecast, license, or deployment approval.

All issuers share a calendar and an exact-key lookup of the last TWSE daily
batch. An official dated bounds receipt is read once, then checked separately
for each issuer. Missing data never authorizes another provider call.
"""
from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from market.services.fugle_minute_grant_review import FILENAMES
from market.services.fugle_minute_permission import reviewed_minute_permission
from market.services.probabilistic_core import matches_mapped_evaluation
from market.services.probabilistic_twse_bounds import TAIPEI, validate_twse_dated_bounds
from market.services.research_calendar import ResearchCalendarStore, validate_calendar_supplements
from market.services.research_companies import ResearchCompanyStore
from market.services.research_price_store import PriceObservation
from market.services.research_public_feeds import ResearchPublicFeedStore
from market.services.research_return_evidence import twse_price_bands_url
from market.services.research_total_return import ReturnBar
from market.services.stock_universe import DEFAULT_STOCK, stock_choices
from market.services.trading_costs import ordinary_stock_tick


_INVALID = (ValueError, TypeError, AttributeError, KeyError, OSError, OverflowError,
            InvalidOperation, sqlite3.Error)


def _bytes(path, limit):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing independent receipt")
    with path.open("rb") as stream:
        contents = stream.read(limit + 1)
    if len(contents) > limit:
        raise ValueError("Receipt too large")
    return contents


def _store(root, store, filename):
    path = root / filename
    if not path.is_file() or any(Path(str(path) + suffix).is_symlink()
                                 for suffix in ("", "-wal", "-shm", "-journal")):
        raise ValueError("Store unavailable")
    return store(path)


def _previous_session(root, session, cutoff):
    calendars = _store(root, ResearchCalendarStore, "v3-calendar-observations.sqlite3")
    calendar = calendars.sessions_as_of(exchange="TWSE", since=session - timedelta(days=21),
                                        until=session, prediction_at=cutoff)
    if calendar["status"] != "available":
        return None
    for source in calendar["sources"]:
        validate_calendar_supplements(source, as_of=cutoff)
    days = calendar["sessions"]
    return days[-2] if len(days) >= 2 and days[-1] == session else None


def _daily_receipts(root, symbols, prior, cutoff):
    feed = _store(root, ResearchPublicFeedStore, "v3-public-official-feeds.sqlite3")
    rows = feed.observations_for_events(
        source_key="twse_daily_quotes", event_keys=[f"{s}:{prior}" for s in symbols],
        prediction_at=cutoff, require_committed=True,
    )
    companies = _store(root, ResearchCompanyStore, "v3-company-observations.sqlite3")
    observed = {}
    for row in rows:
        try:
            symbol = row["symbol"]
            received = datetime.fromisoformat(row["available_at"])
            committed = datetime.fromisoformat(row["committed_at"])
            if (symbol not in symbols or row["event_key"] != f"{symbol}:{prior}"
                    or row["trade_date"] != prior.isoformat() or row["exchange"] != "TWSE"
                    or row["parser_version"] != "twse-official-daily-csv-v1"
                    or row["ohlcv_complete"] is not True or row["volume_shares"] <= 0
                    or not received <= committed <= cutoff):
                continue
            company = companies.company_as_of(exchange="TWSE", symbol=symbol, prediction_at=received)
            if (not company or company["active"] is not True or company["currency"] != "TWD"
                    or company["lot_size"] != 1000 or company["symbol"] != symbol
                    or company["exchange"] != "TWSE" or not company["revision"]
                    or datetime.fromisoformat(company["available_at"]) > received):
                continue
            prices = [Decimal(row[k]) for k in ("open", "high", "low", "close")]
            bar = PriceObservation("TWSE", symbol, "D", "TWSEOfficialDailyOpenData",
                datetime.combine(prior, time.min, TAIPEI), datetime.combine(prior, time(13, 30), TAIPEI),
                received, committed, row["revision"], *prices, row["volume_shares"])
            bar.row()  # Includes completion, observation, availability and OHLC checks.
            ReturnBar("TWSE", symbol, prior, *prices, row["volume_shares"], committed,
                      bar.source, bar.revision).validate()
            observed[symbol] = committed.isoformat()
        except _INVALID:
            continue
    return observed


def _dated_bounds(folder, symbols, session, cutoff):
    result = {}
    if not folder.is_dir() or folder.is_symlink():
        return result
    paths = sorted(folder.glob(f"twse-dated-bounds-{session:%Y%m%d}-*.receipt.json"), reverse=True)
    for path in paths[:20]:
        try:
            receipt = json.loads(_bytes(path, 8192))
            if receipt["source_url"] != twse_price_bands_url(session):
                continue
            raw = _bytes(path.with_name(path.name.removesuffix(".receipt.json") + ".json"), 2_000_000)
        except _INVALID:
            continue
        for symbol in symbols:
            try:
                prices = validate_twse_dated_bounds(raw, receipt, symbol=symbol, trade_date=session,
                                                     cutoff=cutoff, tick=ordinary_stock_tick)
                result.setdefault(symbol, set()).add(prices)
            except _INVALID:
                continue
    return {s: "matched_receipt" if len(values) == 1 else "conflicting_receipts"
            for s, values in result.items()}


def _artifact_status(folder, symbol, market, cutoff):
    """Consistency only: a matching artifact is not an authorization to publish."""
    if folder.is_symlink():
        return "invalid"
    paths = [folder / f"{symbol}-{suffix}.json" for suffix in
             ("validation-v1", "validation-v1-mapped-ticks", "empirical-v1")]
    if any(not p.is_file() for p in paths):
        return "missing"
    try:
        validation, mapped = (json.loads(_bytes(p, 8_000_000)) for p in paths[:2])
        raw = _bytes(paths[2], 32_000_000)
        model = json.loads(raw)
        if (not matches_mapped_evaluation(validation, mapped)
                or sha256(raw).hexdigest() != validation["model_sha256"]
                or (model["symbol"], model["market"]) != (symbol, market)
                or (validation["symbol"], validation["market"]) != (symbol, market)
                or model["model"] != "empirical-date-distribution-v1"
                or validation["model_version"] != model["model"]
                or not model["opening"] or not all(model["intraday"].get(slot)
                    for slot in ("09:05", "10:30", "12:00", "13:00"))
                or datetime.fromisoformat(model["trained_at"]) > cutoff):
            return "invalid"
    except _INVALID:
        return "invalid"
    return "identity_and_digest_match_only"


def _minute_scope(root, symbol, market, api_key, cutoff):
    """No legitimate grant schema for other issuers exists in this checkout."""
    if (symbol, market) != DEFAULT_STOCK[:2]:
        return "instrument_scope_unavailable"
    if not api_key:
        return "unverified"
    try:
        reviewed_minute_permission(api_key, root / FILENAMES["m1"], scope="m1", now=cutoff)
    except _INVALID:
        return "unverified"
    return "m1_review_matched_only"


def audit_inputs(root, *, session, cutoff, now, api_key=None):
    """Read-only, bounded preflight. No credential, raw evidence or model is returned."""
    root = Path(root)
    if (not root.is_dir() or root.is_symlink() or cutoff.utcoffset() is None
            or now.utcoffset() is None or cutoff > now):
        raise ValueError("An existing work directory and a non-future aware cutoff are required")
    instruments = stock_choices()
    symbols = [s["symbol"] for s in instruments if s["market"] == "TWSE"]
    folder = root / "probabilistic-core-v1"
    prior = None
    daily = {}
    try:
        prior = _previous_session(root, session, cutoff)
        if prior:
            daily = _daily_receipts(root, symbols, prior, cutoff)
    except _INVALID:
        pass
    bounds = _dated_bounds(folder, symbols, session, cutoff)
    rows = []
    for instrument in instruments:
        symbol, market = instrument["symbol"], instrument["market"]
        row = dict(symbol=symbol, market=market, adapter="legacy_2330_only"
                   if (symbol, market) == DEFAULT_STOCK[:2] else "not_registered",
                   previous_daily_committed_at=daily.get(symbol),
                   target_bounds=bounds.get(symbol, "not_verified"),
                   artifact=_artifact_status(folder, symbol, market, cutoff),
                   minute_review=_minute_scope(root, symbol, market, api_key, cutoff))
        rows.append(row)
    return dict(status="inventory_only", target_session=session.isoformat(), as_of=cutoff.isoformat(),
                previous_session=prior.isoformat() if prior else None, instruments=rows,
                requests=0, forecasts_written=0, authorizes_publication=False,
                attribution="臺灣證券交易所 上市日成交資訊；OGDL 1.0")
