"""Serve the market-only opening estimate separately from saved CORE observations."""
from datetime import date, datetime
from hashlib import sha256
import json
from math import fsum, isfinite
from pathlib import Path

from .. import TAIPEI

DATA = Path(__file__).with_suffix(".json")
DIGEST = "370a31fa1e3df7dca86e0cff528ee35bab4ae532a7dc1e88dbfd8b07b4baa0cc"
VERSION = "market-open-ridge-v1"
GROUPS = ("market", "technical", "institutions", "overseas")


def local_time(value):
    stamp = datetime.fromisoformat(str(value))
    return stamp.replace(tzinfo=TAIPEI) if stamp.tzinfo is None else stamp.astimezone(TAIPEI)


def project(source, data, now):
    """Replay the price component of the fitted model. Never mutate a stored record."""
    core = source["forecast"]
    ref = core["reference"]
    cutoff = datetime.fromisoformat(data["cutoff"])
    issued = datetime.fromisoformat(data["generated_at"])
    received = datetime.fromisoformat(data["volume_received"])
    day = date.fromisoformat(data["day"])
    target = date.fromisoformat(data["target"])
    if not (
        data["version"] == VERSION
        and source["forecast_type"] == "opening"
        and source["market"] == data["market"] == "TWSE"
        and source["symbol"] == data["symbol"]
        and str(source["target_session"]) == data["target"]
        and local_time(source["as_of"]) == local_time(source["data_cutoff"]) == cutoff
        and cutoff <= local_time(source["generated_at"]) <= issued <= now
        and cutoff.astimezone(TAIPEI).date() == issued.astimezone(TAIPEI).date() == day < target
        and received <= cutoff
        and date.fromisoformat(data["training_end"]) < day
        and date.fromisoformat(data["us_through"]) < day
        and data["reference"] == ref > 0
        and data["sample_days"] == core["samples"]
        and set(data["contributions"]) == set(GROUPS)
    ):
        raise ValueError("opening snapshot mismatch")

    # Each term is a group sum of standardized market inputs times fitted coefficients.
    gap = fsum([data["intercept"], *data["contributions"].values()])
    lo, hi = data["residual_q10_q90"]
    forecast = ref * (1 + gap)
    low, high = (ref * (1 + gap + q) for q in (lo, hi))
    if not (0 < low < forecast < high and isfinite(high)):
        raise ValueError("invalid opening interval")

    payload = dict(core, predicted_open=forecast, predicted_gap=gap,
                   opening_price_quantiles=dict(p10=low, p90=high),
                   opening_gap_quantiles=dict(p10=gap+lo, p90=gap+hi),
                   nearest_tick=data["nearest_tick"],
                   returns_model=source["model_version"])
    # Direction frequencies are from the original empirical distribution, not Ridge.
    payload.pop("opening_direction", None)
    return dict(source, forecast=payload, generated_at=issued, model_version=VERSION,
                forecast_id=f"{VERSION}-{cutoff.isoformat()}", track="market_open_snapshot",
                source_forecast_id=source["forecast_id"], calibration_version="residual-q10-q90",
                note="開盤估計由量價、技術指標、法人與美股資料計算。獲利機率及淨報酬按實際開盤進場的歷史情境估算。")


def current(record):
    if not record:
        return None
    try:
        raw = DATA.read_bytes().replace(b"\r\n", b"\n")
        if sha256(raw).hexdigest() != DIGEST:
            return record
        return project(record, json.loads(raw), datetime.now(TAIPEI))
    except (OSError, KeyError, TypeError, ValueError, ArithmeticError):
        return record
