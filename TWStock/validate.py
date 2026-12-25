"""Historical development only. Three consecutive annual expanding folds. No parameter selection."""

import numpy as np
import json
from engine import Panel, VERSION, buy, sell, digest
from sources import DATA, now, STOCKS


def ratio(a, b):
    return float(a / b) if b > 1e-14 else None


def metrics(nav, bench, results, offers):
    v = np.asarray(nav)
    r = v[1:] / v[:-1] - 1
    b = np.array(bench)
    y = np.array(results)
    dd = float((1 - v / np.maximum.accumulate(v)).max())
    growth = (v[-1] / v[0]) ** (252 / len(r)) - 1
    alpha = (
        np.linalg.lstsq(np.column_stack([np.ones(len(b)), b]), r, rcond=None)[0][0]
        * 252
    )
    m = dict(
        orders=offers,
        trades=len(y),
        win=float(np.mean(y > 0)) if len(y) else None,
        sharpe=ratio(np.sqrt(252) * r.mean(), r.std(ddof=1)),
        sortino=ratio(np.sqrt(252) * r.mean(), np.sqrt(np.mean(np.minimum(0, r) ** 2))),
        calmar=ratio(growth, dd),
        pf=ratio(y[y > 0].sum(), -y[y < 0].sum()),
        mdd=dd,
        ev=float(y.mean()) if len(y) else None,
        alpha=float(alpha),
        annual=float(growth),
    )
    m["passes"] = bool(
        len(y) >= 50
        and dd <= 0.20
        and m["ev"] > 0
        and alpha > 0
        and all(
            m[k] != None and m[k] >= n
            for k, n in [("sharpe", 1), ("sortino", 1.5), ("calmar", 1), ("pf", 1.3)]
        )
    )
    return m


def conditional(p, cut, stop):
    """L2 logistic fit. Same per-security sample and train-only scaling as the opening model."""
    ids = np.array([i for i in p.trainable if i + 5 <= cut - 10])
    x = np.array([p.x[i] for i in ids])
    mu = x.mean(0)
    sd = np.maximum(1e-7, x.std(0))

    def transform(x):
        return np.column_stack([np.ones(len(x)), np.clip((x - mu) / sd, -3, 3)])

    z = transform(x)
    eligible = [i for i in range(cut, stop) if i in p.x]
    test = transform(np.array([p.x[i] for i in eligible]))
    out = {i: {} for i in eligible}

    def sig(v):
        return 1 / (1 + np.exp(-np.clip(v, -30, 30)))

    for h in (3, 5):
        y = np.array([p.payout(i, h) > buy(p.op[i]) for i in ids], dtype=float)
        b = np.zeros(z.shape[1])
        reg = np.eye(len(b)) * 0.35 * len(y)
        reg[0, 0] = 0
        for _ in range(30):
            prob = sig(z @ b)
            step = np.linalg.solve(
                (z.T * (prob * (1 - prob))) @ z + reg, z.T @ (prob - y) + reg @ b
            )
            b -= step
            if np.max(abs(step)) < 1e-9:
                break
        for i, v in zip(eligible, sig(test @ b)):
            out[i][str(h)] = float(v)
    return out


def timing(p, cut, stop):
    """Single predeclared challenger. Regress after-cost, volatility-normalised
    H3/H5 open returns on lagged features with the existing Ridge penalty.
    Prior days only. Trade only if the forecast exceeds one training standard
    error adjusted for overlapping labels. Never use this for live decisions.
    """
    ids = np.array([i for i in p.trainable if i + 5 <= cut - 10])
    x = np.array([p.x[i] for i in ids])
    mu = x.mean(0)
    sd = np.maximum(1e-7, x.std(0))
    z = np.clip((x - mu) / sd, -3, 3)
    eligible = [i for i in range(cut, stop) if i in p.x]
    test = np.clip((np.array([p.x[i] for i in eligible]) - mu) / sd, -3, 3)
    u = z - z.mean(0)
    inv = np.linalg.inv(u.T @ u + np.eye(u.shape[1]) * 1.5 * len(z))
    flags = {i: {} for i in eligible}
    for h in (3, 5):
        y = np.array([p.payout(i, h) / buy(p.op[i]) - 1 for i in ids])
        y = y / np.maximum(0.005, x[:, 5])
        coef = inv @ u.T @ (y - y.mean())
        estimate = y.mean() + (test - z.mean(0)) @ coef
        error = (y - y.mean() - u @ coef).std() * np.sqrt(h / len(ids))
        for i, v in zip(eligible, estimate):
            flags[i][str(h)] = bool(v > error)
    return flags


def simulate(p, orders, start, end, h, policy):
    cash = 1e7
    nav = [cash]
    bench = []
    out = []
    offers = 0
    exit_i = -1
    for i in range(start, end):
        day = p.dates[i]
        bench.append(p.mkt[day] / p.mkt[p.dates[i - 1]] - 1)
        if exit_i < 0 and i in orders and i + h <= end and p.ok[i : i + h].all():
            o = orders[i]
            if (
                policy in ("all", "open")
                or (policy == "conditional" and o["conditional"][str(h)] >= 0.5)
                or (policy == "timing" and o["timing"][str(h)])
                or (policy == "positive" and o[str(h)]["mean"] > 0)
            ):
                offers += 1
                if policy in ("open", "timing", "conditional") or p.lo[i] < o["price"]:
                    price = (
                        p.op[i]
                        if policy in ("open", "timing", "conditional")
                        else min(p.op[i], o["price"])
                    )
                    entry = buy(price)
                    cash -= entry
                    held = i
                    exit_i = i + h - 1
        if exit_i >= 0 and i > held:
            cash += 1000 * p.div[i]
        if i == exit_i:
            cash += sell(p.close[i])
            out.append(p.payout(held, h) / entry - 1)
            exit_i = -1
        nav.append(cash + (0 if exit_i < 0 else p.close[i] * 1000))
    return metrics(nav, bench, out, offers)


def run(s):
    p = Panel(s)
    orders = {}
    sections = []
    errors = []
    scores = {"3": [], "5": []}
    for year in (2024, 2025, 2026):
        ids = [i for i, d in enumerate(p.dates) if d.startswith(str(year))]
        a, b = ids[0], ids[-1] + 1
        if not sections:
            start = a
        predict, model = p.fit(a)
        flags = timing(p, a, b)
        conditional_probs = conditional(p, a, b)
        for i in ids:
            if i not in p.x or p.div[i] != 0:
                continue
            o, price, prob = predict(i)
            o["timing"] = flags[i]
            o["conditional"] = conditional_probs[i]
            orders[i] = o
            if not p.ok[i]:
                continue
            errors.append([p.op[i], price, p.close[i - 1]])
            for h in (3, 5):
                if i + h <= p.n and p.ok[i : i + h].all():
                    scores[str(h)].append(
                        (
                            prob[h],
                            conditional_probs[i][str(h)],
                            int(p.payout(i, h) > buy(p.op[i])),
                        )
                    )
        sections.append(
            dict(
                start=p.dates[a],
                end=p.dates[b - 1],
                trained=model["trained_through"],
                model_hash=digest(model),
                timing={str(h): simulate(p, orders, a, b, h, "timing") for h in (3, 5)},
                metrics={
                    str(h): simulate(p, orders, a, b, h, "positive") for h in (3, 5)
                },
            )
        )
    y, yhat, base = np.array(errors).T
    quality = dict(
        n=len(y),
        rmse=np.mean((y - yhat) ** 2) ** 0.5,
        close_rmse=np.mean((y - base) ** 2) ** 0.5,
        r2=1 - np.sum((y - yhat) ** 2) / np.sum((y - y.mean()) ** 2),
    )
    for k, rows in scores.items():
        q, alt, y = np.array(rows).T
        quality[k] = dict(
            conditional_recall=ratio(((alt >= 0.5) & (y == 1)).sum(), y.sum()),
            conditional_brier=np.mean((alt - y) ** 2),
            recall=ratio(((q >= 0.5) & (y == 1)).sum(), y.sum()),
            brier=np.mean((q - y) ** 2),
        )
    policy = {
        key: {str(h): simulate(p, orders, start, b, h, key) for h in (3, 5)}
        for key in ["positive", "all", "open", "timing", "conditional"]
    }
    print(
        s,
        [
            (
                h,
                round(r["conditional_brier"], 5),
                round(r["conditional_recall"], 3),
                policy["conditional"][h]["trades"],
                policy["conditional"][h]["sharpe"],
            )
            for h, r in quality.items()
            if h in ("3", "5")
        ],
        flush=True,
    )
    return dict(
        stock=s,
        version=VERSION,
        as_of=now().isoformat(),
        quality=quality,
        folds=sections,
        label="historical_reconstructed_development",
        policies=policy,
        approved=False,
    )


if __name__ == "__main__":
    for s in STOCKS:
        dst = DATA / (s + "-audit.json")
        r = run(s)
        dst.write_text(json.dumps(r, allow_nan=False, default=float), encoding="utf8")
