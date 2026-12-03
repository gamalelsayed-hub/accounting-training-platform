"""لون المستند: لون واحد لكل الأقسام + منتقي ألوان يُحفظ ويسري على النموذجين المحلي وخادم المستندات."""
import json, os, subprocess, sys, time, urllib.request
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
            pg = br.new_page(viewport={"width": 1366, "height": 900}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base + "/"); pg.evaluate("localStorage.clear()")
            lum = """(c)=>{let m=c.match(/[\\d.]+/g).map(Number);if(c.startsWith('color(srgb'))m=m.map(v=>v*255);const f=v=>{v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)};return .2126*f(m[0])+.7152*f(m[1])+.0722*f(m[2])}"""
            def contrast(sel_fg, sel_bg):
                return pg.evaluate("(a)=>{const L="+lum+";const fg=getComputedStyle(document.querySelector(a[0])).color;let e=document.querySelector(a[1]);let bg;while(e){bg=getComputedStyle(e).backgroundColor;if(!/rgba\\(.*, 0\\)|transparent/.test(bg))break;e=e.parentElement}const x=L(fg),y=L(bg);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05)}", [sel_fg, sel_bg])
            pg.goto(base + "/#/erp/purchase-order/new"); pg.wait_for_selector("#dcp")
            page_bg = lambda: pg.evaluate("getComputedStyle(document.querySelector('.dpage')).backgroundColor")
            sb_bg = lambda: pg.evaluate("getComputedStyle(document.querySelector('.sys-sb')).backgroundColor")
            ok("eight_swatches", pg.locator("#dcp button").count() == 8)
            ok("default_dark", pg.evaluate("document.querySelector('.dpage').dataset.dc") == "dark")
            sb0 = sb_bg(); seen = {}
            for c in ("white", "yellow", "green", "blue", "rose", "violet", "gray"):
                pg.click(f'#dcp button[data-c="{c}"]'); seen[c] = page_bg()
                ok("readable_" + c, contrast(".fsec-h h3", ".fsec-h") >= 3 and contrast("#f-date", "#f-date") >= 4.5 and contrast(".fsec-b label", ".fsec-b") >= 3)
            ok("backgrounds_all_differ", len(set(seen.values())) == 7)
            ok("sidebar_stays_dark", sb_bg() == sb0)
            pg.click('#dcp button[data-c="green"]'); pg.reload(); pg.wait_for_selector("#dcp")
            ok("persists_after_reload", pg.evaluate("document.querySelector('.dpage').dataset.dc") == "green" and pg.locator('#dcp button.on[data-c="green"]').count() == 1)
            pg.fill("#f-date", "2026-01-02"); pg.click('#dcp button[data-c="yellow"]')
            ok("picking_keeps_form_input", pg.input_value("#f-date") == "2026-01-02")
            pg.click('#dcp button[data-c="dark"]')
            ok("dark_restores_plain", pg.evaluate("getComputedStyle(document.querySelector('.dpage')).backgroundColor") in ("rgba(0, 0, 0, 0)", "transparent"))
            pg.goto(base + "/#/erp/backend"); pg.wait_for_selector("#b-login")
            pg.fill("#b-email", "fc@x.com"); pg.fill("#b-name", "م"); pg.fill("#b-pw", "password123")
            pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            pg.click("#b-new"); pg.wait_for_selector("#b-on"); pg.check("#b-on"); pg.wait_for_selector("a.chip.ok")
            pg.goto(base + "/#/erp/bd/purchase-orders/new"); pg.wait_for_selector("#dcp")
            pg.click('#dcp button[data-c="blue"]')
            ok("server_form_uses_page_bg", pg.evaluate("document.querySelector('.dpage').dataset.dc") == "blue" and contrast(".fsec-h h3", ".fsec-h") >= 3 and contrast("#bf-date", "#bf-date") >= 4.5)
            pg.screenshot(path="docs/ui_forms/bg_blue_server.png")
            pg.click('#dcp button[data-c="yellow"]'); pg.screenshot(path="docs/ui_forms/bg_yellow_server.png")
            ok("no_js_errors", not errs)
    finally: srv.terminate()
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v]}, ensure_ascii=False))
main()
