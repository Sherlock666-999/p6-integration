"""Deterministic fingerprints of research inputs without exporting raw rows."""

import hashlib
import json
from decimal import Decimal


def _digest(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode()).hexdigest()


def decimal_text(value):
    if value is None:
        return None
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError("Manifest monetary values require finite Decimal")
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def daily_data_manifest(bars_by_symbol):
    series = []
    for symbol, bars in sorted(bars_by_symbol.items()):
        encoded = [[
            row.symbol, row.trade_date.isoformat(),
            *[decimal_text(getattr(row, key)) for key in ("open", "high", "low", "close")],
            row.volume_shares,
        ] for row in bars]
        # Sorting full rows preserves duplicate rows in a deterministic order.
        encoded.sort(key=lambda row: json.dumps(row, separators=(",", ":")))
        dates = [row.trade_date for row in bars]
        series.append({
            "symbol": symbol, "rows": len(encoded), "rows_sha256": _digest(encoded),
            "first_date": min(dates).isoformat() if dates else None,
            "last_date": max(dates).isoformat() if dates else None,
        })
    return {"schema": "daily-input-manifest-v1", "series": series,
            "input_sha256": _digest(series)}


def sample_manifest(samples):
    rows = [[
        sample.symbol, sample.signal_date.isoformat(), sample.entry_date.isoformat(),
        sample.exit_date.isoformat(), list(sample.features),
        decimal_text(sample.net_return), decimal_text(sample.raw_return),
        decimal_text(sample.max_adverse),
    ] for sample in samples]
    rows.sort(key=lambda row: json.dumps(row, separators=(",", ":")))
    return {"schema": "forecast-samples-v1", "count": len(rows), "input_sha256": _digest(rows)}
