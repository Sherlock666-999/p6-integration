"""Same frozen model specification, independently estimated for every issuer."""

import bisect
import sys
from decimal import Decimal
import numpy as np
from sources import (
    ROOT,
    US,
    flows,
    data,
    verified,
    next_day,
    sessions,
    bounds,
    hashlib,
    json,
)

sys.path.insert(0, str(ROOT.parent))
from market.services.probabilistic_core import opening_forecast, ordinary_stock_tick

VERSION = "CORE-Four-1"
D = Decimal


def buy(p):
    a = p * 1000
    return a + np.maximum(20, np.floor(a * 0.001425 + 0.50000001))


def sell(p):
    a = p * 1000
    return (
        a
        - np.maximum(20, np.floor(a * 0.001425 + 0.50000001))
        - np.floor(a * 0.003 + 1e-8)
    )


def floor_tick(p):
    t = np.select(
        [p < 10, p < 50, p < 100, p < 500, p < 1000],
        [0.01, 0.05, 0.1, 0.5, 1],
        default=5.0,
    )
    return np.round(np.floor(p / t + 1e-9) * t, 2)


def grid(ref, lower):
    r = D(str(ref))
    p = D(str(lower))
    out = []
    step = ordinary_stock_tick(p)
    p = (p / step).to_integral_value(rounding="ROUND_CEILING") * step
    while p <= r:
        out.append(float(p))
        p += ordinary_stock_tick(p)
    return np.array(out)


def digest(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, allow_nan=False, default=float).encode()
    ).hexdigest()


def features(b, flow, us, div, preopen_date=None):
    # b ends at the signal session. US closes of the same calendar date are unavailable.
    dates = [v["date"] for v in b]
    c = np.array([v["close"] for v in b])
    t = b[-1]
    v = t["Trading_Volume"]
    day = dates[-1]
    ret = (c[1:] + div[1:]) / c[:-1] - 1
    f = flow[day]
    level = np.cumprod(1 + ret)
    x = [
        np.log(v / np.median([r["Trading_Volume"] for r in b[:-1]])),
        (t["max"] - t["min"]) / c[-1],
        (c[-1] - t["min"]) / max(0.001, t["max"] - t["min"]),
        ret[-1],
        level[-1] / level[-6] - 1,
        ret.std(),
        level[-1] / level.mean() - 1,
        sum(np.maximum(ret[-14:], 0)) / max(1e-9, sum(abs(ret[-14:]))),
        c[-1] / t["open"] - 1,
        *[a / v for a in f],
        sum(flow[k][0] for k in dates[-5:]) / sum(r["Trading_Volume"] for r in b[-5:]),
    ]
    for idx, prices in us:
        i = bisect.bisect_left(idx, preopen_date or day) - 1
        j = bisect.bisect_left(idx, day if preopen_date else dates[-2]) - 1
        if j < 0 or prices[idx[j]] <= 0:
            raise ValueError("US price missing")
        x.append(prices[idx[i]] / prices[idx[j]] - 1)
    return x


class Panel:
    def __init__(self, s, preopen=False):
        self.s = s
        last = verified(s)
        self.b = data("bars", s)
        self.dates = [r["date"] for r in self.b]
        if self.dates != [d for d in sessions() if self.dates[0] <= d <= last]:
            raise ValueError("calendar mismatch")
        self.n = len(self.b)
        self.close = np.array([r["close"] for r in self.b])
        self.op = np.array([r["open"] for r in self.b])
        self.lo = np.array([r["min"] for r in self.b])
        self.ok = (
            (self.lo > 0)
            & (self.op > 0)
            & (self.close > 0)
            & np.array([r["Trading_Volume"] > 0 for r in self.b])
        )
        self.div = np.zeros(self.n)
        self.ref = np.roll(self.close, 1)
        for a in data("actions", s):
            if a["date"] not in self.dates:
                continue
            i = self.dates.index(a["date"])
            if a["stock_or_cache_dividend"] not in ("除息", "息"):
                self.ok[i] = False
                continue
            self.div[i] = a["stock_and_cache_dividend"]
            self.ref[i] = a["reference_price"]
        flow = flows(s)
        us = []
        for name in US:
            p = {r["date"]: r["Close"] for r in data(name) if r["Close"] > 0}
            us.append((sorted(p), p))
        self.x = {}
        for i in range(21, self.n + 1):
            if self.ok[i - 21 : i].all() and all(
                d in flow for d in self.dates[i - 5 : i]
            ):
                self.x[i] = features(
                    self.b[i - 21 : i],
                    flow,
                    us,
                    self.div[i - 21 : i],
                    (self.dates[i] if i < self.n else next_day(last))
                    if preopen
                    else None,
                )
        self.mkt = {r["date"]: r["close"] for r in data("index")}
        self.trainable = [
            i for i in self.x if i + 5 <= self.n and self.ok[i : i + 5].all()
        ]
        self.target = next_day(last)
        self.band = bounds(s, last, self.target)
        if self.n not in self.x:
            raise ValueError("feature gap")

    def payout(self, i, h):
        return sell(self.close[i + h - 1]) + self.div[i + 1 : i + h].sum() * 1000

    def fit(self, cut):
        # Entry i is label day one. Last label exits before ten purged sessions.
        ids = np.array([i for i in self.trainable if i + 5 <= cut - 10])
        if len(ids) < 200:
            raise ValueError("insufficient training")
        x = np.array([self.x[i] for i in ids])
        center = x.mean(0)
        scale = np.maximum(x.std(0), 1e-7)
        z = np.clip((x - center) / scale, -3, 3)
        y = self.op[ids] / self.ref[ids] - 1
        mu = z.mean(0)
        u = z - mu
        coef = np.linalg.solve(
            u.T @ u + np.eye(z.shape[1]) * 1.5 * len(ids), u.T @ (y - y.mean())
        )
        bias = y.mean() - mu @ coef
        err = y - z @ coef - bias
        residual = np.quantile(err, [0.1, 0.9], method="inverted_cdf")
        cash = {h: np.array([self.payout(i, h) for i in ids]) for h in [3, 5]}
        op = self.op[ids]
        ref = self.ref[ids]
        lo = self.lo[ids]
        open_net = {h: v / buy(op) - 1 for h, v in cash.items()}
        lower = np.array([ceil_tick(r * 0.9) for r in ref])
        model = dict(
            version=VERSION,
            stock=self.s,
            trained_through=self.dates[ids[-1] + 4],
            n=len(ids),
            center=center.tolist(),
            scale=scale.tolist(),
            coef=coef.tolist(),
            bias=bias,
            inputs=digest(
                [
                    ids.tolist(),
                    x.tolist(),
                    y.tolist(),
                    lo.tolist(),
                    ref.tolist(),
                    *[v.tolist() for v in cash.values()],
                ]
            ),
        )

        def predict(i, live=False):
            a = np.clip((self.x[i] - center) / scale, -3, 3)
            gap = a @ coef + bias
            last = self.close[i - 1]
            bottom, r, top = self.band if live else (last * 0.9, last, last * 1.1)
            prices = grid(r, bottom)
            mapped = np.maximum(floor_tick(prices[:, None] / r * ref), lower)
            hit = lo < mapped
            kernel = np.exp(-np.mean((z - a) ** 2, axis=1))
            w = 0.5 / len(ids) + 0.5 * kernel / kernel.sum()
            hw = hit * w
            prob = hw.sum(1)
            ess = prob**2 / np.maximum(1e-14, (hw**2).sum(1))
            costs = buy(np.minimum(op, mapped))
            returns = {h: cash[h] / costs - 1 for h in cash}
            joint = ((returns[3] > 0) & (returns[5] > 0)) * hw
            both = joint.sum(1) / np.maximum(prob, 1e-14)
            ok = np.flatnonzero((prob >= 0.25) & (ess >= 60))
            if not len(ok):
                raise ValueError("no supported limit")
            k = max(ok, key=lambda j: (both[j], prob[j] * both[j], -prices[j]))
            order = dict(
                price=prices[k],
                penetration=prob[k],
                both=both[k],
                samples=int(hit[k].sum()),
                ticks=len(prices),
            )
            for h in (3, 5):
                net = returns[h][k]
                order[str(h)] = dict(
                    win_probability=hw[k] @ (net > 0) / prob[k],
                    mean=hw[k] @ net / prob[k],
                )
            if not live:
                return (
                    order,
                    last * (1 + gap),
                    {h: float(np.mean(v > 0)) for h, v in open_net.items()},
                )
            scenarios = [
                dict(gap=g, returns={str(h): v[j] for h, v in open_net.items()})
                for j, g in enumerate(y)
            ]
            record = opening_forecast(D(str(r)), scenarios)
            predicted = float(np.clip(r * (1 + gap), bottom, top))
            tick = float(ordinary_stock_tick(D(str(predicted))))
            record.update(
                predicted_open=predicted,
                predicted_gap=predicted / r - 1,
                nearest_tick=round(round(predicted / tick) * tick, 2),
                opening_price_quantiles=dict(
                    zip(["p10", "p90"], np.clip(r * (1 + gap + residual), bottom, top))
                ),
                opening_gap_quantiles=dict(zip(["p10", "p90"], gap + residual)),
                returns_model="CORE V1",
                order=order,
                model_hash=digest(model),
                input_hash=digest([self.s, self.dates[-1], self.x[i], self.band]),
                trained_through=model["trained_through"],
                price_band=self.band,
                feature_day=self.dates[-1],
            )
            return record

        return predict, model


def ceil_tick(x):
    t = float(ordinary_stock_tick(D(str(round(x, 7)))))
    return round(np.ceil(x / t - 1e-9) * t, 2)
