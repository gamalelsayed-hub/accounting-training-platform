# -*- coding: utf-8 -*-
"""ترحيل فعلي من SQLite إلى PostgreSQL ثم إثبات السلامة والتطابق ومتابعة العمل على PostgreSQL. يعمل عند ATP_TEST_BACKEND=pg.
البيانات تُبنى عبر واجهة التطبيق على SQLite (مستخدمان، ثلاث شركات، دورات كاملة مع إلغاءات ومرتجعات وجرد وتحويل
وتحصيل افتتاحي وفاتورة مصروفات وقيد يدوي وإلغاؤه وإقفال فترة) ثم تُرحَّل وتُقارن."""
import os, tempfile, unittest
from decimal import Decimal
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app
from server import migrate, db as dbm

PG = dbh.BACKEND == "pg"


def scenario(cli, cid):
    u = f"/api/companies/{cid}"; P = lambda p, b: cli.call("POST", u + p, b)[1]
    po = P("/docs/purchase-orders", {"date": "2026-01-05", "supplier": "s1", "lines": [{"item": "i1", "qty": "100", "rate": "10"}, {"item": "i3", "qty": "50", "rate": "40"}]})
    g1 = P("/docs/receipts", {"date": "2026-01-06", "lines": [{"po_line_id": po["lines"][0]["id"], "qty": "60", "warehouse": "w0"}, {"po_line_id": po["lines"][1]["id"], "qty": "50", "warehouse": "w0"}]})
    g2 = P("/docs/receipts", {"date": "2026-01-07", "lines": [{"po_line_id": po["lines"][0]["id"], "qty": "40", "warehouse": "w0"}]})
    pi1 = P("/docs/purchase-invoices", {"date": "2026-01-08", "lines": [{"receipt_line_id": g1["lines"][0]["id"], "qty": "60", "rate": "11"}, {"receipt_line_id": g1["lines"][1]["id"], "qty": "50"}]})
    pi2 = P("/docs/purchase-invoices", {"date": "2026-01-08", "lines": [{"receipt_line_id": g2["lines"][0]["id"], "qty": "40"}]})
    P("/docs/payments", {"date": "2026-01-09", "supplier": "s1", "method": "bank", "allocations": [{"invoice_id": pi1["id"], "amount": "1000"}]})
    P("/docs/purchase-returns", {"date": "2026-01-10", "lines": [{"invoice_line_id": pi2["lines"][0]["id"], "qty": "5"}]})
    so = P("/docs/sales-orders", {"date": "2026-01-11", "customer": "c1", "lines": [{"item": "i1", "qty": "30", "rate": "20"}]})
    d1 = P("/docs/deliveries", {"date": "2026-01-12", "lines": [{"so_line_id": so["lines"][0]["id"], "qty": "30", "warehouse": "w0"}]})
    si = P("/docs/sales-invoices", {"date": "2026-01-13", "lines": [{"delivery_line_id": d1["lines"][0]["id"], "qty": "30"}]})
    P("/docs/sales-returns", {"date": "2026-01-14", "lines": [{"invoice_line_id": si["lines"][0]["id"], "qty": "4"}]})
    P("/docs/receipt-vouchers", {"date": "2026-01-15", "customer": "c1", "method": "cash", "allocations": [{"invoice_id": si["id"], "amount": "100"}, {"opening": True, "amount": "500"}]})
    x = P("/docs/deliveries", {"date": "2026-01-16", "customer": "c2", "lines": [{"item": "i3", "qty": "5", "rate": "65", "warehouse": "w0"}]})
    cli.call("POST", f"{u}/docs/deliveries/{x['id']}/cancel", {"date": "2026-01-17"})
    P("/docs/purchase-invoices", {"date": "2026-01-18", "supplier": "s2", "lines": [{"account": "5450", "amount": "300"}]})
    P("/stock-entries", {"type": "transfer", "date": "2026-01-19", "lines": [{"item": "i6", "qty": "10", "from": "w0", "to": "w1"}]})
    P("/stock-entries", {"type": "adjustment", "date": "2026-01-20", "lines": [{"item": "i4", "warehouse": "w0", "counted": "15990"}]})
    je = cli.call("POST", u + "/journal-entries", {"date": "2026-01-21", "case": "T07", "lines": [{"account": "5820", "debit": "400"}, {"account": "1400", "debit": "60"}, {"account": "1100", "credit": "460"}]})[1]
    j2 = cli.call("POST", u + "/journal-entries", {"date": "2026-01-22", "lines": [{"account": "5840", "debit": "7"}, {"account": "1100", "credit": "7"}]})[1]
    cli.call("POST", f"{u}/journal-entries/{j2['id']}", {"date": "2026-01-23"})
    cli.call("POST", u + "/supplier-payable-account", {"supplier": "s3", "account": "2110"})
    cli.call("POST", u + "/tax", {"code": "VAT-X", "name": "x", "rate": "5", "output_account": "2200", "input_account": "1400"})
    cli.call("POST", u + "/periods/2026-01", {"closed": True})


@unittest.skipUnless(PG, "PostgreSQL فقط")
class Migration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = tempfile.mktemp(suffix=".db"); app = make_app(cls.src)
        cls.a, cls.b = Client(app), Client(app); cls.a.user("a@x.com"); cls.b.user("b@x.com")
        cls.ca = cls.a.call("POST", "/api/companies", {})[1]["id"]; cls.ca2 = cls.a.call("POST", "/api/companies", {"name": "ثانية"})[1]["id"]
        cls.cb = cls.b.call("POST", "/api/companies", {})[1]["id"]
        for cli, cid in ((cls.a, cls.ca), (cls.a, cls.ca2), (cls.b, cls.cb)):
            scenario(cli, cid)
        cls.before = {cid: cli.call("GET", f"/api/companies/{cid}/reports/consistency")[1] for cli, cid in ((cls.a, cls.ca), (cls.a, cls.ca2), (cls.b, cls.cb))}
        app.state.store.close()
        cls.target = dbh.new_target(); name = dbh.dbname(cls.target)
        cls.rep = migrate.migrate(cls.src, dbh._ci(name, "postgres"), dbh._ci(name, "atp_app"), os.path.join(os.path.dirname(__file__), "..", "..", "docs", "migration_report.json"))
        cls.pgapp = make_app(cls.target)

    @classmethod
    def tearDownClass(cls):
        dbh.drop_target(cls.target, cls.pgapp); os.path.exists(cls.src) and os.remove(cls.src)

    def test_all_rows_copied_identically(self):
        self.assertTrue(self.rep["ok"], {k: v for k, v in self.rep.items() if k != "rows"})
        rows = self.rep["rows"]
        self.assertEqual(len(rows), 37)
        for t, v in rows.items():
            self.assertEqual(v["sqlite_rows"], v["pg_rows"], t); self.assertTrue(v["digest_equal"], t)
        self.assertGreater(rows["journal_lines"]["pg_rows"], 100); self.assertGreater(rows["stock_moves"]["pg_rows"], 30)
        self.assertEqual(self.rep["missing_columns"], {})

    def test_no_orphan_references(self):
        self.assertEqual(self.rep["orphan_foreign_keys"], {})

    def test_every_report_identical_for_every_company(self):
        self.assertEqual(len(self.rep["business"]), 3)
        for cid, v in self.rep["business"].items():
            self.assertTrue(v["equal"], (cid, v["differing_reports"])); self.assertTrue(v["consistency_ok_pg"], cid)

    def test_work_continues_on_pg_with_sessions_ids_numbering_and_rules(self):
        a, b = Client(self.pgapp), Client(self.pgapp)
        a.tok = self.a.tok; b.tok = self.b.tok                                     # الجلسات القائمة منقولة وتعمل
        self.assertEqual(a.call("GET", "/api/me")[1]["email"], "a@x.com")
        t = a.call("POST", "/api/login", {"email": "a@x.com", "password": "password123"}, token=None)        # كلمات المرور المجزأة منقولة
        self.assertEqual(t[0], 200)
        u = f"/api/companies/{self.ca}"
        old = a.call("GET", u + "/docs/purchase-orders")[1]["rows"]
        st, po = a.call("POST", u + "/docs/purchase-orders", {"date": "2026-02-01", "supplier": "s1", "lines": [{"item": "i1", "qty": "1", "rate": "1"}]})
        self.assertEqual(st, 200, po); self.assertEqual(po["doc_no"], "PO-2026-%05d" % (len(old) + 1)); self.assertGreater(po["id"], max(r["id"] for r in old))
        self.assertEqual(a.call("POST", u + "/journal-entries", {"date": "2026-01-25", "lines": [{"account": "5840", "debit": "1"}, {"account": "1100", "credit": "1"}]})[0], 422)  # يناير مقفل
        inv = [r for r in a.call("GET", u + "/docs/sales-invoices")[1]["rows"]][0]
        self.assertEqual(a.call("POST", f"{u}/docs/sales-invoices/{inv['id']}/cancel", {"date": "2026-02-02"})[0], 422)    # عليه سند وتخصيص: القاعدة فعالة بعد النقل
        self.assertTrue(a.call("GET", u + "/reports/consistency")[1]["ok"])
        self.assertEqual(b.call("GET", u + "/reports/trial-balance")[0], 404)                                                # العزل على البيانات المنقولة
        conn = dbh.app_connect(self.target); conn.set_context(user_id=a.call("GET", "/api/me")[1]["id"])
        self.assertEqual(conn.execute("SELECT count(*) FROM journal_lines WHERE company_id=?", (self.cb,)).fetchone()[0], 0)
        with self.assertRaises(dbm.DBError):
            conn.execute("UPDATE journal_lines SET debit=debit+1 WHERE company_id=?", (self.ca,))
        conn.close()

    def test_migrating_into_non_empty_target_is_refused(self):
        with self.assertRaises(dbm.DBError):
            migrate.copy(self.src, dbh._ci(dbh.dbname(self.target), "postgres"))


if __name__ == "__main__":
    unittest.main()
