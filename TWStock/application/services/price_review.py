"""Read-only diagnostics for one already published opening forecast."""
from functools import lru_cache
import json
import re
import numpy as np
from engine import Panel, buy, ceil_tick, digest, floor_tick, grid
from sources import DATA, STOCKS


def intervals(ids, weights, wins):
    # Pair each day and resample 20 trading dates together, at a fixed price.
    n = int(ids[-1] - ids[0] + 1)
    block = 20
    daily = np.zeros((n, 3))
    daily[ids - ids[0]] = np.column_stack([weights, weights[:, None] * wins])
    sums = np.vstack([np.zeros(3), daily.cumsum(axis=0)])
    rng = np.random.default_rng(2330)
    total = np.zeros((10000, 3))
    for i in range(0, n, block):
        left = rng.integers(0, n-block+1, size=len(total))
        total += sums[left + min(block, n-i)] - sums[left]
    if np.any(total[:, 0] <= 0):
        return None
    return np.quantile(total[:, 1:] / total[:, :1], [.025, .975], axis=0).T.tolist()


@lru_cache(maxsize=12)
def ladder(symbol, model_hash, input_hash, preopen, feature_day, price_band, order_json):
    if symbol not in STOCKS or not re.fullmatch(r"[0-9a-f]{64}", model_hash):
        raise ValueError("invalid model")
    model = json.loads((DATA / (model_hash + ".model.json")).read_bytes())
    p = Panel(symbol, preopen=preopen)
    if (model["stock"] != symbol or digest(model) != model_hash
        or feature_day != p.dates[-1] or tuple(p.band) != price_band
        or digest([symbol, feature_day, p.x[p.n], p.band]) != input_hash):
        raise ValueError("input changed")
    ids = np.array([i for i in p.trainable if i + 5 <= p.n - 10])
    x = np.array([p.x[i] for i in ids])
    ref, lo, op = p.ref[ids], p.lo[ids], p.op[ids]
    cash = [np.array([p.payout(i,h) for i in ids]) for h in (3,5)]
    if digest([ids.tolist(), x.tolist(), (op/ref-1).tolist(), lo.tolist(), ref.tolist(),
               *[v.tolist() for v in cash]]) != model["inputs"]:
        raise ValueError("historical inputs changed")
    # Reuse frozen scaling. Never fit a model or refresh a quote from this route.
    def transform(v):
        return np.clip((np.asarray(v)-model["center"])/model["scale"], -3, 3)
    kernel = np.exp(-np.mean((transform(x)-transform(p.x[p.n]))**2, axis=1))
    w = .5/len(ids)+.5*kernel/kernel.sum()
    floor = np.array([ceil_tick(v*.9) for v in ref])
    low, anchor, _ = price_band
    order = json.loads(order_json)
    rows, ci = [], None
    for limit in grid(anchor,low):
        mapped = np.maximum(floor_tick(limit/anchor*ref), floor)
        hit = (lo < mapped)*w
        prob = hit.sum()
        if prob < .25 or prob**2/(hit@hit) < 60:
            continue
        net = np.array(cash).T/buy(np.minimum(op,mapped))[:,None]-1
        wins = net>0
        p3,p5 = hit@wins/prob
        row = dict(price=float(limit), penetration=float(prob), p3=float(p3), p5=float(p5),
                   both=float(hit@wins.all(axis=1)/prob), means=(hit@net/prob).tolist())
        rows.append(row)
        if limit == order["price"]:
            actual = [prob, p3, p5, row["both"], *row["means"]]
            expected = [order["penetration"], order["3"]["win_probability"],
                        order["5"]["win_probability"], order["both"],
                        order["3"]["mean"], order["5"]["mean"]]
            if not np.allclose(actual, expected, atol=1e-10, rtol=0):
                raise ValueError("incompatible forecast")
            ci = intervals(ids, hit, wins)
    if not rows or not any(v["price"]==order["price"] for v in rows):
        raise ValueError("order absent")
    return dict(rows=rows, intervals=ci)


def evidence(symbol, opening):
    result = {}
    path = DATA / ("review-" + symbol + ".json")
    if path.is_file():
        try:
            data = json.loads(path.read_bytes())
            if data["stock"] == symbol and data["track"] == "historical_reconstructed_development":
                result["history"] = data
        except (OSError, KeyError, ValueError, TypeError):
            pass
    if symbol in STOCKS:
        try:
            current = json.loads((DATA / "study5" / (symbol + "-summary.json")).read_bytes())
            if (current["stock"] == symbol
                    and current["track"] == "historical_reconstructed_development"
                    and current["protocol"] == "bfee02dd05ba15359f6653ff768587e04914557f9736576cf2f93c1c6d58f138"):
                result["validation"] = current
        except (OSError, KeyError, ValueError, TypeError):
            pass
    if opening and opening["symbol"] == symbol:
        f = opening["forecast"]
        try:
            result["prices"] = ladder(symbol, f["model_hash"], f["input_hash"],
                f["stage"] == "preopen", f["feature_day"], tuple(f["price_band"]),
                json.dumps(f["order"],sort_keys=True))
        except (KeyError, ValueError, TypeError, OSError, IndexError, ArithmeticError):
            result["prices"] = None
    return result
