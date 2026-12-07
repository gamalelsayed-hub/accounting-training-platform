# -*- coding: utf-8 -*-
"""عزل الشركات على مستوى قاعدة البيانات (PostgreSQL + RLS) باستعلامات مباشرة بدور التطبيق atp_app،
لا عبر الكود فقط. يعمل فقط عند ATP_TEST_BACKEND=pg.
الشركات: المستخدم أ يملك شركتين (ca وca2)، والمستخدم ب يملك cb. كل شركة فيها دورة كاملة لتمتلئ كل الجداول."""
import unittest
from decimal import Decimal
from server.tests import dbh
from server.tests.test_phase4c import P4C
from server import db as dbm

PG = dbh.BACKEND == "pg"


@unittest.skipUnless(PG, "PostgreSQL فقط")
class RLS(P4C):
    def setUp(self):
        super().setUp()
        self.ca2 = self.a.call("POST", "/api/companies", {"name": "شركة أ الثانية"})[1]["id"]
        for cli, cid in ((self.a, self.ca), (self.a, self.ca2), (self.b, self.cb)):
            u = f"/api/companies/{cid}"
            po = cli.call("POST", u + "/docs/purchase-orders", {"date": "2026-02-01", "supplier": "s1", "lines": [{"item": "i1", "qty": "10", "rate": "10"}]})[1]
            g = cli.call("POST", u + "/docs/receipts", {"date": "2026-02-02", "lines": [{"po_line_id": po["lines"][0]["id"], "qty": "10", "warehouse": "w0"}]})[1]
            inv = cli.call("POST", u + "/docs/purchase-invoices", {"date": "2026-02-03", "lines": [{"receipt_line_id": g["lines"][0]["id"], "qty": "10"}]})[1]
            cli.call("POST", u + "/docs/payments", {"date": "2026-02-04", "supplier": "s1", "method": "bank", "allocations": [{"invoice_id": inv["id"], "amount": "115"}]})
            cli.call("POST", u + "/docs/receipt-vouchers", {"date": "2026-02-04", "customer": "c1", "method": "bank", "allocations": [{"opening": True, "amount": "100"}]})
            cli.call("POST", u + "/supplier-payable-account", {"supplier": "s2", "account": "2110"})
        sup = dbh.connect(self.f)
        self.ua, self.ub = [sup.execute("SELECT id FROM users WHERE email=?", (e,)).fetchone()[0] for e in ("a@x.com", "b@x.com")]
        self.tables = sorted(r[0] for r in sup.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'"))
        self.ctables = [t for t in self.tables if "company_id" in dbh.table_cols(sup)[t]]
        self.total = {t: sup.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in self.tables}
        sup.close()
        self.app_conn = dbh.app_connect(self.f)

    def tearDown(self):
        self.app_conn.close(); super().tearDown()

    def q(self, sql, params=()):
        return self.app_conn.execute(sql, params)

    def test_every_table_has_forced_rls_and_a_policy(self):
        sup = dbh.connect(self.f)
        rows = {r[0]: (r[1], r[2]) for r in sup.execute("SELECT relname,relrowsecurity,relforcerowsecurity FROM pg_class WHERE relkind='r' AND relnamespace='public'::regnamespace")}
        pol = {r[0] for r in sup.execute("SELECT tablename FROM pg_policies WHERE schemaname='public'")}
        sup.close()
        self.assertEqual(len(rows), 32)
        self.assertEqual([t for t, (e, f) in rows.items() if not (e and f)], [])
        self.assertEqual(sorted(set(rows) - pol), [])

    def test_no_session_context_sees_nothing(self):
        self.app_conn.set_context()
        for t in self.tables:
            self.assertEqual(self.q(f"SELECT count(*) FROM {t}").fetchone()[0], 0, t)

    def test_user_sees_only_own_companies_in_every_company_table(self):
        self.app_conn.set_context(user_id=self.ua)
        populated = 0
        for t in self.ctables:
            self.assertEqual(self.q(f"SELECT count(*) FROM {t} WHERE company_id=?", (self.cb,)).fetchone()[0], 0, t)
            if self.q(f"SELECT count(*) FROM {t}").fetchone()[0]:
                populated += 1
        self.assertGreaterEqual(populated, 18)
        self.assertEqual(sorted(r[0] for r in self.q("SELECT id FROM companies")), sorted([self.ca, self.ca2]))

    def test_company_context_narrows_to_one_company(self):
        self.app_conn.set_context(user_id=self.ua, company_id=self.ca)
        for t in self.ctables:
            self.assertEqual(self.q(f"SELECT count(*) FROM {t} WHERE company_id<>?", (self.ca,)).fetchone()[0], 0, t)
        self.assertEqual([r[0] for r in self.q("SELECT id FROM companies")], [self.ca])

    def test_setting_other_users_company_id_gives_nothing(self):
        self.app_conn.set_context(user_id=self.ua, company_id=self.cb)       # محاولة تمرير شركة غيره
        for t in self.ctables + ["companies"]:
            self.assertEqual(self.q(f"SELECT count(*) FROM {t}").fetchone()[0], 0, t)

    def test_cannot_insert_rows_into_other_company(self):
        self.app_conn.set_context(user_id=self.ua)
        sup = dbh.connect(self.f); pb = sup.execute("SELECT id FROM parties WHERE company_id=? LIMIT 1", (self.cb,)).fetchone()[0]; sup.close()
        attempts = [
            ("INSERT INTO accounts(company_id,code,name) VALUES(?,'9999','x')", (self.cb,)),
            ("INSERT INTO parties(company_id,kind,code,name) VALUES(?,'customer','zz','x')", (self.cb,)),
            ("INSERT INTO items(company_id,code,name,unit,price) VALUES(?,'zz','x','u','1')", (self.cb,)),
            ("INSERT INTO branches(company_id,code,name) VALUES(?,'ZZ','x')", (self.cb,)),
            ("INSERT INTO journal_entries(company_id,entry_no,entry_date) VALUES(?,'X-1','2026-01-05')", (self.cb,)),
            ("INSERT INTO documents(company_id,doc_type,doc_no,doc_date) VALUES(?,'x','X-1','2026-01-05')", (self.cb,)),
            ("INSERT INTO fiscal_periods(company_id,code,start_date,end_date) VALUES(?,'2030-01','2030-01-01','2030-01-31')", (self.cb,)),
            ("INSERT INTO tax_templates(company_id,code,name,rate) VALUES(?,'ZZ','x','1')", (self.cb,)),
            ("INSERT INTO audit_log(company_id,user_id,action) VALUES(?,?,'x')", (self.cb, self.ua)),
            ("INSERT INTO party_accounts(company_id,party_id,role,account_code) VALUES(?,?,'payable','2110')", (self.cb, pb)),
            ("INSERT INTO companies(owner_user_id,name,template,country,currency) VALUES(?,'x','trade','SA','SAR')", (self.ub,)),
            ("INSERT INTO sessions(token_hash,user_id,expires) VALUES('forged',?,9999999999)", (self.ub,)),
        ]
        for sql, p in attempts:
            with self.assertRaises(dbm.DBError, msg=sql) as c:
                self.q(sql, p)
            self.assertEqual(c.exception.sqlstate, "42501", sql)          # insufficient_privilege: مخالفة سياسة RLS

    def test_update_and_delete_on_other_company_affect_nothing(self):
        self.app_conn.set_context(user_id=self.ua)
        for t in self.ctables:
            if t in ("journal_lines", "stock_moves", "doc_lines", "doc_amounts", "payment_allocations", "opening_allocations", "documents", "journal_entries"):
                continue      # هذه محمية أيضًا بقيود عدم التعديل؛ نختبرها بالقراءة والإدراج
            self.assertEqual(self.q(f"UPDATE {t} SET company_id=company_id WHERE company_id=?", (self.cb,)).rowcount, 0, t)
            self.assertEqual(self.q(f"DELETE FROM {t} WHERE company_id=?", (self.cb,)).rowcount, 0, t)
        sup = dbh.connect(self.f)
        for t in self.tables:
            self.assertEqual(sup.execute(f"SELECT count(*) FROM {t}").fetchone()[0], self.total[t], t)
        sup.close()

    def test_cannot_move_own_rows_into_other_company(self):
        self.app_conn.set_context(user_id=self.ua)
        with self.assertRaises(dbm.DBError) as c:
            self.q("UPDATE accounts SET company_id=? WHERE company_id=? AND code='5450'", (self.cb, self.ca))
        self.assertIn(c.exception.sqlstate, ("42501", "23503", "23505"))
        with self.assertRaises(dbm.DBError):
            self.q("UPDATE companies SET owner_user_id=? WHERE id=?", (self.ub, self.ca))

    def test_users_and_sessions_isolated(self):
        self.app_conn.set_context(user_id=self.ua)
        self.assertEqual([r[0] for r in self.q("SELECT id FROM users")], [self.ua])
        self.assertEqual(self.q("SELECT count(*) FROM sessions WHERE user_id=?", (self.ub,)).fetchone()[0], 0)
        self.app_conn.set_context(login_email="b@x.com")                   # بريد الدخول يكشف صف صاحبه فقط
        self.assertEqual([r[0] for r in self.q("SELECT id FROM users")], [self.ub])
        self.app_conn.set_context(token_hash="not-a-real-token")
        self.assertEqual(self.q("SELECT count(*) FROM users").fetchone()[0], 0)

    def test_privilege_escalation_attempts_fail(self):
        self.app_conn.set_context(user_id=self.ua)
        for sql in ("SET ROLE atp_owner", "SET ROLE postgres", "ALTER TABLE accounts DISABLE ROW LEVEL SECURITY", "ALTER TABLE accounts NO FORCE ROW LEVEL SECURITY",
                    "DROP POLICY p_accounts ON accounts", "TRUNCATE journal_lines", "DROP TABLE stock_bin",
                    "CREATE FUNCTION evil() RETURNS int LANGUAGE sql SECURITY DEFINER AS 'SELECT 1'", "CREATE TABLE x(a int)",
                    "ALTER ROLE atp_app BYPASSRLS"):
            with self.assertRaises(dbm.DBError, msg=sql):
                self.q(sql, None)
        self.q("SET row_security = off", None)
        with self.assertRaises(dbm.DBError) as c:                        # مع FORCE: الاستعلام يُرفض بدل تجاوز السياسة
            self.q("SELECT count(*) FROM accounts")
        self.assertEqual(c.exception.sqlstate, "42501")

    def test_reports_via_api_unaffected_by_other_company_data(self):
        for cli, cid in ((self.a, self.ca), (self.a, self.ca2), (self.b, self.cb)):
            r = cli.call("GET", f"/api/companies/{cid}/reports/consistency")[1]; self.assertTrue(r["ok"], r)
            tb = cli.call("GET", f"/api/companies/{cid}/reports/trial-balance")[1]
            self.assertEqual(tb["total_debit"], self.a.call("GET", f"/api/companies/{self.ca}/reports/trial-balance")[1]["total_debit"])
        self.assertEqual(self.a.call("GET", f"/api/companies/{self.cb}/reports/consistency")[0], 404)
        self.assertEqual(self.b.call("GET", f"/api/companies/{self.ca2}/docs/purchase-invoices")[0], 404)


if __name__ == "__main__":
    unittest.main()
