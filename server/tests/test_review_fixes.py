# -*- coding: utf-8 -*-
"""اختبارات ملاحظات المراجعة: (1) اعتماد الأرصدة الافتتاحية وفرق 1300، (2) سياسة تاريخ الإلغاء الموحدة،
(3) المخزون السالب وإعادة التوريد، (5) اكتشاف حركة بلا رصيد في stock_bin، وعزل الشركات."""
from server.tests import dbh
import sqlite3, unittest
from decimal import Decimal
from server.tests.test_phase3 import Base


class B(Base):
    def raw(self):
        db = dbh.connect(self.f); db.execute("PRAGMA foreign_keys=ON"); return db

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
    """الأرصدة الافتتاحية اعتمدها المالك في 2026-12-02. يبقى فرق 1300 عن المواصفات ظاهرًا للمعلومة، وتبقى آلية كشف غير المعتمد مختبرة."""
    def rep(self): return self.a.call("GET", self.u + "/reports/opening-reconciliation")[1]

    def test_approved_opening_balances_and_is_approved(self):
        r = self.rep()
        self.assertTrue(r["posting_ok"]); self.assertTrue(r["ok"]); self.assertTrue(r["approved"]); self.assertEqual(r["approval_issues"], [])
        self.assertEqual((r["total_debit"], r["total_credit"]), ("1023200.00", "1023200.00"))

    def test_1300_spec_difference_still_visible_but_approved(self):
        r = self.rep()
        self.assertEqual(r["spec_differences"], [{"account": "1300", "posted": "432000.00", "spec_value": "400000.00", "diff": "32000.00", "approved": True}])
        row = {x["account"]: x for x in r["rows"]}["1300"]
        self.assertEqual((row["status"], row["approved_on"], row["approved_by"]), ("approved_differs_from_spec", "2026-12-02", "owner"))

    def test_trial_balance_has_no_unapproved_opening(self):
        tb = self.tb("2026-01-01")
        self.assertEqual(tb["unapproved_opening"], []); self.assertTrue(tb["opening_approved"]); self.assertIsNone(tb["opening_note"])
        by = {x["account"]: x for x in tb["rows"]}
        self.assertEqual((by["1300"]["closing"], tb["total_debit"]), ("432000.00", "1023200.00"))

    def test_mechanism_still_flags_any_unapproved_line(self):
        """آلية الكشف لم تُحذف: لو أُزيل اعتماد أي سطر من القالب يظهر غير معتمد في التقرير والميزان."""
        import server.stock as st
        orig = st.core_template
        def patched(name):
            t = orig(name)
            for l in t["opening_balances"]:
                if l["account"] in ("1300", "2900"):
                    l.pop("approved", None)
            return t
        st.core_template = patched
        try:
            r = self.rep(); self.assertFalse(r["ok"])
            st_ = {x["account"]: x["status"] for x in r["rows"]}
            self.assertEqual((st_["1300"], st_["2900"]), ("derived_spec_mismatch", "derived_unapproved"))
            self.assertEqual({x["account"] for x in self.tb()["unapproved_opening"]}, {"1300", "2900"})
        finally:
            st.core_template = orig

    def test_suspense_account_still_guarded(self):
        st_, r = self.a.call("POST", self.u + "/journal-entries", {"date": "2026-01-05", "lines": [{"account": "3990", "debit": "1"}, {"account": "1100", "credit": "1"}]})
        self.assertEqual(st_, 422)

    def test_local_and_backend_opening_are_one_source(self):
        import json, os
        here = os.path.dirname(__file__)
        t = json.load(open(os.path.join(here, "..", "templates", "trade.json"), encoding="utf-8"))["opening_balances"]
        loc = json.load(open(os.path.join(here, "..", "..", "web", "data.json"), encoding="utf-8"))["trade"]["opening"]
        self.assertEqual(sorted((l["account"], Decimal(l["debit"]), Decimal(l["credit"])) for l in t), sorted((l["a"], Decimal(str(l["d"])), Decimal(str(l["c"]))) for l in loc))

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
        with self.assertRaises(dbh.DatabaseError): db.execute("UPDATE documents SET cancelled_on='2026-02-01' WHERE id=?", (d["id"],))
        with self.assertRaises(dbh.DatabaseError): db.execute("UPDATE documents SET cancelled_on='2026-01-25' WHERE id=?", (d2["id"],))   # بلا تغيير الحالة
        db.close()

    def test_other_company_cannot_cancel(self):
        d = self.tx([{"item": "i6", "qty": "10", "from": "w0", "to": "w1"}])
        self.assertEqual(self.b.call("POST", f"{self.u}/stock-entries/{d['id']}", {"date": "2026-02-01"})[0], 404)
        self.assertEqual(self.b.call("POST", f"/api/companies/{self.cb}/stock-entries/{d['id']}", {})[0], 404)
        self.assertEqual(self.a.call("GET", f"{self.u}/stock-entries/{d['id']}")[1]["status"], "submitted")


# ---------- (3) المخزون السالب: ممنوع منعًا تامًا ----------
class NegativeStock(B):
    """w1 يبدأ بالصنف i6: 128 وحدة × 25 = 3,200."""
    def bin(self, w="w1", i="i6"):
        db = self.raw(); wid = db.execute("SELECT id FROM warehouses WHERE company_id=? AND code=?", (self.ca, w)).fetchone()[0]
        iid = db.execute("SELECT id FROM items WHERE company_id=? AND code=?", (self.ca, i)).fetchone()[0]
        r = db.execute("SELECT qty,value FROM stock_bin WHERE company_id=? AND warehouse_id=? AND item_id=?", (self.ca, wid, iid)).fetchone(); db.close(); return r

    def test_warn_policy_no_longer_exists(self):
        self.assertEqual(self.a.call("PATCH", self.u + "/settings", {"negative_stock": "warn"})[0], 422)
        s = self.a.call("GET", self.u + "/settings")[1]; self.assertEqual((s["negative_stock"], s["effective_negative_stock"]), ("block", "block"))
        db = self.raw()
        with self.assertRaises(dbh.DatabaseError): db.execute("UPDATE companies SET negative_stock='warn' WHERE id=?", (self.ca,))
        db.close()

    def test_issue_beyond_balance_rejected_with_no_trace(self):
        before = (self.bin(), self.bal("w2", "i6"), self.tbv("1320"), self.tbv("1321"))
        n = len(self.a.call("GET", self.u + "/stock-entries")[1]["rows"])
        st, r = self.tr([{"item": "i6", "qty": "128.001", "from": "w1", "to": "w2"}]); self.assertEqual(st, 422); self.assertIn("المتاح 128.000", r["error"])
        self.assertEqual((self.bin(), self.bal("w2", "i6"), self.tbv("1320"), self.tbv("1321")), before)
        self.assertEqual(len(self.a.call("GET", self.u + "/stock-entries")[1]["rows"]), n); self.ok()

    def test_issue_exactly_whole_balance_leaves_zero_qty_and_zero_value(self):
        self.tx([{"item": "i6", "qty": "128", "from": "w1", "to": "w2"}])
        self.assertEqual(self.bin(), (0, 0)); self.ok()
        # وارد لاحق بتكلفة مختلفة يبدأ من صفر نظيف: لا أثر للتكلفة السابقة
        self.adj([{"item": "i6", "warehouse": "w1", "counted": "40", "rate": "31"}], date="2026-01-13")
        self.assertEqual(self.bin(), (40000, 124000)); self.ok()

    def test_repeated_partial_issues_drain_value_exactly(self):
        self.adj([{"item": "i4", "warehouse": "w1", "counted": "3", "rate": "3.33"}])     # 3 × 3.33 = 9.99
        for d in ("2026-01-13", "2026-01-14", "2026-01-15"):
            self.tx([{"item": "i4", "qty": "1", "from": "w1", "to": "w2"}], date=d)
        self.assertEqual(self.bin(i="i4"), (0, 0)); self.ok()

    def test_exam_mode_also_blocks(self):
        self.a.call("PATCH", self.u + "/settings", {"exam_mode": True})
        self.tx([{"item": "i6", "qty": "129", "from": "w1", "to": "w2"}], expect=422)

    def test_db_rejects_negative_or_zero_qty_with_value(self):
        db = self.raw()
        with self.assertRaises(dbh.DatabaseError): db.execute("UPDATE stock_bin SET qty=-1 WHERE company_id=?", (self.ca,))
        with self.assertRaises(dbh.DatabaseError): db.execute("UPDATE stock_bin SET qty=0,value=5 WHERE company_id=?", (self.ca,))
        db.close()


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
