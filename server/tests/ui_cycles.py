# -*- coding: utf-8 -*-
"""اختبار متكامل من الواجهة لسيناريوهات دورة المستندات (كل إنشاء وإلغاء بالنقر في الشاشات؛ القراءة للتحقق فقط).
يغطي: الجزئي والمتبقي في الشراء والبيع، التحصيل الجزئي، إلغاء فاتورة لها دفعات، إلغاء مستند له لاحق، المرتجعات الجزئية والكاملة،
فاتورة المصروفات وضريبتها، منع التكرار وتجاوز الكميات والأرصدة، وعدم تكرار أثر المخزون أو القيد بين المراحل، ثم تناسق التقارير.
التشغيل: python3 -m server.tests.ui_cycles   (يحتاج playwright وChrome)"""
import json, os, subprocess, sys, tempfile, time, urllib.request
from decimal import Decimal as D
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import free_port, ROOT

OUT = os.path.join(ROOT, "docs", "ui_cycles" + ("_pg" if dbh.BACKEND == "pg" else "") + ".json")


def main():
    port = free_port(); db = dbh.new_target(); base = f"http://127.0.0.1:{port}"
    subprocess.run([sys.executable, "web/src/build.py"], cwd=ROOT, check=True, capture_output=True)
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env={**os.environ, "ATP_SERVE": "1", "ATP_DB": db})
    R = {}; errs = []
    try:
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            pg = br.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base + "/"); pg.evaluate("localStorage.clear()")
            pg.goto(base + "/#/erp/backend"); pg.wait_for_selector("#b-login")
            pg.fill("#b-email", "cycles@x.com"); pg.fill("#b-name", "متدرب"); pg.fill("#b-pw", "password123")
            pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            pg.click("#b-new"); pg.wait_for_selector("#b-on"); pg.check("#b-on"); pg.wait_for_selector("a.chip.ok")

            def go(h):
                if pg.evaluate("location.hash") == "#/erp/" + h: pg.goto(base + "/#/erp/home"); pg.wait_for_selector("#erpmain")
                pg.goto(base + "/#/erp/" + h)
            def get(path): return pg.evaluate("p=>API.req('GET',API.co(p))", path)
            def tb(a):
                r = [x for x in get("/reports/trial-balance")["rows"] if x["account"] == a]; return D(r[0]["closing"]) if r else D(0)
            def qty(w, i):
                r = [x for x in get(f"/reports/stock-balance?warehouse={w}")["rows"] if x["item"] == i]; return D(r[0]["qty"]) if r else D(0)
            def n_entries(): return len(get("/journal-entries")["rows"])
            def n_moves(): return len(get("/reports/stock-movements")["rows"])
            def ok(name, cond): R[name] = bool(cond)
            def form_new(kind):
                go(f"bd/{kind}/new"); pg.wait_for_selector("#bf-go")
            def from_view(kind, did, nxt):
                go(f"bd/{kind}/{did}"); pg.wait_for_selector(f'[data-next="{nxt}"]'); pg.click(f'[data-next="{nxt}"]'); pg.wait_for_selector("#bf-go")
            def submit(kind, date):
                pg.fill("#bf-date", date); pg.click("#bf-go")
                pg.wait_for_function(f"/bd\\/{kind}\\/\\d+$/.test(location.hash)&&!!document.querySelector('#erpmain .card p')||!!document.querySelector('#bf-msg .msg.bad')")
                if pg.query_selector("#bf-msg .msg.bad"): raise AssertionError(f"{kind} {date}: " + pg.inner_text("#bf-msg"))
                return int(pg.evaluate("location.hash.split('/').pop()"))
            def fail(date, frag):
                pg.fill("#bf-date", date); pg.click("#bf-go"); pg.wait_for_selector("#bf-msg .msg.bad"); t = pg.inner_text("#bf-msg"); return frag in t, t
            def srcq(i, q): pg.fill(f'.bf-q[data-i="{i}"]', q)
            def lines(rows):
                for i, (item, q, r, *w) in enumerate(rows):
                    if i: pg.click("#bf-add")
                    pg.select_option(f'.bl-i[data-i="{i}"]', item); pg.fill(f'.bl-q[data-i="{i}"]', q); pg.fill(f'.bl-r[data-i="{i}"]', r)
                    if w: pg.select_option(f'.bl-w[data-i="{i}"]', w[0])
            def cancel(kind, did, date=None):
                go(f"bd/{kind}/{did}"); pg.wait_for_selector("#bc")
                if date: pg.fill("#bcd", date)
                pg.click("#bc"); pg.click("#bc"); pg.wait_for_function("!!document.querySelector('#bm .msg')||/ملغى بتاريخ/.test(document.querySelector('#erpmain').innerText)")
                return pg.inner_text("#erpmain")
            def pay(kind, party, method, amounts, date):
                form_new(kind); pg.select_option("#bf-party", party); pg.wait_for_function("!!document.querySelector('.bp-a')||!!document.querySelector('#erpmain .msg')")
                for i, a in amounts.items():
                    if a == "all": pg.click(f'.bp-all[data-i="{i}"]'); pg.wait_for_function(f"document.querySelector('.bp-a[data-i=\"{i}\"]').value!==''")
                    else: pg.fill(f'.bp-a[data-i="{i}"]', a)
                pg.select_option("#bf-method", method)

            # ===== أ. الشراء: أمر ← استلام جزئي ← استلام متبقٍ ← فاتورة جزئية ← فاتورة متبقية ← سداد =====
            q0, e0, m0 = qty("w0", "i3"), n_entries(), n_moves()
            form_new("purchase-orders"); pg.select_option("#bf-party", "s2"); lines([("i3", "100", "40")]); po = submit("purchase-orders", "2026-02-01")
            ok("po_no_stock_no_entry", qty("w0", "i3") == q0 and n_entries() == e0 and n_moves() == m0)
            from_view("purchase-orders", po, "receipts"); srcq(0, "60"); r1 = submit("receipts", "2026-02-02")
            ok("receipt1_stock_plus_60_grni_2400", qty("w0", "i3") == q0 + 60 and tb("2120") == D("-2400") and n_entries() == e0 + 1)
            from_view("purchase-orders", po, "receipts")
            ok("po_remaining_40_prefilled", pg.input_value('.bf-q[data-i="0"]') == "40")
            srcq(0, "41"); ok("receipt_over_ordered_rejected", fail("2026-02-03", "المتبقي")[0])
            srcq(0, "40"); r2 = submit("receipts", "2026-02-03")
            ok("receipt2_stock_plus_40", qty("w0", "i3") == q0 + 100 and tb("2120") == D("-4000"))
            from_view("purchase-orders", po, "receipts"); ok("po_fully_received_nothing_left", "لا يوجد متبقٍ" in pg.inner_text("#erpmain"))
            s_before, m_before = qty("w0", "i3"), n_moves()
            from_view("receipts", r1, "purchase-invoices"); srcq(0, "30"); i1 = submit("purchase-invoices", "2026-02-04")
            from_view("receipts", r1, "purchase-invoices"); ok("receipt1_remaining_30", pg.input_value('.bf-q[data-i="0"]') == "30"); i2 = submit("purchase-invoices", "2026-02-05")
            from_view("receipts", r2, "purchase-invoices"); i3 = submit("purchase-invoices", "2026-02-05")
            ok("invoices_no_stock_effect", qty("w0", "i3") == s_before and n_moves() == m_before)
            ok("invoices_clear_grni_to_zero", tb("2120") == 0 and tb("2100") == D("-4600"))
            pay("payments", "s2", "bank", {0: "all", 1: "all", 2: "all"}, "2026-02-06"); submit("payments", "2026-02-06")
            ok("supplier_paid_zero", tb("2100") == 0)

            # ===== ب. البيع: أمر ← تسليم جزئي ← تسليم متبقٍ ← فاتورة ← تحصيل جزئي ← تحصيل متبقٍ =====
            s0, c0 = qty("w0", "i5"), tb("5100")
            form_new("sales-orders"); pg.select_option("#bf-party", "c2"); lines([("i5", "20", "135")]); so = submit("sales-orders", "2026-02-10")
            from_view("sales-orders", so, "deliveries"); srcq(0, "8"); d1 = submit("deliveries", "2026-02-11")
            c1 = tb("5100"); ok("delivery1_stock_minus_8_cogs_up", qty("w0", "i5") == s0 - 8 and c1 > c0)
            from_view("sales-orders", so, "deliveries"); srcq(0, "13"); ok("delivery_over_ordered_rejected", fail("2026-02-12", "المتبقي")[0])
            srcq(0, "12"); d2 = submit("deliveries", "2026-02-12")
            c2 = tb("5100"); ok("delivery2_stock_minus_12", qty("w0", "i5") == s0 - 20)
            from_view("deliveries", d1, "sales-invoices"); si1 = submit("sales-invoices", "2026-02-13")
            from_view("deliveries", d2, "sales-invoices"); si2 = submit("sales-invoices", "2026-02-13")
            ok("invoice_no_second_cogs_no_stock", tb("5100") == c2 and qty("w0", "i5") == s0 - 20)
            ar = D(next(r["balance"] for r in get("/reports/party-balances")["customers"] if r["code"] == "c2"))
            ok("customer_balance_opening_plus_invoices", ar == D("20000") + D("1242") + D("1863"))
            pay("receipt-vouchers", "c2", "bank", {0: "2000"}, "2026-02-14"); ok("collection_over_invoice_rejected", fail("2026-02-14", "يتجاوز")[0])
            pay("receipt-vouchers", "c2", "bank", {0: "500"}, "2026-02-14"); v1 = submit("receipt-vouchers", "2026-02-14")      # الفاتورة الأولى (1,242) جزئيًا
            pay("receipt-vouchers", "c2", "cash", {0: "all"}, "2026-02-15"); v2 = submit("receipt-vouchers", "2026-02-15")       # ثم المتبقي 742
            st = {x["doc_no"]: x["outstanding"] for x in get("/reports/sales-status")["invoices"]}
            ok("partial_then_remaining_collection_settles_invoice1", sorted(st.values()) == ["0.00", "1863.00"])

            # ===== ج. إلغاء فاتورة لها دفعات مخصصة، ومستند له لاحق =====
            t = cancel("sales-invoices", si1); ok("cancel_invoice_with_allocations_blocked", "دفعات مخصصة" in t or "ألغِها أولًا" in t)
            t = cancel("sales-orders", so); ok("cancel_doc_with_later_docs_blocked", "لاحقة" in t)
            t = cancel("deliveries", d1); ok("cancel_delivery_with_invoice_blocked", "لاحقة" in t)
            cancel("receipt-vouchers", v2); cancel("receipt-vouchers", v1)
            t = cancel("sales-invoices", si1); ok("cancel_invoice_after_payments_cancelled", "ملغى بتاريخ" in t)
            ok("invoice1_cancel_restores_ar", D(next(r["balance"] for r in get("/reports/party-balances")["customers"] if r["code"] == "c2")) == D("20000") + D("1863"))

            # ===== د. مرتجعات جزئية وكاملة =====
            sq, sc = qty("w0", "i5"), tb("5100")
            from_view("sales-invoices", si2, "sales-returns"); srcq(0, "5"); sr1 = submit("sales-returns", "2026-02-16")
            from_view("sales-invoices", si2, "sales-returns"); srcq(0, "8"); ok("sales_return_over_rejected", fail("2026-02-16", "يتجاوز")[0])
            srcq(0, "7"); sr2 = submit("sales-returns", "2026-02-16")
            ok("sales_returns_stock_back_cogs_reversed", qty("w0", "i5") == sq + 12 and tb("5100") == sc - (c2 - c1))
            ok("sales_full_return_invoice_zero", all(x["outstanding"] == "0.00" for x in get("/reports/sales-status")["invoices"]))
            form_new("receipts"); pg.check('input[name="bf-mode"][value="direct"]'); pg.wait_for_selector("#bf-party")
            pg.select_option("#bf-party", "s3"); lines([("i2", "10", "2400", "w1")]); rr = submit("receipts", "2026-02-17")
            from_view("receipts", rr, "purchase-invoices"); pi = submit("purchase-invoices", "2026-02-17")
            from_view("purchase-invoices", pi, "purchase-returns"); srcq(0, "4"); submit("purchase-returns", "2026-02-18")
            from_view("purchase-invoices", pi, "purchase-returns"); srcq(0, "6"); submit("purchase-returns", "2026-02-18")
            ok("purchase_returns_stock_zero_ap_zero", qty("w1", "i2") == 0 and tb("2100") == 0)

            # ===== هـ. فاتورة مصروفات وضريبتها =====
            t1400, m_ex = tb("1400"), n_moves()
            form_new("purchase-invoices"); pg.check('input[name="bf-mode"][value="expense"]'); pg.wait_for_selector("#bf-party")
            pg.select_option("#bf-party", "s1"); pg.fill('.be-a[data-i="0"]', "5450"); pg.fill('.be-m[data-i="0"]', "1000"); ex = submit("purchase-invoices", "2026-02-19")
            ok("expense_invoice_tax_and_payable", tb("5450") == D("1000") and tb("1400") - t1400 == D("150") and tb("2100") == D("-1150") and n_moves() == m_ex)
            form_new("purchase-invoices"); pg.check('input[name="bf-mode"][value="expense"]'); pg.wait_for_selector("#bf-party")
            pg.select_option("#bf-party", "s1"); pg.fill('.be-a[data-i="0"]', "1300"); pg.fill('.be-m[data-i="0"]', "10"); ok("expense_on_control_account_rejected", fail("2026-02-19", "تحكم")[0])

            # ===== و. منع التكرار ومنع التجاوز =====
            n_so = len(get("/docs/sales-orders")["rows"])
            form_new("sales-orders"); pg.select_option("#bf-party", "c3"); lines([("i1", "1", "20")]); pg.fill("#bf-date", "2026-02-20")
            pg.evaluate("()=>{const b=document.querySelector('#bf-go');b.click();b.click();b.click()}")
            pg.wait_for_function("/bd\\/sales-orders\\/\\d+$/.test(location.hash)"); time.sleep(0.5)
            ok("triple_click_creates_one_document", len(get("/docs/sales-orders")["rows"]) == n_so + 1)
            form_new("deliveries"); pg.check('input[name="bf-mode"][value="direct"]'); pg.wait_for_selector("#bf-party")
            pg.select_option("#bf-party", "c3"); lines([("i8", "100000", "1", "w0")]); ok("delivery_beyond_stock_rejected", fail("2026-02-20", "لا يكفي")[0])

            # ===== ز. التناسق: التقارير من مصدر واحد وتطابق المستندات بما فيها الإلغاءات والمرتجعات =====
            cs = get("/reports/consistency"); R["consistency_failed_checks"] = [c["check"] for c in cs["checks"] if not c["ok"]]
            ok("consistency_all_ok", cs["ok"]); ok("one_entry_per_document", next(c for c in cs["checks"] if "قيد واحد" in c["check"])["ok"])
            go("bd/checks"); pg.wait_for_selector("#cs-ok"); ok("consistency_shown_in_ui", pg.inner_text("#cs-ok") == "متناسق")
            for scr, sel in (("bd/moves", "#erpmain table"), ("bd/parties", "#erpmain table"), ("bd/count/new", "#bk-go")):
                go(scr); pg.wait_for_selector(sel)
            # جرد من الشاشة: عجز 5 أكياس في w0
            go("bd/count/new"); pg.wait_for_selector("#bk-go"); q1 = qty("w0", "i1"); pg.fill("#bk-date", "2026-02-21")
            pg.fill('.bk-c[data-item="i1"]', str(q1 - 5)); pg.click("#bk-go"); pg.wait_for_function("/bd\\/count\\/\\d+$/.test(location.hash)")
            ok("count_shortage_posted", qty("w0", "i1") == q1 - 5 and tb("5360") == D("60") and get("/reports/consistency")["ok"])
            R["page_errors"] = errs; br.close()
    finally:
        srv.terminate(); srv.wait(); dbh.drop_target(db)
    checks = {k: v for k, v in R.items() if isinstance(v, bool)}
    summary = {"passed": sum(checks.values()), "total": len(checks), "failed": [k for k, v in checks.items() if not v], "page_errors": len(errs)}
    os.makedirs(os.path.dirname(OUT), exist_ok=True); json.dump({"summary": summary, "checks": R}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({"summary": summary, "consistency_failed": R.get("consistency_failed_checks")}, ensure_ascii=False, indent=1))
    return 0 if not summary["failed"] and not errs else 1


if __name__ == "__main__":
    sys.exit(main())
