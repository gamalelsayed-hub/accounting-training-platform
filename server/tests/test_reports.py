# -*- coding: utf-8 -*-
"""التقارير من مصدر واحد: الأستاذ والميزان وأرصدة الأطراف والمخزون وتكلفة المبيعات والاستلام غير المفوتر،
بعد سيناريو مختلط فيه إلغاءات ومرتجعات وجرد وقيد يدوي. ثم عزل الشركات على التقارير الجديدة."""
from server.tests import dbh
import sqlite3, unittest
from decimal import Decimal as D
from server.tests.test_phase4c import P4C


class Mixed(P4C):
    def scenario(self):
        po, g, pinv = self.full_cycle(qty="100", po_rate="10", inv_rate="11")            # فرق سعر
        self.pay([{"invoice_id": pinv["id"], "amount": "500"}], date="2026-02-04")
        so, dl, sinv = self.cycle(qty="30", price="20")
        self.srt([{"invoice_line_id": sinv["lines"][0]["id"], "qty": "10"}], date="2026-02-05")
        self.rcv([{"invoice_id": sinv["id"], "amount": "100"}, {"opening": True, "amount": "1000"}], date="2026-02-06")
        x = self.cycle(qty="5", price="65", item="i3"); self.cancel("sales-invoices", x[2]["id"], date="2026-02-07"); self.cancel("deliveries", x[1]["id"], date="2026-02-07")
        self.exp([{"account": "5450", "amount": "300"}], date="2026-02-08")
        self.a.call("POST", self.u + "/stock-entries", {"type": "adjustment", "date": "2026-02-09", "lines": [{"item": "i3", "warehouse": "w0", "counted": "1490"}]})
        self.a.call("POST", self.u + "/journal-entries", {"date": "2026-02-10", "lines": [{"account": "5100", "debit": "7"}, {"account": "1100", "credit": "7"}]})   # قيد يدوي على 5100

    def cons(self): return self.a.call("GET", self.u + "/reports/consistency")[1]

    def test_all_reports_agree_after_mixed_scenario(self):
        self.scenario(); c = self.cons()
        self.assertTrue(c["ok"], [x for x in c["checks"] if not x["ok"]])
        names = " | ".join(x["check"] for x in c["checks"])
        for frag in ("الأستاذ = الميزان", "مجموع أرصدة العملاء", "مجموع أرصدة الموردين", "قيمة المخزون", "الاستلامات غير المفوترة", "تكلفة المبيعات", "قيده معكوس", "قيد واحد"):
            self.assertIn(frag, names)

    def test_party_balances_equal_trial_balance_and_documents(self):
        self.scenario()
        pb = self.a.call("GET", self.u + "/reports/party-balances")[1]
        self.assertEqual(D(pb["customer_totals_by_account"]["1200"]), self.tb_val("1200"))
        self.assertEqual(-D(pb["supplier_totals_by_account"]["2100"]), self.tb_val("2100"))
        s1 = next(r for r in pb["suppliers"] if r["code"] == "s1"); self.assertEqual(D(s1["balance"]), D("1265") - D("500") + D("345"))
        c1 = next(r for r in pb["customers"] if r["code"] == "c1"); self.assertEqual(D(c1["balance"]), D("25000") + D("690") - D("230") - D("1100"))

    def test_stock_movements_report_matches_stock_balance(self):
        self.scenario()
        mv = self.a.call("GET", self.u + "/reports/stock-movements?item=i1&warehouse=w0")[1]["rows"]
        self.assertEqual(D(mv[-1]["bal_qty"]), self.bal("w0", "i1")[0]); self.assertEqual(D(mv[-1]["bal_value"]), self.bal("w0", "i1")[1])
        self.assertEqual(sum(D(r["qty"]) for r in mv), self.bal("w0", "i1")[0])
        m3 = self.a.call("GET", self.u + "/reports/stock-movements?item=i3&warehouse=w0")[1]["rows"]
        self.assertTrue(any(r["reversal"] and r["type"] == "delivery" for r in m3))      # إلغاء التسليم ظاهر كحركة عكسية
        self.assertEqual(D(m3[-1]["bal_qty"]), self.bal("w0", "i3")[0])

    def test_tampering_breaks_consistency(self):
        self.scenario()
        db = dbh.connect(self.f); db.execute("UPDATE stock_bin SET value=value+100 WHERE company_id=? AND qty>0", (self.ca,)); db.commit(); db.close()
        self.assertFalse(self.cons()["ok"])

    def test_reports_isolated_between_companies(self):
        self.scenario()
        for p in ("party-balances", "stock-movements", "consistency"):
            self.assertEqual(self.b.call("GET", f"{self.u}/reports/{p}")[0], 404, p)
            r = self.b.call("GET", f"/api/companies/{self.cb}/reports/{p}")
            self.assertEqual(r[0], 200)
        mine = self.b.call("GET", f"/api/companies/{self.cb}/reports/stock-movements")[1]["rows"]
        self.assertTrue(all(r["type"] == "opening" for r in mine))      # لا تظهر حركات الشركة الأخرى
        self.assertEqual(self.a.call("GET", f"{self.u}/reports/consistency", token=None)[0], 401)

    def test_cross_company_document_ids_rejected_everywhere(self):
        po, g, pinv = self.full_cycle(); so, dl, sinv = self.cycle()
        cb = f"/api/companies/{self.cb}"
        for kind, did in (("purchase-orders", po["id"]), ("receipts", g["id"]), ("purchase-invoices", pinv["id"]), ("sales-invoices", sinv["id"])):
            self.assertEqual(self.b.call("GET", f"{cb}/docs/{kind}/{did}")[0], 404)
            self.assertEqual(self.b.call("POST", f"{cb}/docs/{kind}/{did}/cancel", {})[0], 404)
        for kind, body in (("payments", {"date": "2026-02-05", "supplier": "s1", "method": "bank", "allocations": [{"invoice_id": pinv["id"], "amount": "1"}]}),
                           ("receipt-vouchers", {"date": "2026-02-05", "customer": "c1", "method": "bank", "allocations": [{"invoice_id": sinv["id"], "amount": "1"}]}),
                           ("sales-returns", {"date": "2026-02-05", "lines": [{"invoice_line_id": sinv["lines"][0]["id"], "qty": "1"}]}),
                           ("purchase-returns", {"date": "2026-02-05", "lines": [{"invoice_line_id": pinv["lines"][0]["id"], "qty": "1"}]})):
            self.assertEqual(self.b.call("POST", f"{cb}/docs/{kind}", body)[0], 422, kind)
        self.assertEqual(self.b.call("GET", f"{cb}/journal-entries/{pinv['journal_entry_id']}")[0], 404)
        self.recs()


if __name__ == "__main__":
    unittest.main()
