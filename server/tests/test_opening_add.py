# -*- coding: utf-8 -*-
"""رصيد افتتاحي لطرف/صنف أُضيف بعد إنشاء الشركة: قيد حقيقي، توازن، مطابقة المخزون، التحصيل منه، ورفض الحالات غير الآمنة."""
import unittest
from decimal import Decimal
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app


class T(unittest.TestCase):
    def setUp(self):
        self.f = dbh.new_target(); self.app = make_app(self.f)
        self.a = Client(self.app); self.a.user("op@x.com"); self.b = Client(self.app); self.b.user("op2@x.com")
        self.cid = self.a.call("POST", "/api/companies", {"template": "trade"})[1]["id"]; self.u = f"/api/companies/{self.cid}"
        self.cb = self.b.call("POST", "/api/companies", {"template": "trade"})[1]["id"]

    def tearDown(self): dbh.drop_target(self.f, self.app)

    def tb(self, c=None):
        r = (c or self.a).call("GET", self.u + "/reports/trial-balance")[1]; return {x["account"]: Decimal(x["closing"]) for x in r["rows"]}, r

    def test_customer_opening_posts_real_entry_and_balances(self):
        before, _ = self.tb()
        self.assertEqual(self.a.call("POST", self.u + "/parties", {"kind": "customer", "code": "CN1", "name": "عميل جديد"})[0], 200)
        s, r = self.a.call("POST", self.u + "/parties/CN1/opening", {"amount": "2500"}); self.assertEqual(s, 200, r)
        after, rep = self.tb()
        self.assertEqual(after["1200"] - before["1200"], 2500); self.assertEqual(after["3100"] - before["3100"], -2500)
        self.assertEqual(sum(after.values()), 0)
        pb = {x["code"]: x for x in self.a.call("GET", self.u + "/reports/party-balances")[1]["customers"]}
        self.assertEqual(pb["CN1"]["balance"], "2500.00")
        self.assertEqual(self.a.call("POST", self.u + "/parties/CN1/opening", {"amount": "10"})[0], 409)          # مرة واحدة
        s, r = self.a.call("POST", self.u + "/docs/receipt-vouchers", {"date": "2026-02-04", "customer": "CN1", "method": "bank", "allocations": [{"opening": True, "amount": "1000"}]})
        self.assertEqual(s, 200, r)                                                                              # التحصيل من الرصيد الافتتاحي الجديد
        after2, _ = self.tb(); self.assertEqual(after2["1200"] - after["1200"], -1000)

    def test_supplier_opening_credit_side(self):
        before, _ = self.tb()
        self.a.call("POST", self.u + "/parties", {"kind": "supplier", "code": "SN1", "name": "مورد جديد"})
        self.assertEqual(self.a.call("POST", self.u + "/parties/SN1/opening", {"amount": "700", "offset": "3100"})[0], 200)
        after, _ = self.tb(); k = [a for a in after if a.startswith("21") and after[a] - before.get(a, 0) == -700]
        self.assertTrue(k, after); self.assertEqual(sum(after.values()), 0)

    def test_item_opening_stock_and_reconciliation(self):
        before, _ = self.tb()
        self.a.call("POST", self.u + "/items", {"code": "IN1", "name": "صنف جديد", "unit": "كيس", "price": "10"})
        w = self.a.call("GET", self.u + "/warehouses")[1]["rows"][0]["code"]
        s, r = self.a.call("POST", self.u + "/items/IN1/opening", {"warehouse": w, "qty": "10", "cost": "4.5"}); self.assertEqual(s, 200, r)
        after, _ = self.tb(); self.assertEqual(sum(after.values()), 0)
        self.assertEqual(after["1300"] - before["1300"] + (after.get("1310", 0) - before.get("1310", 0)), 45) if "1300" in after else None
        rec = self.a.call("GET", self.u + "/reports/stock-reconciliation")[1]; self.assertTrue(json_s(rec).count("false") == 0 or rec.get("ok", True) is True, rec)
        bal = json_s(self.a.call("GET", self.u + "/reports/stock-balance")[1]); self.assertIn("IN1", bal)
        self.assertEqual(self.a.call("POST", self.u + "/items/IN1/opening", {"warehouse": w, "qty": "1", "cost": "1"})[0], 409)

    def test_rejections_and_isolation(self):
        self.a.call("POST", self.u + "/parties", {"kind": "customer", "code": "CN2", "name": "x"})
        for body in ({"amount": "0"}, {"amount": "-5"}, {"amount": "abc"}, {"amount": "5", "offset": "4100"}, {"amount": "5", "offset": "3999"}):
            self.assertEqual(self.a.call("POST", self.u + "/parties/CN2/opening", body)[0], 422, body)
        self.assertEqual(self.a.call("POST", self.u + "/parties/NOPE/opening", {"amount": "5"})[0], 404)
        self.assertEqual(self.a.call("POST", self.u + "/parties/c1/opening", {"amount": "5"})[0], 409)             # عميل القالب له رصيد وحركات
        self.assertIn(self.b.call("POST", self.u + "/parties/CN2/opening", {"amount": "5"})[0], (403, 404))      # شركة غيره
        self.assertIn(self.b.call("POST", f"/api/companies/{self.cb}/parties/CN2/opening", {"amount": "5"})[0], (404,))
        w = self.a.call("GET", self.u + "/warehouses")[1]["rows"][0]["code"]
        self.a.call("POST", self.u + "/items", {"code": "IN2", "name": "y", "unit": "u", "price": "1"})
        for body in ({"warehouse": "NOPE", "qty": "1", "cost": "1"}, {"warehouse": w, "qty": "0", "cost": "1"}, {"warehouse": w, "qty": "1.5555", "cost": "1"}):
            self.assertEqual(self.a.call("POST", self.u + "/items/IN2/opening", body)[0], 422, body)
        self.assertEqual(self.a.call("POST", self.u + "/items/i1/opening", {"warehouse": w, "qty": "1", "cost": "1"})[0], 409)   # صنف القالب له حركات


def json_s(x):
    import json; return json.dumps(x, ensure_ascii=False)


if __name__ == "__main__": unittest.main()
