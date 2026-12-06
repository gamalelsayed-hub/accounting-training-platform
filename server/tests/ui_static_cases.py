"""شاشة «الحالات الثابتة»: تعديل حالة ثابتة (مسودة ثم نشر)، ظهور النص المعدّل للمتدرب، استرجاع الأصل، واعتماد حالة مفترضة."""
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
            own = br.new_page(viewport={"width": 1366, "height": 1000}); own.on("pageerror", lambda e: errs.append(str(e)))
            tr = br.new_page(viewport={"width": 1366, "height": 900}); tr.on("pageerror", lambda e: errs.append("t:" + str(e)))
            login(own, "owner@x.com"); login(tr, "trainee@x.com")
            own.goto(base + "/#/cases-admin"); own.wait_for_selector("#tab-static"); own.click("#tab-static"); own.wait_for_selector(".sf-ed")
            ok("static_tab_lists_cases", own.locator(".sf-ed").count() > 20 and "C-S-01" in own.inner_text("#app"))
            ok("approvals_section_lists_16", own.locator(".sf-ap").count() == 16 and own.inner_text("#app").count("معتمدة") >= 16)
            own.fill("#sf-q", "C-S-01"); own.press("#sf-q", "Enter"); own.wait_for_function("document.querySelectorAll('.sf-ed').length<5")
            own.click('.sf-ed[data-c="C-S-01"]'); own.wait_for_selector("#ca-sit")
            ok("form_prefilled_from_original", "1,000" in own.input_value("#ca-sit") and own.input_value("#ca-act") == "trade" and own.is_disabled("#ca-act"))
            own.fill("#ca-sit", "بيع آجل لعميل بمبلغ 2,000 + ضريبة 300")
            own.fill('.ca-d[data-i="0"][data-j="0"]', "2300"); own.fill('.ca-c[data-i="0"][data-j="1"]', "2000"); own.fill('.ca-c[data-i="0"][data-j="2"]', "300")
            own.click("#cas"); own.wait_for_selector(".sf-tg")
            ok("saved_as_draft", "مسودة تعديل" in own.inner_text("#app"))
            tr.goto(base + "/#/practice/trade"); tr.reload(); tr.wait_for_selector(".item")
            ok("draft_hidden_from_trainee", "1,000" in tr.evaluate("DATA.trade.cases.find(c=>c.code==='C-S-01').situation"))
            own.click(".sf-tg"); own.wait_for_function("document.body.innerText.includes('معدّلة ومنشورة')")
            tr.reload(); tr.wait_for_selector(".item"); tr.wait_for_function("DATA.trade.cases.find(c=>c.code==='C-S-01').situation.includes('2,000')")
            ok("published_edit_reaches_trainee", True)
            ok("count_still_77_and_226", tr.evaluate("DATA.trade.cases.length")==77 and tr.evaluate("totalCases()")==226)
            own.screenshot(path="docs/ui_forms/admin_static_cases.png")
            own.on("dialog", lambda d: d.accept())
            own.click(".sf-rv"); own.wait_for_function("!document.body.innerText.includes('معدّلة ومنشورة')")
            tr.reload(); tr.wait_for_selector(".item"); tr.wait_for_function("DATA.trade.cases.find(c=>c.code==='C-S-01').situation.includes('1,000')")
            ok("revert_restores_original", True)
            own.fill("#sf-q", ""); own.press("#sf-q", "Enter"); own.wait_for_selector(".sf-ap")
            own.click('.sf-ap[data-c="TR-02"]'); own.wait_for_function("document.querySelectorAll('.sf-ap')[1] && [...document.querySelectorAll('.sf-ap')].filter(b=>b.textContent.includes('اعتماد')&&!b.textContent.includes('إلغاء')).length===1")
            ok("approval_toggled", own.locator(".sf-ap", has_text="إلغاء الاعتماد").count() == 15)
            ok("no_page_errors", not errs)
            br.close()
    finally:
        srv.terminate()
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v], "errs": []}, ensure_ascii=False))
if __name__ == "__main__": main()
