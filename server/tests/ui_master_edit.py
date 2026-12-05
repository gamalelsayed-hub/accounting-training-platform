"""تعديل الأسماء من الواجهة: محليًا للسجلات المضافة فقط، وعلى الخادم لأي سجل، دون تغيير الأرقام والرموز."""
import json, os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import free_port, ROOT
R = {}
def ok(n, c): R[n] = bool(c)
def main():
    port = free_port(); db = dbh.new_target(); base = f"http://127.0.0.1:{port}"
    subprocess.run([sys.executable, "web/src/build.py"], cwd=ROOT, check=True, capture_output=True)
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env={**os.environ, "ATP_SERVE": "1", "ATP_DB": db})
    try:
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            pg = br.new_page(viewport={"width": 1366, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base + "/"); pg.evaluate("localStorage.clear()")
            go = lambda h: pg.goto(base + "/#/erp/" + h)
            def add(btn, **vals):
                pg.click(f'.vw-add:has-text("{btn}")'); pg.wait_for_selector("#af-go")
                for k, v in vals.items(): pg.fill(f"#af-{k}", v)
                pg.click("#af-go")
            def edit(row_text, **vals):
                pg.locator(f'#vw-b tr:has-text("{row_text}") .vw-ed, #vw-b .vw-n:has-text("{row_text}") .vw-ed').first.click(); pg.wait_for_selector("#af-go")
                for k, v in vals.items(): pg.fill(f"#af-{k}", v)
                pg.click("#af-go")
            # محلي
            go("customers"); pg.wait_for_selector(".vw-add")
            ok("local_base_customer_not_editable", pg.locator("#vw-b tbody tr:first-child .vw-ed").count() == 0)
            add("+ عميل", name="عميل قديم", city="جدة"); pg.wait_for_function("document.body.innerText.includes('عميل قديم')")
            edit("عميل قديم", name="عميل جديد الاسم", city="مكة"); pg.wait_for_function("document.body.innerText.includes('عميل جديد الاسم')")
            ok("local_customer_renamed", "عميل قديم" not in pg.inner_text("#vw-b") and "مكة" in pg.inner_text("#vw-b"))
            go("items"); pg.wait_for_selector(".vw-add"); add("+ صنف", name="صنف ا", unit="كيس", price="30", cost="20"); pg.wait_for_function("document.body.innerText.includes('صنف ا')")
            edit("صنف ا", name="صنف معدّل", price="45"); pg.wait_for_function("document.body.innerText.includes('صنف معدّل')")
            ok("local_item_renamed_and_price", "45" in pg.inner_text("#vw-b"))
            go("coa"); pg.wait_for_selector(".vw-add"); add("+ حساب", code="5995", name="مصروف أ"); pg.wait_for_function("document.body.innerText.includes('مصروف أ')")
            edit("مصروف أ", name="مصروف ب"); pg.wait_for_function("document.body.innerText.includes('مصروف ب')")
            ok("local_account_renamed", "مصروف أ" not in pg.inner_text("#vw-b") and "5995" in pg.inner_text("#vw-b"))
            pg.reload(); pg.wait_for_selector(".vw-add"); ok("local_rename_persists", "مصروف ب" in pg.inner_text("#vw-b"))
            # الخادم
            go("backend"); pg.wait_for_selector("#b-login")
            pg.fill("#b-email", "me@x.com"); pg.fill("#b-name", "م"); pg.fill("#b-pw", "password123")
            pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            pg.click("#b-new"); pg.wait_for_selector("#b-on"); pg.check("#b-on"); pg.wait_for_selector("a.chip.ok")
            go("customers"); pg.wait_for_selector(".vw-add"); add("+ عميل", code="C77", name="عميل خادم"); pg.wait_for_function("document.body.innerText.includes('عميل خادم')")
            edit("عميل خادم", name="عميل خادم معدّل", city="الدمام"); pg.wait_for_function("document.body.innerText.includes('عميل خادم معدّل')")
            ok("server_customer_renamed", "الدمام" in pg.inner_text("#vw-b"))
            go("items"); pg.wait_for_selector(".vw-ed"); first = pg.locator("#vw-b tbody tr").first.inner_text()
            pg.locator("#vw-b tbody tr .vw-ed").first.click(); pg.wait_for_selector("#af-go"); pg.fill("#af-name", "صنف أساسي معدّل"); pg.fill("#af-price", "77"); pg.click("#af-go")
            pg.wait_for_function("document.body.innerText.includes('صنف أساسي معدّل')"); ok("server_base_item_renamed", "77" in pg.inner_text("#vw-b"))
            go("coa"); pg.wait_for_selector(".vw-ed")
            edit("المبيعات", name="المبيعات المعدّلة") if False else None
            pg.locator("#vw-b tr:has-text('4100') .vw-ed").first.click(); pg.wait_for_selector("#af-go"); pg.fill("#af-name", "إيراد المبيعات"); pg.click("#af-go")
            pg.wait_for_function("document.body.innerText.includes('إيراد المبيعات')"); ok("server_account_renamed_code_kept", "4100" in pg.inner_text("#vw-b"))
            pg.locator("#vw-b tr:has-text('4100') .vw-ed").first.click(); pg.wait_for_selector("#af-go"); pg.fill("#af-name", "  "); pg.click("#af-go")
            pg.wait_for_selector("#af-m .msg"); ok("empty_name_rejected", True)
            # أرصدة افتتاحية للجديد
            go("customers"); pg.wait_for_selector(".vw-add"); pg.click('.vw-add:has-text("+ عميل")'); pg.wait_for_selector("#af-go")
            pg.fill("#af-code", "C88"); pg.fill("#af-name", "عميل برصيد"); pg.fill("#af-opening", "1200"); pg.click("#af-go")
            pg.wait_for_function("document.body.innerText.includes('عميل برصيد')"); pg.wait_for_selector("#vw-b tr:has-text('عميل برصيد')")
            ok("server_customer_opening_shown", "1,200" in pg.inner_text("#vw-b tr:has-text('عميل برصيد')"))
            go("items"); pg.wait_for_selector(".vw-add"); pg.click('.vw-add:has-text("+ صنف")'); pg.wait_for_selector("#af-go")
            pg.fill("#af-code", "i88"); pg.fill("#af-name", "صنف برصيد"); pg.fill("#af-unit", "كيس"); pg.fill("#af-oq", "10"); pg.fill("#af-oc", "7"); pg.click("#af-go")
            pg.wait_for_selector("#vw-b tr:has-text('صنف برصيد')")
            go("stock-balance"); pg.wait_for_selector("#erpmain table, #erpmain .tbl"); pg.wait_for_timeout(800); print(pg.inner_text("#erpmain")[-500:]); ok("server_item_opening_in_stock", "صنف برصيد" in pg.inner_text("#erpmain") or "i88" in pg.inner_text("#erpmain"))
            ok("no_js_errors", not errs)
    finally: srv.terminate()
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v], "errs": errs}, ensure_ascii=False))
main()
