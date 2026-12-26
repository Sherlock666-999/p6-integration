import unittest

from application import create_app
from application.services.price_review import ladder
from sources import STOCKS


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.client = create_app().test_client()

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
            best = max(prices["rows"], key=lambda r: (r["both"], r["both"]*r["penetration"], -r["price"]))
            self.assertEqual(best["price"], order["price"])
            for h in ("3", "5"):
                self.assertAlmostEqual(best["p"+h], order[h]["win_probability"])
            summary = self.client.get(route + "?view=summary&market=" + market).get_json()
            self.assertNotIn("review", summary)
            self.assertEqual(summary["forecasts"]["opening"]["forecast"], f)
            for i,h in enumerate(("3","5")):
                d=summary["decision_review"][h]
                self.assertEqual(len(d["peers"]),4)
                self.assertAlmostEqual(d["ev"],max(v["penetration"]*v["means"][i] for v in prices["rows"]))
                self.assertTrue(0<=d["dynamic"]<=1)
                self.assertTrue(d["reasons"])
            if s != "2330":
                self.assertEqual(self.client.get(route+"archive/?market="+market).status_code, 404)

    def test_invalid_hash(self):
        with self.assertRaises(ValueError):
            ladder("2330", "../invalid", "", False, "", (), "")

    def test_state_machine(self):
        from application.services.opportunities import decide
        q=dict(win_probability=.55, ev=.01, penetration=.3, samples=85)
        self.assertEqual(decide(q,False,True)["action"],"TRADE")
        self.assertEqual(decide(q,False)["status"],"僅研究條件成立")
        self.assertEqual(decide(q,True,True)["action"],"NO_TRADE")
        for name,value in [("win_probability",.5),("ev",0),("penetration",.24),("samples",59)]:
            self.assertEqual(decide(dict(q,**{name:value}),False,True)["status"],"條件未齊")
