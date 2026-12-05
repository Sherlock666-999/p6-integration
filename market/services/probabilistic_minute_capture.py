"""Capture the existing 2330 minute source shortly before live forecast cutoffs."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo


TAIPEI = ZoneInfo("Asia/Taipei")
CAPTURE_BEFORE = {
    "09:05": time(9, 4, 20),
    "12:00": time(11, 59, 20),
    "13:00": time(12, 59, 20),
}
CAPTURE_GRACE = timedelta(seconds=20)


def capture_slot_at(now):
    """Return the scheduled forecast slot only inside its narrow live window."""
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError("An aware current time is required")
    local = now.astimezone(TAIPEI)
    for forecast_slot, capture_time in CAPTURE_BEFORE.items():
        capture_at = datetime.combine(local.date(), capture_time, TAIPEI)
        if capture_at - CAPTURE_GRACE <= local <= capture_at + CAPTURE_GRACE:
            return dict(
                forecast_slot=forecast_slot,
                capture_at=capture_at,
                forecast_at=datetime.combine(
                    local.date(), time.fromisoformat(forecast_slot), TAIPEI
                ),
            )
    return None
