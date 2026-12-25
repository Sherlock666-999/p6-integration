"""One market window at a time. No waking, no catch-up forecasting, no orders."""

import time
from concurrent.futures import ThreadPoolExecutor
from sources import now, STOCKS, refresh, sync_public, sessions
from storage import writer, prices, minutes, news, log
from pipeline import opening, intraday, settle, Panel


def record_failure(job, exc):
    msg = type(exc).__name__
    print(now(), job, msg, flush=True)
    try:
        with writer() as cur:
            log(cur, job + "-error", msg)
    except Exception:
        pass


def capture_news():
    sync_public(news_only=True)
    with writer() as cur:
        news(cur)


def capture_minutes():
    from minutes import capture

    for s, rows, at in capture():
        if rows[-1][1].date() != at.date():
            with writer() as cur:
                log(cur, s + "-minute-stale", rows[-1][1])
            continue
        with writer() as cur:
            minutes(cur, rows)


def daily():
    refresh()
    sync_public()
    for s in STOCKS:
        try:
            with writer() as cur:
                prices(cur, s, False)
        except Exception as e:
            record_failure(s + "-daily", e)
    with writer() as cur:
        news(cur)


def settlement():
    for s in STOCKS:
        try:
            p = Panel(s)
            with writer() as cur:
                settle(cur, p)
        except Exception as e:
            record_failure(s + "-settle", e)


def schedule(t):
    m = t.hour * 60 + t.minute
    events = []
    if 510 <= m <= 810 and m % 5 == 0:
        events.append("news")
    if m == 515:
        events.append("overseas")
    if m == 525:
        events.append("preopen")
    if 541 <= m <= 811:
        events.append("minutes")
    if 545 <= m <= 805 and m % 5 == 0:
        events.append("intraday")
    if m == 1190:
        events.extend(["daily", "minutes"])
    if m == 1200:
        events.append("evening")
    if m in (1205, 1207):
        events.append("settle")
    return events


def perform(key, stamp):
    try:
        if key in ("evening", "preopen"):
            opening(key)
        elif key == "overseas":
            refresh(us_only=True)
        elif key == "intraday":
            intraday(stamp)
        else:
            {
                "minutes": capture_minutes,
                "news": capture_news,
                "settle": settlement,
                "daily": daily,
            }[key]()
    except Exception as e:
        record_failure(key, e)


def run():
    start = now()
    if start.date().isoformat() not in sessions():
        return
    close = "13:32" if start.hour < 14 else "20:10"
    if not (
        "08:30" <= start.strftime("%H:%M") < "13:32"
        or "19:50" <= start.strftime("%H:%M") < "20:10"
    ):
        return
    last = None
    tasks = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        while True:
            t = now()
            stamp = t.strftime("%H:%M")
            if t.date() != start.date() or stamp >= close:
                break
            if stamp != last:
                last = stamp
                for key in schedule(t):
                    if key == "intraday":
                        continue
                    if key not in tasks or tasks[key].done():
                        tasks[key] = pool.submit(perform, key, stamp)
                if "intraday" in schedule(t) and t.second < 35:
                    time.sleep(max(0, 23 - t.second))
                    if now().strftime("%H:%M") == stamp:
                        tasks["intraday"] = pool.submit(perform, "intraday", stamp)
            time.sleep(max(0.5, 60 - now().second - now().microsecond / 1e6))


if __name__ == "__main__":
    run()
