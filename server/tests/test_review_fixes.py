# -*- coding: utf-8 -*-
"""اختبارات ملاحظات المراجعة: (1) اعتماد الأرصدة الافتتاحية وفرق 1300، (2) سياسة تاريخ الإلغاء الموحدة،
(3) المخزون السالب وإعادة التوريد، (5) اكتشاف حركة بلا رصيد في stock_bin، وعزل الشركات."""
import sqlite3, unittest
from decimal import Decimal
from server.tests.test_phase3 import Base


class B(Base):
    def raw(self):
        db = sqlite3.connect(self.f); db.execute("PRAGMA foreign_keys=ON"); return db

    def adj(self, lines, date="2026-01-12", expect=200):
        st, r = self.a.call("POST", self.u + "/stock-entries", {"type": "adjustment", "date": date, "lines": lines}); self.assertEqual(st, expect, r); return r

    def tx(self, lines, date="2026-01-10", expect=200):
        st, r = self.tr(lines, date); self.assertEqual(st, expect, r); return r

    def cancel(self, did, date=None, expect=200):
        st, r = self.a.call("POST", f"{self.u}/stock-entries/{did}", {"date": date} if date else {}); self.assertEqual(st, expect, r); return r

    def je(self, eid): return self.a.call("GET", f"{self.u}/journal-entries/{eid}")[1]

    def tb(self, to=None): return self.a.call("GET", self.u + "/reports/trial-balance" + (f"?to={to}" if to else ""))[1]

    def tbv(self, acct, to=None):
        r = [x for x in self.tb(to)["rows"] if x["account"] == acct]; return Decimal(r[0]["closing"]) if r else Decimal(0)

    def ok(self):
        r = self.rec(); self.assertTrue(r["ok"], r); self.assertTrue(self.tb()["balanced"])


# ---------- (1) الأرصدة الافتتاحية ----------
class Opening(B):
    def rep(self): return self.a.call("GET", self.u + "/reports/opening-reconciliation")[1]

    def test_1300_spec_difference_is_explicit_and_fails_approval(self):
        r = self.rep()
        self.assertTrue(r["posting_ok"]); self.assertFalse(r["ok"]); self.assertFalse(r["approved"])
        self.assertEqual(r["spec_differences"], [{"account": "1300", "posted": "432000.00", "spec_value": "400000.00", "diff": "32000.00"}])
        row = {x["account"]: x for x in r["rows"]}["1300"]
        self.assertEqual((row["status"], row["ok"], row["posted_matches_template"]), ("derived_spec_mismatch", False, True))
        self.assertTrue(any("32000.00" in i and "1300" in i for i in r["approval_issues"]))

    def test_every_derived_or_balancing_balance_is_unapproved_none_assumed_approved(self):
        r = self.rep(); rows = {x["account"]: x for x in r["rows"]}
        self.assertEqual({a for a, x in rows.items() if x["approved"]}, {"1100", "1110", "1200"})
        for a, x in rows.items():
            if x["provenance"] != "spec":
                self.assertFalse(x["ok"], a); self.assertTrue(any(a in i for i in r["approval_issues"]), a)

    def test_trial_balance_flags_all_derived_and_balancing_not_only_3990(self):
        tb = self.tb("2026-01-01"); by = {x["account"]: x for x in tb["rows"]}
        flagged = {x["account"] for x in tb["unapproved_opening"]}
        self.assertEqual(flagged, {"1300", "1320", "1800", "1821", "1830", "1831", "1840", "2320", "2900", "3990"})
        self.assertFalse(tb["opening_approved"]); self.assertTrue(tb["opening_note"])
        self.assertEqual((by["1300"]["opening_status"], by["1300"]["opening_spec_value"], by["1300"]["opening_spec_diff"]), ("derived_spec_mismatch", "400000.00", "32000.00"))
        self.assertEqual(by["3990"]["opening_status"], "balancing_unapproved")
        for a in ("1100", "1110", "1200"):
            self.assertNotIn("opening_status", by[a])
        # لا رقم تغيّر: الأرصدة المرحّلة كما هي
        self.assertEqual((by["1300"]["closing"], by["3990"]["closing"], tb["total_debit"]), ("432000.00", "-935200.00", "963200.00"))

    def test_flags_persist_after_later_activity_and_reset(self):
        self.tx([{"item": "i6", "qty": "10", "from": "w0", "to": "w1"}])
        self.assertEqual(len(self.tb()["unapproved_opening"]), 10)
        self.a.call("POST", self.u + "/reset", {}); self.assertFalse(self.rep()["ok"]); self.assertEqual(self.rep()["spec_differences"][0]["diff"], "32000.00")

    def test_isolated(self):
        self.assertEqual(self.b.call("GET", self.u + "/reports/opening-reconciliation")[0], 404)
        self.assertEqual(self.b.call("GET", self.u + "/reports/trial-balance")[0], 404)


# ---------- (2) تاريخ الإلغاء ----------
class CancelDate(B):
    def test_default_cancel_date_is_document_date_for_doc_journal_and_moves(self):
        d = self.tx([{"item": "i6", "qty": "100", "from": "w0", "to": "w1"}])
        c = self.cancel(d["id"])
        db = self.raw()
        self.assertEqual(db.execute("SELECT cancelled_on FROM documents WHERE id=?", (d["id"],)).fetchone()[0], "2026-01-10")
        self.assertEqual({r[0] for r in db.execute("SELECT move_date FROM stock_moves WHERE voucher_id=? AND reverses_id IS NOT NULL", (d["id"],))}, {"2026-01-10"})
        rev = self.je(self.je(d["journal_entry_id"])["reversed_by_id"]); self.assertEqual(rev["entry_date"], "2026-01-10"); db.close()

    def test_cancel_in_later_period_uses_one_date_everywhere_and_reports_follow(self):
        d = self.tx([{"item": "i6", "qty": "100", "from": "w0", "to": "w1"}])
        self.a.call("POST", self.u + "/periods/2026-01", {"closed": True})        # الفترة الأصلية مقفلة، والإلغاء في فترة لاحقة مفتوحة
        self.cancel(d["id"], "2026-02-15")
        db = self.raw()
        self.assertEqual(db.execute("SELECT cancelled_on,status FROM documents WHERE id=?", (d["id"],)).fetchone(), ("2026-02-15", "cancelled"))
        self.assertEqual({r[0] for r in db.execute("SELECT move_date FROM stock_moves WHERE voucher_id=? AND reverses_id IS NOT NULL", (d["id"],))}, {"2026-02-15"}); db.close()
        self.assertEqual(self.je(self.je(d["journal_entry_id"])["reversed_by_id"])["entry_date"], "2026-02-15")
        # الأستاذ: يناير يحتفظ بأثر التحويل، وفبراير يعكسه
        self.assertEqual(self.tbv("1320", "2026-01-31"), Decimal("3200") + Decimal("2500"))
        self.assertEqual(self.tbv("1320", "2026-02-28"), Decimal("3200"))
        # تقرير المخزون: الحركة الأصلية بتاريخها والعكسية بتاريخ الإلغاء
        led = self.a.call("GET", self.u + "/reports/stock-ledger?item=i6&warehouse=w1")[1]["rows"]
        self.assertEqual([(r["date"], r["qty"]) for r in led][-2:], [("2026-01-10", "100.000"), ("2026-02-15", "-100.000")])
        self.assertEqual(self.bal("w1", "i6"), (Decimal(128), Decimal("3200.00"))); self.ok()

    def test_cancel_in_closed_period_rejected_and_nothing_changes(self):
        d = self.tx([{"item": "i6", "qty": "100", "from": "w0", "to": "w1"}])
        before = (self.bal("w0", "i6"), self.bal("w1", "i6"), self.tbv("1300"), self.tbv("1320"))
        self.a.call("POST", self.u + "/periods/2026-02", {"closed": True})
        st, r = self.a.call("POST", f"{self.u}/stock-entries/{d['id']}", {"date": "2026-02-10"}); self.assertEqual(st, 422); self.assertIn("مقفلة", r["error"])
        self.a.call("POST", self.u + "/periods/2026-01", {"closed": True})
        self.assertEqual(self.a.call("POST", f"{self.u}/stock-entries/{d['id']}", {})[0], 422)          # الافتراضي (تاريخ المستند) مقفل أيضًا
        self.assertEqual(self.a.call("GET", f"{self.u}/stock-entries/{d['id']}")[1]["status"], "submitted")
        self.assertEqual((self.bal("w0", "i6"), self.bal("w1", "i6"), self.tbv("1300"), self.tbv("1320")), before)
        db = self.raw(); self.assertEqual(db.execute("SELECT count(*) FROM stock_moves WHERE voucher_id=? AND reverses_id IS NOT NULL", (d["id"],)).fetchone()[0], 0); db.close(); self.ok()

    def test_cancel_date_before_document_date_or_invalid_rejected(self):
        d = self.tx([{"item": "i6", "qty": "10", "from": "w0", "to": "w1"}])
        self.assertEqual(self.a.call("POST", f"{self.u}/stock-entries/{d['id']}", {"date": "2026-01-09"})[0], 422)
        self.assertEqual(self.a.call("POST", f"{self.u}/stock-entries/{d['id']}", {"date": "2026-13-40"})[0], 422)
        self.assertEqual(self.a.call("GET", f"{self.u}/stock-entries/{d['id']}")[1]["status"], "submitted")

    def test_adjustment_cancel_in_later_period(self):
        d = self.adj([{"item": "i6", "warehouse": "w0", "counted": "790"}])
        self.cancel(d["id"], "2026-03-01")
        self.assertEqual(self.tbv("5360", "2026-02-28"), Decimal("250")); self.assertEqual(self.tbv("5360"), Decimal(0)); self.ok()

    def test_cancelled_on_frozen_in_db(self):
        d = self.tx([{"item": "i6", "qty": "10", "from": "w0", "to": "w1"}]); self.cancel(d["id"], "2026-01-20")
        d2 = self.tx([{"item": "i6", "qty": "1", "from": "w0", "to": "w1"}], date="2026-01-21")
        db = self.raw()
        with self.assertRaises(sqlite3.DatabaseError): db.execute("UPDATE documents SET cancelled_on='2026-02-01' WHERE id=?", (d["id"],))
        with self.assertRaises(sqlite3.DatabaseError): db.execute("UPDATE documents SET cancelled_on='2026-01-25' WHERE id=?", (d2["id"],))   # بلا تغيير الحالة
        db.close()

    def test_other_company_cannot_cancel(self):
        d = self.tx([{"item": "i6", "qty": "10", "from": "w0", "to": "w1"}])
        self.assertEqual(self.b.call("POST", f"{self.u}/stock-entries/{d['id']}", {"date": "2026-02-01"})[0], 404)
        self.assertEqual(self.b.call("POST", f"/api/companies/{self.cb}/stock-entries/{d['id']}", {})[0], 404)
        self.assertEqual(self.a.call("GET", f"{self.u}/stock-entries/{d['id']}")[1]["status"], "submitted")


# ---------- (3) المخزون السالب وإعادة التوريد ----------
class NegativeStock(B):
    """w1 يبدأ بالصنف i6: 128 وحدة × 25 = 3,200 (رصيد موجب)."""
    def setUp(self):
        super().setUp(); self.a.call("PATCH", self.u + "/settings", {"negative_stock": "warn"})

    def bin(self, w="w1", i="i6"):
        db = self.raw(); wid = db.execute("SELECT id FROM warehouses WHERE company_id=? AND code=?", (self.ca, w)).fetchone()[0]
        iid = db.execute("SELECT id FROM items WHERE company_id=? AND code=?", (self.ca, i)).fetchone()[0]
        r = db.execute("SELECT qty,value FROM stock_bin WHERE company_id=? AND warehouse_id=? AND item_id=?", (self.ca, wid, iid)).fetchone(); db.close(); return r

    def test_issue_beyond_balance_then_restock_at_different_cost_through_zero_to_positive(self):
        c0 = self.tbv("5100")
        # صرف يتجاوز الرصيد: 150 من 128 ⇒ −22 بتكلفة تقديرية 25 (آخر متوسط)
        d = self.tx([{"item": "i6", "qty": "150", "from": "w1", "to": "w2"}]); self.assertTrue(d["warnings"])
        self.assertEqual(self.bin(), (-22000, -55000)); self.ok()
        # وارد بتكلفة 30 يغطي العجز بالضبط ⇒ كمية صفر وقيمة صفر، والفرق 22 × (30−25) = 110 إلى حساب الفرق
        r = self.adj([{"item": "i6", "warehouse": "w1", "counted": "0", "rate": "30"}])
        self.assertEqual(self.bin(), (0, 0))
        self.assertEqual(self.tbv("5100") - c0, Decimal("110"))
        lines = {(l["account"], l["debit"], l["credit"]) for l in self.je(r["journal_entry_id"])["lines"]}
        self.assertEqual(lines, {("1320", "550.00", "0.00"), ("5100", "110.00", "0.00"), ("4150", "0.00", "660.00")}); self.ok()
        # وارد لاحق يجعل الرصيد موجبًا: 40 × 31 — بلا فرق لأن الرصيد صفر
        self.adj([{"item": "i6", "warehouse": "w1", "counted": "40", "rate": "31"}], date="2026-01-13")
        self.assertEqual(self.bin(), (40000, 124000)); self.assertEqual(self.tbv("5100") - c0, Decimal("110")); self.ok()

    def test_single_receipt_crossing_from_negative_to_positive(self):
        self.tx([{"item": "i6", "qty": "150", "from": "w1", "to": "w2"}])            # −22 بقيمة −550
        r = self.adj([{"item": "i6", "warehouse": "w1", "counted": "30", "rate": "30"}])   # وارد 52 × 30 = 1,560
        self.assertEqual(self.bin(), (30000, 90000))            # الباقي بسعر الوارد تمامًا: 30 × 30
        self.assertEqual(self.tbv("5100"), Decimal("110"))      # 22 × 5
        self.assertEqual(self.tbv("1320"), Decimal("900")); self.ok()

    def test_cheaper_restock_credits_variance(self):
        self.tx([{"item": "i6", "qty": "150", "from": "w1", "to": "w2"}])
        self.adj([{"item": "i6", "warehouse": "w1", "counted": "0", "rate": "20"}])
        self.assertEqual(self.bin(), (0, 0)); self.assertEqual(self.tbv("5100"), Decimal("-110")); self.ok()

    def test_partial_cover_keeps_remaining_deficit_at_its_cost(self):
        self.tx([{"item": "i6", "qty": "150", "from": "w1", "to": "w2"}])            # −22 @ 25
        st, r = self.a.call("POST", self.u + "/stock-entries", {"type": "transfer", "date": "2026-01-11", "lines": [{"item": "i6", "qty": "10", "from": "w0", "to": "w1"}]}); self.assertEqual(st, 200, r)
        self.assertEqual(self.bin(), (-12000, -30000))           # الباقي −12 بسعر 25
        self.assertEqual(self.tbv("5100"), Decimal(0)); self.ok()   # المصدر w0 متوسطه 25 فلا فرق

    def test_transfer_in_at_different_cost_covers_deficit_with_variance(self):
        self.tx([{"item": "i6", "qty": "150", "from": "w1", "to": "w2"}])            # w1 −22 @25
        self.adj([{"item": "i6", "warehouse": "w0", "counted": "850", "rate": "1"}], date="2026-01-10")  # w0 ما زال 800@25 + 50 بمتوسط 25 (رصيد موجب ⇒ يأخذ المتوسط)
        self.adj([{"item": "i6", "warehouse": "w2", "counted": "0"}], date="2026-01-11")   # w2 يُفرَّغ
        self.adj([{"item": "i6", "warehouse": "w2", "counted": "22", "rate": "40"}], date="2026-01-12")  # w2: 22 @ 40
        r = self.tx([{"item": "i6", "qty": "22", "from": "w2", "to": "w1"}], date="2026-01-13")
        self.assertEqual(self.bin(), (0, 0)); self.assertEqual(self.tbv("5100"), Decimal("330"))      # 22 × (40−25)
        accts = {l["account"] for l in self.je(r["journal_entry_id"])["lines"]}; self.assertEqual(accts, {"1321", "1320", "5100"}); self.ok()

    def test_cancel_crossing_document_restores_negative_balance_exactly(self):
        self.tx([{"item": "i6", "qty": "150", "from": "w1", "to": "w2"}])
        r = self.adj([{"item": "i6", "warehouse": "w1", "counted": "30", "rate": "30"}])
        self.cancel(r["id"]); self.assertEqual(self.bin(), (-22000, -55000)); self.assertEqual(self.tbv("5100"), Decimal(0)); self.ok()

    def test_block_policy_and_exam_mode_still_block(self):
        self.a.call("PATCH", self.u + "/settings", {"negative_stock": "block"})
        self.tx([{"item": "i6", "qty": "150", "from": "w1", "to": "w2"}], expect=422)
        self.a.call("PATCH", self.u + "/settings", {"negative_stock": "warn", "exam_mode": True})
        self.tx([{"item": "i6", "qty": "150", "from": "w1", "to": "w2"}], expect=422)

    def test_zero_quantity_with_value_is_rejected_by_db(self):
        db = self.raw()
        with self.assertRaises(sqlite3.DatabaseError):
            db.execute("UPDATE stock_bin SET qty=0,value=5 WHERE company_id=?", (self.ca,))
        db.close()

    def test_missing_variance_role_fails_instead_of_silently_dropping(self):
        db = self.raw(); db.execute("DELETE FROM account_roles WHERE company_id=? AND role='negative_stock_variance'", (self.ca,)); db.commit(); db.close()
        self.tx([{"item": "i6", "qty": "150", "from": "w1", "to": "w2"}])
        st, r = self.a.call("POST", self.u + "/stock-entries", {"type": "adjustment", "date": "2026-01-12", "lines": [{"item": "i6", "warehouse": "w1", "counted": "0", "rate": "30"}]})
        self.assertEqual(st, 422); self.assertIn("negative_stock_variance", r["error"]); self.assertEqual(self.bin(), (-22000, -55000)); self.ok()


# ---------- (5) حركة بلا رصيد ----------
class Integrity(B):
    def test_deleted_bin_with_moves_is_detected(self):
        self.tx([{"item": "i6", "qty": "10", "from": "w0", "to": "w1"}])
        self.assertTrue(self.rec()["ok"])
        db = self.raw(); wid = db.execute("SELECT id FROM warehouses WHERE company_id=? AND code='w1'", (self.ca,)).fetchone()[0]
        db.execute("DELETE FROM stock_bin WHERE company_id=? AND warehouse_id=?", (self.ca, wid)); db.commit(); db.close()
        r = self.rec(); self.assertFalse(r["ok"])
        self.assertTrue(any("بلا رصيد مقابل في stock_bin" in i for i in r["issues"]), r["issues"])
        self.assertTrue(any("1320" in i for i in r["issues"]))        # والأستاذ لم يعد يطابق قيمة المخزون
        # أي ترحيل جديد يُرفض ما دام التطابق مكسورًا
        st, _ = self.tr([{"item": "i6", "qty": "1", "from": "w0", "to": "w2"}], "2026-01-11"); self.assertEqual(st, 422)

    def test_tampered_bin_value_detected(self):
        db = self.raw(); db.execute("UPDATE stock_bin SET value=value+1 WHERE company_id=? AND qty>0", (self.ca,)); db.commit(); db.close()
        r = self.rec(); self.assertFalse(r["ok"]); self.assertTrue(any("لا يطابق حركاته" in i for i in r["issues"]))

    def test_tampering_in_one_company_does_not_affect_another(self):
        db = self.raw(); db.execute("DELETE FROM stock_bin WHERE company_id=?", (self.ca,)); db.commit(); db.close()
        self.assertFalse(self.rec()["ok"])
        r = self.b.call("GET", f"/api/companies/{self.cb}/reports/stock-reconciliation")[1]; self.assertTrue(r["ok"], r)
        self.assertEqual(self.b.call("GET", self.u + "/reports/stock-reconciliation")[0], 404)
        st, _ = self.tr([{"item": "i6", "qty": "1", "from": "w0", "to": "w1"}], cli=self.b, cid=self.cb); self.assertEqual(st, 200)


if __name__ == "__main__":
    unittest.main()
