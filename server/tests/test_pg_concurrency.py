# -*- coding: utf-8 -*-
"""معاملات متزامنة على PostgreSQL (SERIALIZABLE + إعادة المحاولة): لا بيع مكرر للمخزون، ولا دفع مكرر، ولا تجاوز الكميات،
وترقيم بلا تكرار ولا فجوات، والتطابقات سليمة بعد كل سباق. تعمل فقط عند ATP_TEST_BACKEND=pg."""
import threading, unittest
from collections import Counter
from decimal import Decimal
from server.tests import dbh
from server.tests.test_phase4c import P4C

PG = dbh.BACKEND == "pg"


@unittest.skipUnless(PG, "PostgreSQL فقط")
class Race(P4C):
    def race(self, n, body_fn):
        res = [None] * n; go = threading.Barrier(n)
        def run(i):
            go.wait(); res[i] = body_fn(i)
        th = [threading.Thread(target=run, args=(i,)) for i in range(n)]
        [t.start() for t in th]; [t.join() for t in th]
        return res

    def post(self, kind, body):
        return self.a.call("POST", f"{self.u}/docs/{kind}", body)

    def test_parallel_numbering_unique_and_gapless(self):
        res = self.race(12, lambda i: self.post("purchase-orders", {"date": "2026-02-01", "supplier": "s1", "lines": [{"item": "i1", "qty": "1", "rate": "1"}]}))
        self.assertEqual(Counter(r[0] for r in res), Counter({200: 12}), res)
        nos = sorted(r[1]["doc_no"] for r in res)
        self.assertEqual(nos, [f"PO-2026-{i:05d}" for i in range(1, 13)])

    def test_no_double_sale_of_same_stock(self):
        q, v = self.bal("w0", "i2")                                   # 60 طنًا
        res = self.race(5, lambda i: self.post("deliveries", {"date": "2026-02-02", "customer": "c1", "lines": [{"item": "i2", "qty": str(q), "rate": "1", "warehouse": "w0"}]}))
        codes = Counter(r[0] for r in res)
        self.assertEqual(codes[200], 1, res); self.assertEqual(sum(codes.values()), 5)
        self.assertTrue(all(r[0] in (200, 422, 409) for r in res))
        self.assertEqual(self.bal("w0", "i2"), (Decimal(0), Decimal(0))); self.recs()
        self.assertEqual(len(self.a.call("GET", self.u + "/docs/deliveries")[1]["rows"]), 1)

    def test_no_double_payment_of_same_invoice(self):
        _, _, inv = self.full_cycle()
        res = self.race(5, lambda i: self.post("payments", {"date": "2026-02-04", "supplier": "s1", "method": "bank", "allocations": [{"invoice_id": inv["id"], "amount": "1150"}]}))
        self.assertEqual(Counter(r[0] for r in res)[200], 1, res)
        self.assertEqual(self.tb_val("2100"), Decimal(0)); self.recs()

    def test_no_over_receipt_of_same_order_line(self):
        po = self.po([{"item": "i1", "qty": "10", "rate": "10"}]); l = po["lines"][0]["id"]
        res = self.race(5, lambda i: self.post("receipts", {"date": "2026-02-02", "lines": [{"po_line_id": l, "qty": "10", "warehouse": "w0"}]}))
        self.assertEqual(Counter(r[0] for r in res)[200], 1, res)
        st = self.a.call("GET", self.u + "/reports/purchase-status")[1]["orders"]
        self.assertEqual([(x["received"], x["remaining"]) for x in st], [("10.000", "0.000")])          # استلام واحد فقط، ولا متبقٍ
        self.assertEqual(len(self.a.call("GET", self.u + "/docs/receipts")[1]["rows"]), 1)
        self.recs()

    def test_parallel_mixed_operations_keep_books_consistent(self):
        _, _, inv = self.full_cycle(qty="100", po_rate="10")
        ops = [lambda i: self.post("deliveries", {"date": "2026-02-05", "customer": "c2", "lines": [{"item": "i3", "qty": "100", "rate": "65", "warehouse": "w0"}]}),
               lambda i: self.post("payments", {"date": "2026-02-05", "supplier": "s1", "method": "cash", "allocations": [{"invoice_id": inv["id"], "amount": "300"}]}),
               lambda i: self.a.call("POST", self.u + "/stock-entries", {"type": "transfer", "date": "2026-02-05", "lines": [{"item": "i6", "qty": "10", "from": "w0", "to": "w1"}]}),
               lambda i: self.a.call("POST", self.u + "/journal-entries", {"date": "2026-02-05", "lines": [{"account": "5840", "debit": "10"}, {"account": "1100", "credit": "10"}]})]
        res = self.race(8, lambda i: ops[i % 4](i))
        self.assertTrue(all(r[0] in (200, 422, 409) for r in res), res)
        c = self.a.call("GET", self.u + "/reports/consistency")[1]; self.assertTrue(c["ok"], [x for x in c["checks"] if not x["ok"]])
        self.assertTrue(self.a.call("GET", self.u + "/reports/trial-balance")[1]["balanced"])

    def test_failed_transaction_rolls_back_completely(self):
        sup = dbh.connect(self.f); before = {t: sup.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("documents", "doc_lines", "stock_moves", "journal_entries", "journal_lines", "doc_series")}
        last = sup.execute("SELECT last_no FROM doc_series WHERE company_id=? AND prefix='DLV'", (self.ca,)).fetchone()
        r = self.post("deliveries", {"date": "2026-02-02", "customer": "c1", "lines": [{"item": "i1", "qty": "1", "rate": "20", "warehouse": "w0"}, {"item": "i2", "qty": "99999", "rate": "1", "warehouse": "w0"}]})
        self.assertEqual(r[0], 422)
        after = {t: sup.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in before}
        self.assertEqual(after, before)
        self.assertEqual(sup.execute("SELECT last_no FROM doc_series WHERE company_id=? AND prefix='DLV'", (self.ca,)).fetchone(), last); sup.close()


if __name__ == "__main__":
    unittest.main()
