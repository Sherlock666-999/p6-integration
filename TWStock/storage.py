"""Isolated writer. The website has no database write privileges."""

from sources import (
    DATA,
    now,
    dt,
    TW,
    STOCKS,
    company_row,
    flows,
    data,
    document,
    verified,
    hashlib,
    roc,
    CACHE,
)
import mysql.connector
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from contextlib import contextmanager


@contextmanager
def writer():
    with mysql.connector.connect(
        host="127.0.0.1",
        port=33319,
        user="core_ingest",
        password=(DATA / "ingest").read_text(),
        database="twstock_core",
        use_pure=True,
        connection_timeout=6,
        read_timeout=30,
        write_timeout=30,
    ) as db:
        with db.cursor() as cur:
            cur.execute("SELECT @@port,DATABASE(),CURRENT_USER(),@@datadir")
            port, name, user, home = cur.fetchone()
            if (port, name, user) != (
                33319,
                "twstock_core",
                "core_ingest@localhost",
            ) or not (DATA / "mysql").samefile(home):
                raise RuntimeError("Wrong instance")
            yield cur
            db.commit()


def save(cur, table, rows, updates=""):
    if not rows:
        return
    sql = "INSERT INTO " + table + " VALUES (" + ",".join(["%s"] * len(rows[0])) + ")"
    if updates:
        sql += " AS incoming ON DUPLICATE KEY UPDATE " + ",".join(
            k + "=incoming." + k for k in updates.split()
        )
    for start in range(0, len(rows), 750):
        cur.executemany(sql, rows[start : start + 750])


def log(cur, key, msg):
    save(cur, "update_log", [(now().replace(tzinfo=None), key, str(msg)[:120])])


def fundamentals(cur, s):
    per = {r["date"]: r for r in data("per", s)}
    date = max(per)
    v = per[date]
    reports = {}
    for r in data("fin", s):
        reports.setdefault(r["date"], {})[r["type"]] = r["value"]
    rows = []
    for day, r in reports.items():
        if not r.get("Revenue"):
            continue

        def percent(k):
            return 100 * r[k] / r["Revenue"] if k in r else None

        rows.append(
            (
                s,
                date,
                date,
                day,
                r.get("EPS"),
                None,
                v["PER"] or None,
                v["PBR"] or None,
                v["dividend_yield"],
                percent("GrossProfit"),
                percent("IncomeAfterTaxes"),
                None,
                "FinMind",
            )
        )
    save(
        cur,
        "fundamentals",
        rows,
        "pe_date valuation_date eps pe_ratio pb_ratio dividend_yield gross_margin net_margin",
    )
    sales = {
        int(r["revenue_year"]) * 12 + int(r["revenue_month"]) - 1: r["revenue"]
        for r in data("sales", s)
        if r["create_time"] <= now().date().isoformat()
    }

    def change(i, j):
        return (sales[i] / sales[i - j] - 1) * 100 if sales.get(i - j) else None

    save(
        cur,
        "monthly_revenues",
        [
            (
                s,
                dt.date(i // 12, i % 12 + 1, 1),
                v,
                change(i, 1),
                change(i, 12),
                "FinMind",
            )
            for i, v in sales.items()
        ],
        "revenue mom_pct yoy_pct",
    )


def prices(cur, s, full):
    last = verified(s)
    name, market, company = STOCKS[s]
    row = company_row(s)
    cap = row.get("實收資本額", row.get("Paidin.Capital.NTDollars"))
    date = row.get("成立日期", row.get("DateOfIncorporation"))
    save(
        cur,
        "stocks",
        [
            (
                s,
                name,
                market,
                "半導體業",
                company,
                None,
                int(cap),
                dt.datetime.strptime(date, "%Y%m%d").date(),
                "TPEx" if s == "5347" else "TWSE",
            )
        ],
        "capital",
    )
    bars = data("bars", s)
    start = bars[0 if full else -10]["date"]
    valid = [
        (
            s,
            r["date"],
            r["open"],
            r["max"],
            r["min"],
            r["close"],
            r["Trading_Volume"],
            "FinMind",
        )
        for r in bars
        if r["date"] >= start and r["min"] > 0 and r["Trading_Volume"] > 0
    ]
    save(
        cur, "daily_prices", valid, "open_price high_price low_price close_price volume"
    )
    save(
        cur,
        "institutional",
        [(s, d, *f, "FinMind") for d, f in flows(s).items() if d >= start],
        "foreign_net trust_net dealer_net",
    )
    fundamentals(cur, s)
    log(cur, s + "-daily", last)
    r = bars[-1]
    note(
        cur,
        s,
        "company",
        name + "收盤 " + str(r["close"]) + " 元",
        "開盤 "
        + str(r["open"])
        + "，最高 "
        + str(r["max"])
        + "，最低 "
        + str(r["min"])
        + "，成交 "
        + format(r["Trading_Volume"], ",")
        + " 股。",
        None,
        dt.datetime.fromisoformat(last + "T13:30:00"),
        "收盤行情彙整",
    )


def note(cur, s, kind, title, summary, link, stamp, source):
    if stamp > now().replace(tzinfo=None):
        return
    key = int(
        hashlib.sha256(str((source, s, title, stamp)).encode()).hexdigest()[:8], 16
    )
    save(
        cur,
        "news",
        [(key, s, kind, title[:160], summary[:600], link, stamp, source)],
        "summary",
    )


def news(cur):
    for key in ("mops", "mopsotc"):
        if not (CACHE / key).exists():
            continue
        for item in document(key):
            r = {k.strip(): v for k, v in item.items()}
            s = r.get("公司代號", r.get("SecuritiesCompanyCode"))
            if s not in STOCKS:
                continue
            stamp = dt.datetime.strptime(
                roc(r["發言日期"]) + r["發言時間"].zfill(6), "%Y-%m-%d%H%M%S"
            )
            note(
                cur,
                s,
                "announcement",
                r["主旨"].strip(),
                "公開資訊觀測站重大訊息",
                "https://mops.twse.com.tw/",
                stamp,
                "MOPS",
            )
    if (CACHE / "fed").exists():
        for r in ET.fromstring((CACHE / "fed").read_bytes()).findall(".//item"):
            at = (
                parsedate_to_datetime(r.findtext("pubDate"))
                .astimezone(TW)
                .replace(tzinfo=None)
            )
            note(
                cur,
                None,
                "international",
                r.findtext("title"),
                r.findtext("category") or "Fed",
                r.findtext("link"),
                at,
                "Federal Reserve",
            )
    for key in ["mops", "mopsotc", "fed"]:
        if (CACHE / key).exists():
            log(
                cur,
                key,
                dt.datetime.fromtimestamp(
                    (CACHE / key).stat().st_mtime, TW
                ).isoformat(),
            )


def minutes(cur, rows):
    save(
        cur, "minute_prices", rows, "open_price high_price low_price close_price volume"
    )
    if rows:
        log(cur, rows[0][0] + "-minutes", rows[-1][1])


def bootstrap():
    from minutes import read_bars

    for s in STOCKS:
        with writer() as cur:
            prices(cur, s, True)
        count = 0
        for part in ["history", "minutes"]:
            for path in sorted((DATA / part / s).glob("*.json")):
                rows = read_bars(path.read_bytes(), s, now())
                with writer() as cur:
                    minutes(cur, rows)
                count += len(rows)
        print(s, count, flush=True)
    with writer() as cur:
        news(cur)


if __name__ == "__main__":
    bootstrap()
