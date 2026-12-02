# -*- coding: utf-8 -*-
"""المرحلة 4ج: المرتجعات، فاتورة المصروفات، وتحصيل الأرصدة الافتتاحية."""
from server.tests import dbh
import sqlite3, unittest
from decimal import Decimal
from server.tests.test_phase4b import P4B


class P4C(P4B):
    def srt(self, lines, date="2026-02-05", **kw):
        return self.d("sales-returns", {"date": date, "lines": lines, **kw})

    def prt(self, lines, date="2026-02-05", **kw):
        return self.d("purchase-returns", {"date": date, "lines": lines, **kw})

    def exp(self, lines, date="2026-02-02", supplier="s1", **kw):
        return self.d("purchase-invoices", {"date": date, "supplier": supplier, "lines": lines, **kw})

    def cancel(self, kind, did, expect=200, date=None):
        st, r = self.a.call("POST", f"{self.u}/docs/{kind}/{did}/cancel", {"date": date} if date else {}); self.assertEqual(st, expect, r); return r


class SalesReturn(P4C):
    def test_return_restores_stock_at_original_cost_and_reverses_revenue_tax_ar(self):
        q0, v0 = self.bal("w0", "i1"); c0 = self.tb_val("5100"); ar0 = self.tb_val("1200")
        so, g, inv = self.cycle(qty="100", price="20.00")
        cost = self.tb_val("5100") - c0
        # يتغير المتوسط بعد التسليم (شراء بسعر مرتفع) ثم يُرجَع بتكلفة التسليم الأصلية لا الحالية
        po = self.po([{"item": "i1", "qty": "50", "rate": "99"}], date="2026-02-03"); self.grn([{"po_line_id": po["lines"][0]["id"], "qty": "50", "warehouse": "w0"}], date="2026-02-04")
        q1, v1 = self.bal("w0", "i1")
        r = self.srt([{"invoice_line_id": inv["lines"][0]["id"], "qty": "40"}])
        self.assertEqual((r["amounts"]["net"], r["amounts"]["tax"], r["amounts"]["gross"]), ("800.00", "120.00", "920.00"))
        q2, v2 = self.bal("w0", "i1")
        self.assertEqual(q2, q1 + 40); self.assertEqual(v2 - v1, (cost * Decimal(40) / 100).quantize(Decimal("0.01")))
        self.assertEqual(self.tb_val("5100") - c0, cost - (v2 - v1)); self.assertEqual(self.tb_val("4110"), Decimal("800"))
        self.assertEqual(self.tb_val("2200"), Decimal("-300") + Decimal("120")); self.assertEqual(self.tb_val("1200") - ar0, Decimal("2300") - Decimal("920"))
        st = self.a.call("GET", self.u + "/reports/sales-status")[1]["invoices"][0]; self.assertEqual(st["outstanding"], "1380.00")
        self.recs()

    def test_partial_returns_accumulate_cost_without_drift_and_full_return_zeroes_cogs(self):
        c0 = self.tb_val("5100")
        so = self.so([{"item": "i4", "qty": "3", "rate": "7.77"}]); g = self.dlv([{"so_line_id": so["lines"][0]["id"], "qty": "3", "warehouse": "w0"}])
        inv = self.sinv([{"delivery_line_id": g["lines"][0]["id"], "qty": "3"}]); l = inv["lines"][0]["id"]
        for _ in range(3):
            self.srt([{"invoice_line_id": l, "qty": "1"}]); self.recs()
        self.assertEqual(self.tb_val("5100"), c0); self.assertEqual(self.tb_val("4110"), Decimal("23.31"))
        self.srt_fail = self.d("sales-returns", {"date": "2026-02-05", "lines": [{"invoice_line_id": l, "qty": "0.001"}]}, expect=422)

    def test_cannot_return_more_than_invoiced_or_after_full_payment(self):
        so, g, inv = self.cycle(); l = inv["lines"][0]["id"]
        self.d("sales-returns", {"date": "2026-02-05", "lines": [{"invoice_line_id": l, "qty": "101"}]}, expect=422)
        self.rcv([{"invoice_id": inv["id"], "amount": "2300"}])
        self.d("sales-returns", {"date": "2026-02-05", "lines": [{"invoice_line_id": l, "qty": "1"}]}, expect=422)   # الفاتورة مسددة: يلزم رد مبلغ (غير مدعوم بعد)
        self.recs()

    def test_return_before_invoice_date_rejected_and_wrong_source_type(self):
        so, g, inv = self.cycle()
        self.d("sales-returns", {"date": "2026-02-02", "lines": [{"invoice_line_id": inv["lines"][0]["id"], "qty": "1"}]}, expect=422)
        self.d("sales-returns", {"date": "2026-02-05", "lines": [{"invoice_line_id": g["lines"][0]["id"], "qty": "1"}]}, expect=422)   # سطر تسليم لا فاتورة

    def test_return_can_target_another_warehouse_and_keeps_traceability(self):
        so, g, inv = self.cycle(qty="10", price="40", wh="w0", item="i6")
        r = self.srt([{"invoice_line_id": inv["lines"][0]["id"], "qty": "4", "warehouse": "w1"}])
        wh = {w["code"]: w for w in self.a.call("GET", self.u + "/warehouses")[1]["rows"]}
        je = self.a.call("GET", f"{self.u}/journal-entries/{r['journal_entry_id']}")[1]["lines"]
        self.assertTrue(any(l["account"] == "1320" and l["warehouse_id"] == wh["w1"]["id"] for l in je)); self.recs()

    def test_cancel_return_and_invoice_guard(self):
        q0, v0 = self.bal("w0", "i1")
        so, g, inv = self.cycle(); r = self.srt([{"invoice_line_id": inv["lines"][0]["id"], "qty": "10"}])
        self.cancel("sales-invoices", inv["id"], 422)          # عليه مرتجع
        self.cancel("sales-returns", r["id"]); self.recs()
        # سياسة الإلغاء الموحدة: عكس المرتجع بتاريخ 02-05، فلا تُعكس حركة التسليم بتاريخ يسبقه
        self.cancel("sales-invoices", inv["id"]); self.cancel("deliveries", g["id"], 422); self.cancel("deliveries", g["id"], date="2026-02-05"); self.recs()
        self.assertEqual(self.bal("w0", "i1"), (q0, v0))

    def test_return_triggers_direct(self):
        _, _, pinv = self.full_cycle()
        so, g, inv = self.cycle(); r = self.srt([{"invoice_line_id": inv["lines"][0]["id"], "qty": "10"}], date="2026-02-06")
        db = dbh.connect(self.f); db.execute("PRAGMA foreign_keys=ON")
        with self.assertRaises(dbh.DatabaseError):   # مرتجع بيع على فاتورة شراء
            db.execute("INSERT INTO payment_allocations(company_id,payment_doc_id,invoice_doc_id,amount) VALUES(?,?,?,?)", (self.ca, r["id"], pinv["id"], 1))
        with self.assertRaises(dbh.DatabaseError):   # تجاوز مبلغ المرتجع
            db.execute("INSERT INTO payment_allocations(company_id,payment_doc_id,invoice_doc_id,amount) VALUES(?,?,?,?)", (self.ca, r["id"], inv["id"], 1))
        db.close()


class PurchaseReturn(P4C):
    def test_return_goods_at_current_average_with_variance_and_ap_reduction(self):
        po, g, inv = self.full_cycle(qty="100", po_rate="10.00", inv_rate="11.00")     # فرق سعر +100 على الفاتورة
        q0, v0 = self.bal("w0", "i1"); ap0 = self.tb_val("2100"); var0 = self.tb_val("5365")
        r = self.prt([{"invoice_line_id": inv["lines"][0]["id"], "qty": "40"}])
        self.assertEqual((r["amounts"]["net"], r["amounts"]["tax"], r["amounts"]["gross"]), ("440.00", "66.00", "506.00"))
        q1, v1 = self.bal("w0", "i1"); out = v0 - v1
        self.assertEqual(q0 - q1, 40)
        self.assertEqual(self.tb_val("2100") - ap0, Decimal("506"))                      # الذمة تنخفض بإجمالي الفاتورة (الدائن أقل سالبية)
        self.assertEqual(self.tb_val("5365") - var0, -(Decimal("440") - out))             # الفرق بين قيمة الفاتورة والمخزون الخارج
        st = self.a.call("GET", self.u + "/reports/purchase-status")[1]["invoices"][0]; self.assertEqual(st["outstanding"], "759.00")
        self.recs()

    def test_limits_and_cancel(self):
        po, g, inv = self.full_cycle(); l = inv["lines"][0]["id"]
        self.d("purchase-returns", {"date": "2026-02-05", "lines": [{"invoice_line_id": l, "qty": "101"}]}, expect=422)
        self.d("purchase-returns", {"date": "2026-02-02", "lines": [{"invoice_line_id": l, "qty": "1"}]}, expect=422)
        r = self.prt([{"invoice_line_id": l, "qty": "10"}])
        self.cancel("purchase-invoices", inv["id"], 422); self.cancel("purchase-returns", r["id"]); self.recs()
        self.pay([{"invoice_id": inv["id"], "amount": "1150"}], date="2026-02-06")
        self.d("purchase-returns", {"date": "2026-02-07", "lines": [{"invoice_line_id": l, "qty": "1"}]}, expect=422)   # مسددة بالكامل
        self.recs()

    def test_cannot_return_goods_already_sold_when_stock_blocking(self):
        po, g, inv = self.full_cycle(qty="100", po_rate="1")
        n = self.bal("w0", "i1")[0]
        self.dlv([{"item": "i1", "qty": str(n), "rate": "1", "warehouse": "w0"}], customer="c1", date="2026-02-04")      # يستنزف المخزون كله
        self.d("purchase-returns", {"date": "2026-02-05", "lines": [{"invoice_line_id": inv["lines"][0]["id"], "qty": "1"}]}, expect=422)
        self.recs()


class Expense(P4C):
    def test_expense_invoice_tax_payable_and_payment(self):
        e = self.exp([{"account": "5450", "amount": "1000", "memo": "صيانة"}, {"account": "5840", "amount": "500"}])
        self.assertEqual((e["amounts"]["net"], e["amounts"]["tax"], e["amounts"]["gross"]), ("1500.00", "225.00", "1725.00"))
        self.assertEqual(self.tb_val("5450"), Decimal("1000")); self.assertEqual(self.tb_val("1400"), Decimal("225")); self.assertEqual(self.tb_val("2100"), Decimal("-1725"))
        self.pay([{"invoice_id": e["id"], "amount": "1725"}], date="2026-02-03"); self.assertEqual(self.tb_val("2100"), Decimal(0)); self.recs()

    def test_expense_rejects_control_accounts_zero_and_mixing(self):
        for l in ([{"account": "1300", "amount": "10"}], [{"account": "3990", "amount": "10"}], [{"account": "9999", "amount": "10"}], [{"account": "5450", "amount": "0"}], [{"account": "5450", "amount": "10", "branch": "ZZ"}]):
            self.d("purchase-invoices", {"date": "2026-02-02", "supplier": "s1", "lines": l}, expect=422)
        po = self.po([{"item": "i1", "qty": "1", "rate": "10"}]); g = self.grn([{"po_line_id": po["lines"][0]["id"], "qty": "1", "warehouse": "w0"}])
        self.d("purchase-invoices", {"date": "2026-02-03", "supplier": "s1", "lines": [{"account": "5450", "amount": "10"}, {"receipt_line_id": g["lines"][0]["id"], "qty": "1"}]}, expect=422)

    def test_expense_tax_is_company_setting_and_cancel(self):
        self.a.call("POST", self.u + "/tax", {"code": "VAT-STD", "name": "x", "rate": "5", "output_account": "2200", "input_account": "1400"})
        e = self.exp([{"account": "5450", "amount": "1000", "branch": "B1"}]); self.assertEqual(e["amounts"]["tax"], "50.00")
        self.cancel("purchase-invoices", e["id"]); self.recs()


class OpeningCollection(P4C):
    def test_collect_opening_balance_of_customer(self):
        ar0 = self.tb_val("1200")
        v = self.rcv([{"opening": True, "amount": "10000"}]); self.assertEqual(v["amounts"]["gross"], "10000.00")
        self.assertEqual(self.tb_val("1200"), ar0 - Decimal("10000")); self.recs()
        ar = self.a.call("GET", self.u + "/reports/ar-reconciliation")[1]["rows"]
        self.assertEqual({r["customer"]: r["opening_outstanding"] for r in ar}["c1"], "15000.00")
        self.d("receipt-vouchers", {"date": "2026-02-05", "customer": "c1", "method": "cash", "allocations": [{"opening": True, "amount": "15000.01"}]}, expect=422)
        self.rcv([{"opening": True, "amount": "15000"}], date="2026-02-05"); self.recs()

    def test_mixed_invoice_and_opening_in_one_voucher_and_cancel(self):
        so, g, inv = self.cycle(); v = self.rcv([{"invoice_id": inv["id"], "amount": "2300"}, {"opening": True, "amount": "700"}])
        self.assertEqual(v["amounts"]["gross"], "3000.00"); self.recs()
        self.cancel("receipt-vouchers", v["id"]); self.recs()
        self.rcv([{"opening": True, "amount": "25000"}])           # بعد الإلغاء يعود الرصيد المتاح

    def test_customer_without_opening_and_duplicate_opening_item_rejected(self):
        self.d("receipt-vouchers", {"date": "2026-02-04", "customer": "c4", "method": "cash", "allocations": [{"opening": True, "amount": "1"}]}, expect=422)
        self.d("receipt-vouchers", {"date": "2026-02-04", "customer": "c1", "method": "cash", "allocations": [{"opening": True, "amount": "1"}, {"opening": True, "amount": "1"}]}, expect=422)

    def test_opening_trigger_directly(self):
        v = self.rcv([{"opening": True, "amount": "100"}])
        db = dbh.connect(self.f); db.execute("PRAGMA foreign_keys=ON")
        c2 = db.execute("SELECT id FROM parties WHERE company_id=? AND code='c2'", (self.ca,)).fetchone()[0]
        with self.assertRaises(dbh.DatabaseError):    # عميل لا يطابق السند
            db.execute("INSERT INTO opening_allocations(company_id,payment_doc_id,party_id,amount) VALUES(?,?,?,?)", (self.ca, v["id"], c2, 1))
        with self.assertRaises(dbh.DatabaseError):
            db.execute("UPDATE opening_allocations SET amount=1")
        db.close()


class Isolation(P4C):
    def test_other_user_cannot_return_or_expense(self):
        so, g, inv = self.cycle()
        for k, b in (("sales-returns", {"date": "2026-02-05", "lines": [{"invoice_line_id": inv["lines"][0]["id"], "qty": "1"}]}), ("purchase-returns", {"date": "2026-02-05", "lines": []})):
            self.assertEqual(self.b.call("POST", f"/api/companies/{self.ca}/docs/{k}", b)[0], 404)
            self.assertEqual(self.b.call("POST", f"/api/companies/{self.cb}/docs/{k}", b)[0], 422)
        self.assertEqual(self.b.call("POST", f"/api/companies/{self.cb}/docs/purchase-invoices", {"date": "2026-02-02", "supplier": "s1", "lines": [{"account": "5450", "amount": "10"}]})[0], 200)
        self.assertEqual(self.a.call("GET", self.u + "/docs/purchase-invoices")[1]["rows"], [])


if __name__ == "__main__":
    unittest.main()
