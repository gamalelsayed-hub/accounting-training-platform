# -*- coding: utf-8 -*-
"""اختبار قبول لشاشة الحالات المفتوحة (cases/trade_cases.json) في وضع الخلفية، عبر نماذج المتصفح نفسها.
TC-01 (شراء كامل) وTC-06 (بيع نقدي) تُنفَّذان بالنقر والتعبئة فتُطابقان؛ وTC-04 بأمر بيع فقط فيُبلَّغ بالنقص.
التشغيل: PYTHONPATH=. python3 server/tests/ui_cases.py   (يحتاج playwright وChrome)"""
import json, os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import free_port, ROOT

OUT = os.path.join(ROOT, "docs", "ui_cases" + ("_pg" if dbh.BACKEND == "pg" else "") + ".json")


def main():
    port = free_port(); db = dbh.new_target(); base = f"http://127.0.0.1:{port}"
    subprocess.run([sys.executable, "web/src/build.py"], cwd=ROOT, check=True, capture_output=True)
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env={**os.environ, "ATP_SERVE": "1", "ATP_DB": db})
    rep = {}
    try:
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            pg = br.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base + "/"); pg.evaluate("localStorage.clear()")
            pg.goto(base + "/#/erp/backend"); pg.wait_for_selector("#b-login")
            pg.fill("#b-email", "ui-cases@x.com"); pg.fill("#b-name", "متدرب"); pg.fill("#b-pw", "password123")
            pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            pg.click("#b-new"); pg.wait_for_selector("#b-on"); pg.check("#b-on"); pg.wait_for_selector("a.chip.ok")

            def go(h): pg.goto(base + "/#/erp/" + h)
            def saved(kind): pg.wait_for_function(f"/bd\\/{kind}\\/\\d+$/.test(location.hash)&&!!document.querySelector('#erpmain .card p')")
            def submit(kind): pg.click("#bf-go"); saved(kind)
            def nxt(kind): pg.click(f'[data-next="{kind}"]'); pg.wait_for_selector("#bf-go")
            def lines(rows):
                for i, (item, q, r, *w) in enumerate(rows):
                    if i: pg.click("#bf-add")
                    pg.select_option(f'.bl-i[data-i="{i}"]', item); pg.fill(f'.bl-q[data-i="{i}"]', q); pg.fill(f'.bl-r[data-i="{i}"]', r)
                    if w: pg.select_option(f'.bl-w[data-i="{i}"]', w[0])
            def pay(kind, party, method):
                go(f"bd/{kind}/new"); pg.wait_for_selector("#bf-party"); pg.select_option("#bf-party", party); pg.wait_for_selector(".bp-all")
                pg.click(".bp-all"); pg.wait_for_function("document.querySelector('.bp-a').value!==''"); pg.select_option("#bf-method", method); submit(kind)
            def start(code):
                go("cases"); pg.wait_for_selector(f'[data-start="{code}"]'); pg.click(f'[data-start="{code}"]'); pg.wait_for_selector("#chkd")
            def check():
                pg.click("#chkd"); pg.wait_for_function("document.querySelector('#cres .msg')"); return pg.inner_text("#cres")

            go("cases"); pg.wait_for_selector("[data-case]")
            rep["lists_all_cases_from_server"] = pg.locator("[data-case]").count() == len(json.load(open(os.path.join(ROOT, "cases", "trade_cases.json"), encoding="utf-8"))["cases"]) == 12
            rep["starts_at_zero"] = "0 من 12" in pg.inner_text("#cs-count")
            start("TC-01"); t = check(); rep["empty_case_reported"] = "لم تُنشأ" in t and "مطابقة" not in t.replace("غير مطابقة", "")
            go("bd/purchase-orders/new"); pg.wait_for_selector("#bf-party"); pg.select_option("#bf-party", "s2"); lines([("i1", "10000", "14")]); submit("purchase-orders")
            nxt("receipts"); submit("receipts"); nxt("purchase-invoices"); submit("purchase-invoices")
            go("home"); pg.wait_for_selector("#chkd"); t = check(); rep["tc01_matches_via_ui"] = "الحالة مطابقة" in t
            start("TC-04"); go("bd/sales-orders/new"); pg.wait_for_selector("#bf-party"); pg.select_option("#bf-party", "c1"); lines([("i1", "3000", "20"), ("i2", "20", "2900")]); submit("sales-orders")
            go("home"); pg.wait_for_selector("#chkd"); t = check(); rep["partial_case_reports_missing_docs"] = "مستندات ناقصة" in t and "تسليم بضاعة" in t and "فاتورة بيع" in t and "الحالة مطابقة" not in t
            start("TC-06"); go("bd/deliveries/new"); pg.wait_for_selector('input[name="bf-mode"][value="direct"]'); pg.check('input[name="bf-mode"][value="direct"]'); pg.wait_for_selector("#bf-party")
            pg.select_option("#bf-party", "c4"); lines([("i5", "20", "135", "w0"), ("i6", "50", "40", "w0")]); submit("deliveries")
            nxt("sales-invoices"); submit("sales-invoices"); pay("receipt-vouchers", "c4", "cash")
            go("home"); pg.wait_for_selector("#chkd"); t = check(); rep["tc06_cash_sale_matches_via_ui"] = "الحالة مطابقة" in t
            go("cases"); pg.wait_for_selector("#cs-count")
            rep["count_reflects_progress"] = "2 من 12" in pg.inner_text("#cs-count")
            rep["old_days_still_reachable"] = (go("olddays"), pg.wait_for_selector("a.folder"), pg.locator("a.folder").count() == 7)[2]
            rep["page_errors"] = errs; br.close()
    finally:
        srv.terminate(); srv.wait(); dbh.drop_target(db)
    ok = all(v for k, v in rep.items() if k != "page_errors") and not rep["page_errors"]
    os.makedirs(os.path.dirname(OUT), exist_ok=True); json.dump(rep, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1)); return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
