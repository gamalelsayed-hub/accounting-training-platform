"""رحلة التعلّم: خريطة بثلاث مراحل، شريط أين أنت، خطوة تالية تتغير بالتقدم، والتوصية غير إلزامية."""
import json, os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests.parity_t01_t07 import free_port, ROOT
R = {}
def ok(n, c): R[n] = bool(c)
def main():
    port = free_port(); db = "/tmp/jr.db"
    if os.path.exists(db): os.remove(db)
    subprocess.run([sys.executable, "web/src/build.py"], cwd=ROOT, check=True, capture_output=True)
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env={**os.environ, "ATP_SERVE": "1", "ATP_DB": db})
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); pg = br.new_page(viewport={"width": 1366, "height": 1000}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base + "/"); pg.evaluate("localStorage.clear()"); pg.goto(base + "/#/journey"); pg.wait_for_selector(".stage")
            t = pg.inner_text("#app")
            ok("three_stages", pg.locator(".stage").count() == 3 and all(x in t for x in ("افهم القيد", "طبّق في النظام", "اختبر نفسك")))
            ok("says_order_is_recommendation", "توصية" in t and "في أي وقت" in t)
            ok("nav_numbered_and_has_journey", pg.evaluate("[...document.querySelectorAll('#nav a, #who a')].map(a=>a.textContent).join('|')") .count("٣ · الاختبارات") == 1 and "رحلة التعلّم" in pg.text_content("#nav"))
            ok("next_step_starts_with_case", "تابع المرحلة ١" in t and pg.locator(".next a.btn").get_attribute("href").startswith("#/practice/trade/"))
            ok("progress_zero", "0 من 226" in t or "0 من 22" in t)
            pg.screenshot(path="docs/ui_forms/journey_start.png")
            # ملاحظة: التقدّم يتغير بإنجاز الحالات (تعديل الحالة مباشرة لاختبار منطق «الخطوة التالية»)
            pg.evaluate("()=>{const s=st('trade');DATA.trade.cases.slice(0,10).forEach(c=>s.done[c.code]=1);saveP();vJourney()}")
            t = pg.inner_text("#app"); ok("after_10_cases_suggests_erp_day", "جرّب يوم عمل" in t and pg.locator(".next a.btn").get_attribute("href").startswith("#/erp/file/"))
            ok("progress_updates", "10 من 226" in t)
            pg.evaluate("()=>{days().slice(0,3).forEach(d=>eP().done[d.id]=1);saveP();vJourney()}")
            ok("after_3_days_suggests_tests", "اختبر نفسك" in pg.inner_text(".next") and pg.locator(".next a.btn").get_attribute("href") == "#/tests")
            # شريط المراحل في كل مرحلة
            pg.goto(base + "/#/practice"); pg.wait_for_selector(".stagebar"); ok("practice_has_bar_stage1", "افهم القيد" in pg.inner_text(".stagebar a.on") and "المرحلة ١" in pg.inner_text("#app"))
            pg.goto(base + "/#/erp/cases"); pg.wait_for_selector(".stagebar"); ok("erp_has_bar_stage2", "طبّق في النظام" in pg.inner_text(".stagebar a.on"))
            pg.goto(base + "/#/tests"); pg.wait_for_selector(".stagebar"); ok("tests_has_bar_stage3", "اختبر نفسك" in pg.inner_text(".stagebar a.on"))
            # التوصية غير إلزامية: كل المراحل تُفتح مباشرة
            pg.evaluate("localStorage.clear()"); pg.goto(base + "/#/erp/cases"); pg.reload(); pg.wait_for_selector(".folder")
            ok("stage2_open_without_stage1", pg.locator(".folder").count() >= 17)
            # تمهيد الحالة
            pg.goto(base + "/#/practice/trade/C-S-01"); pg.wait_for_selector(".howto"); pg.click(".howto summary"); ok("howto_hint_shown", "مدين" in pg.inner_text(".howto") and "تحقق" in pg.inner_text(".howto"))
            pg.goto(base + "/#/journey"); pg.wait_for_selector(".stagebar") if False else None
            ok("no_js_errors", not errs)
    finally: srv.terminate()
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v], "errs": errs}, ensure_ascii=False))
main()
