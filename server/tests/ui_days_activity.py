"""أيام ERP لنشاط غير التجارة: المالك ينشئ يومًا لنشاط الفنادق، والمتدرب يراه في شركة فنادق لا في شركة تجارة."""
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
    errs = []
    try:
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            def login(pg, email):
                pg.goto(base + "/"); pg.evaluate("localStorage.clear();sessionStorage.clear()")
                pg.goto(base + "/#/erp/backend"); pg.wait_for_selector("#b-login")
                pg.fill("#b-email", email); pg.fill("#b-name", "م"); pg.fill("#b-pw", "password123"); pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            own = br.new_page(viewport={"width": 1366, "height": 1100}); own.on("pageerror", lambda e: errs.append(str(e)))
            tr = br.new_page(viewport={"width": 1366, "height": 900}); tr.on("pageerror", lambda e: errs.append("t:" + str(e)))
            login(own, "owner@x.com"); login(tr, "trainee@x.com")
            own.goto(base + "/#/cases-admin"); own.wait_for_selector("#tab-days"); own.click("#tab-days"); own.wait_for_selector("#dyn"); own.click("#dyn"); own.wait_for_selector("#dy-act")
            own.select_option("#dy-act", "hotel")
            own.fill("#dy-ti", "يوم الفندق الأول"); own.fill("#dy-st", "استقبلنا نزلاء وحصّلنا إيراد غرف نقدًا"); own.fill('.dy-tx[data-i="0"]', "سجّل إيراد الغرف النقدي")
            opts = own.evaluate("[...document.querySelectorAll('.dy-rf[data-i=\"0\"] option')].map(o=>o.value)")
            ok("refs_come_from_hotel_only", "HT-01" in opts and "C-S-01" not in opts)
            own.select_option('.dy-rf[data-i="0"]', "HT-01")
            ok("preview_uses_hotel_chart", "2210" in own.inner_text("#dy-prev") and "ضريبة بلدية" in own.inner_text("#dy-prev"))
            own.click("#dysp"); own.wait_for_selector("#dyn"); ok("listed_with_activity", "UD-001" in own.inner_text("#app") and "فنادق" in own.inner_text("#app"))
            # المتدرب: شركة فنادق
            tr.select_option("#b-act", "hotel"); tr.click("#b-new"); tr.wait_for_selector("#b-on"); tr.check("#b-on"); tr.wait_for_selector("a.chip.ok")
            tr.goto(base + "/#/erp/cases"); tr.reload(); tr.wait_for_selector("#erpmain"); tr.wait_for_function("Array.isArray(ERP.cdays)&&ERP.cdays.length>0")
            tr.wait_for_function("document.querySelector('#erpmain').innerText.includes('يوم الفندق الأول')")
            ok("hotel_company_sees_hotel_day", True)
            ok("hotel_company_hides_trade_days", tr.evaluate("days().map(d=>d.id).join()")=="UD-001" and "T01" not in tr.inner_text("#erpmain"))
            # شركة تجارة: لا ترى يوم الفندق
            tr.goto(base + "/#/erp/backend"); tr.wait_for_selector("#b-new"); tr.select_option("#b-act", "trade"); tr.click("#b-new"); tr.wait_for_function("document.querySelectorAll('#b-cid option').length===2"); tr.wait_for_function("API.cfg().act==='trade'")
            tr.goto(base + "/#/erp/cases"); tr.reload(); tr.wait_for_selector("#erpmain"); tr.wait_for_function("Array.isArray(ERP.cdays)&&ERP.cdays.length>0")
            ok("trade_company_hides_hotel_day", "يوم الفندق الأول" not in tr.inner_text("#erpmain") and tr.evaluate("days().length")==17)
            ok("no_js_errors", not errs)
            br.close()
    finally: srv.terminate()
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v], "errs": errs}, ensure_ascii=False))
main()
