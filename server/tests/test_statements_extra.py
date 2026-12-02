# -*- coding: utf-8 -*-
"""المرحلة 7 — اختبارات تكميلية لما لا يغطيه test_statements.py: التلاعب، الافتتاحي غير المعتمد، وربط بنود القوائم بأرصدتها التفصيلية.
كل رقم متوقع يُقرأ من تقرير مستقل (أرصدة الأطراف، تسوية المخزون، ميزان المراجعة) لا من وحدة statements."""
from decimal import Decimal as D
import json, unittest
from server.tests import dbh
from server.tests import test_reports as TR
from server.tests.test_phase4c import P4C
import server.stock as stockmod


class Extra(P4C):
    def g(self, path, cid=None):
        st, r = self.a.call("GET", f"/api/companies/{cid or self.ca}/reports/{path}"); self.assertEqual(st, 200, r); return r

    def amt(self, lines, code):
        x = [l for l in lines if l["account"] == code]
        return D(x[0]["amount"]) if x else D(0)

    def failed(self): return [x for x in self.g("consistency")["checks"] if not x["ok"]]


class Opening(Extra):
    def test_opening_contra_accounts_negative_and_totals(self):
        bs = self.g("balance-sheet")
        self.assertEqual(D(bs["total_assets"]), D("1000700"))                       # صافي بعد مجمّعي الإهلاك
        self.assertEqual(self.amt(bs["assets"], "1821"), D("-21000")); self.assertEqual(self.amt(bs["assets"], "1831"), D("-1500"))
        self.assertEqual(D(self.g("trial-balance")["closing_total_debit"]), D("1023200"))   # إجمالي الجانب المدين في الميزان (ليس الأصول)
        self.assertEqual((D(bs["total_liabilities"]), D(bs["total_equity"])), (D("5500"), D("995200")))
        self.assertTrue(bs["balanced"])

    def test_unapproved_opening_is_disclosed_not_hidden(self):
        orig = stockmod.core_template

        def tpl(name):
            t = json.loads(json.dumps(orig(name)))
            for l in t["opening_balances"]:
                if l["account"] == "3300": l["approved"] = False; l["provenance"] = "derived"
            return t
        stockmod.core_template = tpl
        try:
            bs, inc = self.g("balance-sheet"), self.g("income-statement")
        finally:
            stockmod.core_template = orig
        for r in (bs, inc):
            self.assertFalse(r["opening_approved"]); self.assertEqual([o["account"] for o in r["unapproved_opening"]], ["3300"])
        self.assertEqual(self.amt(bs["equity"], "3300"), D("35200"))                 # مضمّن في المجاميع كما في الأستاذ ومعروض تنبيهًا
        self.assertTrue(bs["balanced"])
        self.assertTrue(self.g("balance-sheet")["opening_approved"])

    def test_posting_to_unapproved_account_blocked_so_never_in_statements(self):
        st, r = self.a.call("POST", self.u + "/journal-entries", {"date": "2026-02-11", "lines": [{"account": "3990", "credit": "125"}, {"account": "1100", "debit": "125"}]})
        self.assertEqual(st, 422); self.assertIn("غير معتمدة", r["error"])
        self.assertEqual(self.amt(self.g("balance-sheet")["equity"], "3990"), D(0))


class Mixed(Extra):
    def setUp(self):
        super().setUp(); TR.Mixed.scenario(self)

    def test_statement_lines_tie_to_subledgers(self):
        bs = self.g("balance-sheet"); pb = self.g("party-balances")
        self.assertEqual(self.amt(bs["assets"], "1200"), D(pb["customer_totals_by_account"]["1200"]))        # العملاء من أرصدة الأطراف
        self.assertEqual(self.amt(bs["liabilities"], "2100"), D(pb["supplier_totals_by_account"]["2100"]))   # الموردون
        for x in self.g("stock-reconciliation")["accounts"]:                                                  # المخزون من حركاته
            self.assertEqual(self.amt(bs["assets"], x["account"]), D(x["stock_value"]), x["account"])
        self.assertTrue(self.g("consistency")["ok"], self.failed())

    def test_unclassified_account_fails_consistency_and_is_listed(self):
        db = dbh.connect(self.f); db.execute("INSERT INTO accounts(company_id,code,name) VALUES(?,?,?)", (self.ca, "9000", "حساب خارج التصنيف")); db.commit(); db.close()
        self.a.call("PATCH", self.u + "/settings", {"allow_manual_control": True})
        st, r = self.a.call("POST", self.u + "/journal-entries", {"date": "2026-02-11", "lines": [{"account": "9000", "debit": "50"}, {"account": "1100", "credit": "50"}]})
        self.assertEqual(st, 200, r)
        bs = self.g("balance-sheet")
        self.assertEqual([(x["account"], D(x["amount"])) for x in bs["unclassified"]], [("9000", D("50"))])
        self.assertFalse(bs["balanced"]); self.assertEqual(D(bs["equation_diff"]), D("-50"))                  # يُعرض الفرق كما هو ولا يُفرض صفرًا
        c = self.g("consistency"); self.assertFalse(c["ok"])
        self.assertTrue(any("خارج فئات" in x["check"] for x in self.failed()))

    def test_tampered_stock_value_breaks_consistency(self):
        db = dbh.connect(self.f); db.execute("UPDATE stock_bin SET value=value+100 WHERE company_id=? AND qty>0", (self.ca,)); db.commit(); db.close()
        self.assertFalse(self.g("consistency")["ok"])


if __name__ == "__main__":
    unittest.main()
