"""Compare an explicit official session list with the retained daily archive."""

from datetime import datetime, time
from zoneinfo import ZoneInfo


TAIPEI = ZoneInfo("Asia/Taipei")


def daily_gap_plan(store, *, exchange, symbols, source, sessions, as_of, refresh_sessions=0):
    if type(refresh_sessions) is not int or not 0 <= refresh_sessions <= 20:
        raise ValueError("Refresh session count must be 0..20")
    ordered = sorted(set(sessions))
    expected = [
        day for day in ordered
        if datetime.combine(day, time(13, 30), TAIPEI) <= as_of
    ]
    results = []
    for symbol in dict.fromkeys(symbols):
        rows = store.as_of(
            exchange=exchange, symbol=symbol, timeframe="D", source=source,
            # Official daily records use midnight; Fugle records use 09:00.
            # Bound by the whole session date so both retain the first day.
            start_at=datetime.combine(expected[0], time(0), TAIPEI), prediction_at=as_of,
        ) if expected and store is not None else []
        present = {row.bar_start_at.astimezone(TAIPEI).date() for row in rows}
        missing = [day for day in expected if day not in present]
        refresh = expected[-refresh_sessions:] if refresh_sessions else []
        selected = set(missing) | set(refresh)
        windows = []
        current = []
        for day in expected:
            if day not in selected:
                if current:
                    windows.append(current)
                    current = []
            else:
                if current and (day - current[0]).days >= 365:
                    windows.append(current)
                    current = []
                current.append(day)
        if current:
            windows.append(current)
        results.append({
            "exchange": exchange, "symbol": symbol, "source": source,
            "expected_sessions": len(expected),
            "present_sessions": len(expected) - len(missing),
            "missing_sessions": [day.isoformat() for day in missing],
            "refresh_sessions": [day.isoformat() for day in refresh],
            "backfill_windows": [{
                "since": window[0].isoformat(), "until": window[-1].isoformat(),
                "sessions": [day.isoformat() for day in window],
            } for window in windows],
        })
    return results
