"""Actual-time append only forecasts. Replays never call publish()."""

import datetime as dt
import json
from decimal import Decimal
from sources import DATA, STOCKS, now
from engine import Panel, VERSION, digest, buy, floor_tick, ceil_tick
from market.services.probabilistic_core import intraday_forecast, InstrumentConfig
from storage import writer, log, save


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
        return
    stamp = now().replace(tzinfo=None)
    if kind == "intraday" and stamp.strftime("%H:%M") != stage:
        raise ValueError("late")
    if (
        stage in ("preopen", "evening")
        and stamp.strftime("%H:%M") != {"preopen": "08:45", "evening": "20:00"}[stage]
    ):
        raise ValueError("late")
    record.update(stage=stage, news_applied=False)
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


def opening(stage):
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
                publish(cur, s, result, p.target, "overnight", stage)
        except Exception as exc:
            print("opening blocked", s, type(exc).__name__, flush=True)
            with writer() as cur:
                log(cur, s + "-blocked", type(exc).__name__)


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
