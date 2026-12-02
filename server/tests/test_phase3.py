# -*- coding: utf-8 -*-
import os, sqlite3, tempfile, unittest
from decimal import Decimal
from server import core, stock, ledger
from server.core import Err
from server.tests.test_phase1 import Client
from server.app import make_app


class Base(unittest.TestCase):
    def setUp(self):
        self.f = tempfile.mktemp(suffix=".db"); self.app = make_app(self.f)
        self.a, self.b = Client(self.app), Client(self.app)
        self.a.user("a@x.com"); self.b.user("b@x.com")
        self.ca = self.a.call("POST", "/api/companies", {})[1]["id"]; self.cb = self.b.call("POST", "/api/companies", {})[1]["id"]
        self.u = f"/api/companies/{self.ca}"

    def tearDown(self): os.path.exists(self.f) and os.remove(self.f)

    def tr(self, lines, date="2026-01-10", cli=None, cid=None):
        return (cli or self.a).call("POST", f"/api/companies/{cid or self.ca}/stock-entries", {"type": "transfer", "date": date, "lines": lines})

    def bal(self, wh, item, cli=None, cid=None):
        rows = (cli or self.a).call("GET", f"/api/companies/{cid or self.ca}/reports/stock-balance?warehouse={wh}")[1]["rows"]
        r = [x for x in rows if x["item"] == item]
        return (Decimal(r[0]["qty"]), Decimal(r[0]["value"])) if r else (Decimal(0), Decimal(0))

    def rec(self): return self.a.call("GET", self.u + "/reports/stock-reconciliation")[1]

    def tb_val(self, acct):
        r = [x for x in self.a.call("GET", self.u + "/reports/trial-balance")[1]["rows"] if x["account"] == acct]
        return Decimal(r[0]["balance_debit"]) - Decimal(r[0]["balance_credit"]) if r else Decimal(0)


class Opening(Base):
    def test_opening_loaded_and_reconciled(self):
        r = self.rec(); self.assertTrue(r["ok"], r)
        by = {x["account"]: x for x in r["accounts"]}
        self.assertEqual((by["1300"]["stock_value"], by["1300"]["gl_balance"]), ("432000.00", "432000.00"))
        self.assertEqual((by["1320"]["stock_value"], by["1320"]["gl_balance"]), ("3200.00", "3200.00"))
        self.assertEqual(by["1321"]["stock_value"], "0.00")
        tb = self.a.call("GET", self.u + "/reports/trial-balance")[1]
        self.assertTrue(tb["balanced"]); self.assertEqual(tb["total_debit"], "963200.00")

    def test_opening_customer_balances_by_party(self):
        parties = {p["id"]: p for p in self.a.call("GET", self.u + "/parties")[1]["rows"]}
        e = self.a.call("GET", self.u + "/journal-entries")[1]["rows"][0]
        lines = self.a.call("GET", f"{self.u}/journal-entries/{e['id']}")[1]["lines"]
        ar = {parties[l["party_id"]]["code"]: l["debit"] for l in lines if l["account"] == "1200"}
        self.assertEqual(ar, {"c1": "25000.00", "c2": "20000.00", "c3": "15000.00"})

    def test_opening_cost_is_layer_not_fixed_item_cost(self):
        self.assertEqual(self.bal("w1", "i6"), (Decimal("128.000"), Decimal("3200.00")))


class Transfers(Base):
    def test_transfer_between_warehouses(self):
        s, d = self.tr([{"item": "i6", "qty": "100", "from": "w0", "to": "w1"}]); self.assertEqual(s, 200, d)
        self.assertEqual(self.bal("w0", "i6")[0], Decimal(700)); self.assertEqual(self.bal("w1", "i6"), (Decimal(228), Decimal("5700.00")))
        r = self.rec(); self.assertTrue(r["ok"])
        self.assertEqual(self.tb_val("1300"), Decimal("432000") - Decimal("2500")); self.assertEqual(self.tb_val("1320"), Decimal("5700"))
        je = self.a.call("GET", f"{self.u}/journal-entries/{d['journal_entry_id']}")[1]
        self.assertEqual({(l["account"], l["debit"], l["credit"]) for l in je["lines"]}, {("1320", "2500.00", "0.00"), ("1300", "0.00", "2500.00")})
        self.assertTrue(all(l["warehouse_id"] for l in je["lines"]))

    def test_moves_traceable_by_branch_and_warehouse(self):
        self.tr([{"item": "i6", "qty": "10", "from": "w0", "to": "w2"}])
        rows = self.a.call("GET", self.u + "/reports/stock-ledger?item=i6&warehouse=w2")[1]["rows"]
        self.assertEqual((rows[-1]["qty"], rows[-1]["value"], rows[-1]["voucher"]), ("10.000", "250.00", "stock-transfer")); self.assertTrue(rows[-1]["branch_id"])

    def test_average_moves_with_transfer_cost(self):
        self.tr([{"item": "i6", "qty": "100", "from": "w0", "to": "w1"}])      # يدخل فرع 1 بتكلفة 25
        self.tr([{"item": "i6", "qty": "28", "from": "w1", "to": "w2"}], date="2026-01-11")
        self.assertEqual(self.bal("w2", "i6"), (Decimal(28), Decimal("700.00")))
        self.assertTrue(self.rec()["ok"])

    def test_block_insufficient_stock_atomic(self):
        before = self.a.call("GET", self.u + "/stock-entries")[1]["rows"]
        s, r = self.tr([{"item": "i6", "qty": "10", "from": "w0", "to": "w1"}, {"item": "i6", "qty": "5000", "from": "w0", "to": "w1"}])
        self.assertEqual(s, 422); self.assertIn("المخزون لا يكفي", r["error"])
        self.assertEqual(self.a.call("GET", self.u + "/stock-entries")[1]["rows"], before)
        self.assertEqual(self.bal("w0", "i6")[0], Decimal(800)); self.assertTrue(self.rec()["ok"])
        n = self.tr([{"item": "i6", "qty": "1", "from": "w0", "to": "w1"}])[1]["doc_no"]; self.assertEqual(n, "STE-2026-00001")   # لم يُستهلك رقم

    def test_warn_policy_and_exam_mode(self):
        self.a.call("PATCH", self.u + "/settings", {"negative_stock": "warn"})
        s, d = self.tr([{"item": "i6", "qty": "810", "from": "w0", "to": "w1"}]); self.assertEqual(s, 200, d); self.assertTrue(d["warnings"])
        self.assertEqual(self.bal("w0", "i6")[0], Decimal(-10)); self.assertTrue(self.rec()["ok"])
        self.a.call("PATCH", self.u + "/settings", {"exam_mode": True})
        self.assertEqual(self.tr([{"item": "i6", "qty": "5", "from": "w0", "to": "w1"}], date="2026-01-11")[0], 422)

    def test_backdating_blocked(self):
        self.tr([{"item": "i6", "qty": "1", "from": "w0", "to": "w1"}], date="2026-02-01")
        s, r = self.tr([{"item": "i6", "qty": "1", "from": "w0", "to": "w1"}], date="2026-01-15"); self.assertEqual(s, 422); self.assertIn("قبل آخر حركة", r["error"])
        self.assertEqual(self.tr([{"item": "i7", "qty": "1", "from": "w0", "to": "w1"}], date="2026-01-15")[0], 200)   # صنف آخر لا يتأثر

    def test_bad_lines(self):
        for l in ({"item": "i6", "qty": "0", "from": "w0", "to": "w1"}, {"item": "i6", "qty": "-3", "from": "w0", "to": "w1"}, {"item": "i6", "qty": "0.0005", "from": "w0", "to": "w1"},
                  {"item": "i6", "qty": "x", "from": "w0", "to": "w1"}, {"item": "nope", "qty": "1", "from": "w0", "to": "w1"}, {"item": "i6", "qty": "1", "from": "w0", "to": "w0"},
                  {"item": "i6", "qty": "1", "from": "w0", "to": "zz"}):
            self.assertEqual(self.tr([l])[0], 422, l)
        self.assertEqual(self.a.call("POST", self.u + "/stock-entries", {"type": "weird", "date": "2026-01-10", "lines": [1]})[0], 422)

    def test_cancel_transfer(self):
        d = self.tr([{"item": "i6", "qty": "100", "from": "w0", "to": "w1"}])[1]
        s, c = self.a.call("POST", f"{self.u}/stock-entries/{d['id']}", {}); self.assertEqual(s, 200); self.assertEqual(c["status"], "cancelled")
        self.assertEqual(self.bal("w0", "i6"), (Decimal(800), Decimal("20000.00"))); self.assertEqual(self.bal("w1", "i6"), (Decimal(128), Decimal("3200.00")))
        self.assertTrue(self.rec()["ok"]); self.assertEqual(self.tb_val("1300"), Decimal(432000))
        self.assertEqual(self.a.call("POST", f"{self.u}/stock-entries/{d['id']}", {})[0], 409)

    def test_cancel_blocked_when_later_move_exists_and_closed_period(self):
        d1 = self.tr([{"item": "i6", "qty": "100", "from": "w0", "to": "w1"}])[1]
        d2 = self.tr([{"item": "i6", "qty": "10", "from": "w1", "to": "w2"}], date="2026-01-11")[1]
        s, r = self.a.call("POST", f"{self.u}/stock-entries/{d1['id']}", {}); self.assertEqual(s, 409); self.assertIn("لاحقة", r["error"])
        self.assertEqual(self.a.call("POST", f"{self.u}/stock-entries/{d2['id']}", {})[0], 200)
        # سياسة الإلغاء الموحدة: الحركات العكسية لـ d2 بتاريخ 01-11، فلا يُلغى d1 بتاريخ يسبقها (منع التاريخ السابق)
        s, r = self.a.call("POST", f"{self.u}/stock-entries/{d1['id']}", {}); self.assertEqual(s, 422); self.assertIn("قبل آخر حركة", r["error"])
        self.assertEqual(self.a.call("POST", f"{self.u}/stock-entries/{d1['id']}", {"date": "2026-01-11"})[0], 200)       # بالترتيب وبتاريخ لاحق ينجح
        d3 = self.tr([{"item": "i6", "qty": "5", "from": "w0", "to": "w1"}], date="2026-01-20")[1]
        self.a.call("POST", self.u + "/periods/2026-01", {"closed": True})
        self.assertEqual(self.a.call("POST", f"{self.u}/stock-entries/{d3['id']}", {})[0], 422)
        self.assertEqual(self.a.call("GET", f"{self.u}/stock-entries/{d3['id']}")[1]["status"], "submitted"); self.assertTrue(self.rec()["ok"])


class Adjustments(Base):
    def adj(self, lines, date="2026-01-12"): return self.a.call("POST", self.u + "/stock-entries", {"type": "adjustment", "date": date, "lines": lines})

    def test_shortage_and_surplus(self):
        s, d = self.adj([{"item": "i6", "warehouse": "w0", "counted": "790"}]); self.assertEqual(s, 200, d)
        self.assertEqual(self.bal("w0", "i6"), (Decimal(790), Decimal("19750.00")))
        self.assertEqual(self.tb_val("5360"), Decimal("250"))
        self.assertEqual(self.adj([{"item": "i6", "warehouse": "w0", "counted": "800"}], date="2026-01-13")[0], 200)
        self.assertEqual(self.tb_val("4150"), Decimal("-250")); self.assertTrue(self.rec()["ok"])

    def test_no_diff_no_entry_and_new_item_needs_rate(self):
        s, d = self.adj([{"item": "i6", "warehouse": "w0", "counted": "800"}]); self.assertEqual(s, 200); self.assertIsNone(d["journal_entry_id"])
        s, r = self.adj([{"item": "i6", "warehouse": "w2", "counted": "5"}]); self.assertEqual(s, 422); self.assertIn("سعر", r["error"])
        s, d = self.adj([{"item": "i6", "warehouse": "w2", "counted": "5", "rate": "26"}]); self.assertEqual(s, 200, d)
        self.assertEqual(self.bal("w2", "i6"), (Decimal(5), Decimal("130.00"))); self.assertTrue(self.rec()["ok"])


class WAC(Base):
    """محرك المتوسط المتحرك مباشرة، بدون مستندات، لإثبات أن التكلفة تتبع الشراء لا تكلفة ثابتة."""
    def run_moves(self, steps):
        db = core.connect(self.f); u = dict(db.execute("SELECT id,email,name,role FROM users WHERE email='a@x.com'").fetchone())
        sc = core.Scope(db, u, self.ca); wh = dict(db.execute("SELECT * FROM warehouses WHERE company_id=? AND code='w2'", (self.ca,)).fetchone())
        item = db.execute("SELECT id FROM items WHERE company_id=? AND code='i7'", (self.ca,)).fetchone()["id"]
        out = []; db.execute("BEGIN IMMEDIATE")
        did = stock.new_doc(sc, "test", "TST", "2026-01-02", None, {})
        for k, q, v in steps:
            if k == "in": stock.move_in(sc, wh, item, "2026-01-02", stock.to_qty(q), ledger.to_minor(v), "test", did)
            else: out.append(stock.move_out(sc, wh, item, "2026-01-02", stock.to_qty(q), "test", did)[0])
        bq, bv, _ = stock._bin(db, self.ca, wh["id"], item); db.commit(); db.close()
        return out, bq, bv

    def test_moving_average_follows_purchases(self):
        out, bq, bv = self.run_moves([("in", "100", "1000"), ("in", "100", "1200"), ("out", "50", 0)])
        self.assertEqual(out, [55000])                                  # متوسط 11 × 50
        out, bq, bv = self.run_moves([("in", "100", "2000"), ("out", "250", 0)])   # الرصيد السابق 150 كمية/1650 + 100@2000 = 250/3650
        self.assertEqual((out, bq, bv), ([365000], 0, 0))               # الخروج الكامل يستهلك القيمة كلها بلا بقايا

    def test_rounding_residue_never_left(self):
        out, bq, bv = self.run_moves([("in", "3", "10"), ("out", "1", 0), ("out", "1", 0), ("out", "1", 0)])
        self.assertEqual(sum(out), 1000); self.assertEqual((bq, bv), (0, 0)); self.assertEqual(sorted(out), [333, 333, 334])

    def test_fractional_quantities(self):
        out, bq, bv = self.run_moves([("in", "2.5", "100"), ("out", "0.5", 0)])
        self.assertEqual((out, bq, bv), ([2000], 2000, 8000))

    def test_fifo_not_enabled(self):
        self.assertEqual(self.a.call("PATCH", self.u + "/settings", {"valuation_method": "fifo"})[0], 422)


class DbLevel(Base):
    def test_immutable_and_reconciliation_detects_tamper(self):
        self.tr([{"item": "i6", "qty": "1", "from": "w0", "to": "w1"}])
        db = sqlite3.connect(self.f)
        for sql in ("UPDATE stock_moves SET qty=5", "DELETE FROM stock_moves", "UPDATE documents SET doc_date='2026-03-03'", "DELETE FROM documents", "UPDATE documents SET data='x'"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql): db.execute(sql)
        db.execute("UPDATE stock_bin SET value=value+100 WHERE warehouse_id=(SELECT id FROM warehouses WHERE code='w0' AND company_id=%d) AND company_id=%d" % (self.ca, self.ca)); db.commit(); db.close()
        r = self.rec(); self.assertFalse(r["ok"]); self.assertTrue(r["issues"])

    def test_cross_company_stock_refs_rejected(self):
        db = sqlite3.connect(self.f); db.execute("PRAGMA foreign_keys=ON")
        wb = db.execute("SELECT id,branch_id FROM warehouses WHERE company_id=? LIMIT 1", (self.cb,)).fetchone()
        ia = db.execute("SELECT id FROM items WHERE company_id=? LIMIT 1", (self.ca,)).fetchone()[0]
        with self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO stock_moves(company_id,warehouse_id,branch_id,item_id,move_date,voucher_type,voucher_id,qty,value,bal_qty,bal_value) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       (self.ca, wb[0], wb[1], ia, "2026-01-01", "x", 1, 1, 1, 1, 1))
        db.rollback(); db.close()


class Isolation(Base):
    def test_other_trainee_cannot_touch(self):
        d = self.tr([{"item": "i6", "qty": "1", "from": "w0", "to": "w1"}])[1]
        for m, p, bd in (("GET", f"/stock-entries/{d['id']}", None), ("POST", f"/stock-entries/{d['id']}", {}), ("GET", "/stock-entries", None), ("GET", "/reports/stock-balance", None),
                         ("GET", "/reports/stock-reconciliation", None), ("GET", "/reports/stock-ledger?item=i6&warehouse=w0", None),
                         ("POST", "/stock-entries", {"type": "transfer", "date": "2026-01-10", "lines": []})):
            self.assertEqual(self.b.call(m, self.u + p, bd)[0], 404, p)
        self.assertEqual(self.bal("w0", "i6", self.b, self.cb)[0], Decimal(800))        # شركة ب لم تتأثر
        self.assertEqual(Client(self.app).call("GET", self.u + "/stock-entries", token=None)[0], 401)

    def test_reset_restores_opening(self):
        self.tr([{"item": "i6", "qty": "100", "from": "w0", "to": "w1"}]); self.a.call("POST", self.u + "/reset", {})
        self.assertEqual(self.a.call("GET", self.u + "/stock-entries")[1]["rows"][0]["doc_type"], "opening")
        self.assertEqual(self.bal("w0", "i6"), (Decimal(800), Decimal("20000.00"))); self.assertTrue(self.rec()["ok"])
        self.assertEqual(self.tb_val("1300"), Decimal(432000))


if __name__ == "__main__":
    unittest.main()
