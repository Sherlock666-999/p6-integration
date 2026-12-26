import unittest
from tempfile import TemporaryDirectory

from application import create_app
from application.services.price_review import ladder
from sources import STOCKS


class ReviewTests(unittest.TestCase):
    def setUp(self):
        app = create_app()
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["workspace_user"] = app.config["WORKSPACE_USER"]

    def test_issuer_isolation(self):
        for s in STOCKS:
            market = "TPEX" if s == "5347" else "TWSE"
            route = f"/api/v4/forecasts/{s}/"
            response = self.client.get(route + "?market=" + market)
            self.assertEqual(response.status_code, 200)
            data = response.get_json()
            f = data["forecasts"]["opening"]["forecast"]
            review = data["review"]
            if "history" in review:
                self.assertEqual(review["history"]["stock"], s)
            prices = review["prices"]
            order = f["order"]
            self.assertEqual(len(prices["rows"]), order["ticks"])
            self.assertTrue(all("eligible" in row for row in prices["rows"]))
            eligible = [r for r in prices["rows"] if r["eligible"]]
            self.assertTrue(eligible)
            best = max(eligible, key=lambda r: (r["both"], r["both"]*r["penetration"], -r["price"]))
            self.assertEqual(best["price"], order["price"])
            self.assertEqual(prices["methods"]["3"]["P0"]["price"], order["price"])
            self.assertEqual(prices["methods"]["5"]["P0"]["price"], order["price"])
            for h in ("3", "5"):
                self.assertAlmostEqual(prices["methods"][h]["P0"]["p_win_given_fill"], order[h]["win_probability"])
                self.assertAlmostEqual(prices["methods"][h]["P0"]["e_net_given_fill"], order[h]["mean"])
                for method in ("P0", "P1", "P2", "P3"):
                    item=prices["methods"][h][method]
                    self.assertIn(item["price"],[row["price"] for row in prices["rows"]])
                    self.assertAlmostEqual(item["e_order"],item["penetration"]*item["e_net_given_fill"])
            summary = self.client.get(route + "?view=summary&market=" + market).get_json()
            self.assertNotIn("review", summary)
            self.assertEqual(summary["forecasts"]["opening"]["forecast"], f)
            for i,h in enumerate(("3","5")):
                d=summary["decision_review"][h]
                self.assertEqual(len(d["peers"]),4)
                self.assertEqual([v["rank"] for v in d["peers"]],list(range(1,5)))
                self.assertEqual(d["peers"],sorted(d["peers"],key=lambda v:(-v["ev"],v["symbol"])))
                self.assertAlmostEqual(d["ev"],max(v["penetration"]*v["means"][i] for v in eligible))
                self.assertTrue(0<=d["dynamic"]<=1)
                self.assertTrue(d["reasons"])
            if s != "2330":
                self.assertEqual(self.client.get(route+"archive/?market="+market).status_code, 404)

    def test_invalid_hash(self):
        with self.assertRaises(ValueError):
            ladder("2330", "../invalid", "", False, "", (), "")

    def test_state_machine(self):
        from application.services.opportunities import decide
        from application.services.price_review import expected_shortfall
        q=dict(win_probability=.35, ev=.01, penetration=.3, samples=85,ess=70,price=100)
        self.assertEqual(decide(q,False,True)["action"],"QUALIFIED")
        self.assertEqual(decide(q,False)["status"],"WATCH")
        self.assertEqual(decide(q,False,recorded=True)["action"],"PAPER_TRADE")
        self.assertEqual(decide(q,True,True)["action"],"NO_TRADE")
        self.assertEqual(decide(dict(q,ev=-.001),False)["status"],"RISK_BLOCKED")
        self.assertEqual(decide(dict(q,win_probability=.2),False)["status"],"WATCH")
        self.assertEqual(decide(dict(q,win_probability=.2),False,recorded=True)["action"],"PAPER_TRADE")
        self.assertEqual(decide(dict(q,ev=0),False)["status"],"RISK_BLOCKED")
        self.assertEqual(decide(dict(q,penetration=.24),False)["status"],"WATCH")
        self.assertEqual(decide(dict(q,ess=59),False)["status"],"WATCH")
        self.assertEqual(decide({},False)["status"],"INSUFFICIENT_DATA")
        self.assertEqual(decide(None,True)["status"],"HISTORICAL")
        self.assertAlmostEqual(expected_shortfall([.02,.10,.99],[.08,.12,0],.05),.10)

    def test_shadow_ledger_is_idempotent_and_isolated(self):
        from shadow_ledger import append, contains, stats
        row=dict(symbol="2330",forecast_hash="forecast-v1",horizon=3,
                 target_session="2026-12-28",stage="evening",status="WATCH",
                 action="NO_TRADE",real_order_sent=False)
        with TemporaryDirectory() as temp:
            self.assertEqual(append([row],temp),1)
            self.assertEqual(append([row],temp),0)
            self.assertTrue(contains("2330","forecast-v1",3,temp))
            self.assertFalse(contains("2303","forecast-v1",3,temp))
            self.assertEqual(stats("2330",temp)["count"],1)

    def test_release_requires_full_prospective_gates(self):
        from opportunity import POLICY
        from application.services.opportunities import release_passes
        policy = POLICY["formal_release"]
        evidence = dict(
            strategy="limit-ev-v1", stock="2330", stage="evening", hold=3,
            approved=True, track="prospective", non_overlapping=True,
            prospective_days=60, mature_fills=50, win=.35, ev_lower95_20d=.0001,
            risk_passed=True, penetration_passed=True, sharpe=1.0,
            sortino=1.5, calmar=1.0, pf=1.3, mdd=.15, alpha=.001, ev=.001,
        )
        self.assertTrue(release_passes(evidence, "2330", "evening", "3", policy))
        self.assertFalse(release_passes(dict(evidence, ev_lower95_20d=0.0), "2330", "evening", "3", policy))
        self.assertFalse(release_passes(dict(evidence, ev_lower95_20d=-.0001), "2330", "evening", "3", policy))
        self.assertFalse(release_passes(dict(evidence, prospective_days=59), "2330", "evening", "3", policy))
        self.assertFalse(release_passes(dict(evidence, mdd=.150001), "2330", "evening", "3", policy))
        self.assertFalse(release_passes(dict(evidence, alpha=-.001), "2330", "evening", "3", policy))
        self.assertFalse(release_passes({k:v for k,v in evidence.items() if k!="prospective_days"}, "2330", "evening", "3", policy))
        self.assertFalse(release_passes({k:v for k,v in evidence.items() if k!="ev_lower95_20d"}, "2330", "evening", "3", policy))
