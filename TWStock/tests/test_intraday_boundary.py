"""Cross-check the SQL time comparison with the minute bars used for settlement."""

import datetime as dt
import unittest
from unittest.mock import patch

import mysql.connector

import pipeline
from application import create_app


class IntradayBoundaryTests(unittest.TestCase):
    def test_strictly_later_minute_only(self):
        # Real observations. Derive the oracle from full timestamps, independent
        # of MySQL's interpretation of comparisons against HH:MM text.
        panel = pipeline.Panel("5347")
        i = panel.n - 6
        day = panel.dates[i]
        slot = "09:05"
        with mysql.connector.connect(**create_app().config["DATABASE"]) as conn:
            with conn.cursor() as cur:
                cur.execute("SET SESSION TRANSACTION READ ONLY")
                cur.execute(
                    "SELECT bar_time,low_price FROM minute_prices "
                    "WHERE stock_id=%s AND bar_time<%s AND volume>0",
                    (panel.s, panel.dates[i - 14]),
                )
                lows = {}
                for stamp, low in cur.fetchall():
                    date = stamp.date().isoformat()
                    if stamp.time() > dt.time(9, 5):
                        lows[date] = min(lows.get(date, low), low)
                with patch.object(pipeline, "intraday_forecast",
                                  wraps=pipeline.intraday_forecast) as forecast:
                    ref = float(panel.ref[i])
                    result = pipeline.model_intraday(
                        cur, panel, day, slot, [ref * .9, ref, ref * 1.1]
                    )
                self.assertLess(result["minute_at"], day + "T" + slot)
                scenarios = forecast.call_args.args[3]
                self.assertTrue(scenarios)
                for row in scenarios:
                    self.assertLessEqual(row["i"] + 15, i)
                    self.assertEqual(row["low"], lows[panel.dates[row["i"]]])
