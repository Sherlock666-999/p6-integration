"""Read-only public data ingestion. Never commit cache, credentials or news bodies."""

import datetime as dt
import hashlib
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / ".private"
CACHE = DATA / "cache"
TW = dt.timezone(dt.timedelta(hours=8))


def now():
    return dt.datetime.now(TW)


STOCKS = {
    "2330": ("台積電", "上市", "台灣積體電路製造股份有限公司"),
    "2303": ("聯電", "上市", "聯華電子股份有限公司"),
    "5347": ("世界", "上櫃", "世界先進積體電路股份有限公司"),
    "6770": ("力積電", "上市", "力晶積成電子製造股份有限公司"),
}
SETS = {
    "bars": ("TaiwanStockPrice", "2022-01-01"),
    "actions": ("TaiwanStockDividendResult", "2022-01-01"),
    "flow": ("TaiwanStockInstitutionalInvestorsBuySell", "2022-01-01"),
    "sales": ("TaiwanStockMonthRevenue", "2024-01-01"),
    "per": ("TaiwanStockPER", "2026-01-01"),
    "fin": ("TaiwanStockFinancialStatements", "2025-01-01"),
}
US = {"SOX": "^SOX", "NDX": "^IXIC", "TSM": "TSM"}


def fetch(key, url, ttl=21600, xml=False):
    CACHE.mkdir(exist_ok=True, parents=True)
    p = CACHE / key
    if p.exists() and 0 <= time.time() - p.stat().st_mtime < ttl:
        raw = p.read_bytes()
    else:
        time.sleep(1.4)
        req = urllib.request.Request(url, headers={"User-Agent": "TWStock-Private/1.0"})
        with urllib.request.urlopen(req, timeout=18) as res:
            raw = res.read(12000000)
        if not xml:
            doc = json.loads(raw)
            if isinstance(doc, dict) and (
                "status" in doc
                and doc["status"] != 200
                or "data" in doc
                and not doc["data"]
            ):
                raise ValueError(str(doc.get("msg"))[:90])
        else:
            import xml.etree.ElementTree as ET

            ET.fromstring(raw)
        temp = p.with_suffix(".part")
        temp.write_bytes(raw)
        temp.replace(p)
        with (DATA / "sources.jsonl").open("a", encoding="utf8") as f:
            f.write(
                json.dumps(
                    [now().isoformat(), key, url, hashlib.sha256(raw).hexdigest()]
                )
                + "\n"
            )
    return raw if xml else json.loads(raw)


def refresh(us_only=False):
    mapping = {
        s + "-" + k: (ds, s, start) for k, (ds, start) in SETS.items() for s in STOCKS
    }
    if us_only:
        mapping.clear()
    mapping.update({k: ("USStockPrice", s, "2022-01-01") for k, s in US.items()})
    for name, (ds, s, start) in mapping.items():
        try:
            url = "https://api.finmindtrade.com/api/v4/data?" + urllib.parse.urlencode(
                dict(dataset=ds, data_id=s, start_date=start)
            )
            rows = fetch(name, url, ttl=14400)["data"]
            print(name, len(rows), rows[-1].get("date"), flush=True)
        except Exception as exc:
            print(name, type(exc).__name__, getattr(exc, "code", ""), flush=True)
            if getattr(exc, "code", 0) in (402, 429):
                break


if __name__ == "__main__":
    refresh()


def document(key):
    return json.loads((CACHE / key).read_bytes())


def data(key, s=None):
    rows = document((s + "-" if s else "") + key)["data"]
    expected = US.get(key, "TAIEX" if key == "index" else s)
    if expected and any(r["stock_id"] != expected for r in rows):
        raise ValueError("cross-security")
    return rows


def sessions():
    return sorted(r["date"] for r in data("tradecal"))


def next_day(day):
    return next(d for d in sessions() if d > day)


def roc(v):
    return str(1911 + int(v[:3])) + "-" + v[3:5] + "-" + v[5:7]


def bounds(s, day, target):
    if next_day(day) != target:
        raise ValueError("calendar")
    if s == "5347":
        row = next(r for r in document("otcmarket") if r["SecuritiesCompanyCode"] == s)
        if roc(row["Date"]) != day:
            raise ValueError("old TPEX bounds")
        return [
            float(row[k])
            for k in ("NextLimitDown", "NextReferencePrice", "NextLimitUp")
        ]
    result = document("bounds-" + target.replace("-", ""))
    if result["date"] != target.replace("-", ""):
        raise ValueError("wrong TWSE bounds")
    row = next(r for r in result["data"] if r[0] == s)
    return [float(row[i].replace(",", "")) for i in (4, 3, 2)]


def company_row(s):
    return next(
        r
        for r in document("otc" if s == "5347" else "listed")
        if r.get("公司代號", r.get("SecuritiesCompanyCode")) == s
    )


def flows(s):
    vals = {}
    for row in data("flow", s):
        vals.setdefault(row["date"], {})[row["name"]] = row["buy"] - row["sell"]
    return {
        k: (
            v["Foreign_Investor"],
            v["Investment_Trust"],
            v["Dealer_self"] + v["Dealer_Hedging"],
        )
        for k, v in vals.items()
        if {"Foreign_Investor", "Investment_Trust", "Dealer_self", "Dealer_Hedging"}
        <= v.keys()
    }


def verified(s):
    row = data("bars", s)[-1]
    otc = s == "5347"
    r = next(
        r
        for r in document("otcmarket" if otc else "board")
        if r.get("Code", r.get("SecuritiesCompanyCode")) == s
    )
    keys = (
        ["Open", "High", "Low", "Close", "TradingShares"]
        if otc
        else [
            "OpeningPrice",
            "HighestPrice",
            "LowestPrice",
            "ClosingPrice",
            "TradeVolume",
        ]
    )
    if (
        roc(r["Date"]) != row["date"]
        or row["date"] > now().date().isoformat()
        or any(
            float(r[k].replace(",", "")) != row[b]
            for k, b in zip(keys, ("open", "max", "min", "close", "Trading_Volume"))
        )
    ):
        raise ValueError("exchange mismatch")
    return row["date"]


def sync_public(news_only=False):
    tw = "https://openapi.twse.com.tw/v1/"
    otc = "https://www.tpex.org.tw/openapi/v1/"
    feeds = {
        "mops": tw + "opendata/t187ap04_L",
        "mopsotc": otc + "mopsfin_t187ap04_O",
        "fed": "https://www.federalreserve.gov/feeds/press_all.xml",
    }
    if not news_only:
        feeds.update(
            listed=tw + "opendata/t187ap03_L",
            otc=otc + "mopsfin_t187ap03_O",
            board=tw + "exchangeReport/STOCK_DAY_ALL",
            otcmarket=otc + "tpex_mainboard_daily_close_quotes",
            tradecal="https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockTradingDate",
            index="https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockPrice&data_id=TAIEX&start_date=2022-01-01",
        )
    for k, url in feeds.items():
        try:
            fetch(
                k,
                url,
                ttl=900 if k == "fed" else 295 if k.startswith("mops") else 21600,
                xml=k == "fed",
            )
        except Exception as e:
            print(k, type(e).__name__, flush=True)
    if not news_only:
        target = next_day(verified("2330")).replace("-", "")
        fetch(
            "bounds-" + target,
            "https://www.twse.com.tw/exchangeReport/TWT84U?response=json&date="
            + target,
            ttl=21600,
        )
