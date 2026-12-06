"""إدارة الحالات: ظهورها للأدمن فقط، إنشاء/تعديل/إيقاف حالة قيود، ورؤية المتدرب لها دون المساس بالحالات الثابتة."""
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
            def login(pg, email, reg=True):
                pg.goto(base + "/"); pg.evaluate("localStorage.clear();sessionStorage.clear()")
                pg.goto(base + "/#/erp/backend"); pg.wait_for_selector("#b-login")
                pg.fill("#b-email", email); pg.fill("#b-name", "م"); pg.fill("#b-pw", "password123")
                if reg: pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg")
                pg.click("#b-login"); pg.wait_for_selector("#b-new")
            own = br.new_page(viewport={"width": 1366, "height": 1000}); errs = []; own.on("pageerror", lambda e: errs.append(str(e)))
            tr = br.new_page(viewport={"width": 1366, "height": 900}); tr.on("pageerror", lambda e: errs.append("t:" + str(e)))
            login(own, "owner@x.com"); login(tr, "trainee@x.com")
            own.wait_for_function("[...document.querySelectorAll('#nav a, #who a')].some(a=>a.textContent.includes('إدارة الحالات'))")
            ok("owner_sees_admin_nav", True)
            ok("trainee_does_not_see_admin_nav", not tr.evaluate("[...document.querySelectorAll('#nav a, #who a')].some(a=>a.textContent.includes('إدارة الحالات'))"))
            tr.goto(base + "/#/cases-admin"); tr.wait_for_selector("#app .msg.bad")
            ok("trainee_blocked_by_server", "لمدير المنصة" in tr.inner_text("#app"))
            own.goto(base + "/#/cases-admin"); own.wait_for_selector("#can"); own.click("#can"); own.wait_for_selector("#ca-sit")
            own.fill("#ca-sit", "بيع آجل لعميل بمبلغ 2,000 + ضريبة 300"); own.fill("#ca-scr", "فاتورة مبيعات"); own.fill("#ca-exp", "ذمم مدينة مقابل مبيعات وضريبة")
            sel = lambda i, j: f'.ca-a[data-i="{i}"][data-j="{j}"]'
            own.select_option(sel(0, 0), "1200"); own.fill('.ca-d[data-i="0"][data-j="0"]', "2300")
            own.select_option(sel(0, 1), "4100"); own.fill('.ca-c[data-i="0"][data-j="1"]', "2000")
            ok("unbalanced_flagged_live", "غير متوازن" in own.inner_text(".ca-bal"))
            own.click("#cas"); own.wait_for_selector("#cam .msg.bad"); ok("server_rejects_unbalanced", "متوازن" in own.inner_text("#cam"))
            own.click('.ca-al[data-i="0"]'); own.select_option(sel(0, 2), "2200"); own.fill('.ca-c[data-i="0"][data-j="2"]', "300")
            ok("balanced_flagged_live", "متوازن · 2,300" in own.inner_text(".ca-bal").replace("٬", ","))
            prev = own.inner_text("#ca-prev")
            ok("preview_shows_nature_and_effect", "أصول" in prev and "إيرادات" in prev and "خصوم" in prev and "صافي الربح +2" in prev.replace(",", ""))
            own.screenshot(path="docs/ui_forms/admin_case_form.png")
            own.click("#cas"); own.wait_for_selector("#can")
            ok("created_and_listed", "U-TRA-001" in own.inner_text("#app"))
            ok("saved_as_draft", "مسودة" in own.inner_text("#app"))
            tr.goto(base + "/#/practice/trade"); tr.reload(); tr.wait_for_selector(".item"); tr.wait_for_function("DATA.trade.custom!==undefined")
            ok("draft_hidden_from_trainee", tr.evaluate("DATA.trade.custom.length")==0)
            own.click(".ca-tg"); own.wait_for_function("document.body.innerText.includes('منشورة للجميع')")
            ok("publish_button_works", True)
            # المتدرب يرى الحالة بوسم «مخصصة» ويعمل عليها دون أن تتغير أرقام الـ77
            tr.goto(base + "/"); tr.evaluate("location.reload()"); tr.goto(base + "/#/practice/trade"); tr.wait_for_selector(".item")
            tr.wait_for_function("document.body.innerText.includes('U-TRA-001')")
            ok("trainee_sees_custom_case_with_chip", tr.evaluate("[...document.querySelectorAll('.item')].some(b=>b.innerText.includes('U-TRA-001')&&b.innerText.includes('مخصصة'))"))
            ok("fixed_cases_still_77", tr.evaluate("DATA.trade.cases.length")==77 and tr.evaluate("DATA.trade.cases.every(c=>!c.custom)"))
            ok("custom_in_separate_list", tr.evaluate("DATA.trade.custom.length")==1)
            tr.click('.item:has-text("U-TRA-001")'); tr.wait_for_selector("#case .sit")
            ok("case_opens_with_situation", "2,000" in tr.inner_text("#case"))
            ok("landing_counts_unchanged_226", tr.evaluate("totalCases()")==226)
            # إيقاف الحالة تُخفيها عن المتدرب
            own.goto(base + "/#/cases-admin"); own.wait_for_selector(".ca-tg"); own.click(".ca-tg"); own.wait_for_function("document.body.innerText.includes('مسودة')")
            ok("disabled_listed_for_admin", True)
            tr.reload(); tr.wait_for_selector(".item"); tr.wait_for_function("DATA.trade.custom!==undefined")
            ok("disabled_hidden_from_trainee", tr.evaluate("DATA.trade.custom.length")==0)
            # تعديل
            own.reload(); own.wait_for_selector(".ca-ed"); own.click(".ca-ed"); own.wait_for_selector("#ca-sit")
            own.fill("#ca-sit", "بيع آجل (معدّل)"); own.click("#cas"); own.wait_for_selector("#can")
            ok("edit_saved", "معدّل" in own.inner_text("#app") and "U-TRA-001" in own.inner_text("#app"))
            own.screenshot(path="docs/ui_forms/admin_cases_list.png")
            ok("no_js_errors", not errs)
    finally: srv.terminate()
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v], "errs": errs}, ensure_ascii=False))
main()
