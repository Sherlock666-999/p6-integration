"""Actual-time append only forecasts. Replays never call publish()."""

import datetime as dt
import json
from decimal import Decimal
from sources import DATA, STOCKS, now
from engine import Panel, VERSION, digest, buy, floor_tick, ceil_tick
from market.services.probabilistic_core import intraday_forecast, InstrumentConfig
from storage import writer, log, save
from shadow_ledger import append as append_shadow


def publish(cur, s, record, target, kind, stage):
    at = now()
    day = at.date().isoformat()
    if not record or record.get("evidence_status") != "historical_estimate":
        raise ValueError("unavailable estimate")
    if kind == "overnight":
        if (
            day > target
            or (day == target and at.hour >= 9)
            or day < record["feature_day"]
        ):
            raise ValueError("missed open")
    elif day != target or not "09:05" <= at.strftime("%H:%M") <= "13:25":
        raise ValueError("outside session")
    cur.execute(
        'SELECT 1 FROM predictions WHERE stock_id=%s AND target_date=%s AND session_type=%s AND JSON_UNQUOTE(JSON_EXTRACT(payload,"$.stage"))=%s LIMIT 1',
        (s, target, kind, stage),
    )
    if cur.fetchone():
        return None
    stamp = now().replace(tzinfo=None)
    if kind == "intraday" and stamp.strftime("%H:%M") != stage:
        raise ValueError("late")
    if (
        stage in ("preopen", "evening")
        and stamp.strftime("%H:%M") != {"preopen": "08:45", "evening": "20:00"}[stage]
    ):
        raise ValueError("late")
    record.update(stage=stage, news_applied=False, issued_at=stamp.isoformat())
    cur.execute(
        "SELECT id FROM news WHERE (stock_id=%s OR stock_id IS NULL) AND published_at BETWEEN %s AND %s ORDER BY id",
        (s, stamp - dt.timedelta(hours=72), stamp),
    )
    record["visible_event_ids"] = [r[0] for r in cur.fetchall()]
    record["forecast_hash"] = digest([s, target, stamp.isoformat(), record])
    r = record["returns"]
    band = record.get("opening_price_quantiles", record.get("remaining_low_quantiles"))
    save(
        cur,
        "predictions",
        [
            (
                s,
                stamp.replace(microsecond=0),
                kind,
                target,
                record.get("predicted_open"),
                float(band["p10"]),
                float(band["p90"]),
                record.get("reference_buy", record.get("order", {}).get("price")),
                *[r[h][k] for k in ("win_probability", "mean") for h in ("3", "5")],
                record.get("touch_probability"),
                "獲利機率採 CORE 歷史條件分布，未啟用新聞修正。穿價為模擬條件。",
                record.get("opening_version", VERSION),
                stamp,
                json.dumps(record, ensure_ascii=False, allow_nan=False, default=float),
            )
        ],
    )
    log(cur, s + "-" + stage, target)
    print("saved", s, stage, stamp, target, flush=True)
    return record


def record_shadow(published, stage):
    """Append current scheduled decisions only; never reconstruct earlier signals."""
    from opportunity import evaluate, reasons
    from application.services.opportunities import qualified

    rows = []
    for p, forecast in published:
        _, estimates = next(evaluate(p, p.n, p.n + 1, p.band), (None, {}))
        symbol = forecast.get("symbol", p.s)
        for h in (3, 5):
            q = estimates.get(str(h))
            release = qualified(symbol, stage, str(h))
            failed = reasons(q) if q else ["本次沒有足夠且可用的研究情境"]
            if q and release and not failed:
                status, action = "QUALIFIED", "QUALIFIED"
            elif q and not failed:
                status, action = "PAPER_TRADE", "PAPER_TRADE"
            elif q and q.get("ev", 0) <= 0:
                status, action = "RISK_BLOCKED", "NO_TRADE"
            elif q:
                status, action = "WATCH", "NO_TRADE"
            else:
                status, action = "INSUFFICIENT_DATA", "NO_TRADE"
            original = forecast.get("order", {}).get(str(h), {})
            rows.append(
                dict(
                    track="prospective",
                    symbol=symbol,
                    target_session=str(p.target),
                    stage=stage,
                    horizon=h,
                    issued_at=forecast.get("issued_at"),
                    data_cutoff=forecast.get("feature_day"),
                    model_version=forecast.get("opening_version", VERSION),
                    model_hash=forecast.get("model_hash"),
                    input_hash=forecast.get("input_hash"),
                    forecast_hash=forecast.get("forecast_hash"),
                    original_core_limit=original.get("price"),
                    original_core_probability=original.get("win_probability"),
                    candidate_price=q.get("price") if q else None,
                    candidate_probability=q.get("win_probability") if q else None,
                    penetration=q.get("penetration") if q else None,
                    mean_net_if_fill=q.get("mean") if q else None,
                    expected_net_per_order=q.get("ev") if q else None,
                    effective_sample_size=q.get("ess") if q else None,
                    status=status,
                    action=action,
                    reasons=failed,
                    real_order_sent=False,
                )
            )
    for h in (3, 5):
        peers = [r for r in rows if r["horizon"] == h and r["expected_net_per_order"] is not None]
        peers.sort(key=lambda r: (-r["expected_net_per_order"], r["symbol"]))
        for rank, row in enumerate(peers, 1):
            row["rank"] = rank
            row["peer_count"] = len(peers)
    return append_shadow(rows)


def opening(stage):
    published = []
    for s in STOCKS:
        try:
            p = Panel(s, preopen=stage == "preopen")
            at = now()
            if stage == "evening" and (
                p.dates[-1] != at.date().isoformat() or at.strftime("%H:%M") != "20:00"
            ):
                raise ValueError("not current close")
            if stage == "preopen" and (
                p.target != at.date().isoformat() or at.strftime("%H:%M") != "08:45"
            ):
                raise ValueError("not current preopen")
            pred, model = p.fit(p.n)
            result = pred(p.n, True)
            if stage == "preopen" and s == "6770":
                from opening_gap import apply_if_ready
                result, model = apply_if_ready(p, result, model, at)
            path = DATA / (result["model_hash"] + ".model.json")
            if not path.exists():
                path.write_text(json.dumps(model, allow_nan=False, default=float))
            with writer() as cur:
                saved = publish(cur, s, result, p.target, "overnight", stage)
            if saved:
                published.append((p, saved))
        except Exception as exc:
            print("opening blocked", s, type(exc).__name__, flush=True)
            with writer() as cur:
                log(cur, s + "-blocked", type(exc).__name__)
    if published:
        try:
            count = record_shadow(published, stage)
            print("shadow decisions", stage, count, flush=True)
        except Exception as exc:
            print("shadow ledger unavailable", stage, type(exc).__name__, flush=True)


def model_intraday(cur, p, day, slot, band):
    # Only the last completed minute is visible today. Earlier sessions must
    # have a mature H5 and a ten-session gap before this decision.
    cut = dt.datetime.fromisoformat(day + "T" + slot)
    cur.execute(
        "SELECT bar_time,close_price FROM minute_prices WHERE stock_id=%s AND bar_time>=%s AND bar_time<%s AND volume>0 ORDER BY bar_time DESC LIMIT 1",
        (p.s, cut - dt.timedelta(minutes=5), cut),
    )
    top = cur.fetchone()
    if not top:
        return None
    current = top[1]
    idx = p.dates.index(day) if day in p.dates else p.n
    if idx == p.n and day != p.target:
        return None
    last = idx - 15
    if last < 0:
        return None
    # Use TIME on both sides. MySQL can compare HH:MM:SS to an HH:MM
    # string lexically and count the issuance minute as a later bar.
    cur.execute(
        """SELECT DATE(bar_time),MAX(CASE WHEN TIME(bar_time)<CAST(%s AS TIME) AND TIME(bar_time)>=CAST(%s AS TIME) THEN bar_time END),
           MIN(CASE WHEN TIME(bar_time)>CAST(%s AS TIME) THEN low_price END),MAX(TIME(bar_time)),COUNT(*)
           FROM minute_prices WHERE stock_id=%s AND bar_time<%s AND volume>0 GROUP BY DATE(bar_time)""",
        (cut.time(), (cut - dt.timedelta(minutes=5)).time(), cut.time(), p.s, p.dates[last + 1]),
    )
    refs = cur.fetchall()
    scenarios = []
    for d, tm, low, close_time, n in refs:
        if (
            tm is None
            or low is None
            or n < 100
            or close_time < dt.timedelta(hours=13, minutes=25)
        ):
            continue
        if str(d) not in p.dates:
            continue
        i = p.dates.index(str(d))
        if i > last or not p.ok[i : i + 5].all():
            continue
        cur.execute(
            "SELECT close_price FROM minute_prices WHERE stock_id=%s AND bar_time=%s",
            (p.s, tm),
        )
        px = cur.fetchone()[0]
        scenarios.append(dict(relative_low=float(low / px - 1), low=low, px=px, i=i))

    def mapped(row, t):
        return Decimal(
            str(
                max(
                    ceil_tick(p.ref[row["i"]] * 0.90),
                    floor_tick(float(row["px"]) * (1 + float(t))).item(),
                )
            )
        )

    def returns(row, t, h):
        return float(p.payout(row["i"], h) / buy(float(mapped(row, t))) - 1)

    lower, ref, upper = map(lambda a: Decimal(str(a)), band)
    config = InstrumentConfig(
        p.s, "TPEX" if p.s == "5347" else "TWSE", price_band=lambda r: (lower, upper)
    )
    result = intraday_forecast(
        config, current, ref, scenarios, returns, scenario_limit=mapped
    )
    result.update(
        current=float(current),
        minute_at=top[0].isoformat(),
        feature_day=day,
        input_hash=digest([p.s, day, slot, str(current), band]),
        model_hash=digest(
            [
                VERSION,
                "intraday-after-minute-v2",
                p.s,
                slot,
                [
                    [
                        r["i"],
                        float(r["px"]),
                        float(r["low"]),
                        float(p.payout(r["i"], 3)),
                        float(p.payout(r["i"], 5)),
                    ]
                    for r in scenarios
                ],
            ]
        ),
    )
    return result


def intraday(slot):
    day = now().date().isoformat()
    for s in STOCKS:
        try:
            p = Panel(s)
            if day != p.target:
                raise ValueError("missing prior session")
            with writer() as cur:
                out = model_intraday(cur, p, day, slot, p.band)
                publish(cur, s, out, day, "intraday", slot)
        except Exception as e:
            print(s, "slot unavailable", slot, type(e).__name__)
            with writer() as cur:
                log(cur, s + "-slot-unavailable", slot + " " + type(e).__name__)


def outcome(cur, p, i, h, kind, r, issued):
    if i < 0 or i + h > p.n or not p.ok[i : i + h].all():
        return None
    target = dt.date.fromisoformat(p.dates[i])
    entry = p.op[i]
    out = dict(
        exit_day=p.dates[i + h - 1],
        exit_price=p.close[i + h - 1],
        dividend=p.div[i + 1 : i + h].sum(),
    )
    if kind == "intraday":
        entry = r["reference_buy"]
        cur.execute(
            "SELECT MIN(low_price),MAX(bar_time) FROM minute_prices WHERE stock_id=%s AND bar_time>%s AND bar_time<%s AND volume>0",
            (p.s, issued, target + dt.timedelta(days=1)),
        )
        low, end = cur.fetchone()
        if not end or end.hour != 13 or end.minute < 29:
            return None
        if low >= Decimal(str(entry)):
            entry = None
    else:
        price = r["order"]["price"]
        out["open_error"] = r["predicted_open"] - entry
        out["limit_net"] = (
            p.payout(i, h) / buy(min(entry, price)) - 1 if p.lo[i] < price else None
        )
    out.update(
        assumed_entry=entry, net=p.payout(i, h) / buy(entry) - 1 if entry else None
    )
    return out


def settle(cur, p):
    cur.execute(
        """SELECT p.as_of,p.session_type,p.target_date,p.payload,p.generated_at
        FROM predictions p LEFT JOIN settlements a USING(stock_id,as_of,session_type)
        WHERE p.stock_id=%s GROUP BY p.stock_id,p.as_of,p.session_type HAVING COUNT(a.horizon)<2""",
        (p.s,),
    )
    for at, kind, target, raw, issued in cur.fetchall():
        if str(target) not in p.dates:
            continue
        i = p.dates.index(str(target))
        r = json.loads(raw)
        for h in (3, 5):
            if i + h > p.n or not p.ok[i : i + h].all():
                continue
            cur.execute(
                "SELECT 1 FROM settlements WHERE stock_id=%s AND as_of=%s AND session_type=%s AND horizon=%s",
                (p.s, at, kind, h),
            )
            if cur.fetchone():
                continue
            out = outcome(cur, p, i, h, kind, r, issued)
            if out is None:
                continue
            save(
                cur,
                "settlements",
                [
                    (
                        p.s,
                        at,
                        kind,
                        h,
                        json.dumps(out, default=float, allow_nan=False),
                        now().replace(tzinfo=None),
                    )
                ],
            )


if __name__ == "__main__":
    opening("initial")
