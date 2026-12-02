# -*- coding: utf-8 -*-
"""سياسة تاريخ الإلغاء الموحدة على مستندات المرحلة 4 (المخزنية وغير المخزنية)."""
from server.tests import dbh
import sqlite3, unittest
from decimal import Decimal
from server.tests.test_phase4c import P4C


class CancelPolicy(P4C):
    def docrow(self, did):
        db = dbh.connect(self.f); r = db.execute("SELECT status,cancelled_on FROM documents WHERE id=?", (did,)).fetchone(); db.close(); return r

    def je(self, eid): return self.a.call("GET", f"{self.u}/journal-entries/{eid}")[1]

    def tbv(self, acct, to):
        r = [x for x in self.a.call("GET", self.u + f"/reports/trial-balance?to={to}")[1]["rows"] if x["account"] == acct]; return Decimal(r[0]["closing"]) if r else Decimal(0)

    def test_non_stock_document_cancel_in_later_period(self):
        _, _, inv = self.full_cycle()
        self.a.call("POST", self.u + "/periods/2026-02", {"closed": True})
        self.cancel("purchase-invoices", inv["id"], date="2026-03-10")
        self.assertEqual(self.docrow(inv["id"]), ("cancelled", "2026-03-10"))
        self.assertEqual(self.je(self.je(inv["journal_entry_id"])["reversed_by_id"])["entry_date"], "2026-03-10")
        self.assertEqual(self.tbv("2100", "2026-02-28"), Decimal("-1150")); self.assertEqual(self.tbv("2100", "2026-03-31"), Decimal(0)); self.recs()

    def test_stock_document_cancel_in_later_period_one_date_everywhere(self):
        so, g, inv = self.cycle()
        self.cancel("sales-invoices", inv["id"], date="2026-03-01"); self.cancel("deliveries", g["id"], date="2026-03-01")
        self.assertEqual(self.docrow(g["id"]), ("cancelled", "2026-03-01"))
        db = dbh.connect(self.f)
        self.assertEqual({r[0] for r in db.execute("SELECT move_date FROM stock_moves WHERE voucher_id=? AND reverses_id IS NOT NULL", (g["id"],))}, {"2026-03-01"}); db.close()
        self.assertGreater(self.tbv("5100", "2026-02-28"), 0); self.assertEqual(self.tbv("5100", "2026-03-31"), Decimal(0)); self.recs()

    def test_cancel_in_closed_period_or_before_document_rejected_without_trace(self):
        _, g, inv = self.cycle()
        self.a.call("POST", self.u + "/periods/2026-02", {"closed": True})
        for kind, did in (("sales-invoices", inv["id"]), ("deliveries", g["id"])):
            self.cancel(kind, did, 422); self.cancel(kind, did, 422, date="2026-02-20")
            self.assertEqual(self.docrow(did), ("submitted", None))
        self.a.call("POST", self.u + "/periods/2026-02", {"closed": False})
        self.cancel("sales-invoices", inv["id"], 422, date="2026-02-02")      # قبل تاريخ الفاتورة 02-03
        self.assertEqual(self.docrow(inv["id"]), ("submitted", None)); self.recs()

    def test_order_cancel_sets_date(self):
        po = self.po([{"item": "i1", "qty": "1", "rate": "1"}]); self.cancel("purchase-orders", po["id"])
        self.assertEqual(self.docrow(po["id"]), ("cancelled", "2026-02-01"))


if __name__ == "__main__":
    unittest.main()
