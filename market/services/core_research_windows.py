"""Taipei-time work windows for independent research entry points."""
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from market.services.research_calendar import ResearchCalendarStore, validate_calendar_supplements

TAIPEI = ZoneInfo("Asia/Taipei")
NEWS_WINDOWS = (
    ("preopen", time(8, 30), time(8, 45)),
    ("intraday", time(9), time(13, 30)),
    ("evening", time(19, 50), time(20, 10)),
)


def news_window(at, *, request_margin=0):
    if at.utcoffset() is None:
        raise ValueError("Research decisions require a time zone")
    local = at.astimezone(TAIPEI)
    if local.weekday() >= 5:
        return None
    for name, start, end in NEWS_WINDOWS:
        lower = datetime.combine(local.date(), start, TAIPEI)
        upper = datetime.combine(local.date(), end, TAIPEI)
        if lower <= local < upper - timedelta(seconds=request_margin):
            return name
    return None


def trading_session(calendar_path, at, *, exchange="TWSE"):
    if at.utcoffset() is None:
        raise ValueError("Research decisions require a time zone")
    path = Path(calendar_path)
    if not path.is_file() or path.is_symlink():
        return "calendar_unavailable"
    day = at.astimezone(TAIPEI).date()
    result = ResearchCalendarStore(path).sessions_as_of(exchange=exchange, since=day, until=day, prediction_at=at)
    if result["status"] != "available":
        return "calendar_unavailable"
    for source in result["sources"]:
        validate_calendar_supplements(source, as_of=at)
    return "open" if day in result["sessions"] else "closed"
