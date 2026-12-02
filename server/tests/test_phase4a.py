# -*- coding: utf-8 -*-
"""المرحلة 4أ: دورة الشراء (أمر شراء ← استلام ← فاتورة ← دفع)."""
from server.tests import dbh
import os, sqlite3, tempfile, unittest
from decimal import Decimal
from server.tests.test_phase3 import Base


class P4(Base):
    def d(self, kind, body, cli=None, cid=None, expect=200):
        st, r = (cli or self.a).call("POST", f"/api/companies/{cid or self.ca}/docs/{kind}", body)
        self.assertEqual(st, expect, r)
        return r

    def po(self, lines, date="2026-02-01", supplier="s1", **kw):
        return self.d("purchase-orders", {"date": date, "supplier": supplier, "lines": lines, **kw})

    def grn(self, lines, date="2026-02-02", **kw):
        return self.d("receipts", {"date": date, "lines": lines, **kw})

    def pinv(self, lines, date="2026-02-03", **kw):
        return self.d("purchase-invoices", {"date": date, "lines": lines, **kw})

    def pay(self, allocs, date="2026-02-04", supplier="s1", method="bank", **kw):
        return self.d("payments", {"date": date, "supplier": supplier, "method": method, "allocations": allocs, **kw})

    def recs(self):
        g = self.a.call("GET", self.u + "/reports/grni-reconciliation")[1]
        p = self.a.call("GET", self.u + "/reports/ap-reconciliation")[1]
        s = self.rec()
        self.assertTrue(g["ok"] and p["ok"] and s["ok"], (g, p, s))
        return g, p

    def full_cycle(self, qty="100", po_rate="10.00", inv_rate=None):
        po = self.po([{"item": "i1", "qty": qty, "rate": po_rate}])
        g = self.grn([{"po_line_id": po["lines"][0]["id"], "qty": qty, "warehouse": "w0"}])
        inv = self.pinv([{"receipt_line_id": g["lines"][0]["id"], "qty": qty, **({"rate": inv_rate} if inv_rate else {})}])
        return po, g, inv


class Cycle(P4):
    def test_full_cycle_gl_and_stock(self):
        q0, v0 = self.bal("w0", "i1")
        po = self.po([{"item": "i1", "qty": "100", "rate": "10.00"}])
        # أمر الشراء بلا قيد ولا مخزون
        self.assertIsNone(po["journal_entry_id"]); self.assertEqual(self.bal("w0", "i1")[0], q0)
        g = self.grn([{"po_line_id": po["lines"][0]["id"], "qty": "100", "warehouse": "w0"}])
        inv = self.pinv([{"receipt_line_id": g["lines"][0]["id"], "qty": "100"}])
        # الاستلام: مخزون + بضاعة مستلمة غير مفوترة
        self.assertEqual(g["amounts"]["net"], "1000.00"); self.assertEqual(self.tb_val("2120"), Decimal("0"))
        self.assertEqual(self.bal("w0", "i1"), (q0 + 100, v0 + 1000))
        # الفاتورة: الضريبة من قالب الشركة (15% في القالب الافتراضي)
        self.assertEqual((inv["amounts"]["net"], inv["amounts"]["tax"], inv["amounts"]["gross"]), ("1000.00", "150.00", "1150.00"))
        self.assertEqual(self.tb_val("1400"), Decimal("150")); self.assertEqual(self.tb_val("2100"), Decimal("-1150"))
        self.assertEqual(self.tb_val("5365"), Decimal("0"))
        p = self.pay([{"invoice_id": inv["id"], "amount": "1150"}])
        self.assertEqual(self.tb_val("2100"), Decimal("0")); self.assertEqual(self.tb_val("1110"), Decimal("400000") - Decimal("1150"))
        self.recs()
        st = self.a.call("GET", self.u + "/reports/purchase-status")[1]
        self.assertEqual(st["invoices"][0]["outstanding"], "0.00"); self.assertEqual(st["orders"][0]["remaining"], "0.000")

    def test_tax_rate_is_per_company_setting(self):
        self.a.call("POST", self.u + "/tax", {"code": "VAT-STD", "name": "x", "rate": "5", "output_account": "2200", "input_account": "1400"})
        _, _, inv = self.full_cycle()
        self.assertEqual(inv["amounts"]["tax"], "50.00")
        self.assertEqual(inv["data"]["tax_rate"], "5")
        self.recs()

    def test_branch_and_warehouse_traceable(self):
        po = self.po([{"item": "i6", "qty": "10", "rate": "25"}])
        g = self.grn([{"po_line_id": po["lines"][0]["id"], "qty": "10", "warehouse": "w1"}])
        lines = self.a.call("GET", f"{self.u}/journal-entries/{self.a.call('GET', self.u + '/journal-entries')[1]['rows'][-1]['id']}")[1]["lines"]
        wh = {w["code"]: w for w in self.a.call("GET", self.u + "/warehouses")[1]["rows"]}
        self.assertTrue(all(l["warehouse_id"] == wh["w1"]["id"] and l["branch_id"] == wh["w1"]["branch_id"] for l in lines))
        self.assertEqual({l["account"] for l in lines}, {"1320", "2120"})

    def test_direct_receipt_without_po(self):
        g = self.grn([{"item": "i3", "qty": "5", "rate": "40", "warehouse": "w0"}], supplier="s2")
        self.assertEqual(g["amounts"]["net"], "200.00"); self.recs()
        r = self.a.call("POST", self.u + "/docs/receipts", {"date": "2026-02-02", "lines": [{"item": "i3", "qty": "5", "rate": "40", "warehouse": "w0"}]})
        self.assertEqual(r[0], 422)


class Variance(P4):
    def test_price_difference_goes_to_variance_not_inventory(self):
        _, v0 = self.bal("w0", "i1")
        po, g, inv = self.full_cycle(inv_rate="11.00")
        self.assertEqual(self.tb_val("5365"), Decimal("100"))
        self.assertEqual(self.bal("w0", "i1")[1], v0 + 1000)       # المخزون على سعر الاستلام
        self.assertEqual(inv["amounts"]["net"], "1100.00"); self.assertEqual(self.tb_val("2120"), Decimal("0"))
        self.recs()

    def test_negative_variance(self):
        self.full_cycle(inv_rate="9.50")
        self.assertEqual(self.tb_val("5365"), Decimal("-50")); self.recs()

    def test_partial_invoices_clear_grni_to_zero_without_rounding_drift(self):
        po = self.po([{"item": "i4", "qty": "3", "rate": "3.33"}])
        g = self.grn([{"po_line_id": po["lines"][0]["id"], "qty": "3", "warehouse": "w0"}])
        rl = g["lines"][0]["id"]
        for q in ("1", "1", "1"):
            self.pinv([{"receipt_line_id": rl, "qty": q}]); self.recs()
        self.assertEqual(self.tb_val("2120"), Decimal("0"))


class Limits(P4):
    def test_cannot_receive_more_than_ordered(self):
        po = self.po([{"item": "i1", "qty": "10", "rate": "10"}])
        l = po["lines"][0]["id"]
        self.grn([{"po_line_id": l, "qty": "6", "warehouse": "w0"}])
        self.d("receipts", {"date": "2026-02-02", "lines": [{"po_line_id": l, "qty": "5", "warehouse": "w0"}]}, expect=422)
        self.grn([{"po_line_id": l, "qty": "4", "warehouse": "w0"}]); self.recs()

    def test_cannot_invoice_more_than_received(self):
        po = self.po([{"item": "i1", "qty": "10", "rate": "10"}])
        g = self.grn([{"po_line_id": po["lines"][0]["id"], "qty": "6", "warehouse": "w0"}])
        self.d("purchase-invoices", {"date": "2026-02-03", "lines": [{"receipt_line_id": g["lines"][0]["id"], "qty": "7"}]}, expect=422)

    def test_payment_limits_party_and_direction(self):
        _, _, inv = self.full_cycle()
        self.d("payments", {"date": "2026-02-04", "supplier": "s1", "method": "bank", "allocations": [{"invoice_id": inv["id"], "amount": "1150.01"}]}, expect=422)
        self.d("payments", {"date": "2026-02-04", "supplier": "s2", "method": "bank", "allocations": [{"invoice_id": inv["id"], "amount": "10"}]}, expect=422)
        self.d("payments", {"date": "2026-02-04", "supplier": "s1", "method": "bank", "allocations": [{"invoice_id": inv["id"], "amount": "10"}], "amount": "20"}, expect=422)
        self.d("payments", {"date": "2026-02-04", "supplier": "s1", "method": "check", "allocations": [{"invoice_id": inv["id"], "amount": "10"}]}, expect=422)
        self.pay([{"invoice_id": inv["id"], "amount": "1000"}])
        self.d("payments", {"date": "2026-02-05", "supplier": "s1", "method": "cash", "allocations": [{"invoice_id": inv["id"], "amount": "150.01"}]}, expect=422)
        self.pay([{"invoice_id": inv["id"], "amount": "150"}], date="2026-02-05", method="cash")
        self.recs()

    def test_db_triggers_enforce_limits_directly(self):
        po, g, inv = self.full_cycle()
        db = dbh.connect(self.f); db.execute("PRAGMA foreign_keys=ON")
        with self.assertRaises(dbh.DatabaseError):   # تجاوز كمية الاستلام على سطر الأمر
            db.execute("INSERT INTO doc_lines(company_id,doc_id,line_no,item_id,warehouse_id,qty,unit_minor,value_minor,src_line_id) VALUES(?,?,?,?,?,?,?,?,?)",
                       (self.ca, g["id"], 9, g["lines"][0]["item_id"], g["lines"][0]["warehouse_id"], 1, 1, 1, po["lines"][0]["id"]))
        with self.assertRaises(dbh.DatabaseError):   # تخصيص من غير مستند دفع
            db.execute("INSERT INTO payment_allocations(company_id,payment_doc_id,invoice_doc_id,amount) VALUES(?,?,?,?)", (self.ca, g["id"], inv["id"], 1))
        with self.assertRaises(dbh.DatabaseError):
            db.execute("UPDATE doc_lines SET qty=1 WHERE doc_id=?", (g["id"],))
        db.close()

    def test_no_back_dated_chain(self):
        po = self.po([{"item": "i1", "qty": "10", "rate": "10"}], date="2026-03-10")
        l = po["lines"][0]["id"]
        self.d("receipts", {"date": "2026-03-09", "lines": [{"po_line_id": l, "qty": "10", "warehouse": "w0"}]}, expect=422)
        g = self.grn([{"po_line_id": l, "qty": "10", "warehouse": "w0"}], date="2026-03-11")
        self.d("purchase-invoices", {"date": "2026-03-10", "lines": [{"receipt_line_id": g["lines"][0]["id"], "qty": "10"}]}, expect=422)
        inv = self.pinv([{"receipt_line_id": g["lines"][0]["id"], "qty": "10"}], date="2026-03-12")
        self.d("payments", {"date": "2026-03-11", "supplier": "s1", "method": "bank", "allocations": [{"invoice_id": inv["id"], "amount": "10"}]}, expect=422)

    def test_closed_period_rejected(self):
        self.a.call("POST", self.u + "/periods/2026-02", {"closed": True})
        self.d("purchase-orders", {"date": "2026-02-01", "supplier": "s1", "lines": [{"item": "i1", "qty": "1", "rate": "1"}]}, expect=422)

    def test_customer_is_not_a_supplier_and_bad_inputs(self):
        for b in ({"supplier": "c1"}, {"supplier": "zzz"}, {"supplier": "s1", "lines": []}, {"supplier": "s1", "lines": [{"item": "i1", "qty": "0", "rate": "1"}]},
                  {"supplier": "s1", "lines": [{"item": "i1", "qty": "1", "rate": "0"}]}, {"supplier": "s1", "lines": [{"item": "i1", "qty": "1.0005", "rate": "1"}]}):
            self.d("purchase-orders", {"date": "2026-02-01", "lines": [{"item": "i1", "qty": "1", "rate": "1"}], **b}, expect=422)

    def test_negative_stock_policy_not_involved_in_receipts_but_exam_mode_cancel(self):
        g = self.grn([{"item": "i3", "qty": "5", "rate": "40", "warehouse": "w0"}], supplier="s2")
        q = self.bal("w0", "i3")[0]
        self.assertEqual(q, Decimal("1505"))


class Cancel(P4):
    def cancel(self, kind, did, expect=200, date=None):
        st, r = self.a.call("POST", f"{self.u}/docs/{kind}/{did}/cancel", {"date": date} if date else {})
        self.assertEqual(st, expect, r); return r

    def test_cancel_chain_in_reverse_order(self):
        q0, v0 = self.bal("w0", "i1"); tb0 = self.a.call("GET", self.u + "/reports/trial-balance")[1]
        po, g, inv = self.full_cycle()
        p = self.pay([{"invoice_id": inv["id"], "amount": "1150"}])
        self.cancel("purchase-invoices", inv["id"], 422)      # عليه دفعة نشطة
        self.cancel("receipts", g["id"], 422)                 # عليه فاتورة
        self.cancel("purchase-orders", po["id"], 422)         # عليه استلام
        self.cancel("payments", p["id"]); self.recs()
        self.cancel("purchase-invoices", inv["id"]); self.recs()
        self.cancel("receipts", g["id"]); self.recs()
        self.assertEqual(self.bal("w0", "i1"), (q0, v0))
        self.cancel("purchase-orders", po["id"])
        self.cancel("purchase-orders", po["id"], 409)
        # الحسابات كلها عادت (القيود العكسية بقيت للتتبع)
        for r in self.a.call("GET", self.u + "/reports/trial-balance")[1]["rows"]:
            if r["account"] in ("2100", "2120", "1400", "5365"):
                self.assertEqual(r["closing"], "0.00")

    def test_cancelled_receipt_line_cannot_be_invoiced_and_quantity_is_released(self):
        po = self.po([{"item": "i1", "qty": "10", "rate": "10"}])
        l = po["lines"][0]["id"]
        g = self.grn([{"po_line_id": l, "qty": "10", "warehouse": "w0"}])
        self.cancel("receipts", g["id"])
        self.d("purchase-invoices", {"date": "2026-02-03", "lines": [{"receipt_line_id": g["lines"][0]["id"], "qty": "1"}]}, expect=422)
        self.grn([{"po_line_id": l, "qty": "10", "warehouse": "w0"}]); self.recs()

    def test_cancelled_payment_frees_invoice_balance(self):
        _, _, inv = self.full_cycle()
        p = self.pay([{"invoice_id": inv["id"], "amount": "1150"}]); self.cancel("payments", p["id"])
        self.pay([{"invoice_id": inv["id"], "amount": "1150"}]); self.recs()

    def test_wrong_kind_in_url_is_404(self):
        po, g, inv = self.full_cycle()
        self.assertEqual(self.a.call("GET", f"{self.u}/docs/receipts/{po['id']}")[0], 404)
        self.assertEqual(self.a.call("POST", f"{self.u}/docs/receipts/{po['id']}/cancel", {})[0], 404)


class External(P4):
    def test_supplier_specific_payable_account(self):
        st, _ = self.a.call("POST", self.u + "/supplier-payable-account", {"supplier": "s2", "account": "2110"}); self.assertEqual(st, 200)
        po = self.po([{"item": "i1", "qty": "10", "rate": "10"}], supplier="s2")
        g = self.grn([{"po_line_id": po["lines"][0]["id"], "qty": "10", "warehouse": "w0"}])
        inv = self.pinv([{"receipt_line_id": g["lines"][0]["id"], "qty": "10"}])
        self.assertEqual(self.tb_val("2110"), Decimal("-115")); self.assertEqual(self.tb_val("2100"), Decimal("0"))
        self.pay([{"invoice_id": inv["id"], "amount": "115"}], supplier="s2")
        self.assertEqual(self.tb_val("2110"), Decimal("0")); self.recs()
        self.assertEqual(self.a.call("POST", self.u + "/supplier-payable-account", {"supplier": "c1", "account": "2110"})[0], 422)


class Isolation(P4):
    def test_other_user_cannot_touch_documents(self):
        po, g, inv = self.full_cycle()
        for m, p, b in (("GET", f"/docs/purchase-invoices/{inv['id']}", None), ("POST", f"/docs/purchase-orders", {"date": "2026-02-01", "supplier": "s1", "lines": [{"item": "i1", "qty": "1", "rate": "1"}]}),
                        ("POST", f"/docs/purchase-invoices/{inv['id']}/cancel", {}), ("GET", "/reports/purchase-status", None), ("GET", "/reports/ap-reconciliation", None)):
            self.assertEqual(self.b.call(m, f"/api/companies/{self.ca}{p}", b)[0], 404)
        # شركة المستخدم الآخر مستقلة: لا ترى بيانات الأولى
        self.assertEqual(self.b.call("GET", f"/api/companies/{self.cb}/docs/purchase-invoices")[1]["rows"], [])
        self.assertEqual(self.b.call("GET", f"/api/companies/{self.cb}/docs/bogus")[0], 404)
        # سطر مصدر من شركة أخرى مرفوض
        r = self.b.call("POST", f"/api/companies/{self.cb}/docs/receipts", {"date": "2026-02-02", "lines": [{"po_line_id": po["lines"][0]["id"], "qty": "1", "warehouse": "w0"}]})
        self.assertEqual(r[0], 422)

    def test_reset_clears_purchase_documents(self):
        self.full_cycle()
        self.assertEqual(self.a.call("POST", self.u + "/reset", {})[0], 200)
        self.assertEqual(self.a.call("GET", self.u + "/docs/purchase-orders")[1]["rows"], [])
        self.recs()


if __name__ == "__main__":
    unittest.main()
