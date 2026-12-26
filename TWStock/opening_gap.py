"""Pure 08:45 opening estimate, with no order or probability inputs."""
import datetime as dt

import numpy as np


def previous_weekday(day):
    t = dt.date.fromisoformat(day) - dt.timedelta(days=1)
    while t.weekday() >= 5:
        t -= dt.timedelta(days=1)
    return t.isoformat()


def estimate(x, y, current):
    # Same three chronological US changes as CORE. Keep intercept for missing US sessions.
    z = np.column_stack([np.ones(len(x)), x[:, -3:]])
    fit, _, rank, _ = np.linalg.lstsq(z, y, rcond=None)
    if rank != 4 or not np.isfinite(fit).all():
        raise ValueError("Unidentified overnight regression")
    gap = float(np.r_[1., current[-3:]] @ fit)
    if not np.isfinite(gap):
        raise ValueError("Nonfinite gap")
    return gap, fit, np.quantile(y - z @ fit, [.1, .9], method="inverted_cdf")


VERSION = "CORE-US-Gap-1"


def _overnight_inputs(panel, at):
    import hashlib
    import json

    from sources import CACHE, DATA, US

    expected = previous_weekday(panel.target)
    if expected < panel.dates[-1] or tuple(US) != ("SOX", "NDX", "TSM"):
        raise ValueError("No overnight interval")
    hashes, changes, receipts = {}, [], {}
    with (DATA / "sources.jsonl").open(encoding="utf-8") as log:
        for line in log:
            stamp, feed, _, sha = json.loads(line)
            if feed in US:
                receipts[feed] = (dt.datetime.fromisoformat(stamp), sha)
    for feed in US:
        path = CACHE / feed
        raw = path.read_bytes()
        acquired, expected_hash = receipts[feed]
        if (acquired.date() != at.date() or acquired.time() < dt.time(8, 35)
                or acquired > at or hashlib.sha256(raw).hexdigest() != expected_hash):
            raise ValueError("Missing morning refresh")
        rows = json.loads(raw)["data"]
        closes = {r["date"]: r["Close"] for r in rows if r["Close"] > 0}
        if max(closes) != expected:
            raise ValueError("Overnight close unavailable")
        previous = max(k for k in closes if k < panel.dates[-1])
        changes.append(closes[expected] / closes[previous] - 1)
        hashes[feed] = dict(sha256=expected_hash, fetched_at=acquired.isoformat())
    if not np.allclose(changes, panel.x[panel.n][-3:], atol=1e-12, rtol=0):
        raise ValueError("Feature mismatch")
    return dict(through=expected, feeds=hashes)


def _adjust(panel, record, model, evidence):
    from engine import D, digest, ordinary_stock_tick

    ids = np.array([i for i in panel.trainable if i + 5 <= panel.n - 10])
    if len(ids) != model["n"] or len(ids) < 200:
        raise ValueError("Inconsistent cohort")
    x = np.array([panel.x[i] for i in ids])
    y = panel.op[ids] / panel.ref[ids] - 1
    gap, coef, residual = estimate(x, y, np.asarray(panel.x[panel.n]))
    bottom, ref, top = panel.band
    price = float(np.clip(ref * (1 + gap), bottom, top))
    tick = float(ordinary_stock_tick(D(str(price))))
    updated = dict(model, opening=dict(version=VERSION, coef=coef.tolist(),
                                      residual=residual.tolist(), inputs=evidence))
    return dict(
        record, opening_version=VERSION, core_predicted_open=record["predicted_open"],
        predicted_open=price, predicted_gap=price / ref - 1,
        nearest_tick=round(round(price / tick) * tick, 2),
        opening_price_quantiles=dict(zip(("p10", "p90"), np.clip(ref * (1 + gap + residual), bottom, top))),
        opening_gap_quantiles=dict(zip(("p10", "p90"), gap + residual)),
        model_hash=digest(updated),
    ), updated


def apply_if_ready(panel, record, model, at):
    """Price only. Leave the forecast, order and training snapshot intact on failure."""
    if (panel.s != "6770" or at.strftime("%H:%M") != "08:45"
            or panel.target != at.date().isoformat() or panel.band[1] != panel.close[-1]):
        return record, model
    try:
        return _adjust(panel, record, model, _overnight_inputs(panel, at))
    except (OSError, ValueError, TypeError, KeyError, IndexError, ArithmeticError,
            np.linalg.LinAlgError) as error:
        print(panel.s, "using baseline gap", type(error).__name__, flush=True)
        return record, model
