"""Shared account ledger, explicit local grant. No order or brokerage endpoints."""

import sys
from decimal import Decimal
from dotenv import dotenv_values
from sources import ROOT, DATA, STOCKS, TW, now, dt, json, time, urllib

sys.path.insert(0, str(ROOT.parent))
from market.services.fugle_readonly_control import account_id, ReadonlyProviderControl
from market.providers.fugle_http import _controlled_open
from market.providers.minute_candles import parse_minute_payload


class FocusControl(ReadonlyProviderControl):
    def _minute_allowed(self, symbol, at):
        return (
            symbol in STOCKS
            and symbol in self.authorized
            and self.start <= at < self.end
        )


def credentials():
    g = json.loads((DATA / "minute-grant.json").read_text())
    key = dotenv_values(g["config"], interpolate=False)["FUGLE_API_KEY"]
    if account_id(key) != g["account"] or set(g["uses"]) != {
        "intraday",
        "close",
        "local_retention",
        "private_research",
    }:
        raise PermissionError("scope")
    c = FocusControl(
        g["ledger"],
        account=g["account"],
        policy=dict(
            active_seconds=60,
            active_symbols=50,
            lease_seconds=60,
            per_minute=45,
            spacing_seconds=2,
        ),
    )
    c.start, c.end = (dt.datetime.fromisoformat(g[k]) for k in ("approved", "expires"))
    c.authorized = g["symbols"]
    if not (c.start <= now() < c.end <= c.start + dt.timedelta(days=7)):
        raise PermissionError("review expiry")
    return key, c


def read_bars(raw, s, at):
    payload = json.loads(raw, parse_float=Decimal)
    return [
        (
            s,
            r.started_at.astimezone(TW).replace(tzinfo=None),
            r.open,
            r.high,
            r.low,
            r.close,
            r.volume_lots * 1000,
            "Fugle",
        )
        for r in parse_minute_payload(payload, s)
        if r.started_at + dt.timedelta(minutes=1) <= at
        and (
            "09:00" <= (minute := r.started_at.astimezone(TW).strftime("%H:%M")) <= "13:30"
            or (minute == "13:33" and r.volume_lots > 0)
        )
    ]


def capture():
    key, c = credentials()
    for i, s in enumerate(STOCKS):
        if i:
            time.sleep(2.2)
        if not c._minute_allowed(s, now()):
            continue
        req = urllib.request.Request(
            "https://api.fugle.tw/marketdata/v1.0/stock/intraday/candles/"
            + s
            + "?timeframe=1&sort=asc",
            headers={"X-API-KEY": key},
        )
        try:
            with _controlled_open(
                c, req, timeout=6, symbol=s, scope="minute", reviewed_at=c.start
            ) as response:
                raw = response.read(5000001)
                if len(raw) > 5000000:
                    raise ValueError("size")
                at = now()
                rows = read_bars(raw, s, at)
            if not rows:
                print(s, "no complete minutes")
                continue
            directory = DATA / "minutes" / s
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / (at.strftime("%Y%m%d%H%M%S%f") + ".json")
            path.write_bytes(raw)
            print(s, len(rows), rows[-1][1], flush=True)
            yield s, rows, at
        except Exception as exc:
            code = getattr(exc, "code", type(exc).__name__)
            print(s, code, flush=True)
            if code in (401, 403, 429):
                break


if __name__ == "__main__":
    list(capture())


def collect_history(end, blocks=10):
    key, c = credentials()
    grant = json.loads((DATA / "minute-grant.json").read_text())
    if grant.get("history") is not True or end >= now().date() or not 1 <= blocks <= 12:
        raise PermissionError("history")
    for i in range(blocks):
        last = end - dt.timedelta(days=20 * i)
        first = last - dt.timedelta(days=19)
        for s in STOCKS:
            path = DATA / "history" / s / (str(last) + ".json")
            if path.exists():
                continue
            if not c._minute_allowed(s, now()):
                return
            q = urllib.parse.urlencode(
                {
                    "from": first,
                    "to": last,
                    "timeframe": "1",
                    "fields": "open,high,low,close,volume",
                }
            )
            req = urllib.request.Request(
                "https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/"
                + s
                + "?"
                + q,
                headers={"X-API-KEY": key},
            )
            try:
                with _controlled_open(
                    c, req, timeout=15, symbol=s, scope="minute", reviewed_at=c.start
                ) as res:
                    raw = res.read(5000001)
                    rows = read_bars(raw, s, now())
                    if (
                        len(raw) > 5000000
                        or not rows
                        or any(not first <= r[1].date() <= last for r in rows)
                    ):
                        raise ValueError("invalid range")
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as f:
                    f.write(raw)
                print(s, last, len(rows), flush=True)
            except Exception as exc:
                print(s, last, getattr(exc, "code", type(exc).__name__), flush=True)
                return
            time.sleep(2.25)
