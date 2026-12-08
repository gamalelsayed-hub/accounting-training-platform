"""الصفحات القانونية والنصوص الصادقة: ثلاث صفحات تفتح من التذييل، لا عبارة «تجريبي» في الأسعار، ولا ادعاء دفع إلكتروني."""
import os, subprocess, sys, time, urllib.request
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
            pg = br.new_context(viewport={"width": 1280, "height": 900}).new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base + "/#/"); pg.wait_for_selector(".ft-col")
            ok("footer_links", pg.locator("footer a[href='#/privacy']").count() == 1 and pg.locator("footer a[href='#/terms']").count() == 1 and pg.locator("footer a[href='#/subscription']").count() == 1)
            for k, t in (("privacy", "سياسة الخصوصية"), ("terms", "شروط الاستخدام"), ("subscription", "سياسة الاشتراك والإلغاء")):
                pg.goto(base + f"/#/{k}"); pg.wait_for_selector("h1"); ok("page_" + k, t in pg.inner_text("h1") and len(pg.inner_text("#app")) > 200)
            pg.goto(base + "/#/plans"); pg.wait_for_selector(".num")
            txt = pg.inner_text("#app")
            ok("plans_no_trial_word", "تجريبي" not in txt and "تجريبية" not in txt)
            ok("plans_states_no_online_payment", "لا يوجد دفع إلكتروني" in txt)
            pg.goto(base + "/#/courses"); pg.wait_for_selector("h1")
            ok("courses_no_trial_prices_chip", "تجريبية" not in pg.inner_text("#app"))
            ok("no_page_errors", not errs)
    finally:
        srv.terminate(); dbh.drop_target(db)
    bad = [k for k, v in R.items() if not v]
    print(f"{len(R)-len(bad)}/{len(R)} ok", *(["FAIL: " + ",".join(bad)] if bad else []))
    sys.exit(1 if bad else 0)
if __name__ == "__main__": main()
