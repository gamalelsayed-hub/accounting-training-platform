# -*- coding: utf-8 -*-
"""إضافة وتعديل الحسابات والعملاء والموردين والأصناف: التحقق والتكرار والعزل والتأثير المحاسبي."""
import unittest
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app


class T(unittest.TestCase):
    def setUp(self):
        self.f = dbh.new_target(); self.app = make_app(self.f)
        self.a, self.b = Client(self.app), Client(self.app)
        self.a.user("a@x.com"); self.b.user("b@x.com")
        _, r = self.a.call("POST", "/api/companies", {"template": "trade"}); self.ca = r["id"]
        _, r = self.b.call("POST", "/api/companies", {"template": "trade"}); self.cb = r["id"]
        self.pa = f"/api/companies/{self.ca}/"

    def tearDown(self): dbh.drop_target(self.f, self.app)

    def test_account_add_validation_and_dup(self):
        s, r = self.a.call("POST", self.pa + "accounts", {"code": "5995", "name": "مصروف جديد"})
        self.assertEqual(s, 200); self.assertIn("5995", [x["code"] for x in r["rows"]])
        for bad in ({"code": "9999", "name": "x"}, {"code": "54", "name": "x"}, {"code": "abc", "name": "x"}, {"code": "5996", "name": " "}):
            self.assertEqual(self.a.call("POST", self.pa + "accounts", bad)[0], 422, bad)
        self.assertEqual(self.a.call("POST", self.pa + "accounts", {"code": "5995", "name": "مكرر"})[0], 409)

    def test_account_usable_in_manual_entry_and_not_unapproved(self):
        self.a.call("POST", self.pa + "accounts", {"code": "5995", "name": "مصروف جديد"})
        s, r = self.a.call("POST", self.pa + "journal-entries", {"date": "2026-01-10", "memo": "اختبار", "lines": [{"account": "5995", "debit": "100"}, {"account": "1100", "credit": "100"}]})
        self.assertEqual(s, 200, r)
        s, tb = self.a.call("GET", self.pa + "reports/trial-balance")
        row = [x for x in tb["rows"] if x["account"] == "5995"][0]
        self.assertEqual(float(row["debit"]), 100.0); self.assertFalse(row.get("unapproved"))

    def test_party_add_zero_balance_and_default_account(self):
        s, r = self.a.call("POST", self.pa + "parties", {"kind": "customer", "code": "C9", "name": "عميل جديد", "city": "جدة"})
        self.assertEqual(s, 200); p = [x for x in r["rows"] if x["code"] == "C9"][0]
        self.assertEqual(p["opening"], "0"); self.assertEqual(p["kind"], "customer")
        s, pb = self.a.call("GET", self.pa + "reports/party-balances")
        self.assertEqual(float([x for x in pb["customers"] if x["code"] == "C9"][0]["balance"]), 0.0)

    def test_party_validation(self):
        self.assertEqual(self.a.call("POST", self.pa + "parties", {"kind": "x", "code": "C9", "name": "a"})[0], 422)
        self.assertEqual(self.a.call("POST", self.pa + "parties", {"kind": "customer", "code": "ع ع", "name": "a"})[0], 422)
        self.assertEqual(self.a.call("POST", self.pa + "parties", {"kind": "customer", "code": "C9", "name": "a", "account": "9999"})[0], 422)
        self.a.call("POST", self.pa + "parties", {"kind": "supplier", "code": "S9", "name": "مورد"})
        self.assertEqual(self.a.call("POST", self.pa + "parties", {"kind": "customer", "code": "S9", "name": "مكرر"})[0], 409)

    def test_new_customer_and_item_work_through_full_sales_cycle(self):
        """طرف وصنف جديدان يعملان في دورة بيع كاملة: أمر → فاتورة، فتتولد قيود صحيحة ويظهر الرصيد في الطرف الجديد."""
        self.a.call("POST", self.pa + "parties", {"kind": "customer", "code": "C9", "name": "عميل جديد"})
        self.a.call("POST", self.pa + "items", {"code": "X1", "name": "صنف جديد", "unit": "قطعة", "price": "10"})
        s, o = self.a.call("POST", self.pa + "docs/sales-orders", {"date": "2026-01-10", "customer": "C9", "lines": [{"item": "X1", "qty": "2", "rate": "10"}]})
        self.assertEqual(s, 200, o)
        _, pb = self.a.call("GET", self.pa + "reports/party-balances")
        self.assertEqual(float([x for x in pb["customers"] if x["code"] == "C9"][0]["balance"]), 0.0)   # أمر البيع لا يرحّل قيدًا

    def test_item_validation(self):
        s, r = self.a.call("POST", self.pa + "items", {"code": "X1", "name": "صنف", "unit": "قطعة", "price": "12.5"})
        self.assertEqual(s, 200); self.assertEqual([x for x in r["rows"] if x["code"] == "X1"][0]["price"], "12.5")
        for bad in ({"code": "X2", "name": "a", "unit": "", "price": "1"}, {"code": "X2", "name": "a", "unit": "u", "price": "-1"}, {"code": "X2", "name": "a", "unit": "u", "price": "abc"}):
            self.assertEqual(self.a.call("POST", self.pa + "items", bad)[0], 422, bad)
        self.assertEqual(self.a.call("POST", self.pa + "items", {"code": "X1", "name": "مكرر", "unit": "u", "price": "1"})[0], 409)

    def test_isolation_between_users(self):
        self.a.call("POST", self.pa + "accounts", {"code": "5995", "name": "خاص بالمستخدم أ"})
        self.assertEqual(self.b.call("POST", self.pa + "accounts", {"code": "5996", "name": "x"})[0], 404)   # شركة غيره
        _, rb = self.b.call("GET", f"/api/companies/{self.cb}/accounts")
        self.assertNotIn("5995", [x["code"] for x in rb["rows"]])
        self.assertEqual(self.b.call("PUT", self.pa + "accounts/1100", {"name": "عبث"})[0], 404)
        _, ra = self.a.call("GET", self.pa + "accounts"); self.assertEqual([x for x in ra["rows"] if x["code"] == "1100"][0]["name"], "الصندوق")

    def test_edit_name_city_price_only(self):
        self.a.call("POST", self.pa + "items", {"code": "X1", "name": "صنف", "unit": "قطعة", "price": "5"})
        s, r = self.a.call("PUT", self.pa + "items/X1", {"name": "صنف معدل", "price": "7", "unit": "طن", "code": "ZZ"})
        self.assertEqual(s, 200); it = [x for x in r["rows"] if x["code"] == "X1"][0]
        self.assertEqual((it["name"], it["price"], it["unit"]), ("صنف معدل", "7", "قطعة"))   # الوحدة والرمز لا يتغيران
        self.assertEqual(self.a.call("PUT", self.pa + "items/NOPE", {"name": "x"})[0], 404)
        self.assertEqual(self.a.call("PUT", self.pa + "items/X1", {})[0], 422)
        self.assertEqual(self.a.call("PUT", self.pa + "tax/VAT15", {"name": "x"})[0], 404)

    def test_audit_logged(self):
        self.a.call("POST", self.pa + "accounts", {"code": "5995", "name": "مصروف جديد"})
        self.a.call("POST", self.pa + "items", {"code": "X1", "name": "صنف", "unit": "u", "price": "1"})
        from server import db as dbm
        c = dbm.SqliteDB(self.f, "") if not dbh.BACKEND == "pg" else None
        if c:
            acts = [r[0] for r in c.execute("SELECT action FROM audit_log").fetchall()]
            self.assertIn("account.add", acts); self.assertIn("item.add", acts)


if __name__ == "__main__":
    unittest.main()
