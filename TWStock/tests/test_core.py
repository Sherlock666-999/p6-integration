"""Run inside TWStock against the local read-only web DB. No network calls or ledger writes."""

import unittest
import datetime as dt
import json
from decimal import Decimal
from application import create_app, db
from engine import Panel, buy, sell, grid, ordinary_stock_tick, digest
from cycle import schedule
from sources import STOCKS, TW
from pipeline import model_intraday
from minutes import FocusControl


class Contracts(unittest.TestCase):
    def test_time_slots(self):
        day = dt.datetime(2026, 12, 28, tzinfo=TW)
        slots = {i: schedule(day + dt.timedelta(minutes=i)) for i in range(1440)}
        self.assertEqual(sum("intraday" in v for v in slots.values()), 53)
        for m, k in [
            (515, "overseas"),
            (525, "preopen"),
            (545, "minutes"),
            (1190, "daily"),
            (1200, "evening"),
            (1205, "settle"),
            (1207, "settle"),
        ]:
            self.assertIn(k, slots[m])
        self.assertFalse(any(v for i, v in slots.items() if i < 510 or i > 1210))

    def test_grant_date_and_scope(self):
        from types import SimpleNamespace

        a = dt.datetime.now(TW)
        g = SimpleNamespace(authorized=["5347"], start=a, end=a + dt.timedelta(days=7))
        self.assertTrue(FocusControl._minute_allowed(g, "5347", a))
        self.assertFalse(FocusControl._minute_allowed(g, "2330", a))
        self.assertFalse(FocusControl._minute_allowed(g, "5347", g.end))

    def test_grid_and_fees(self):
        prices = grid(51, 46)
        self.assertIn(49.95, prices)
        self.assertNotIn(50.05, prices)
        self.assertTrue(
            all(
                Decimal(str(p)) % ordinary_stock_tick(Decimal(str(p))) == 0
                for p in prices
            )
        )
        self.assertEqual(buy(100), 100143)
        self.assertEqual(sell(100), 99557)


class Runtime(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()
        with cls.client.session_transaction() as session:
            session["workspace_user"] = cls.app.config["WORKSPACE_USER"]

    def test_select_only(self):
        with self.app.app_context():
            db.check()
            self.assertEqual(
                db.query("SELECT @@transaction_read_only AS ro")[0]["ro"], 1
            )
            self.assertTrue(
                all(
                    "UPDATE" not in str(r) and "INSERT" not in str(r)
                    for r in db.query("SHOW GRANTS")
                )
            )

    def test_universe(self):
        for s in STOCKS:
            m = "TPEX" if s == "5347" else "TWSE"
            self.assertEqual(
                self.client.get("/api/v1/instruments/?q=" + s).json["results"][0][
                    "exchange"
                ],
                m,
            )
            a = self.client.get("/api/v4/forecasts/" + s + "/?market=" + m).json
            self.assertEqual(a["symbol"], s)
            self.assertEqual(a["audit"]["stock"], s)
            self.assertFalse(a["audit"]["approved"])
            f = a["forecasts"]["opening"]
            self.assertEqual(f["market"], m)
            x = f["forecast"]
            self.assertTrue(
                x["trained_through"] < x["feature_day"] < f["target_session"]
            )
            self.assertFalse(x["news_applied"])
            self.assertTrue(
                x["price_band"][0] <= x["order"]["price"] <= x["price_band"][1]
            )
            for h in ("3", "5"):
                self.assertTrue(0 <= x["returns"][h]["win_probability"] <= 1)
            for path in ("history", "holdings", "intraday/candles", "quotes"):
                r = self.client.get("/api/v1/" + path + "/" + s + "/?market=" + m)
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.json["symbol"], s)
            rows = self.client.get("/api/v1/news/?symbol=" + s + "&market=" + m).json[
                "results"
            ]
            self.assertTrue(all(r["stock_id"] in (s, None) for r in rows))
        self.assertEqual(
            self.client.get("/api/v4/forecasts/5347/?market=TWSE").status_code, 404
        )
        self.assertEqual(self.client.get("/api/v1/quotes/2454/").status_code, 404)

    def test_maturity_and_no_lookahead(self):
        p = Panel("2330")
        cut = p.n - 20
        f, m = p.fit(cut)
        initial = f(cut)
        self.assertLess(p.dates.index(m["trained_through"]), cut - 10)
        p.op[cut:] *= 2
        p.lo[cut:] *= 0.8
        p.close[cut:] *= 1.5
        g, new = p.fit(cut)
        self.assertEqual(m, new)
        self.assertEqual(initial, g(cut))

    def test_record_hash(self):
        with self.app.app_context():
            for r in db.query("SELECT * FROM predictions"):
                obj = json.loads(r["payload"])
                key = obj.pop("forecast_hash")
                self.assertEqual(
                    digest(
                        [
                            r["stock_id"],
                            str(r["target_date"]),
                            r["generated_at"].isoformat(),
                            obj,
                        ]
                    ),
                    key,
                )

    def test_intraday_replay(self):
        # Local evidence only. No write cursor, no created predictions.
        import mysql.connector

        with mysql.connector.connect(**self.app.config["DATABASE"]) as con:
            with con.cursor() as cur:
                cur.execute("SET SESSION TRANSACTION READ ONLY")
                for s in STOCKS:
                    p = Panel(s)
                    for slot in ("09:05", "10:30", "12:00", "13:00"):
                        r = model_intraday(
                            cur,
                            p,
                            p.dates[-1],
                            slot,
                            [p.ref[-1] * 0.9, p.ref[-1], p.ref[-1] * 1.1],
                        )
                        self.assertGreaterEqual(r["samples"], 60)
                        self.assertLessEqual(
                            r["strict_penetration_probability"], r["touch_probability"]
                        )
                        for h in ("3", "5"):
                            self.assertGreaterEqual(r["returns"][h]["samples"], 20)

    def test_delayed_outcomes_on_real_history(self):
        from pipeline import outcome
        from engine import buy
        import mysql.connector

        with mysql.connector.connect(**self.app.config["DATABASE"]) as con:
            with con.cursor() as cur:
                cur.execute("SET SESSION TRANSACTION READ ONLY")
                for s in STOCKS:
                    p = Panel(s)
                    i = p.n - 6
                    day = p.dates[i]
                    issued = dt.datetime.fromisoformat(day + "T10:30:25")
                    record = model_intraday(
                        cur, p, day, "10:30", [p.ref[i] * 0.9, p.ref[i], p.ref[i] * 1.1]
                    )
                    for h in (3, 5):
                        self.assertIsNone(
                            outcome(cur, p, p.n - 1, h, "intraday", record, issued)
                        )
                        result = outcome(cur, p, i, h, "intraday", record, issued)
                        self.assertEqual(result["exit_day"], p.dates[i + h - 1])
                        cur.execute(
                            "SELECT MIN(low_price) FROM minute_prices WHERE stock_id=%s AND bar_time>%s AND DATE(bar_time)=%s AND volume>0",
                            (s, issued, day),
                        )
                        low = cur.fetchone()[0]
                        limit = record["reference_buy"]
                        if float(low) < limit:
                            self.assertAlmostEqual(
                                result["net"], p.payout(i, h) / buy(limit) - 1
                            )
                        else:
                            self.assertIsNone(result["net"])
                        equal = outcome(
                            cur,
                            p,
                            i,
                            h,
                            "intraday",
                            dict(reference_buy=float(low)),
                            issued,
                        )
                        self.assertIsNone(equal["net"])


if __name__ == "__main__":
    unittest.main()
