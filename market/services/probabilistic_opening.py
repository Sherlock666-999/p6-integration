"""TWSE 2330 research comparison, separate from the frozen V1 median and returns."""
import json
from datetime import date, datetime, time, timezone
from math import isfinite
from statistics import fmean, pstdev
from zoneinfo import ZoneInfo

from market.services.probabilistic_core import empirical_quantiles
from market.services.probabilistic_registry import ForecastRegistry, digest

TW = ZoneInfo("Asia/Taipei")
VERSION = "opening-ohlc-neighbours-v1"


def features(prices):
    """Only the completed session before the target. No opening-day features."""
    op, high, low, close = map(float, prices)
    if not (0 < low <= min(op, close) <= max(op, close) <= high
            and all(map(isfinite, (op, high, low, close)))):
        raise ValueError("Invalid prior session")
    return (close / op - 1, (high - low) / close,
            (close - low) / (high - low) if high > low else 0.5)


def prior_session(record):
    """Parse one verified daily proof only, never the newest bar at request time."""
    if (record["market"], record["symbol"], record["forecast_type"]) != ("TWSE", "2330", "opening"):
        raise ValueError("Wrong scope")
    snapshot = record["input_snapshot"]
    if digest(snapshot) != record["input_snapshot_hash"]:
        raise ValueError("Daily proof mismatch")
    (bar,) = snapshot["daily"]
    market, symbol, frequency, source, start, end, seen, available, revision, *values = bar
    if ((market, symbol, frequency) != ("TWSE", "2330", "D") or not revision or
            source not in {"TWSE_MI_INDEX_ALLBUT0999", "TWSEOfficialDailyOpenData"}):
        raise ValueError("Unverified daily source")
    start, end, seen, available, cutoff = map(datetime.fromisoformat,
                                             (start, end, seen, available, record["data_cutoff"]))
    if any(t.utcoffset() is None for t in (start, end, seen, available, cutoff)):
        raise ValueError("Timezone required")
    day = start.astimezone(TW).date()
    if (not start < end <= seen <= available <= cutoff
            or end.astimezone(TW).date() != day or end.astimezone(TW).time() < time(13, 30)
            or not day < date.fromisoformat(record["target_session"])):
        raise ValueError("Unavailable prior session")
    op, high, low, close, volume = values
    if not all(isinstance(v, str) and v.replace(".", "", 1).isdigit() for v in (op, high, low, close)):
        raise ValueError("Invalid source prices")
    if volume is not None and (type(volume) is not int or volume < 0):
        raise ValueError("Invalid source volume")
    features((op, high, low, close))
    return dict(trade_date=day.isoformat(), open=op, high=high, low=low, close=close,
                volume_shares=volume, source=source)


def estimate(rows, point, reference):
    """Fixed nearest quarter by scaled squared distance. Zero is a valid estimate."""
    if len(rows) < 80 or not isfinite(reference) or reference <= 0:
        raise ValueError("Insufficient history or invalid reference")
    scales = [pstdev(column) or 1 for column in zip(*(r["x"] for r in rows))]

    def distance(row):
        return sum(((v - p) / s)**2 for v, p, s in zip(row["x"], point, scales, strict=True))

    neighbours = sorted(rows, key=distance)[:len(rows) // 4]
    gaps = [r["gap"] for r in neighbours]
    quantiles = empirical_quantiles(gaps)
    if not quantiles or min(gaps) <= -1:
        raise ValueError("Invalid gap")
    return dict(predicted_open=reference * (1 + fmean(gaps)), samples=len(gaps),
                reference=reference, opening_price_quantiles={k: reference * (1 + v) for k, v in quantiles.items()},
                opening_direction=dict(up=sum(g > 0 for g in gaps) / len(gaps),
                                       flat=gaps.count(0) / len(gaps),
                                       down=sum(g < 0 for g in gaps) / len(gaps)))


def compare_folds(rows, blocks):
    """Original development blocks, same 10-session purge. Errors relative to reference."""
    results = []
    for block in blocks:
        test = [r for r in rows if block["start"] <= r["date"] <= block["end"]]
        train = [r for r in rows if r["pos"] < test[0]["pos"] - 10]
        median = empirical_quantiles([r["gap"] for r in train])["p50"]
        errors = {"conditional": [], "v1": [], "reference": []}
        for r in test:
            predicted = estimate(train, r["x"], 1)["predicted_open"] - 1
            for key, gap in (("conditional", predicted), ("v1", median), ("reference", 0)):
                errors[key].append(gap - r["gap"])
        metrics = {k: dict(mae=fmean(map(abs, e)), rmse=fmean(x*x for x in e)**0.5)
                   for k, e in errors.items()}
        results.append(dict(fold=block["fold"], train=len(train), test=len(test), metrics=metrics))
    return results


def capture_comparison(root, parent):
    """Append an independent, timestamped calculation before the actual opening only."""
    path = root / f"2330-{VERSION}.json"
    if not parent.get("forecast") or parent.get("blocked_reason") or not path.is_file():
        return None
    day = prior_session(parent)
    artifact = json.loads(path.read_bytes())
    model = artifact["model"]
    if (model["version"] != VERSION or digest(model) != artifact["sha256"]
            or model["base_sha256"] != parent["model_version"]
            or model["last_label_date"] >= parent["target_session"]
            or any(r["date"] > model["last_label_date"] for r in model["rows"])):
        raise ValueError("Comparison cohort mismatch")
    target = date.fromisoformat(parent["target_session"])
    cutoff = datetime.fromisoformat(parent["data_cutoff"])
    x = features(day[k] for k in ("open", "high", "low", "close"))
    result = estimate(model["rows"], x, parent["forecast"]["reference"])
    generated = datetime.now(timezone.utc)
    if not (cutoff <= datetime.fromisoformat(parent["generated_at"]) <= generated
            and datetime.fromisoformat(model["created_at"]) <= generated
            and generated < datetime.combine(target, time(9), TW)):
        return None
    samples = sum(f["test"] for f in model["folds"])
    validation = {k: sum(f["metrics"][k]["mae"] * f["test"] for f in model["folds"]) / samples
                  for k in ("conditional", "v1")}
    return ForecastRegistry(root / f"{VERSION}.sqlite3").append(dict(
        symbol="2330", market="TWSE", forecast_type="opening", track="prospective",
        target_session=target.isoformat(), data_cutoff=cutoff, as_of=generated, generated_at=generated,
        model_version=artifact["sha256"], publication_mode=VERSION, parent_id=parent["forecast_id"],
        input_snapshot_hash=parent["input_snapshot_hash"], forecast=result,
        historical_mae=dict(samples=samples, **validation), research_only=True, servable=False))


def read_comparison(root, parent, now):
    if not parent or not parent.get("forecast") or (parent["market"], parent["symbol"]) != ("TWSE", "2330"):
        return None
    registry = ForecastRegistry(root / f"{VERSION}.sqlite3")
    record = next(iter(registry.list("2330", "TWSE", "opening", limit=1)), None)
    if not record or record["parent_id"] != parent["forecast_id"]:
        return None
    generated = datetime.fromisoformat(record["generated_at"])
    opening = datetime.combine(date.fromisoformat(parent["target_session"]), time(9), TW)
    if (record["target_session"] != parent["target_session"] or record["publication_mode"] != VERSION
            or record["data_cutoff"] != parent["data_cutoff"]
            or record["input_snapshot_hash"] != parent["input_snapshot_hash"]
            or not datetime.fromisoformat(parent["generated_at"]) <= generated <= now or generated >= opening):
        return None
    return {k: record[k] for k in ("generated_at", "target_session", "forecast", "historical_mae",
                                   "model_version", "research_only", "servable")}
