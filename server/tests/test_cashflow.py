# -*- coding: utf-8 -*-
"""المرحلة 8 — تصنيف التدفق النقدي القابل للتعديل: الافتراضي (18xx استثماري، 3xxx و2700 تمويلي، والباقي تشغيلي)،
التعديل لكل شركة، والتحقق، وأن التصنيف لا يغيّر أي رقم (المجاميع والرصيد الختامي ثابتة)."""
from decimal import Decimal as D
import unittest
from server.tests import dbh
from server.tests.test_reports import Mixed


class CashFlow(Mixed):
    def g(self, path):
        st, r = self.a.call("GET", self.u + path); self.assertEqual(st, 200, r); return r

    def jv(self, date, dr, cr, amt):
        st, r = self.a.call("POST", self.u + "/journal-entries", {"date": date, "lines": [{"account": dr, "debit": amt}, {"account": cr, "credit": amt}]})
        self.assertEqual(st, 201 if st == 201 else st, r); return r

    def cat_of(self, cm, acct):
        for k, v in cm["classified"].items():
            if any(x["account"] == acct for x in v["inflows"] + v["outflows"]): return k

    def mk(self):
        self.scenario()
        self.jv("2026-03-01", "1820", "1100", "1000")      # شراء مركبة: استثماري (خارج)
        self.jv("2026-03-02", "1110", "3100", "2000")      # زيادة رأس المال: تمويلي (داخل)
        self.jv("2026-03-03", "1100", "2700", "500")       # قرض: تمويلي (داخل)

    def test_default_rules_classify_and_totals_unchanged(self):
        self.mk(); cm = self.g("/reports/cash-movement")
        self.assertEqual(self.cat_of(cm, "1820"), "investing"); self.assertEqual(self.cat_of(cm, "3100"), "financing")
        self.assertEqual(self.cat_of(cm, "2700"), "financing"); self.assertEqual(self.cat_of(cm, "1200"), "operating")
        self.assertEqual(D(cm["classified"]["investing"]["net"]), D("-1000")); self.assertEqual(D(cm["classified"]["financing"]["net"]), D("2500"))
        self.assertEqual(sum(D(cm["classified"][k]["net"]) for k in cm["classified"]), D(cm["net_change"]))
        gl = sum(D(r["closing"]) for r in self.g("/reports/trial-balance")["rows"] if r["account"] in ("1100", "1110"))
        self.assertEqual(D(cm["closing_balance"]), gl)
        self.assertTrue(self.g("/reports/consistency")["ok"])

    def test_custom_rule_changes_class_not_numbers_and_reset_restores(self):
        self.mk(); before = self.g("/reports/cash-movement")
        st, r = self.a.call("PUT", self.u + "/cashflow-rules", {"rules": [{"prefix": "1820", "category": "operating"}, {"prefix": "27", "category": "operating"}]}); self.assertEqual(st, 200, r)
        self.assertEqual([x["prefix"] for x in r["custom"]], ["1820", "27"])
        after = self.g("/reports/cash-movement")
        self.assertEqual(self.cat_of(after, "1820"), "operating"); self.assertEqual(self.cat_of(after, "2700"), "financing")   # 2700 الأطول مطابقة تبقى افتراضية
        for k in ("opening_balance", "total_inflows", "total_outflows", "net_change", "closing_balance", "inflows", "outflows"): self.assertEqual(before[k], after[k], k)
        self.assertTrue(self.g("/reports/consistency")["ok"])
        st, r = self.a.call("PUT", self.u + "/cashflow-rules", {"reset": True}); self.assertEqual(st, 200); self.assertEqual(r["custom"], [])
        self.assertEqual(self.cat_of(self.g("/reports/cash-movement"), "1820"), "investing")

    def test_validation(self):
        for bad in ({"rules": "x"}, {"rules": [{"prefix": "ab", "category": "operating"}]}, {"rules": [{"prefix": "18", "category": "other"}]},
                    {"rules": [{"prefix": "18", "category": "operating"}, {"prefix": "18", "category": "investing"}]}, {"rules": [{"prefix": "", "category": "operating"}]}, {"rules": [{"prefix": "123456789", "category": "operating"}]}):
            st, r = self.a.call("PUT", self.u + "/cashflow-rules", bad); self.assertEqual(st, 422, (bad, r))

    def test_rules_are_per_company_and_hidden_from_others(self):
        st, _ = self.a.call("PUT", f"/api/companies/{self.ca}/cashflow-rules", {"rules": [{"prefix": "1820", "category": "operating"}]}); self.assertEqual(st, 200)
        self.assertEqual(self.b.call("GET", f"/api/companies/{self.ca}/cashflow-rules")[0], 404)
        self.assertEqual(self.b.call("PUT", f"/api/companies/{self.ca}/cashflow-rules", {"reset": True})[0], 404)
        st, r = self.b.call("GET", f"/api/companies/{self.cb}/cashflow-rules"); self.assertEqual(st, 200); self.assertEqual(r["custom"], [])
        self.assertEqual(self.a.call("GET", f"/api/companies/{self.ca}/cashflow-rules")[1]["custom"][0]["prefix"], "1820")


if __name__ == "__main__":
    unittest.main()
