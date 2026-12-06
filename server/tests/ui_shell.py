# -*- coding: utf-8 -*-
"""اختبار هيكل النظام: القائمة الجانبية، البحث العام، الصفحة الرئيسية، القوائم (بحث/فرز/فلاتر)، الثيم، الجوال، ولقطات الشاشة.
التشغيل: python3 -m server.tests.ui_shell   (يحتاج playwright وChrome)"""
import json, os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import free_port, ROOT

OUT = os.path.join(ROOT, "docs", "ui_shell"); R = {}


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
            pg = br.new_page(viewport={"width": 1366, "height": 800}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base + "/"); pg.evaluate("localStorage.clear()")
            pg.goto(base + "/#/erp/backend"); pg.wait_for_selector("#b-login")
            pg.fill("#b-email", "shell@x.com"); pg.fill("#b-name", "متدرب"); pg.fill("#b-pw", "password123")
            pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            pg.click("#b-new"); pg.wait_for_selector("#b-on"); pg.check("#b-on"); pg.wait_for_selector("a.chip.ok")
            go = lambda h: pg.goto(base + "/#/erp/" + h)
            # أوامر بيع بأطراف وتواريخ مختلفة لاختبار القائمة
            for party, item, q, r, d in (("c1", "i1", "50", "20", "2026-01-05"), ("c2", "i1", "10", "21", "2026-01-09"), ("c1", "i2", "5", "300", "2026-01-12")):
                go("bd/sales-orders/new"); pg.wait_for_selector("#bf-party"); pg.select_option("#bf-party", party)
                pg.select_option('.bl-i[data-i="0"]', item); pg.fill('.bl-q[data-i="0"]', q); pg.fill('.bl-r[data-i="0"]', r); pg.fill("#bf-date", d)
                pg.click("#bf-go"); pg.wait_for_function("/bd\\/sales-orders\\/\\d+$/.test(location.hash)&&!!document.querySelector('#erpmain .card p')")
            # الهيكل
            go("home"); pg.wait_for_selector(".kp2")
            ok("shell_visible_full_width", pg.evaluate("document.querySelector('.sys-app').getBoundingClientRect().width") >= 1360)
            ok("marketing_header_hidden", pg.evaluate("getComputedStyle(document.querySelector('header.top')).display") == "none")
            ok("sidebar_modules", pg.locator(".sys-sb .grp").count() == 4)
            ok("dashboard_counts_from_server", "3" in pg.inner_text('.kp2 a[href="#/erp/bd/sales-orders"]'))
            ok("consistency_chip", "متناسقة" in pg.inner_text("#erpmain"))
            pg.screenshot(path=os.path.join(OUT, "01_home_dark.png"))
            # البحث العام
            pg.keyboard.press("Control+k"); pg.wait_for_selector("#cmdk.on"); pg.fill("#cmd-q", "ميزان"); pg.keyboard.press("Enter")
            pg.wait_for_function("location.hash==='#/erp/tb'"); ok("command_palette_navigates", True)
            pg.keyboard.press("Control+k"); pg.fill("#cmd-q", "جديد: أمر بيع"); pg.screenshot(path=os.path.join(OUT, "02_palette.png")); pg.keyboard.press("Escape")
            ok("palette_escape", pg.evaluate("!document.querySelector('#cmdk.on')"))
            # القائمة: بحث وفلاتر وفرز
            go("bd/sales-orders"); pg.wait_for_selector("#ls-t tbody tr[data-h]")
            ok("list_shows_all", pg.locator("#ls-t tbody tr[data-h]").count() == 3 and "3 من 3" in pg.inner_text("#ls-c"))
            pg.fill("#ls-q", "الأفق"); ok("list_search_by_party", pg.locator("#ls-t tbody tr[data-h]").count() == 1 and "1 من 1" in pg.inner_text("#ls-c"))
            pg.click("#ls-x"); pg.fill("#ls-d1", "2026-01-08"); ok("list_date_filter", pg.locator("#ls-t tbody tr[data-h]").count() == 2)
            pg.click("#ls-x"); pg.select_option("#ls-s", "cancelled"); ok("list_status_filter_empty", pg.locator("#ls-t tbody tr[data-h]").count() == 0 and "لا نتائج" in pg.inner_text("#ls-t"))
            pg.click("#ls-x"); pg.click('#ls-t th[data-c="2"]'); first = pg.inner_text("#ls-t tbody tr >> nth=0"); pg.click('#ls-t th[data-c="2"]')
            ok("list_sort_toggles", first != pg.inner_text("#ls-t tbody tr >> nth=0"))
            pg.screenshot(path=os.path.join(OUT, "03_list.png"))
            pg.click("#ls-t tbody tr[data-h] >> nth=0"); pg.wait_for_selector("#bc"); ok("row_click_opens_document", "أمر بيع" in pg.inner_text("#erpmain") and pg.locator(".stats").count() == 1)
            pg.screenshot(path=os.path.join(OUT, "04_document.png"))
            # الثيم
            pg.click("#th-t"); ok("theme_toggle_light", pg.get_attribute("body", "data-sys") == "light")
            pg.screenshot(path=os.path.join(OUT, "05_document_light.png")); pg.click("#th-t")
            ok("theme_persists_after_reload", (pg.reload(), pg.wait_for_selector(".sys-app"), pg.get_attribute("body", "data-sys"))[2] == "dark")
            # ملء الشاشة: الزر موجود
            ok("fullscreen_button", pg.locator("#fs-t").count() == 1)
            # خروج من النظام يعيد الواجهة العامة
            pg.goto(base + "/#/courses"); pg.wait_for_selector(".nav .dd-b"); ok("leaving_system_restores_site", pg.evaluate("getComputedStyle(document.querySelector('header.top')).display") != "none" and pg.evaluate("!document.body.classList.contains('sys')"))
            # المحرك المحلي (بدون خلفية): نفس الهيكل بلا أخطاء
            L = br.new_page(viewport={"width": 1366, "height": 800}); L.on("pageerror", lambda e: errs.append("L:" + str(e)))
            L.goto(base + "/"); L.evaluate("localStorage.clear()"); L.goto(base + "/#/erp/home"); L.wait_for_selector(".kp2")
            ok("local_home_counts", L.locator(".kp2 a").count() == 10 and "محلي" in L.inner_text(".sys-top"))
            L.goto(base + "/#/erp/sales-order"); L.wait_for_selector("#ls-t"); ok("local_list_renders_empty", "لا توجد مستندات" in L.inner_text("#ls-t"))
            L.goto(base + "/#/erp/cases"); L.wait_for_selector(".folder"); ok("local_cases_inside_shell", L.locator(".sys-sb").count() == 1)
            L.goto(base + "/#/erp/sales-order/new"); L.wait_for_selector("#frm"); ok("local_form_renders", True)
            L.close()
            # الجوال
            m = br.new_page(viewport={"width": 390, "height": 800}); m.on("pageerror", lambda e: errs.append("m:" + str(e)))
            m.goto(base + "/"); m.evaluate("localStorage.clear()"); m.goto(base + "/#/erp/backend"); m.wait_for_selector("#b-login")
            m.fill("#b-email", "shell@x.com"); m.fill("#b-pw", "password123"); m.click("#b-login"); m.wait_for_selector("#b-new,#b-on", timeout=15000)
            if m.query_selector("#b-new") and not m.query_selector("#b-on"): m.click("#b-new")
            m.wait_for_selector("#b-on"); m.check("#b-on"); m.wait_for_selector("a.chip.ok")
            m.goto(base + "/#/erp/bd/sales-orders"); m.wait_for_selector("#ls-t tbody tr[data-h]")
            ok("mobile_no_horizontal_overflow", m.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+1"))
            ok("mobile_sidebar_hidden_when_closed", m.evaluate("document.querySelector('.sys-sb').getBoundingClientRect().left>=innerWidth"))
            m.click("#sb-t"); m.wait_for_timeout(350)
            ok("mobile_sidebar_opens", m.evaluate("(()=>{const r=document.querySelector('.sys-sb').getBoundingClientRect();return r.left<innerWidth&&r.right>innerWidth-5})()"))
            m.screenshot(path=os.path.join(OUT, "06_mobile_sidebar.png")); m.mouse.click(30, 400); m.wait_for_timeout(300); ok("mobile_scrim_closes_sidebar", m.evaluate("!document.body.classList.contains('sb-open')"))
            m.goto(base + "/#/erp/home"); m.wait_for_selector(".kp2"); m.screenshot(path=os.path.join(OUT, "07_mobile_home.png"))
            ok("mobile_kpi_visible", m.locator(".kp2 a").count() >= 10)
            ok("no_page_errors", not errs)
    finally:
        srv.terminate()
    bad = [k for k, v in R.items() if not v]
    json.dump({"results": R, "failed": bad, "page_errors": errs}, open(os.path.join(ROOT, "docs", "ui_shell.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps({"passed": len(R) - len(bad), "total": len(R), "failed": bad, "errs": errs}, ensure_ascii=False))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
