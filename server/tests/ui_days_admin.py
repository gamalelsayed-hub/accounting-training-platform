"""أيام ERP للمالك من الواجهة: إنشاء مسودة، نشر، ظهورها للمتدرب (بلا حساب وبحساب)، واجتياز التحقق المحلي بقيودها."""
import json, os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import free_port, ROOT
R = {}
def ok(n, c): R[n] = bool(c)
CHK = r"""() => { const day = days().find(d => d.id === "UD-001"); P.erp = {}; const p = eP(), m = eM(); p.docs = []; p.n = {};
  const mk = (lines, k) => { const d = {type:"journal-entry", date:day.date, tax:m.tax, status:"submitted", case:day.id, rows:lines.map(l => ({a:l.a, d:(l.d||0)*k, c:(l.c||0)*k}))};
    p.n[d.type] = (p.n[d.type]||0)+1; d.name = DT[d.type].px+"-"+String(p.n[d.type]).padStart(4,"0"); d.gl = genGL(d); p.docs.push(d); };
  const out = {codes: day.codes, own: day.own.length, empty: checkDay(day).ok};
  mk(DATA.trade.cases.find(x => x.code === "C-S-01").entries[0], 1); out.partial = checkDay(day).glOk;
  mk(day.own[0], 1); out.full = checkDay(day).ok; return out; }"""
def main():
    port = free_port(); db = dbh.new_target(); base = f"http://127.0.0.1:{port}"
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env={**os.environ, "ATP_SERVE": "1", "ATP_DB": db, "ATP_OWNER_EMAIL": "owner@x.com"})
    try:
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); errs = []
            def login(pg, email):
                pg.goto(base + "/"); pg.evaluate("localStorage.clear()"); pg.goto(base + "/#/erp/backend"); pg.wait_for_selector("#b-login")
                pg.fill("#b-email", email); pg.fill("#b-name", "م"); pg.fill("#b-pw", "password123"); pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            own = br.new_page(viewport={"width": 1366, "height": 1100}); own.on("pageerror", lambda e: errs.append(str(e)))
            tr = br.new_page(); tr.on("pageerror", lambda e: errs.append("t:" + str(e)))
            login(own, "owner@x.com")
            own.wait_for_function("[...document.querySelectorAll('#nav a, #who a')].some(a=>a.textContent.includes('إدارة الحالات'))")
            own.goto(base + "/#/cases-admin"); own.wait_for_selector("#tab-days"); own.click("#tab-days"); own.wait_for_selector("#dyn"); own.click("#dyn"); own.wait_for_selector("#dy-ti")
            own.fill("#dy-ti", "يوم المالك: مبيعات ومصروف"); own.fill("#dy-st", "بعنا آجلًا ودفعنا عمولة بنكية"); own.fill("#dy-at", "العميل: س\nالمبلغ: 1,000")
            own.fill('.dy-tx[data-i="0"]', "سجّل البيع الآجل"); own.select_option('.dy-rf[data-i="0"]', "C-S-01")
            own.click("#dyt"); own.wait_for_selector('.dy-tx[data-i="1"]'); own.fill('.dy-tx[data-i="1"]', "سجّل عمولة بنكية 300")
            own.select_option('.dy-a[data-i="1"][data-j="0"]', "5600"); own.fill('.dy-d[data-i="1"][data-j="0"]', "300"); own.select_option('.dy-a[data-i="1"][data-j="1"]', "1110"); own.fill('.dy-c[data-i="1"][data-j="1"]', "300")
            ok("balance_shown", "متوازن" in own.inner_text(".dy-bal"))
            ok("preview_has_all_accounts", all(a in own.inner_text("#dy-prev") for a in ("1200", "4100", "2200", "5600", "1110")))
            own.screenshot(path="docs/ui_forms/admin_day_form.png")
            own.click("#dys"); own.wait_for_selector("#dyn"); ok("saved_as_draft", "UD-001" in own.inner_text("#app") and "مسودة" in own.inner_text("#app"))
            tr.goto(base + "/#/erp/cases"); tr.wait_for_selector("#erpmain"); tr.wait_for_function("Array.isArray(ERP.cdays)")
            ok("draft_hidden", "يوم المالك" not in tr.inner_text("#erpmain"))
            own.click(".dy-tg"); own.wait_for_function("document.body.innerText.includes('منشور للجميع')")
            tr.reload(); tr.wait_for_selector("#erpmain"); tr.wait_for_function("Array.isArray(ERP.cdays)&&ERP.cdays.length>0")
            tr.wait_for_function("document.querySelector('#erpmain')&&document.querySelector('#erpmain').innerText.includes('يوم المالك')"); ok("published_visible_to_anonymous", "يوم المالك" in tr.inner_text("#erpmain"))
            ok("old_days_unchanged", tr.evaluate("ERP.days.length")==17)
            o = tr.evaluate(CHK); ok("own_task_present", o["codes"] == ["C-S-01"] and o["own"] == 1)
            ok("local_check_fails_empty_and_partial", o["empty"] is False and o["partial"] is False); ok("local_check_passes_full", o["full"] is True)
            tr.goto(base + "/#/erp/file/UD-001"); tr.wait_for_selector("#erpmain"); ok("file_opens_with_story", "بعنا آجلًا" in tr.inner_text("#erpmain") and "العميل: س" in tr.inner_text("#erpmain"))
            own.click(".dy-ed"); own.wait_for_selector("#dy-ti"); own.fill("#dy-ti", "يوم معدّل"); own.click("#dys"); own.wait_for_selector("#dyn"); ok("edit_saved", "يوم معدّل" in own.inner_text("#app"))
            own.click("#dyn"); own.wait_for_selector("#dy-ti"); own.fill("#dy-ti", "x"); own.click("#dys"); own.wait_for_selector("#dym .msg.bad"); ok("server_error_shown", True)
            ok("no_js_errors", not errs)
    finally: srv.terminate()
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v], "errs": errs}, ensure_ascii=False))
main()
