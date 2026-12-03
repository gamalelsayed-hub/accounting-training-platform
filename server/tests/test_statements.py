# -*- coding: utf-8 -*-
"""القوائم المالية من الخادم (المرحلة 7): قائمة الدخل والمركز المالي وحركة النقد، من الأستاذ وحده.
الاختبارات تعيد الحساب بطريقة مستقلة (من ميزان المراجعة وحسابات الأستاذ كل حساب على حدة) وتقارن، وتتحقق من قيم محسوبة يدويًا."""
from decimal import Decimal as D
import unittest
from server.tests import dbh
from server.tests.test_reports import Mixed


class Statements(Mixed):
    def g(self, path):
        st, r = self.a.call("GET", self.u + path); self.assertEqual(st, 200, r); return r

    def tbm(self, upto=None, frm=None):
        q = "&".join(x for x in ((f"from={frm}" if frm else ""), (f"to={upto}" if upto else "")) if x)
        return self.g("/reports/trial-balance" + ("?" + q if q else ""))["rows"]

    def amt(self, lines, code):
        x = [l for l in lines if l["account"] == code]
        return D(x[0]["amount"]) if x else D(0)

    # ---- توازن وربط ----
    def test_balance_sheet_balances_and_ties_to_trial_balance(self):
        self.scenario(); bs = self.g("/reports/balance-sheet")
        self.assertTrue(bs["balanced"]); self.assertEqual(D(bs["equation_diff"]), 0)
        self.assertEqual(D(bs["total_assets"]), D(bs["total_liabilities_and_equity"]))
        rows = {r["account"]: D(r["closing"]) for r in self.tbm()}
        self.assertEqual(D(bs["total_assets"]), sum(v for a, v in rows.items() if a[0] == "1"))
        for a, v in rows.items():
            if a[0] == "1" and v: self.assertEqual(self.amt(bs["assets"], a), v, a)
            if a[0] in "23" and v: self.assertEqual(self.amt(bs["liabilities"] + bs["equity"], a), -v, a)
        ni = -sum(v for a, v in rows.items() if a[0] == "4") - sum(v for a, v in rows.items() if a[0] == "5")
        self.assertEqual(D(bs["net_income"]), ni)

    def test_income_statement_matches_independent_ledger_sums(self):
        self.scenario(); inc = self.g("/reports/income-statement")
        rev = exp = D(0)
        for r in self.tbm():
            led = self.g("/reports/ledger?account=" + r["account"])
            if r["account"][0] == "4": rev += -(D(led["balance"])); self.assertEqual(self.amt(inc["revenue"], r["account"]), -D(led["balance"]))
            if r["account"][0] == "5": exp += D(led["balance"]); self.assertEqual(self.amt(inc["expenses"], r["account"]), D(led["balance"]))
        self.assertEqual(D(inc["total_revenue"]), rev); self.assertEqual(D(inc["total_expenses"]), exp)
        self.assertEqual(D(inc["net_income"]), rev - exp)

    def test_income_statement_net_equals_balance_sheet_net(self):
        self.scenario(); self.assertEqual(self.g("/reports/income-statement")["net_income"], self.g("/reports/balance-sheet")["net_income"])

    def test_consistency_includes_statement_checks_and_passes(self):
        self.scenario(); c = self.cons(); self.assertTrue(c["ok"], [x for x in c["checks"] if not x["ok"]])
        names = " | ".join(x["check"] for x in c["checks"])
        for frag in ("المركز المالي: الأصول", "صافي الدخل في قائمة الدخل", "حركة النقد", "لا حساب برصيد خارج فئات"):
            self.assertIn(frag, names)

    # ---- الفترات ----
    def test_periods_partition_income_statement(self):
        self.scenario()
        whole = self.g("/reports/income-statement?from=2026-01-01&to=2026-12-31")
        a = self.g("/reports/income-statement?from=2026-01-01&to=2026-02-05"); b = self.g("/reports/income-statement?from=2026-02-06&to=2026-12-31")
        for k in ("total_revenue", "total_expenses", "net_income"):
            self.assertEqual(D(a[k]) + D(b[k]), D(whole[k]), k)
        self.assertEqual(whole["net_income"], self.g("/reports/income-statement")["net_income"])

    def test_balance_sheet_as_of_date_uses_only_earlier_entries(self):
        self.scenario()
        early = self.g("/reports/balance-sheet?as_of=2026-01-31")
        self.assertTrue(early["balanced"]); self.assertEqual(D(early["net_income"]), 0)
        self.assertEqual(D(early["total_assets"]), sum(D(r["closing"]) for r in self.tbm(upto="2026-01-31") if r["account"][0] == "1"))
        mid = self.g("/reports/balance-sheet?as_of=2026-02-05")
        self.assertTrue(mid["balanced"])
        inc_mid = self.g("/reports/income-statement?from=2026-01-01&to=2026-02-05")
        self.assertEqual(mid["net_income"], inc_mid["net_income"])
        full = self.g("/reports/balance-sheet"); self.assertNotEqual(mid["total_assets"], full["total_assets"])

    def test_opening_only_balance_sheet_matches_approved_opening(self):
        bs = self.g("/reports/balance-sheet")
        self.assertTrue(bs["balanced"]); self.assertEqual(D(bs["net_income"]), 0)
        self.assertEqual(D(bs["total_assets"]), sum(D(r["closing"]) for r in self.tbm() if r["account"][0] == "1"))
        self.assertEqual(self.amt(bs["equity"], "3100"), D("960000")); self.assertEqual(self.amt(bs["equity"], "3300"), D("35200"))
        self.assertTrue(bs["opening_approved"]); self.assertEqual(bs["unapproved_opening"], [])
        self.assertEqual(bs["unclassified"], [])

    # ---- حركة النقد ----
    def test_cash_movement_ties_to_trial_balance_and_excludes_opening_from_flows(self):
        self.scenario(); cm = self.g("/reports/cash-movement?from=2026-01-01")
        gl = sum(D(r["closing"]) for r in self.tbm() if r["account"] in ("1100", "1110"))
        self.assertEqual(D(cm["closing_balance"]), gl)
        self.assertEqual(D(cm["opening_balance"]), D("430000"))
        self.assertEqual(D(cm["opening_balance"]) + D(cm["net_change"]), D(cm["closing_balance"]))
        self.assertEqual(D(cm["total_inflows"]) - D(cm["total_outflows"]), D(cm["net_change"]))
        self.assertNotIn("3100", [x["account"] for x in cm["inflows"] + cm["outflows"]])     # رأس المال الافتتاحي ليس تدفقًا

    def test_cash_movement_hand_computed_flows(self):
        self.scenario(); cm = self.g("/reports/cash-movement")
        self.assertEqual(self.amt(cm["inflows"], "1200"), D("1100"))      # سند القبض: 100 على فاتورة + 1000 افتتاحي
        self.assertEqual(self.amt(cm["outflows"], "2100"), D("500"))      # دفعة المورد
        self.assertEqual(self.amt(cm["outflows"], "5100"), D("7"))        # القيد اليدوي: نقدية إلى تكلفة المبيعات

    def test_cash_movement_periods_chain(self):
        self.scenario()
        a = self.g("/reports/cash-movement?from=2026-01-01&to=2026-02-05"); b = self.g("/reports/cash-movement?from=2026-02-06&to=2026-12-31")
        self.assertEqual(a["closing_balance"], b["opening_balance"])
        whole = self.g("/reports/cash-movement")
        self.assertEqual(D(a["net_change"]) + D(b["net_change"]), D(whole["net_change"]))
        self.assertEqual(b["closing_balance"], whole["closing_balance"])

    def test_cash_movement_classification_is_nested_and_does_not_change_totals(self):
        """التصنيف (المعتمد لاحقًا) يُعرض تحت classified فقط؛ الحقول المباشرة القديمة ثابتة لا تتغير."""
        self.scenario(); cm = self.g("/reports/cash-movement")
        for k in ("operating", "investing", "financing"): self.assertNotIn(k, cm)
        self.assertEqual(sorted(cm["classified"]), ["financing", "investing", "operating"])
        self.assertEqual(sum(D(cm["classified"][k]["net"]) for k in cm["classified"]), D(cm["net_change"]))

    # ---- تحقق وعزل ----
    def test_invalid_dates_rejected(self):
        for p in ("/reports/income-statement?from=2026-13-01", "/reports/balance-sheet?as_of=غلط", "/reports/cash-movement?to=2026-02-30"):
            self.assertEqual(self.a.call("GET", self.u + p)[0], 422, p)

    def test_statements_isolated_between_companies(self):
        self.scenario()
        for p in ("income-statement", "balance-sheet", "cash-movement"):
            self.assertEqual(self.b.call("GET", f"{self.u}/reports/{p}")[0], 404, p)
            self.assertEqual(self.a.call("GET", f"{self.u}/reports/{p}", token=None)[0], 401, p)
        other = self.b.call("GET", f"/api/companies/{self.cb}/reports/balance-sheet")[1]
        self.assertEqual(D(other["net_income"]), 0)                                   # لا أثر لمستندات الشركة الأخرى
        self.assertEqual(D(other["total_assets"]), D(self.b.call("GET", f"/api/companies/{self.cb}/reports/balance-sheet")[1]["total_liabilities_and_equity"]))
        self.assertEqual(other["unclassified"], [])
        mine = self.g("/reports/balance-sheet"); self.assertNotEqual(mine["total_assets"], other["total_assets"])

    def test_cancelled_documents_net_out_of_statements(self):
        self.scenario(); inc = self.g("/reports/income-statement")
        # الفاتورة الملغاة (x) عكست أثرها: لا إيراد ولا تكلفة متبقية منها، والتناسق سليم
        self.assertTrue(self.cons()["ok"])
        self.assertTrue(self.g("/reports/balance-sheet")["balanced"])
        self.assertEqual(self.amt(inc["revenue"], "4110"), D("-200"))      # مرتجع 10 وحدات × 20 يظهر سالبًا داخل الإيرادات
        self.assertEqual(self.amt(inc["revenue"], "4100"), D("600"))        # 30 × 20؛ فاتورة الصنف i3 الملغاة لا تُبقي إيرادًا


if __name__ == "__main__":
    unittest.main()
