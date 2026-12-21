"""Integration tests on the supplied snapshot only. No writes or external traffic."""
import unittest
from unittest.mock import patch
from decimal import Decimal
import mysql.connector
from application import create_app,db
from application.services.labels import indicators


class Acceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()

    def test_01_session(self):
        with self.app.app_context():
            self.assertTrue(db.check())
            self.assertEqual(db.query("SELECT @@transaction_read_only AS ro")[0]["ro"],1)

    def test_02_selection(self):
        self.assertEqual(self.client.get("/api/v1/instruments/?q=2330").json["results"][0]["name"],"台積電")
        self.assertFalse(self.client.get("/api/v1/instruments/?q=%27%20OR%201=1").json["results"])
        self.assertEqual(self.client.get("/api/v1/quotes/9999/").status_code,404)

    def test_03_daily(self):
        r=self.client.get("/api/v1/history/2330/?limit=60&market=TWSE").json["results"]
        self.assertEqual(len(r),60)
        self.assertEqual(Decimal(r[-1]["close"]),Decimal("2195"))
        self.assertEqual(r[-1]["volume_shares"],28841692)
        self.assertEqual(r[-1]["trade_date"],"2026-12-21")
        self.assertTrue(all(a["trade_date"]<b["trade_date"] for a,b in zip(r,r[1:])))

    def test_04_model(self):
        j=self.client.get("/api/v4/forecasts/2330/?view=summary").json["forecasts"]
        self.assertEqual(j["opening"]["target_session"],"2026-12-22")
        self.assertAlmostEqual(j["opening"]["forecast"]["predicted_open"],2200.74,places=2)
        self.assertEqual(j["intraday"]["target_session"],"2026-12-16")
        self.assertEqual(j["intraday"]["forecast"]["reference_buy"],2010)
        self.assertNotIn("reference_buy",j["opening"]["forecast"])
        for h in ("3","5"):
            self.assertTrue(0<=j["opening"]["forecast"]["returns"][h]["win_probability"]<=1)

    def test_05_empty(self):
        for code in ("2303","6770"):
            f=self.client.get("/api/v4/forecasts/"+code+"/").json
            self.assertEqual(f["forecasts"],dict(opening=None,intraday=None))
            self.assertIsNone(f["historical_validation"])
        self.assertIsNone(indicators([])["ma20"])

    def test_06_bad_parameters(self):
        for path in ("v1/history/2330/?limit=0","v1/history/2330/?limit=501","v1/news/?symbol=2330&limit=65",
                     "v1/history/2330/?market=X","v3/experiments/2330/?horizon=7d",
                     "v3/overview/2330/?as_of=2099-01-01","v4/forecasts/2330/?intraday_slot=20:00"):
            self.assertEqual(self.client.get("/api/"+path).status_code,400,path)
        self.assertEqual(self.client.post("/api/v1/quotes/2330/").status_code,405)
        self.assertEqual(self.client.get("/missing").status_code,404)

    def test_07_source_failure(self):
        with patch("application.db.mysql.connector.connect",side_effect=mysql.connector.Error("sensitive")):
            r=self.client.get("/api/v1/history/2330/")
            self.assertEqual(r.status_code,503)
            self.assertNotIn(b"sensitive",r.data)
        self.assertEqual(self.client.get("/readyz").status_code,200)

    def test_08_exception(self):
        with patch("application.routes.market.daily",side_effect=RuntimeError("sensitive")):
            r=self.client.get("/api/v1/history/2330/")
            self.assertEqual(r.status_code,500)
            self.assertNotIn(b"sensitive",r.data)

    def test_09_scope(self):
        f=self.client.get("/api/v1/holdings/2330/").json
        self.assertEqual(f["revenues"][0]["revenue"],561906541000)
        self.assertTrue(self.client.get("/api/v1/news/?symbol=2330").json["results"])
        self.assertIsNone(self.client.get("/api/v3/predictions/2330/").json["probability"])
        self.assertIsNone(self.client.get("/api/v1/intraday/analysis/2330/").json["poll_after_seconds"])
        self.assertIsNone(self.client.get("/api/v1/intraday/next-range/2330/").json["valid_for_date"])
        news=self.client.get("/api/v1/news/?symbol=2330").json
        self.assertIsNone(news["news_evidence"]["direct_events"])
        self.assertEqual(news["results"][0]["link"],news["results"][0]["url"])
        archive=self.client.get("/api/v3/research-observations/2330/").json
        self.assertIsNone(archive["first_natural_prediction_status"])
        self.assertFalse(self.client.get("/api/v3/long-term/2330/").json["research_candidate"]["servable"])
        self.assertEqual(self.client.get("/api/v4/forecasts/2330/").json["historical_validation"]["cohort"],833)

    def test_10_pages(self):
        for path in ("/","/research/","/readyz","/healthz","/local/ci-status/"):
            self.assertEqual(self.client.get(path).status_code,200,path)


if __name__=="__main__":
    unittest.main()
