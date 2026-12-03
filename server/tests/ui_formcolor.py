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
            pg.goto(base + "/#/erp/purchase-order/new"); pg.wait_for_selector("#dcp")
            cols = lambda: pg.evaluate("[...document.querySelectorAll('.fsec-h h3')].map(h=>getComputedStyle(h).color)")
            ok("eight_swatches", pg.locator("#dcp button").count() == 8)
            ok("default_gold", pg.evaluate("document.body.dataset.dc") == "gold")
            c = cols(); ok("one_color_all_sections", len(c) >= 3 and len(set(c)) == 1)
            pg.click('#dcp button[data-c="teal"]'); c2 = cols()
            ok("pick_changes_all_sections", len(set(c2)) == 1 and c2[0] != c[0])
            ok("pressed_state", pg.get_attribute('#dcp button[data-c="teal"]', "aria-pressed") == "true" and pg.get_attribute('#dcp button[data-c="gold"]', "aria-pressed") == "false")
            pg.reload(); pg.wait_for_selector("#dcp")
            ok("persists_after_reload", pg.evaluate("document.body.dataset.dc") == "teal")
            pg.fill("#f-date", "2026-01-02"); pg.click('#dcp button[data-c="rose"]')
            ok("picking_keeps_form_input", pg.input_value("#f-date") == "2026-01-02")
            pg.goto(base + "/#/erp/backend"); pg.wait_for_selector("#b-login")
            pg.fill("#b-email", "fc@x.com"); pg.fill("#b-name", "م"); pg.fill("#b-pw", "password123")
            pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            pg.click("#b-new"); pg.wait_for_selector("#b-on"); pg.check("#b-on"); pg.wait_for_selector("a.chip.ok")
            pg.goto(base + "/#/erp/bd/purchase-orders/new"); pg.wait_for_selector("#dcp")
            ok("server_form_same_choice", pg.evaluate("document.body.dataset.dc") == "rose" and pg.locator('#dcp button.on[data-c="rose"]').count() == 1)
            pg.click('#dcp button[data-c="blue"]'); c3 = pg.evaluate("[...document.querySelectorAll('.fsec-h h3')].map(h=>getComputedStyle(h).color)")
            ok("server_one_color", len(set(c3)) == 1)
            for th in ("light", "dark"):
                pg.evaluate(f"document.body.dataset.sys='{th}'"); ok("readable_" + th, pg.evaluate("getComputedStyle(document.querySelector('.fsec-h h3')).color") != pg.evaluate("getComputedStyle(document.querySelector('.fsec-b')).backgroundColor"))
            ok("no_js_errors", not errs)
    finally: srv.terminate()
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v]}, ensure_ascii=False))
main()
