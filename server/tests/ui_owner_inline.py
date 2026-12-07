"""أدوات المالك داخل الصفحات: يوم جديد/تعديل/نشر من المرحلة ٢، مسودة تظهر للمالك فقط، تعديل حالة من المرحلة ١، رابط القائمة الجانبية."""
import json, os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import free_port, ROOT
R = {}
def ok(n, c): R[n] = bool(c)
def main():
    port = free_port(); db = dbh.new_target(); base = f"http://127.0.0.1:{port}"
    subprocess.run([sys.executable, "web/src/build.py"], cwd=ROOT, check=True, capture_output=True)
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env={**os.environ, "ATP_SERVE": "1", "ATP_DB": db, "ATP_OWNER_EMAIL": "owner@x.com"})
    try:
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            def login(pg, email):
                pg.goto(base + "/"); pg.evaluate("localStorage.clear();sessionStorage.clear()")
                pg.goto(base + "/#/erp/backend"); pg.wait_for_selector("#b-login")
                pg.fill("#b-email", email); pg.fill("#b-name", "م"); pg.fill("#b-pw", "password123")
                pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            errs = []
            errs = []
            own = br.new_page(viewport={"width": 1366, "height": 1000}); own.on("pageerror", lambda e: errs.append(str(e)))
            tr = br.new_page(viewport={"width": 1366, "height": 900}); tr.on("pageerror", lambda e: errs.append("t:" + str(e)))
            login(own, "owner@x.com"); login(tr, "trainee@x.com")
            tr.goto(base + "/#/erp/cases"); tr.wait_for_selector(".folder")
            ok("trainee_has_no_owner_tools", tr.locator("#own-new").count() == 0 and "إدارة الحالات" not in tr.inner_text("#erpmain"))
            own.goto(base + "/#/erp/cases"); own.wait_for_selector("#own-new")
            ok("owner_sees_new_day_and_sidebar_link", own.locator('a.lk[href="#/cases-admin"]').count() >= 1)
            own.click("#own-new"); own.wait_for_selector("#dy-ti")
            ok("activity_preset", own.input_value("#dy-act") == "trade")
            own.fill("#dy-ti", "يوم من الصفحة"); own.fill("#dy-st", "بعنا آجلًا"); own.fill("#dy-at", "العميل: س")
            own.fill('.dy-tx[data-i="0"]', "سجّل البيع"); own.select_option('.dy-rf[data-i="0"]', "C-S-01")
            own.click("#dys"); own.wait_for_selector("#own-new"); own.wait_for_selector(".own-ed")
            ok("returns_to_phase2_page", own.evaluate("location.hash") == "#/erp/cases")
            ok("draft_chip_for_owner", "مسودة (أنت فقط)" in own.inner_text("#erpmain") and own.locator(".own-ed").count() == 1)
            tr.reload(); tr.wait_for_selector(".folder")
            ok("draft_hidden_from_trainee", "يوم من الصفحة" not in tr.inner_text("#erpmain"))
            own.click(".folder >> text=يوم من الصفحة"); own.wait_for_selector("text=هذه مسودة")
            ok("draft_file_opens_without_start", own.locator("#startd").count() == 0)
            own.click("text=رجوع"); own.wait_for_selector(".own-tg"); own.click(".own-tg"); own.wait_for_function("!document.body.innerText.includes('مسودة (أنت فقط)')")
            tr.reload(); tr.wait_for_selector(".folder"); ok("published_reaches_trainee", "يوم من الصفحة" in tr.inner_text("#erpmain"))
            own.click(".own-ed"); own.wait_for_selector("#dy-ti"); own.fill("#dy-ti", "يوم معدّل من الصفحة"); own.click("#dys"); own.wait_for_selector("#own-new")
            ok("edit_returns_to_page", "يوم معدّل من الصفحة" in own.inner_text("#erpmain"))
            own.goto(base + "/#/practice/trade"); own.wait_for_selector("#own-newc")
            own.click(".item"); own.wait_for_selector("#own-edc"); own.click("#own-edc"); own.wait_for_selector("#ca-sit")
            ok("phase1_edit_opens_form", own.is_disabled("#ca-act"))
            own.click("#cab"); own.wait_for_selector("#own-newc")
            ok("cancel_returns_to_practice", own.evaluate("location.hash").startswith("#/practice"))
            own.click("#own-newc"); own.wait_for_selector("#ca-sit"); ok("phase1_new_opens_form", not own.is_disabled("#ca-act") or own.input_value("#ca-act") == "trade")
            # خيار «تدخل في الاختبار والشهادة»
            own.goto(base + "/#/cases-admin"); own.wait_for_selector("#can"); own.click("#can"); own.wait_for_selector("#ca-sit")
            own.fill("#ca-sit", "بيع آجل لعميل بمبلغ 2,000 + ضريبة 300"); own.fill("#ca-scr", "فاتورة مبيعات")
            sel = lambda i, j: f'.ca-a[data-i="{i}"][data-j="{j}"]'
            own.select_option(sel(0, 0), "1200"); own.fill('.ca-d[data-i="0"][data-j="0"]', "2300")
            own.select_option(sel(0, 1), "4100"); own.fill('.ca-c[data-i="0"][data-j="1"]', "2000")
            own.click('.ca-al[data-i="0"]'); own.select_option(sel(0, 2), "2200"); own.fill('.ca-c[data-i="0"][data-j="2"]', "300")
            ok("exam_checkbox_default_off", not own.is_checked("#ca-exam"))
            own.check("#ca-exam"); own.click("#cas"); own.wait_for_selector(".ca-ed"); own.click(".ca-tg"); own.wait_for_function("document.body.innerText.includes('منشورة للجميع')")
            ok("exam_chip_in_list", own.locator("td .chip.gold").count() == 1)
            tr.goto(base + "/#/tests"); tr.reload(); tr.wait_for_selector(".card")
            ok("trainee_exam_pool_has_it", tr.evaluate("examCases('trade').some(c=>c.custom&&c.in_exam)") and tr.evaluate("DATA.trade.cases.length")==77)
            own.click(".ca-ed"); own.wait_for_selector("#ca-exam"); own.uncheck("#ca-exam"); own.click("#cas"); own.wait_for_selector(".ca-ed"); own.wait_for_function("document.querySelectorAll('td .chip.gold').length===0")
            tr.reload(); tr.wait_for_selector(".card"); ok("uncheck_removes_from_pool", not tr.evaluate("examCases('trade').some(c=>c.custom)"))
            ok("no_page_errors", not errs)
            br.close()
    finally:
        srv.terminate()
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v], "errs": []}, ensure_ascii=False))
if __name__ == "__main__": main()
