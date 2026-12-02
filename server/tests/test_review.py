# -*- coding: utf-8 -*-
import json, os, sqlite3, tempfile, unittest
from decimal import Decimal
from server.tests.test_phase1 import Client
from server.app import make_app

TPL = json.load(open("server/templates/trade.json", encoding="utf-8"))


def L(a, d="0", c="0", **k): return {"account": a, "debit": d, "credit": c, **k}


class B(unittest.TestCase):
    def setUp(self):
        self.f = tempfile.mktemp(suffix=".db"); self.app = make_app(self.f)
        self.a, self.b = Client(self.app), Client(self.app)
        self.a.user("a@x.com"); self.b.user("b@x.com")
        self.ca = self.a.call("POST", "/api/companies", {})[1]["id"]; self.cb = self.b.call("POST", "/api/companies", {})[1]["id"]
        self.u = f"/api/companies/{self.ca}"

    def tearDown(self): os.path.exists(self.f) and os.remove(self.f)

    def je(self, lines, date="2026-01-05"): return self.a.call("POST", self.u + "/journal-entries", {"date": date, "memo": "t", "lines": lines})

    def raw(self):
        db = sqlite3.connect(self.f); db.execute("PRAGMA foreign_keys=ON"); return db


class OpeningBalances(B):
    def test_opening_matches_template_account_by_account(self):
        r = self.a.call("GET", self.u + "/reports/opening-reconciliation")[1]
        # سلامة الترحيل فقط: القيد يطابق القالب. الاعتماد مستوى منفصل ويفشل (مراجعة: أرصدة مشتقة وموازنة وفرق 1300)
        self.assertTrue(r["posting_ok"], r["posting_issues"]); self.assertEqual(r["total_debit"], r["total_credit"])
        self.assertEqual({x["account"] for x in r["rows"]}, {l["account"] for l in TPL["opening_balances"]})
        self.assertTrue(all(x["posted_matches_template"] for x in r["rows"]))
        self.assertTrue(r["ok"]); self.assertTrue(r["approved"])        # بعد اعتماد المالك للأرصدة الافتتاحية (2026-12-02)

    def test_trial_balance_at_opening_date_equals_template(self):
        tb = self.a.call("GET", self.u + "/reports/trial-balance?to=2026-01-01")[1]; self.assertTrue(tb["balanced"])
        net = {r["account"]: Decimal(r["closing"]) for r in tb["rows"]}
        exp = {}
        for l in TPL["opening_balances"]: exp[l["account"]] = exp.get(l["account"], 0) + Decimal(l["debit"]) - Decimal(l["credit"])
        self.assertEqual(net, {a: v.quantize(Decimal("0.01")) for a, v in exp.items() if v})

    def test_no_invented_accounts_and_party_balances(self):
        tb = self.a.call("GET", self.u + "/reports/trial-balance?to=2026-01-01")[1]
        self.assertLessEqual({r["account"] for r in tb["rows"]}, {l["account"] for l in TPL["opening_balances"]})
        self.assertEqual(sum(Decimal(r["opening"]) for r in tb["rows"]), 0)
        # لا موردون افتتاحيون في القالب، فلا رصيد على 2100 و2110
        self.assertFalse([r for r in tb["rows"] if r["account"] in ("2100", "2110")])

    def test_opening_entry_immutable_and_not_cancellable(self):
        e = self.a.call("GET", self.u + "/journal-entries")[1]["rows"][0]
        self.assertEqual(self.a.call("POST", f"{self.u}/journal-entries/{e['id']}", {})[0], 409)
        with self.assertRaises(sqlite3.DatabaseError): self.raw().execute("UPDATE journal_lines SET debit=1 WHERE entry_id=?", (e["id"],))

    def test_reset_reloads_identical_opening(self):
        self.je([L("1100", "5"), L("4100", "0", "5")]); self.a.call("POST", self.u + "/reset", {})
        self.assertTrue(self.a.call("GET", self.u + "/reports/opening-reconciliation")[1]["posting_ok"])
        self.assertEqual(self.a.call("GET", self.u + "/reports/trial-balance?to=2026-12-31")[1]["total_debit"], "1023200.00")

    def test_opening_report_isolated(self):
        self.assertEqual(self.b.call("GET", self.u + "/reports/opening-reconciliation")[0], 404)


class LedgerOpening(B):
    def test_period_opening_from_all_prior_movements(self):
        self.je([L("1100", "100"), L("4100", "0", "100")], "2026-01-10"); self.je([L("1100", "0", "40"), L("5100", "40")], "2026-01-20")
        self.je([L("1100", "7"), L("4100", "0", "7")], "2026-02-05")
        g = self.a.call("GET", self.u + "/reports/ledger?account=1100&from=2026-02-01")[1]
        self.assertEqual(g["opening_balance"], "30060.00"); self.assertEqual([r["running"] for r in g["rows"]], ["30067.00"]); self.assertEqual(g["balance"], "30067.00")
        g = self.a.call("GET", self.u + "/reports/ledger?account=1100&from=2026-03-01")[1]
        self.assertEqual((g["opening_balance"], g["rows"], g["balance"]), ("30067.00", [], "30067.00"))
        g = self.a.call("GET", self.u + "/reports/ledger?account=1100&from=2026-01-15&to=2026-01-31")[1]
        self.assertEqual((g["opening_balance"], g["balance"]), ("30100.00", "30060.00"))
        g = self.a.call("GET", self.u + "/reports/ledger?account=1100")[1]; self.assertEqual((g["opening_balance"], g["balance"]), ("0.00", "30067.00"))

    def test_trial_balance_periods_chain(self):
        self.je([L("1100", "100"), L("4100", "0", "100")], "2026-01-10"); self.je([L("1100", "0", "40"), L("5100", "40")], "2026-02-10")
        t1 = self.a.call("GET", self.u + "/reports/trial-balance?from=2026-01-01&to=2026-01-31")[1]; t2 = self.a.call("GET", self.u + "/reports/trial-balance?from=2026-02-01&to=2026-02-28")[1]
        self.assertTrue(t1["balanced"] and t2["balanced"])
        for t in (t1, t2):
            for r in t["rows"]: self.assertEqual(Decimal(r["opening"]) + Decimal(r["debit"]) - Decimal(r["credit"]), Decimal(r["closing"]))
        c1 = {r["account"]: r["closing"] for r in t1["rows"]}
        for r in t2["rows"]: self.assertEqual(r["opening"], c1.get(r["account"], "0.00"), r["account"])

    def test_reversed_entries_stay_visible_and_net_zero(self):
        e = self.je([L("1100", "9"), L("4100", "0", "9")])[1]; self.a.call("POST", f"{self.u}/journal-entries/{e['id']}", {})
        g = self.a.call("GET", self.u + "/reports/ledger?account=4100&from=2026-01-02")[1]
        self.assertEqual(len(g["rows"]), 2); self.assertEqual(g["balance"], g["opening_balance"])


class StrictBooleans(B):
    def test_period_close_requires_real_boolean(self):
        for v in ("false", "true", "no", "yes", 1, 0, None, [], "غلق"):
            self.assertEqual(self.a.call("POST", self.u + "/periods/2026-01", {"closed": v})[0], 422, repr(v))
        self.assertEqual(self.a.call("POST", self.u + "/periods/2026-01", {})[0], 422)
        self.assertEqual(self.je([L("1100", "1"), L("4100", "0", "1")])[0], 200)          # لم تُقفل بأي مدخل خاطئ
        self.assertEqual(self.a.call("POST", self.u + "/periods/2026-01", {"closed": True})[0], 200)
        self.assertEqual(self.je([L("1100", "1"), L("4100", "0", "1")])[0], 422)
        self.assertEqual(self.a.call("POST", self.u + "/periods/2026-01", {"closed": False})[0], 200)

    def test_settings_booleans_strict(self):
        for k in ("exam_mode", "allow_manual_control"):
            for v in ("false", "true", 1, 0, "no"):
                self.assertEqual(self.a.call("PATCH", self.u + "/settings", {k: v})[0], 422, (k, v))
        s = self.a.call("GET", self.u + "/settings")[1]; self.assertEqual((s["exam_mode"], s["allow_manual_control"]), (False, False))
        self.assertEqual(self.a.call("PATCH", self.u + "/settings", {"exam_mode": True})[0], 200)

    def test_tax_active_strict(self):
        b = {"code": "Z", "name": "z", "rate": "5"}
        self.assertEqual(self.a.call("POST", self.u + "/tax", {**b, "active": "no"})[0], 422)
        self.assertEqual(self.a.call("POST", self.u + "/tax", {**b, "active": False})[0], 200)


class TenantFKAudit(B):
    def test_every_relation_between_company_tables_includes_company_id(self):
        db = self.raw(); bad = []
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        cols = {t: [c[1] for c in db.execute(f"PRAGMA table_info({t})")] for t in tables}
        for t in tables:
            if "company_id" not in cols[t]: continue
            for fk in db.execute(f"PRAGMA foreign_key_list({t})"):
                parent = fk[2]
                if "company_id" not in cols[parent] or parent == t and False: continue
                fromcols = [x[3] for x in db.execute(f"PRAGMA foreign_key_list({t})") if x[0] == fk[0]]
                if "company_id" not in fromcols: bad.append((t, parent, fromcols))
        self.assertEqual(bad, [])

    def test_known_company_tables_have_id_references_composite(self):
        db = self.raw()
        composite = {r[0] for r in db.execute("SELECT m.name FROM sqlite_master m WHERE type='table'") if any(
            len([y for y in db.execute(f"PRAGMA foreign_key_list({r[0]})") if y[0] == x[0]]) > 1 for x in db.execute(f"PRAGMA foreign_key_list({r[0]})"))}
        for t in ("warehouses", "opening_stock", "journal_lines", "journal_entries", "stock_moves", "stock_bin", "documents", "account_roles"): self.assertIn(t, composite, t)

    def test_opening_stock_cross_company_rejected(self):
        db = self.raw()
        wb = db.execute("SELECT id FROM warehouses WHERE company_id=? LIMIT 1", (self.cb,)).fetchone()[0]
        ia = db.execute("SELECT id FROM items WHERE company_id=? LIMIT 1", (self.ca,)).fetchone()[0]
        with self.assertRaises(sqlite3.IntegrityError): db.execute("INSERT INTO opening_stock VALUES(?,?,?,?,?)", (self.ca, wb, ia, "1", "1"))
        ib = db.execute("SELECT id FROM items WHERE company_id=? LIMIT 1", (self.cb,)).fetchone()[0]
        wa = db.execute("SELECT id FROM warehouses WHERE company_id=? AND code='w2'", (self.ca,)).fetchone()[0]
        with self.assertRaises(sqlite3.IntegrityError): db.execute("INSERT INTO opening_stock VALUES(?,?,?,?,?)", (self.ca, wa, ib, "1", "1"))

    def test_stock_move_branch_must_belong_to_its_warehouse(self):
        db = self.raw()
        w0 = db.execute("SELECT id FROM warehouses WHERE company_id=? AND code='w0'", (self.ca,)).fetchone()[0]
        b1 = db.execute("SELECT id FROM branches WHERE company_id=? AND code='B1'", (self.ca,)).fetchone()[0]
        it = db.execute("SELECT id FROM items WHERE company_id=? LIMIT 1", (self.ca,)).fetchone()[0]
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO stock_moves(company_id,warehouse_id,branch_id,item_id,move_date,voucher_type,voucher_id,qty,value,bal_qty,bal_value) VALUES(?,?,?,?,?,?,?,?,?,?,?)", (self.ca, w0, b1, it, "2026-01-01", "x", 1, 1, 1, 1, 1))


class ReversalIntegrity(B):
    def pair(self):
        e = self.je([L("1100", "50"), L("4100", "0", "50")])[1]
        r = self.a.call("POST", f"{self.u}/journal-entries/{e['id']}", {})[1]; return e["id"], r["reversal"]["id"]

    def test_valid_reversal_is_exact_mirror(self):
        oid, rid = self.pair(); o = self.a.call("GET", f"{self.u}/journal-entries/{oid}")[1]; r = self.a.call("GET", f"{self.u}/journal-entries/{rid}")[1]
        self.assertEqual([(l["account"], l["debit"], l["credit"]) for l in o["lines"]], [(l["account"], l["credit"], l["debit"]) for l in r["lines"]])
        self.assertEqual((o["status"], o["reversed_by_id"], r["reverses_id"]), ("reversed", rid, oid))

    def forge(self, db, original_id, lines, status_target=None):
        i = db.execute("INSERT INTO journal_entries(company_id,entry_no,entry_date,reverses_id) VALUES(?,?,?,?)", (self.ca, "F-%d" % (len(lines) + original_id), "2026-01-05", original_id)).lastrowid
        for n, (a, d, c) in enumerate(lines, 1): db.execute("INSERT INTO journal_lines(company_id,entry_id,line_no,account_code,debit,credit) VALUES(?,?,?,?,?,?)", (self.ca, i, n, a, d, c))
        return i

    def test_forged_reversal_with_wrong_lines_rejected_by_database(self):
        e = self.je([L("1100", "50"), L("4100", "0", "50")])[1]; db = self.raw()
        i = self.forge(db, e["id"], [("1100", 0, 5000), ("5100", 5000, 0)])               # متوازن لكن ليس مرآة
        with self.assertRaises(sqlite3.DatabaseError) as c: db.execute("UPDATE journal_entries SET status='posted' WHERE id=?", (i,))
        self.assertIn("مرآة", str(c.exception)); db.rollback()
        i = self.forge(db, e["id"], [("1100", 0, 5000)] )
        with self.assertRaises(sqlite3.DatabaseError): db.execute("UPDATE journal_entries SET status='posted' WHERE id=?", (i,))

    def test_cannot_mark_reversed_without_real_reversal(self):
        e = self.je([L("1100", "50"), L("4100", "0", "50")])[1]; e2 = self.je([L("1100", "60"), L("4100", "0", "60")])[1]; db = self.raw()
        for rb in (e2["id"], 99999, None):
            with self.assertRaises(sqlite3.DatabaseError): db.execute("UPDATE journal_entries SET status='reversed',reversed_by_id=? WHERE id=?", (rb, e["id"])); db.rollback()

    def test_second_reversal_blocked_by_unique_index(self):
        oid, rid = self.pair(); db = self.raw()
        with self.assertRaises(sqlite3.IntegrityError): self.forge(db, oid, [("1100", 0, 5000), ("4100", 5000, 0)])

    def test_cannot_reverse_a_reversal_or_cross_company_original(self):
        oid, rid = self.pair(); db = self.raw()
        i = self.forge(db, rid, [("1100", 5000, 0), ("4100", 0, 5000)])
        with self.assertRaises(sqlite3.DatabaseError): db.execute("UPDATE journal_entries SET status='posted' WHERE id=?", (i,))
        db.rollback()
        with self.assertRaises(sqlite3.IntegrityError):                                    # قيد شركة ب يعكس قيد شركة أ
            db.execute("INSERT INTO journal_entries(company_id,entry_no,entry_date,reverses_id) VALUES(?,?,?,?)", (self.cb, "X-9", "2026-01-05", oid))

    def test_posted_header_fields_frozen(self):
        oid, rid = self.pair(); db = self.raw()
        for col, val in (("source_type", "'x'"), ("source_id", "5"), ("created_by", "99"), ("reverses_id", "NULL"), ("reversed_by_id", "NULL"), ("status", "'posted'"), ("memo", "'x'"), ("entry_no", "'Z'")):
            for t in (oid, rid):
                with self.assertRaises(sqlite3.DatabaseError, msg=(col, t)): db.execute(f"UPDATE journal_entries SET {col}={val} WHERE id=?", (t,)); db.rollback()


if __name__ == "__main__":
    unittest.main()


class UnapprovedOpeningDiff(B):
    def test_approved_capital_replaces_suspense(self):
        tb = self.a.call("GET", self.u + "/reports/trial-balance?to=2026-01-01")[1]
        by = {r["account"]: r for r in tb["rows"]}
        self.assertNotIn("3990", by)                                      # الحساب المؤقت بلا رصيد
        self.assertEqual((by["3100"]["closing"], by["3300"]["closing"], by["1820"]["closing"]), ("-960000.00", "-35200.00", "60000.00"))
        self.assertIsNone(tb["unapproved_note"]); self.assertFalse(any(r["unapproved"] for r in by.values()))

    def test_provenance_separates_spec_derived_balancing(self):
        r = self.a.call("GET", self.u + "/reports/opening-reconciliation")[1]; g = r["provenance_groups"]
        self.assertEqual(sorted(g["spec"]), ["1100", "1110", "1200"]); self.assertEqual(g["balancing"], [])
        self.assertEqual(sorted(g["approved_assumption"]), ["1820", "3100", "3300"])
        row = {x["account"]: x for x in r["rows"]}
        self.assertEqual((row["1300"]["provenance"], row["1300"]["spec_value"], row["1300"]["status"]), ("derived", "400000.00", "approved_differs_from_spec"))

    def test_suspense_cannot_be_moved_by_anyone(self):
        for lines in ([L("3990", "100"), L("3100", "0", "100")], [L("3100", "100"), L("3990", "0", "100")], [L("3990", "1"), L("1100", "0", "1")]):
            s, r = self.je(lines); self.assertEqual(s, 422); self.assertIn("غير معتمدة", r["error"])
        self.a.call("PATCH", self.u + "/settings", {"allow_manual_control": True})
        self.assertEqual(self.je([L("3990", "100"), L("3100", "0", "100")])[0], 422)          # حتى مع السماح بحسابات التحكم
        db = self.raw()
        with self.assertRaises(sqlite3.DatabaseError): db.execute("UPDATE accounts SET unapproved=0 WHERE company_id=? AND code='3990'", (self.ca,))
        e = self.a.call("GET", self.u + "/journal-entries")[1]["rows"][0]["id"]
        i = db.execute("INSERT INTO journal_entries(company_id,entry_no,entry_date) VALUES(?,?,?)", (self.ca, "X-1", "2026-01-05")).lastrowid
        with self.assertRaises(sqlite3.DatabaseError): db.execute("INSERT INTO journal_lines(company_id,entry_id,line_no,account_code,debit) VALUES(?,?,1,'3990',5)", (self.ca, i))
