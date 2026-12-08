"""شريط خطوات الدرس ومدة الدورة: يظهر في بطاقة الدورة وصفحتها، وصفحة الدرس تعرض خطواتها وتُظهر الخطوة التالية، والاسم موحّد."""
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
            pg.goto(base + "/#/courses"); pg.wait_for_selector("a.card")
            t = pg.inner_text("#app")
            ok("card_shows_duration", "دقيقة" in t or " س" in t)
            ok("brand_unified", "أكاديمية جمال إتقان" in pg.inner_text("#brand") and pg.title() == "أكاديمية جمال إتقان")
            pg.goto(base + "/#/course/f0"); pg.wait_for_selector("h1")
            ok("course_total_duration", "المدة الإجمالية" in pg.inner_text("#app"))
            pg.goto(base + "/#/lesson/f0/f0-1"); pg.wait_for_selector("h1")
            t = pg.inner_text("#app")
            ok("steps_strip", "طبّق الحالات" in t and "أنهِ الدرس" in t and "الخطوة التالية" in t)
            pg.click("#fin")
            pg.wait_for_selector("#fin")
            ok("steps_done_after_finish", "✓ أنهِ الدرس" in pg.inner_text("#app"))
            ok("no_page_errors", not errs)
    finally:
        srv.terminate(); dbh.drop_target(db)
    bad = [k for k, v in R.items() if not v]
    print(f"{len(R)-len(bad)}/{len(R)} ok", *(["FAIL: " + ",".join(bad)] if bad else []))
    sys.exit(1 if bad else 0)
if __name__ == "__main__": main()
