"""أزرار إضافة حساب/عميل/مورد/صنف/فرع/مستودع في الوضعين المحلي والخادم، واستخدام المضاف في المستندات."""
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
                for k, v in vals.items():
                    if pg.locator(f"#af-{k}").evaluate("e=>e.tagName") == "SELECT": pg.select_option(f"#af-{k}", v)
                    else: pg.fill(f"#af-{k}", v)
                pg.click("#af-go")
            # ---- الوضع المحلي ----
            go("customers"); pg.wait_for_selector(".vw-add")
            n0 = pg.locator("#vw-b tbody tr:not(.tot)").count()
            add("+ عميل", name="عميل اختبار محلي", city="الرياض"); pg.wait_for_function(f"document.querySelectorAll('#vw-b tbody tr:not(.tot)').length=={n0+1}")
            ok("local_customer_added", "عميل اختبار محلي" in pg.inner_text("#vw-b"))
            go("suppliers"); pg.wait_for_selector(".vw-add"); add("+ مورد", name="مورد اختبار محلي"); pg.wait_for_function("document.body.innerText.includes('مورد اختبار محلي')")
            go("items"); pg.wait_for_selector(".vw-add"); add("+ صنف", name="صنف اختبار", unit="كيس", price="30", cost="20"); pg.wait_for_function("document.body.innerText.includes('صنف اختبار')")
            go("coa"); pg.wait_for_selector(".vw-add"); add("+ حساب", code="5995", name="مصروف اختبار"); pg.wait_for_function("document.body.innerText.includes('مصروف اختبار')")
            ok("local_account_added", True)
            pg.click('.vw-add:has-text("+ حساب")'); pg.wait_for_selector("#af-go"); pg.fill("#af-code", "5995"); pg.fill("#af-name", "مكرر"); pg.click("#af-go"); pg.wait_for_selector("#af-m .msg, #af-m .bad, #af-m *")
            ok("local_duplicate_account_rejected", "مكرر" in pg.inner_text("#af-m"))
            pg.fill("#af-code", "99"); pg.click("#af-go"); pg.wait_for_function("document.querySelector('#af-m').innerText.includes('رمز')")
            ok("local_bad_account_code_rejected", True)
            pg.reload(); pg.wait_for_selector(".vw-add")
            go("customers"); pg.wait_for_selector(".vw-add")
            ok("local_persists_after_reload", "عميل اختبار محلي" in pg.inner_text("#vw-b"))
            # المضاف يظهر في نموذج المستند والدفتر
            go("sales-invoice/new"); pg.wait_for_selector("#f-party")
            ok("local_new_customer_in_invoice", "عميل اختبار محلي" in pg.inner_text("#f-party"))
            ok("local_new_item_in_invoice", "صنف اختبار" in pg.inner_text('select[data-f="item"]'))
            go("gl"); pg.wait_for_selector("#gla"); ok("local_new_account_in_gl", "5995" in pg.inner_text("#gla"))
            # ---- وضع الخادم ----
            go("backend"); pg.wait_for_selector("#b-login")
            pg.fill("#b-email", "ma@x.com"); pg.fill("#b-name", "م"); pg.fill("#b-pw", "password123")
            pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            pg.click("#b-new"); pg.wait_for_selector("#b-on"); pg.check("#b-on"); pg.wait_for_selector("a.chip.ok")
            go("customers"); pg.wait_for_selector(".vw-add"); add("+ عميل", name="عميل خادم", city="جدة"); pg.wait_for_function("document.body.innerText.includes('عميل خادم')")
            ok("server_customer_added", True)
            go("suppliers"); pg.wait_for_selector(".vw-add"); add("+ مورد", name="مورد خادم"); pg.wait_for_function("document.body.innerText.includes('مورد خادم')")
            go("items"); pg.wait_for_selector(".vw-add"); add("+ صنف", name="صنف خادم", unit="طن", price="99"); pg.wait_for_function("document.body.innerText.includes('صنف خادم')")
            go("coa"); pg.wait_for_selector(".vw-add"); add("+ حساب", code="5995", name="مصروف خادم"); pg.wait_for_function("document.body.innerText.includes('مصروف خادم')")
            ok("server_account_added", True)
            pg.click('.vw-add:has-text("+ حساب")'); pg.wait_for_selector("#af-go"); pg.fill("#af-code", "5995"); pg.fill("#af-name", "مكرر"); pg.click("#af-go")
            pg.wait_for_function("document.querySelector('#af-m').innerText.includes('مكرر')")
            ok("server_duplicate_rejected_with_message", True)
            go("warehouses"); pg.wait_for_selector(".vw-add")
            add("+ فرع", name="فرع اختبار"); pg.wait_for_function("document.body.innerText.includes('فرع اختبار')")
            add("+ مستودع", name="مستودع اختبار", code="W9"); pg.wait_for_function("document.body.innerText.includes('مستودع اختبار')")
            ok("server_branch_and_warehouse_added", True)
            go("bd/sales-orders/new"); pg.wait_for_selector("#bf-party")
            ok("server_new_customer_in_order", "عميل خادم" in pg.inner_text("#bf-party"))
            ok("server_new_item_in_order", "صنف خادم" in pg.inner_text(".bl-i"))
            go("coa"); pg.wait_for_selector(".vw-add"); pg.click('.vw-add'); pg.wait_for_selector("#af-go"); pg.keyboard.press("Escape")
            ok("escape_closes_form", pg.locator("#af-go").count() == 0)
            go("customers"); pg.wait_for_selector(".vw-add"); m = br.new_page(viewport={"width": 390, "height": 800})
            m.goto(base + "/"); m.goto(base + "/#/erp/items"); m.wait_for_selector(".vw-add"); m.click(".vw-add"); m.wait_for_selector("#af-go")
            ok("mobile_no_overflow", m.evaluate("document.documentElement.scrollWidth<=window.innerWidth+2"))
            pg.screenshot(path="docs/ui_forms/master_add.png"); m.screenshot(path="docs/ui_forms/master_add_mobile.png")
            ok("no_js_errors", not errs)
    finally: srv.terminate()
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v], "errs": errs}, ensure_ascii=False))
main()
