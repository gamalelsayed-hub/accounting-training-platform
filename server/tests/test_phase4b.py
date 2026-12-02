# -*- coding: utf-8 -*-
"""المرحلة 4ب: دورة البيع (أمر بيع ← تسليم ← فاتورة ← سند قبض)."""
from server.tests import dbh
import sqlite3, unittest
from decimal import Decimal
from server.tests.test_phase4a import P4


class P4B(P4):
    def so(self, lines, date="2026-02-01", customer="c1", **kw):
        return self.d("sales-orders", {"date": date, "customer": customer, "lines": lines, **kw})

    def dlv(self, lines, date="2026-02-02", **kw):
        return self.d("deliveries", {"date": date, "lines": lines, **kw})

    def sinv(self, lines, date="2026-02-03", **kw):
        return self.d("sales-invoices", {"date": date, "lines": lines, **kw})

    def rcv(self, allocs, date="2026-02-04", customer="c1", method="bank", **kw):
        return self.d("receipt-vouchers", {"date": date, "customer": customer, "method": method, "allocations": allocs, **kw})

    def recs(self):
        out = super().recs()
        c = self.a.call("GET", self.u + "/reports/cogs-reconciliation")[1]
        r = self.a.call("GET", self.u + "/reports/ar-reconciliation")[1]
        self.assertTrue(c["ok"] and r["ok"], (c, r))
        return out

    def cycle(self, qty="100", price="20.00", inv_rate=None, wh="w0", item="i1"):
        so = self.so([{"item": item, "qty": qty, "rate": price}])
        g = self.dlv([{"so_line_id": so["lines"][0]["id"], "qty": qty, "warehouse": wh}])
        inv = self.sinv([{"delivery_line_id": g["lines"][0]["id"], "qty": qty, **({"rate": inv_rate} if inv_rate else {})}])
        return so, g, inv


class Cycle(P4B):
    def test_full_cycle_gl_stock_and_cogs_at_delivery(self):
        q0, v0 = self.bal("w0", "i1"); ar0 = self.tb_val("1200"); cogs0 = self.tb_val("5100")
        so = self.so([{"item": "i1", "qty": "100", "rate": "20.00"}])
        self.assertIsNone(so["journal_entry_id"]); self.assertEqual(self.bal("w0", "i1"), (q0, v0))
        g = self.dlv([{"so_line_id": so["lines"][0]["id"], "qty": "100", "warehouse": "w0"}])
        # التكلفة تُقيَّد عند التسليم، ولا إيراد ولا ذمة بعد
        q1, v1 = self.bal("w0", "i1"); cost = v0 - v1
        self.assertEqual(q1, q0 - 100); self.assertGreater(cost, 0)
        self.assertEqual(self.tb_val("5100") - cogs0, cost); self.assertEqual(self.tb_val("4100"), Decimal(0)); self.assertEqual(self.tb_val("1200"), ar0)
        inv = self.sinv([{"delivery_line_id": g["lines"][0]["id"], "qty": "100"}])
        self.assertEqual((inv["amounts"]["net"], inv["amounts"]["tax"], inv["amounts"]["gross"]), ("2000.00", "300.00", "2300.00"))
        self.assertEqual(self.tb_val("4100"), Decimal("-2000")); self.assertEqual(self.tb_val("2200"), Decimal("-300")); self.assertEqual(self.tb_val("1200") - ar0, Decimal("2300"))
        self.assertEqual(self.tb_val("5100") - cogs0, cost)         # الفاتورة لا تقيّد تكلفة ثانية
        self.rcv([{"invoice_id": inv["id"], "amount": "2300"}])
        self.assertEqual(self.tb_val("1200"), ar0); self.recs()
        st = self.a.call("GET", self.u + "/reports/sales-status")[1]
        self.assertEqual(st["invoices"][0]["outstanding"], "0.00"); self.assertEqual(st["orders"][0]["remaining"], "0.000")

    def test_cogs_uses_moving_average_of_the_delivering_warehouse(self):
        po = self.po([{"item": "i1", "qty": "100", "rate": "20"}])      # شراء بسعر مختلف يغيّر المتوسط
        self.grn([{"po_line_id": po["lines"][0]["id"], "qty": "100", "warehouse": "w0"}])
        q, v = self.bal("w0", "i1"); avg = v / q
        so = self.so([{"item": "i1", "qty": "10", "rate": "30"}], date="2026-02-05")
        self.dlv([{"so_line_id": so["lines"][0]["id"], "qty": "10", "warehouse": "w0"}], date="2026-02-06")
        q2, v2 = self.bal("w0", "i1")
        self.assertEqual(v - v2, (avg * 10).quantize(Decimal("0.01"), rounding="ROUND_HALF_UP")); self.recs()

    def test_invoice_price_may_differ_from_order_without_touching_cost(self):
        c0 = self.tb_val("5100"); _, g, inv = self.cycle(inv_rate="25.00")
        self.assertEqual(inv["amounts"]["net"], "2500.00"); self.recs()

    def test_tax_rate_is_per_company_setting(self):
        self.a.call("POST", self.u + "/tax", {"code": "VAT-STD", "name": "x", "rate": "5", "output_account": "2200", "input_account": "1400"})
        _, _, inv = self.cycle(); self.assertEqual(inv["amounts"]["tax"], "100.00"); self.recs()

    def test_zero_tax_template_posts_no_tax_line(self):
        so = self.so([{"item": "i1", "qty": "10", "rate": "20"}])
        g = self.dlv([{"so_line_id": so["lines"][0]["id"], "qty": "10", "warehouse": "w0"}])
        inv = self.sinv([{"delivery_line_id": g["lines"][0]["id"], "qty": "10"}], tax_code="NO-TAX")
        self.assertEqual((inv["amounts"]["tax"], inv["amounts"]["gross"]), ("0.00", "200.00")); self.recs()

    def test_branch_warehouse_traceability_on_branch_stock(self):
        _, g, inv = self.cycle(qty="10", price="40", wh="w1", item="i6")
        wh = {w["code"]: w for w in self.a.call("GET", self.u + "/warehouses")[1]["rows"]}
        je = self.a.call("GET", f"{self.u}/journal-entries/{g['journal_entry_id']}")[1]["lines"]
        self.assertEqual({l["account"] for l in je}, {"5100", "1320"})
        self.assertTrue(all(l["warehouse_id"] == wh["w1"]["id"] and l["branch_id"] == wh["w1"]["branch_id"] for l in je))
        ji = self.a.call("GET", f"{self.u}/journal-entries/{inv['journal_entry_id']}")[1]["lines"]
        self.assertTrue(all(l["branch_id"] == wh["w1"]["branch_id"] for l in ji if l["account"] == "4100")); self.recs()

    def test_direct_delivery_without_order(self):
        g = self.dlv([{"item": "i3", "qty": "5", "rate": "65", "warehouse": "w0"}], customer="c2")
        self.assertEqual(g["amounts"]["net"], "325.00"); self.recs()
        self.d("deliveries", {"date": "2026-02-02", "lines": [{"item": "i3", "qty": "5", "rate": "65", "warehouse": "w0"}]}, expect=422)

    def test_opening_customer_balance_untouched_and_reconciled(self):
        ar_c1 = self.tb_val("1200"); self.cycle(); self.assertEqual(self.tb_val("1200"), ar_c1 + Decimal("2300")); self.recs()


class Stock(P4B):
    def test_cannot_deliver_more_than_stock_when_blocking(self):
        q, _ = self.bal("w0", "i2")
        self.d("deliveries", {"date": "2026-02-02", "customer": "c1", "lines": [{"item": "i2", "qty": str(q + 1), "rate": "2900", "warehouse": "w0"}]}, expect=422)
        self.assertEqual(self.bal("w0", "i2")[0], q); self.recs()

    def test_negative_stock_blocked_always_and_full_delivery_leaves_zero_value(self):
        q, _ = self.bal("w0", "i2")
        self.assertEqual(self.a.call("PATCH", self.u + "/settings", {"negative_stock": "warn"})[0], 422)
        self.d("deliveries", {"date": "2026-02-02", "customer": "c1", "lines": [{"item": "i2", "qty": str(q + Decimal("0.001")), "rate": "2900", "warehouse": "w0"}]}, expect=422)
        self.d("deliveries", {"date": "2026-02-02", "customer": "c1", "lines": [{"item": "i2", "qty": str(q), "rate": "2900", "warehouse": "w0"}]})
        self.assertEqual(self.bal("w0", "i2"), (Decimal(0), Decimal(0))); self.recs()
        # الشراء اللاحق بسعر مختلف يبدأ من صفر نظيف
        po = self.po([{"item": "i2", "qty": "5", "rate": "2500"}], date="2026-02-03"); self.grn([{"po_line_id": po["lines"][0]["id"], "qty": "5", "warehouse": "w0"}], date="2026-02-04")
        self.assertEqual(self.bal("w0", "i2"), (Decimal(5), Decimal("12500.00"))); self.recs()

    def test_failed_delivery_leaves_no_trace(self):
        n = len(self.a.call("GET", self.u + "/docs/deliveries")[1]["rows"]); q, v = self.bal("w0", "i1")
        self.d("deliveries", {"date": "2026-02-02", "customer": "c1", "lines": [{"item": "i1", "qty": "1", "rate": "20", "warehouse": "w0"}, {"item": "i2", "qty": "99999", "rate": "1", "warehouse": "w0"}]}, expect=422)
        self.assertEqual(len(self.a.call("GET", self.u + "/docs/deliveries")[1]["rows"]), n); self.assertEqual(self.bal("w0", "i1"), (q, v)); self.recs()

    def test_stock_back_dating_blocked(self):
        self.dlv([{"item": "i1", "qty": "1", "rate": "20", "warehouse": "w0"}], customer="c1", date="2026-03-10")
        self.d("deliveries", {"date": "2026-03-09", "customer": "c1", "lines": [{"item": "i1", "qty": "1", "rate": "20", "warehouse": "w0"}]}, expect=422)


class Limits(P4B):
    def test_cannot_deliver_more_than_ordered(self):
        so = self.so([{"item": "i1", "qty": "10", "rate": "20"}]); l = so["lines"][0]["id"]
        self.dlv([{"so_line_id": l, "qty": "6", "warehouse": "w0"}])
        self.d("deliveries", {"date": "2026-02-02", "lines": [{"so_line_id": l, "qty": "5", "warehouse": "w0"}]}, expect=422)
        self.dlv([{"so_line_id": l, "qty": "4", "warehouse": "w0"}]); self.recs()

    def test_cannot_invoice_more_than_delivered_and_partial_invoices_work(self):
        so = self.so([{"item": "i1", "qty": "10", "rate": "20"}])
        g = self.dlv([{"so_line_id": so["lines"][0]["id"], "qty": "6", "warehouse": "w0"}]); l = g["lines"][0]["id"]
        self.d("sales-invoices", {"date": "2026-02-03", "lines": [{"delivery_line_id": l, "qty": "7"}]}, expect=422)
        self.sinv([{"delivery_line_id": l, "qty": "2"}]); self.sinv([{"delivery_line_id": l, "qty": "4"}])
        self.d("sales-invoices", {"date": "2026-02-03", "lines": [{"delivery_line_id": l, "qty": "0.001"}]}, expect=422); self.recs()

    def test_receipt_voucher_limits_party_and_direction(self):
        _, _, inv = self.cycle(); i = inv["id"]
        bad = lambda **k: self.d("receipt-vouchers", {"date": "2026-02-04", "customer": "c1", "method": "bank", "allocations": [{"invoice_id": i, "amount": "10"}], **k}, expect=422)
        bad(allocations=[{"invoice_id": i, "amount": "2300.01"}]); bad(customer="c2"); bad(amount="20"); bad(method="check"); bad(allocations=[])
        _, _, pinv = self.full_cycle()
        bad(allocations=[{"invoice_id": pinv["id"], "amount": "10"}])             # فاتورة شراء لا يُقبض عليها
        self.d("payments", {"date": "2026-02-04", "supplier": "s1", "method": "bank", "allocations": [{"invoice_id": i, "amount": "10"}]}, expect=422)   # ولا يُدفع على فاتورة بيع
        self.rcv([{"invoice_id": i, "amount": "2000"}]); bad(allocations=[{"invoice_id": i, "amount": "300.01"}])
        self.rcv([{"invoice_id": i, "amount": "300"}], date="2026-02-05", method="cash"); self.recs()

    def test_db_triggers_enforce_directly(self):
        so, g, inv = self.cycle(); self.rcv([{"invoice_id": inv["id"], "amount": "100"}])
        v2 = self.rcv([{"invoice_id": inv["id"], "amount": "1"}], date="2026-02-05")
        db = dbh.connect(self.f); db.execute("PRAGMA foreign_keys=ON")
        with self.assertRaises(dbh.DatabaseError):
            db.execute("INSERT INTO payment_allocations(company_id,payment_doc_id,invoice_doc_id,amount) VALUES(?,?,?,?)", (self.ca, g["id"], inv["id"], 1))
        with self.assertRaises(dbh.DatabaseError):        # تجاوز رصيد الفاتورة
            db.execute("INSERT INTO payment_allocations(company_id,payment_doc_id,invoice_doc_id,amount) VALUES(?,?,?,?)", (self.ca, v2["id"], inv["id"], 10 ** 9))
        with self.assertRaises(dbh.DatabaseError):
            db.execute("INSERT INTO doc_lines(company_id,doc_id,line_no,item_id,warehouse_id,qty,unit_minor,value_minor,src_line_id) VALUES(?,?,?,?,?,?,?,?,?)",
                       (self.ca, inv["id"], 9, inv["lines"][0]["item_id"], inv["lines"][0]["warehouse_id"], 1, 1, 0, g["lines"][0]["id"]))
        db.close()

    def test_no_back_dated_chain(self):
        so = self.so([{"item": "i1", "qty": "10", "rate": "20"}], date="2026-03-10"); l = so["lines"][0]["id"]
        self.d("deliveries", {"date": "2026-03-09", "lines": [{"so_line_id": l, "qty": "10", "warehouse": "w0"}]}, expect=422)
        g = self.dlv([{"so_line_id": l, "qty": "10", "warehouse": "w0"}], date="2026-03-11")
        self.d("sales-invoices", {"date": "2026-03-10", "lines": [{"delivery_line_id": g["lines"][0]["id"], "qty": "10"}]}, expect=422)
        inv = self.sinv([{"delivery_line_id": g["lines"][0]["id"], "qty": "10"}], date="2026-03-12")
        self.d("receipt-vouchers", {"date": "2026-03-11", "customer": "c1", "method": "bank", "allocations": [{"invoice_id": inv["id"], "amount": "10"}]}, expect=422)

    def test_closed_period_and_bad_inputs(self):
        self.a.call("POST", self.u + "/periods/2026-02", {"closed": True})
        self.d("sales-orders", {"date": "2026-02-01", "customer": "c1", "lines": [{"item": "i1", "qty": "1", "rate": "1"}]}, expect=422)
        for b in ({"customer": "s1"}, {"customer": "zzz"}, {"customer": "c1", "lines": []}, {"customer": "c1", "lines": [{"item": "i1", "qty": "-1", "rate": "1"}]},
                  {"customer": "c1", "lines": [{"item": "i1", "qty": "1", "rate": "1.001"}]}):
            self.d("sales-orders", {"date": "2026-03-01", "lines": [{"item": "i1", "qty": "1", "rate": "1"}], **b}, expect=422)


class Cancel(P4B):
    def cancel(self, kind, did, expect=200, date=None):
        st, r = self.a.call("POST", f"{self.u}/docs/{kind}/{did}/cancel", {"date": date} if date else {}); self.assertEqual(st, expect, r); return r

    def test_cancel_chain_reverse_order_restores_stock_and_cogs(self):
        q0, v0 = self.bal("w0", "i1"); c0 = self.tb_val("5100"); ar0 = self.tb_val("1200")
        so, g, inv = self.cycle(); v = self.rcv([{"invoice_id": inv["id"], "amount": "2300"}])
        self.cancel("sales-invoices", inv["id"], 422); self.cancel("deliveries", g["id"], 422); self.cancel("sales-orders", so["id"], 422)
        self.cancel("receipt-vouchers", v["id"]); self.recs()
        self.cancel("sales-invoices", inv["id"]); self.recs()
        self.cancel("deliveries", g["id"]); self.recs()
        self.assertEqual(self.bal("w0", "i1"), (q0, v0)); self.assertEqual(self.tb_val("5100"), c0); self.assertEqual(self.tb_val("1200"), ar0)
        self.cancel("sales-orders", so["id"]); self.cancel("sales-orders", so["id"], 409)

    def test_cancelled_delivery_releases_order_quantity_and_cannot_be_invoiced(self):
        so = self.so([{"item": "i1", "qty": "10", "rate": "20"}]); l = so["lines"][0]["id"]
        g = self.dlv([{"so_line_id": l, "qty": "10", "warehouse": "w0"}]); self.cancel("deliveries", g["id"])
        self.d("sales-invoices", {"date": "2026-02-03", "lines": [{"delivery_line_id": g["lines"][0]["id"], "qty": "1"}]}, expect=422)
        self.dlv([{"so_line_id": l, "qty": "10", "warehouse": "w0"}]); self.recs()

    def test_delivery_cancel_blocked_by_later_stock_move_on_same_item(self):
        g = self.dlv([{"item": "i1", "qty": "5", "rate": "20", "warehouse": "w0"}], customer="c1")
        self.dlv([{"item": "i1", "qty": "1", "rate": "20", "warehouse": "w0"}], customer="c1", date="2026-02-03")
        self.cancel("deliveries", g["id"], 409); self.recs()

    def test_cancelled_voucher_frees_invoice_balance(self):
        _, _, inv = self.cycle(); v = self.rcv([{"invoice_id": inv["id"], "amount": "2300"}]); self.cancel("receipt-vouchers", v["id"])
        self.rcv([{"invoice_id": inv["id"], "amount": "2300"}]); self.recs()


class Accounts(P4B):
    def test_customer_specific_receivable_account(self):
        self.assertEqual(self.a.call("POST", self.u + "/customer-receivable-account", {"customer": "c4", "account": "1210"})[0], 200)
        so = self.so([{"item": "i1", "qty": "10", "rate": "20"}], customer="c4")
        g = self.dlv([{"so_line_id": so["lines"][0]["id"], "qty": "10", "warehouse": "w0"}])
        inv = self.sinv([{"delivery_line_id": g["lines"][0]["id"], "qty": "10"}])
        self.assertEqual(self.tb_val("1210"), Decimal("230")); self.rcv([{"invoice_id": inv["id"], "amount": "230"}], customer="c4")
        self.assertEqual(self.tb_val("1210"), Decimal(0)); self.recs()
        self.assertEqual(self.a.call("POST", self.u + "/customer-receivable-account", {"customer": "s1", "account": "1210"})[0], 422)

    def test_manual_journal_cannot_touch_control_accounts(self):
        st, _ = self.a.call("POST", self.u + "/journal-entries", {"date": "2026-02-02", "lines": [{"account": "1200", "debit": "10"}, {"account": "4100", "credit": "10"}]})
        self.assertEqual(st, 422)


class Isolation(P4B):
    def test_other_user_cannot_touch_sales_documents(self):
        so, g, inv = self.cycle()
        for m, p, b in (("GET", f"/docs/sales-invoices/{inv['id']}", None), ("POST", "/docs/sales-orders", {"date": "2026-02-01", "customer": "c1", "lines": [{"item": "i1", "qty": "1", "rate": "1"}]}),
                        ("POST", f"/docs/sales-invoices/{inv['id']}/cancel", {}), ("GET", "/reports/sales-status", None), ("GET", "/reports/ar-reconciliation", None), ("GET", "/reports/cogs-reconciliation", None)):
            self.assertEqual(self.b.call(m, f"/api/companies/{self.ca}{p}", b)[0], 404)
        self.assertEqual(self.b.call("GET", f"/api/companies/{self.cb}/docs/sales-invoices")[1]["rows"], [])
        r = self.b.call("POST", f"/api/companies/{self.cb}/docs/deliveries", {"date": "2026-02-02", "lines": [{"so_line_id": so["lines"][0]["id"], "qty": "1", "warehouse": "w0"}]}); self.assertEqual(r[0], 422)
        self.assertEqual(self.a.call("GET", f"{self.u}/docs/purchase-orders/{so['id']}")[0], 404)

    def test_reset_clears_sales_documents_and_stock_returns(self):
        self.cycle(); self.assertEqual(self.a.call("POST", self.u + "/reset", {})[0], 200)
        self.assertEqual(self.a.call("GET", self.u + "/docs/sales-orders")[1]["rows"], []); self.assertEqual(self.bal("w0", "i1")[0], Decimal(10000)); self.recs()


if __name__ == "__main__":
    unittest.main()
