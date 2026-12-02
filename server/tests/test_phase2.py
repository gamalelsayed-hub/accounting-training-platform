# -*- coding: utf-8 -*-
import json, os, sqlite3, tempfile, unittest
from decimal import Decimal
from server.tests.test_phase1 import Client
from server.app import make_app

CASES = json.load(open("engine/data/trade_cases.json", encoding="utf-8"))["cases"]


def L(a, d="0", c="0", **k): return {"account": a, "debit": d, "credit": c, **k}


class T(unittest.TestCase):
    def setUp(self):
        self.f = tempfile.mktemp(suffix=".db"); self.app = make_app(self.f)
        self.a, self.b = Client(self.app), Client(self.app)
        self.a.user("a@x.com"); self.b.user("b@x.com")
        self.ca = self.a.call("POST", "/api/companies", {})[1]["id"]; self.cb = self.b.call("POST", "/api/companies", {})[1]["id"]
        self.u = f"/api/companies/{self.ca}"

    def tearDown(self): os.path.exists(self.f) and os.remove(self.f)

    def je(self, lines, date="2026-01-05", cli=None, cid=None):
        return (cli or self.a).call("POST", f"/api/companies/{cid or self.ca}/journal-entries", {"date": date, "memo": "t", "lines": lines})

    def ok(self, d="100"): return [L("1100", d, "0"), L("4100", "0", d)]

    def test_balanced_posts_and_numbers(self):
        s, e = self.je(self.ok()); self.assertEqual(s, 200)
        self.assertEqual((e["entry_no"], e["status"]), ("JV-2026-00002", "posted"))   # 00001 هو القيد الافتتاحي
        self.assertEqual(self.je(self.ok())[1]["entry_no"], "JV-2026-00003")
        self.assertEqual(self.je(self.ok(), cli=self.b, cid=self.cb)[1]["entry_no"], "JV-2026-00002")  # ترقيم مستقل لكل شركة

    def test_rejections(self):
        bad = [([L("1100", "100"), L("4100", "0", "99")], "غير متوازن"), ([L("1100", "100")], "سطرين"),
               ([L("1100", "100", "100"), L("4100", "0", "0")], "إما مدين"), ([L("1100", "0", "0"), L("4100", "0", "0")], "إما مدين"),
               ([L("9999", "100"), L("4100", "0", "100")], "حساب غير موجود"), ([L("1100", "-5"), L("4100", "0", "5")], "غير سالب"),
               ([L("1100", "10.005"), L("4100", "0", "10.005")], "خانتين"), ([L("1100", "abc"), L("4100", "0", "1")], "غير صالح")]
        for lines, msg in bad:
            s, r = self.je(lines); self.assertEqual(s, 422, lines); self.assertIn(msg, r["error"])
        self.assertEqual(self.je(self.ok(), date="2026-13-40")[0], 422)
        self.assertEqual(self.je(self.ok(), date="2031-01-01")[0], 422)   # لا فترة
        self.assertEqual(len(self.a.call("GET", self.u + "/journal-entries")[1]["rows"]), 1)  # الافتتاحي فقط

    def test_db_level_balance_and_immutability(self):
        eid = self.je(self.ok())[1]["id"]
        db = sqlite3.connect(self.f)
        for sql in ("UPDATE journal_lines SET debit=5 WHERE entry_id=%d" % eid, "DELETE FROM journal_lines WHERE entry_id=%d" % eid,
                    "DELETE FROM journal_entries WHERE id=%d" % eid, "UPDATE journal_entries SET memo='x' WHERE id=%d" % eid,
                    "UPDATE journal_entries SET entry_date='2026-02-02' WHERE id=%d" % eid, "UPDATE journal_entries SET status='posting' WHERE id=%d" % eid,
                    "INSERT INTO journal_lines(company_id,entry_id,line_no,account_code,debit) VALUES(%d,%d,9,'1100',5)" % (self.ca, eid)):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql): db.execute(sql)
        # قيد غير متوازن مباشرة في القاعدة يُرفض عند الترحيل
        db.execute("PRAGMA foreign_keys=ON")
        i = db.execute("INSERT INTO journal_entries(company_id,entry_no,entry_date) VALUES(?,?,?)", (self.ca, "X-1", "2026-01-05")).lastrowid
        db.execute("INSERT INTO journal_lines(company_id,entry_id,line_no,account_code,debit) VALUES(?,?,1,'1100',100)", (self.ca, i))
        db.execute("INSERT INTO journal_lines(company_id,entry_id,line_no,account_code,credit) VALUES(?,?,2,'4100',99)", (self.ca, i))
        with self.assertRaises(sqlite3.DatabaseError): db.execute("UPDATE journal_entries SET status='posted' WHERE id=?", (i,))
        db.rollback(); db.close()

    def test_db_level_cross_company_refs_rejected(self):
        db = sqlite3.connect(self.f); db.execute("PRAGMA foreign_keys=ON")
        pb = db.execute("SELECT id FROM parties WHERE company_id=? LIMIT 1", (self.cb,)).fetchone()[0]
        eid = self.je(self.ok())[1]["id"]
        # سطر شركة أ بطرف شركة ب
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO journal_lines(company_id,entry_id,line_no,account_code,debit,party_id) VALUES(?,?,8,'1100',1,?)", (self.ca, eid, pb))
        # قيد شركة ب بسطر يشير لقيد شركة أ
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO journal_lines(company_id,entry_id,line_no,account_code,debit) VALUES(?,?,8,'1100',1)", (self.cb, eid))
        # عبر API: طرف شركة أخرى
        db.rollback(); db.close()
        s, r = self.je([L("1200", "10", party_id=pb), L("4100", "0", "10")]); self.assertEqual(s, 422)

    def test_period_close_and_reopen(self):
        self.assertEqual(self.a.call("POST", self.u + "/periods/2026-01", {"closed": True})[0], 200)
        s, r = self.je(self.ok()); self.assertEqual(s, 422); self.assertIn("مقفلة", r["error"])
        self.assertEqual(self.je(self.ok(), date="2026-02-01")[0], 200)
        self.a.call("POST", self.u + "/periods/2026-01", {"closed": False}); self.assertEqual(self.je(self.ok())[0], 200)
        self.assertEqual(self.b.call("POST", self.u + "/periods/2026-01", {"closed": True})[0], 404)

    def test_cancel_by_reversal(self):
        e = self.je(self.ok("250"))[1]
        s, r = self.a.call("POST", f"{self.u}/journal-entries/{e['id']}", {}); self.assertEqual(s, 200)
        self.assertEqual(r["cancelled"]["status"], "reversed"); rv = r["reversal"]
        self.assertEqual((rv["reverses_id"], rv["lines"][0]["credit"], rv["lines"][1]["debit"]), (e["id"], "250.00", "250.00"))
        tb = self.a.call("GET", self.u + "/reports/trial-balance?from=2026-01-02")[1]
        self.assertTrue(tb["balanced"]); self.assertTrue(all(Decimal(x["closing"]) == Decimal(x["opening"]) for x in tb["rows"]))
        self.assertEqual(self.a.call("POST", f"{self.u}/journal-entries/{e['id']}", {})[0], 409)       # مرتين
        self.assertEqual(self.a.call("POST", f"{self.u}/journal-entries/{rv['id']}", {})[0], 409)      # عكس العكس
        self.assertEqual(self.b.call("POST", f"{self.u}/journal-entries/{e['id']}", {})[0], 404)       # شركة غيري

    def test_cancel_in_closed_period_rejected_atomically(self):
        e = self.je(self.ok())[1]; self.a.call("POST", self.u + "/periods/2026-01", {"closed": True})
        self.assertEqual(self.a.call("POST", f"{self.u}/journal-entries/{e['id']}", {})[0], 422)
        self.assertEqual(self.a.call("GET", f"{self.u}/journal-entries/{e['id']}")[1]["status"], "posted")
        self.assertEqual(len(self.a.call("GET", self.u + "/journal-entries")[1]["rows"]), 2)
        s, r = self.a.call("POST", f"{self.u}/journal-entries/{e['id']}", {"date": "2026-02-01"}); self.assertEqual(s, 200)

    def test_ledger_running_balance_and_tb(self):
        self.je([L("1100", "100"), L("4100", "0", "100")]); self.je([L("1100", "0", "30.50"), L("5100", "30.50")], date="2026-01-09")
        g = self.a.call("GET", self.u + "/reports/ledger?account=1100&from=2026-01-02")[1]
        self.assertEqual(g["opening_balance"], "30000.00"); self.assertEqual([r["running"] for r in g["rows"]], ["30100.00", "30069.50"]); self.assertEqual(g["balance"], "30069.50")
        self.assertEqual(self.a.call("GET", self.u + "/reports/ledger?account=1100&from=2026-01-08")[1]["rows"][0]["debit"], "0.00")
        tb = self.a.call("GET", self.u + "/reports/trial-balance?from=2026-01-02")[1]; self.assertTrue(tb["balanced"]); self.assertEqual(tb["total_debit"], "130.50")
        self.assertEqual(self.a.call("GET", self.u + "/reports/ledger?account=0000")[0], 404)

    def test_reports_isolated(self):
        self.je(self.ok())
        self.assertEqual(self.b.call("GET", self.u + "/reports/trial-balance")[0], 404)
        self.assertTrue(all(r["debit"] == r["credit"] == "0.00" for r in self.b.call("GET", f"/api/companies/{self.cb}/reports/trial-balance?from=2026-01-02")[1]["rows"]))
        self.assertEqual(self.b.call("GET", f"{self.u}/journal-entries/1")[0], 404)
        self.assertEqual(Client(self.app).call("GET", self.u + "/journal-entries", token=None)[0], 401)

    def test_reset_clears_ledger(self):
        self.je(self.ok()); self.assertEqual(self.a.call("POST", self.u + "/reset", {})[0], 200)
        self.assertEqual(len(self.a.call("GET", self.u + "/journal-entries")[1]["rows"]), 1)
        self.assertEqual(self.je(self.ok())[1]["entry_no"], "JV-2026-00002")
        self.assertEqual(len(self.a.call("GET", self.u + "/periods")[1]["rows"]), 12)

    def test_all_trade_cases_post_and_match_engine(self):
        """كل قيود حالات التجارة (77 حالة) تُرحَّل عبر محرك الأستاذ، وصافي كل حساب يطابق المحرك.
        القيود تدخل عبر الدالة الداخلية لأن API اليدوي يمنع حسابات التحكم (القرار المعتمد)."""
        from server import core, ledger
        db = core.connect(self.f); u = db.execute("SELECT id,email,name,role FROM users WHERE email='a@x.com'").fetchone()
        sc = core.Scope(db, dict(u), self.ca); exp, n = {}, 0
        for c in CASES:
            for g in c["entries"]:
                if not g: continue
                ledger.post_entry(sc, "2026-01-05", c["code"], [L(x["account"], str(x["debit"]), str(x["credit"])) for x in g], ("case", None)); n += 1
                for x in g: exp[x["account"]] = exp.get(x["account"], Decimal(0)) + Decimal(str(x["debit"])) - Decimal(str(x["credit"]))
        db.close()
        tb = self.a.call("GET", self.u + "/reports/trial-balance?from=2026-01-02")[1]; self.assertTrue(tb["balanced"])
        got = {r["account"]: Decimal(r["debit"]) - Decimal(r["credit"]) for r in tb["rows"]}
        for a, v in exp.items():
            self.assertEqual(got.get(a, Decimal(0)), v.quantize(Decimal("0.01")), a)
        self.assertGreater(n, 70)

    def test_manual_journal_blocks_control_accounts(self):
        for acct in ("1200", "1300", "1320", "2100"):
            s, r = self.je([L(acct, "10"), L("4100", "0", "10")]); self.assertEqual(s, 422, acct); self.assertIn("حسابات التحكم", r["error"])
        self.assertEqual(self.a.call("PATCH", self.u + "/settings", {"allow_manual_control": True})[0], 200)
        self.assertEqual(self.je([L("1200", "10"), L("4100", "0", "10")])[0], 200)

    def test_cases_data_untouched(self):
        self.assertEqual(len(CASES), 77); self.assertEqual(sum(1 for c in CASES if c.get("assumed")), 16)


if __name__ == "__main__":
    unittest.main()
