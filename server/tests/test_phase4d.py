# -*- coding: utf-8 -*-
"""المرحلة 4د: فحص الأيام التدريبية T01–T07 على الخلفية (وسم الحالة، مقارنة المهام، أثر الأستاذ)."""
import unittest
from decimal import Decimal
from server.tests.test_phase4c import P4C
from server import daycheck


class Days(P4C):
    def chk(self, day, cli=None, cid=None):
        st, r = (cli or self.a).call("GET", f"/api/companies/{cid or self.ca}/day-check/{day}"); self.assertEqual(st, 200, r); return r

    def t01(self, case="T01", qty="50"):
        so = self.d("sales-orders", {"date": "2026-01-01", "customer": "c1", "case": case, "lines": [{"item": "i1", "qty": qty, "rate": "20"}]})
        g = self.d("deliveries", {"date": "2026-01-01", "case": case, "lines": [{"so_line_id": so["lines"][0]["id"], "qty": qty, "warehouse": "w0"}]})
        inv = self.d("sales-invoices", {"date": "2026-01-01", "case": case, "lines": [{"delivery_line_id": g["lines"][0]["id"], "qty": qty}]})
        return inv

    def test_days_list_and_unknown_day(self):
        r = self.a.call("GET", "/api/training-days")[1]["days"]
        self.assertEqual([d["id"] for d in r], [f"T{i:02d}" for i in range(1, 18)])
        self.assertEqual(self.a.call("GET", f"{self.u}/day-check/T99")[0], 404)
        self.assertEqual(self.b.call("GET", f"{self.u}/day-check/T01")[0], 404)       # شركة غيره
        self.assertEqual(self.a.call("GET", "/api/training-days", token=None)[0], 401)

    def test_nothing_done_yet(self):
        r = self.chk("T01"); self.assertFalse(r["ok"])
        self.assertEqual([t["msgs"] for t in r["tasks"]], [["لم تُنشأ بعد."]] * 2); self.assertFalse(r["gl_ok"])

    def test_t01_correct_documents_pass(self):
        self.t01(); r = self.chk("T01")
        self.assertTrue(r["ok"], r); self.assertTrue(r["gl_ok"]); self.assertTrue(r["approved"])
        self.assertTrue(r["tasks"][0]["optional"] and r["tasks"][0]["ok"])

    def test_wrong_quantity_party_and_date_are_reported_in_arabic(self):
        so = self.d("sales-orders", {"date": "2026-01-01", "customer": "c2", "case": "T01", "lines": [{"item": "i1", "qty": "40", "rate": "20"}]})
        g = self.d("deliveries", {"date": "2026-01-02", "case": "T01", "lines": [{"so_line_id": so["lines"][0]["id"], "qty": "40", "warehouse": "w0"}]})
        self.d("sales-invoices", {"date": "2026-01-02", "case": "T01", "lines": [{"delivery_line_id": g["lines"][0]["id"], "qty": "40"}]})
        r = self.chk("T01"); self.assertFalse(r["ok"])
        msgs = " ".join(r["tasks"][1]["msgs"])
        for frag in ("تاريخ المستند", "الطرف غير صحيح", "كمية"):
            self.assertIn(frag, msgs)
        self.assertFalse(r["gl_ok"])

    def test_wrong_warehouse_reported(self):
        g = self.d("receipts", {"date": "2026-01-05", "supplier": "s1", "case": "T03", "lines": [{"item": "i6", "qty": "200", "rate": "25", "warehouse": "w1"}]})
        self.d("purchase-invoices", {"date": "2026-01-05", "case": "T03", "lines": [{"receipt_line_id": g["lines"][0]["id"], "qty": "200"}]})
        r = self.chk("T03"); self.assertIn("المستودع غير صحيح", " ".join(r["tasks"][1]["msgs"])); self.assertFalse(r["ok"])

    def test_untagged_or_other_case_documents_do_not_count(self):
        self.t01(case="T05"); self.assertFalse(self.chk("T01")["ok"])
        self.d("sales-orders", {"date": "2026-01-01", "customer": "c1", "lines": [{"item": "i1", "qty": "50", "rate": "20"}]})     # بلا وسم
        self.assertEqual(self.chk("T01")["tasks"][0]["msgs"], ["لم تُنشأ بعد."])

    def test_cancelled_documents_do_not_count(self):
        inv = self.t01(); self.assertTrue(self.chk("T01")["ok"])
        self.a.call("POST", f"{self.u}/docs/sales-invoices/{inv['id']}/cancel", {})
        r = self.chk("T01"); self.assertFalse(r["ok"]); self.assertEqual(r["tasks"][1]["msgs"], ["لم تُنشأ بعد."])

    def test_t02_collection_must_be_linked_to_invoice_bank_and_exact_amount(self):
        inv = self.t01()
        v = self.d("receipt-vouchers", {"date": "2026-01-04", "customer": "c1", "method": "cash", "case": "T02", "allocations": [{"invoice_id": inv["id"], "amount": "1000"}]})
        r = self.chk("T02"); self.assertFalse(r["ok"]); m = " ".join(r["tasks"][0]["msgs"]); self.assertIn("طريقة الدفع", m); self.assertIn("مبلغ السند", m)
        self.a.call("POST", f"{self.u}/docs/receipt-vouchers/{v['id']}/cancel", {})
        self.d("receipt-vouchers", {"date": "2026-01-04", "customer": "c1", "method": "bank", "case": "T02", "allocations": [{"invoice_id": inv["id"], "amount": "1150"}]})
        r = self.chk("T02"); self.assertTrue(r["ok"], r)

    def test_whole_training_week_passes_with_no_valuation_difference(self):
        inv1 = self.t01()
        self.d("receipt-vouchers", {"date": "2026-01-04", "customer": "c1", "method": "bank", "case": "T02", "allocations": [{"invoice_id": inv1["id"], "amount": "1150"}]})
        po = self.d("purchase-orders", {"date": "2026-01-05", "supplier": "s1", "case": "T03", "lines": [{"item": "i6", "qty": "200", "rate": "25"}]})
        g = self.d("receipts", {"date": "2026-01-05", "case": "T03", "lines": [{"po_line_id": po["lines"][0]["id"], "qty": "200", "warehouse": "w0"}]})
        inv3 = self.d("purchase-invoices", {"date": "2026-01-05", "case": "T03", "lines": [{"receipt_line_id": g["lines"][0]["id"], "qty": "200"}]})
        self.d("payments", {"date": "2026-01-06", "supplier": "s1", "method": "bank", "case": "T04", "allocations": [{"invoice_id": inv3["id"], "amount": "5750"}]})
        so = self.d("sales-orders", {"date": "2026-01-07", "customer": "c4", "lines": [{"item": "i1", "qty": "50", "rate": "20"}]})
        g5 = self.d("deliveries", {"date": "2026-01-07", "case": "T05", "lines": [{"so_line_id": so["lines"][0]["id"], "qty": "50", "warehouse": "w0"}]})
        inv5 = self.d("sales-invoices", {"date": "2026-01-07", "case": "T05", "lines": [{"delivery_line_id": g5["lines"][0]["id"], "qty": "50"}]})
        self.d("receipt-vouchers", {"date": "2026-01-07", "customer": "c4", "method": "cash", "case": "T05", "allocations": [{"invoice_id": inv5["id"], "amount": "1150"}]})
        self.a.call("POST", f"{self.u}/stock-entries", {"type": "transfer", "date": "2026-01-08", "case": "T06", "lines": [{"item": "i6", "qty": "32", "from": "w1", "to": "w2"}]})
        self.a.call("POST", self.u + "/journal-entries", {"date": "2026-01-09", "case": "T07", "lines": [{"account": "5820", "debit": "400"}, {"account": "1400", "debit": "60"}, {"account": "1100", "credit": "460"}]})
        for day in [f"T0{i}" for i in range(1, 8)]:
            r = self.chk(day); self.assertTrue(r["ok"], r); self.assertEqual(r["valuation_differences"], [], r)
        self.recs()

    def test_t05_cash_mode_requires_a_linked_cash_voucher(self):
        so = self.d("sales-orders", {"date": "2026-01-07", "customer": "c4", "lines": [{"item": "i1", "qty": "50", "rate": "20"}]})
        g5 = self.d("deliveries", {"date": "2026-01-07", "case": "T05", "lines": [{"so_line_id": so["lines"][0]["id"], "qty": "50", "warehouse": "w0"}]})
        self.d("sales-invoices", {"date": "2026-01-07", "case": "T05", "lines": [{"delivery_line_id": g5["lines"][0]["id"], "qty": "50"}]})
        r = self.chk("T05"); self.assertFalse(r["ok"]); self.assertIn("طريقة الدفع", " ".join(r["tasks"][0]["msgs"]))

    def test_t06_transfer_and_t07_journal(self):
        self.a.call("POST", f"{self.u}/stock-entries", {"type": "transfer", "date": "2026-01-08", "case": "T06", "lines": [{"item": "i6", "qty": "32", "from": "w1", "to": "w2"}]})
        r = self.chk("T06"); self.assertTrue(r["ok"], r)
        self.assertFalse(self.chk("T07")["ok"])
        st, _ = self.a.call("POST", self.u + "/journal-entries", {"date": "2026-01-09", "case": "T07", "lines": [{"account": "5820", "debit": "400"}, {"account": "1400", "debit": "60"}, {"account": "1100", "credit": "460"}]})
        self.assertEqual(st, 200); r = self.chk("T07"); self.assertTrue(r["ok"], r)
        self.a.call("POST", self.u + "/journal-entries", {"date": "2026-01-09", "case": "T07", "lines": [{"account": "5820", "debit": "1"}, {"account": "1100", "credit": "1"}]})
        self.assertFalse(self.chk("T07")["gl_ok"])

    def test_case_tag_validation(self):
        self.d("sales-orders", {"date": "2026-01-01", "customer": "c1", "case": "bad tag!", "lines": [{"item": "i1", "qty": "1", "rate": "1"}]}, expect=422)
        self.d("sales-orders", {"date": "2026-01-01", "customer": "c1", "case": 5, "lines": [{"item": "i1", "qty": "1", "rate": "1"}]}, expect=422)

    def test_valuation_difference_is_reported_separately_not_as_trainee_error(self):
        # شراء بسعر مختلف يغيّر المتوسط فتختلف تكلفة البيع عن التكلفة الثابتة في الحالة
        self.d("receipts", {"date": "2026-01-01", "supplier": "s1", "lines": [{"item": "i1", "qty": "1000", "rate": "30", "warehouse": "w0"}]})
        self.t01(); r = self.chk("T01")
        self.assertTrue(r["gl_ok"]); self.assertTrue(r["ok"], r)
        self.assertTrue(r["valuation_differences"]); self.assertIn("المتوسط المرجح", r["valuation_note"])
        self.assertTrue(any(v["account"] == "5100" for v in r["valuation_differences"]))

    def test_assumed_cases_report_approval_only_after_owner_approval(self):
        days = daycheck._days(); cases = daycheck._cases()
        for d in days.values():
            self.assertEqual(self.chk(d["id"])["approved"], not any(cases[c].get("assumed") and not cases[c].get("approved") for c in d["codes"]))
        # الأرقام ثابتة: 77 حالة منها 16 مفترضة، اعتمدها المالك كلها (ملف approved_assumed.json) دون تغيير أي رقم
        self.assertEqual((len(cases), sum(1 for c in cases.values() if c.get("assumed")), sum(1 for c in cases.values() if c.get("assumed") and c["approved"])), (77, 16, 16))
        self.assertTrue(any(cases[c].get("assumed") for d in days.values() for c in d["codes"]))      # أيام تتضمن مفترضة معتمدة


if __name__ == "__main__":
    unittest.main()
