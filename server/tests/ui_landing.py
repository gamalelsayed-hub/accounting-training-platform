# -*- coding: utf-8 -*-
"""المرحلة 9 (واجهة): الصفحة التسويقية. التشغيل: python3 -m server.tests.ui_landing"""
import json, os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import free_port, ROOT

OUT = os.path.join(ROOT, "docs", "ui_landing"); R = {}


def ok(n, c): R[n] = bool(c)


def main():
    os.makedirs(OUT, exist_ok=True)
    port = free_port(); db = dbh.new_target(); base = f"http://127.0.0.1:{port}"
    subprocess.run([sys.executable, "web/src/build.py"], cwd=ROOT, check=True, capture_output=True)
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env={**os.environ, "ATP_SERVE": "1", "ATP_DB": db})
    errs = []
    try:
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            ctx = br.new_context(viewport={"width": 1366, "height": 800}); pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base + "/"); pg.evaluate("localStorage.clear()"); pg.goto(base + "/#/"); pg.wait_for_selector(".lp .hero h1")
            ok("hero_present", "نظام شركة كامل" in pg.inner_text(".lp .hero h1"))
            ok("shapes_and_canvas", pg.locator(".shp").count() == 4 and pg.locator("#fx").count() == 1)
            # الأرقام من المحتوى الفعلي
            real = pg.evaluate("[totalCases(),Object.keys(DATA).length,CONTENT.courses.length,3].map(n=>fmt(n))")
            pg.wait_for_function("r=>JSON.stringify([...document.querySelectorAll('.stats b')].map(b=>b.textContent))===JSON.stringify(r)", arg=real, timeout=4000)
            ok("stats_match_real_data", pg.evaluate("[...document.querySelectorAll('.stats b')].map(b=>b.textContent)") == real)
            ok("ledger_from_real_case", pg.locator(".ledger tr").count() >= 3)
            # التمرير يُظهر الأقسام
            pg.evaluate("window.scrollTo(0,document.body.scrollHeight)"); pg.wait_for_timeout(1200)
            ok("sections_revealed_on_scroll", pg.evaluate("document.querySelectorAll('.rv-p:not(.in)').length===0"))
            ok("feature_cards_6", pg.locator(".lp-ft").count() == 6)
            ok("activities_8_with_honest_status", pg.locator(".lp-body .act").count() == 8 and pg.locator(".lp-body .act.on").count() == 1 and "قيد التجهيز" in pg.inner_text(".lp-body .act.off >> nth=0"))
            ok("no_fake_claims", not any(w in pg.inner_text("body") for w in ("آلاف المشتركين", "عميل سعيد", "★")))
            pg.locator(".lp-faq details >> nth=0").locator("summary").click(); ok("faq_opens", pg.evaluate("document.querySelector('.lp-faq details').open"))
            pg.evaluate("window.scrollTo(0,0)"); pg.wait_for_timeout(400); pg.screenshot(path=f"{OUT}/01_hero.png")
            pg.screenshot(path=f"{OUT}/02_full.png", full_page=True)
            # الروابط
            pg.click("#lp-go"); pg.wait_for_selector("#st-courses"); ok("cta_goes_to_start", pg.evaluate("location.hash")=="#/start")
            pg.goto(base + "/#/"); pg.wait_for_selector("#lp-see"); pg.click("#lp-see"); pg.wait_for_selector(".sys-app"); ok("see_system_opens", True)
            pg.goto(base + "/#/"); pg.wait_for_selector(".lp .hero h1"); pg.click('#nav .dd-b >> nth=0'); pg.click('#nav a[href="#/courses"]'); pg.wait_for_function("location.hash==='#/courses'"); ok("nav_still_works", True)
            # تقليل الحركة
            rc = br.new_context(viewport={"width": 1366, "height": 800}, reduced_motion="reduce"); rp = rc.new_page(); rp.goto(base + "/#/"); rp.wait_for_selector(".lp .hero h1")
            ok("reduced_motion_content_visible", rp.evaluate("document.querySelectorAll('.rv-p').length===0") and rp.evaluate("getComputedStyle(document.querySelector('.shp')).animationName==='none'"))
            # الجوال
            for w in (360, 390, 768):
                mc = br.new_context(viewport={"width": w, "height": 800}); mp = mc.new_page(); mp.on("pageerror", lambda e: errs.append(str(e)))
                mp.goto(base + "/#/"); mp.wait_for_selector(".lp .hero h1"); mp.evaluate("window.scrollTo(0,document.body.scrollHeight)"); mp.wait_for_timeout(800)
                ok(f"no_overflow_{w}", mp.evaluate("document.documentElement.scrollWidth<=window.innerWidth+1"))
                if w == 390: mp.evaluate("window.scrollTo(0,0)"); mp.wait_for_timeout(300); mp.screenshot(path=f"{OUT}/03_mobile.png")
            ok("no_page_errors", not errs)
            br.close()
    finally:
        srv.terminate()
    json.dump(R, open(os.path.join(ROOT, "docs", "ui_landing.json"), "w"), ensure_ascii=False, indent=1)
    bad = [k for k, v in R.items() if not v]
    print(f"{len(R) - len(bad)}/{len(R)} ok"); [print("FAIL", k) for k in bad]; print("errs", errs)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
