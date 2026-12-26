from datetime import datetime, timezone, timedelta
from pathlib import Path
import os

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / ".private" / "ai_news" / "ledger.sqlite3"
TW = timezone(timedelta(hours=8))
STOCKS = ("2330", "2303", "5347", "6770")
SLOTS = ("06:30", "08:30", "09:30", "11:30", "13:40", "16:30", "20:15", "23:00")
MODELS = ("gpt-5.4", "gpt-5.4-mini")
CREDIT_END = "2027-01-23"


def now():
    return datetime.now(TW)


def credentials():
    local = dotenv_values(ROOT / ".env", encoding="utf-8-sig", interpolate=False)
    return tuple((os.environ.get(name) or local.get(name) or "").strip()
                 for name in ("OPENAI_API_KEY", "OPENAI_PROJECT_ID"))


def next_slot(at):
    for day in (at, at + timedelta(days=1)):
        for slot in SLOTS:
            candidate = datetime.fromisoformat(f"{day.date()}T{slot}").replace(tzinfo=TW)
            if candidate > at:
                return candidate.isoformat()
