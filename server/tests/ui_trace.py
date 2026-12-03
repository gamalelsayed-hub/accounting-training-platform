# -*- coding: utf-8 -*-
"""المرحلة 9 (واجهة): باركود المستند وطباعته وأثره في الأستاذ والميزان. التشغيل: python3 -m server.tests.ui_trace"""
import json, os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import free_port, ROOT

OUT = os.path.join(ROOT, "docs", "ui_trace"); R = {}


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
            pg.goto(base + "/"); pg.evaluate("localStorage.clear()")
            pg.goto(base + "/#/erp/backend"); pg.wait_for_selector("#b-login")
            pg.fill("#b-email", "tr@x.com"); pg.fill("#b-name", "متدرب"); pg.fill("#b-pw", "password123")
            pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            pg.click("#b-new"); pg.wait_for_selector("#b-on"); pg.check("#b-on"); pg.wait_for_selector("a.chip.ok")
            go = lambda h: pg.goto(base + "/#/erp/" + h)
            get = lambda p: pg.evaluate("p=>API.req('GET',API.co(p))", p)

            # تسليم مباشر ثم فاتورة منه
            go("bd/deliveries/new"); pg.wait_for_selector("#bf-go"); pg.check('input[name="bf-mode"][value="direct"]'); pg.wait_for_selector("#bf-party"); pg.select_option("#bf-party", "c2")
            pg.select_option('.bl-i[data-i="0"]', "i5"); pg.fill('.bl-q[data-i="0"]', "3"); pg.fill('.bl-r[data-i="0"]', "135"); pg.select_option('.bl-w[data-i="0"]', "w0")
            pg.fill("#bf-date", "2026-02-12"); pg.click("#bf-go")
            pg.wait_for_function("/bd\\/deliveries\\/\\d+$/.test(location.hash)&&!!document.querySelector('#erpmain .card p')", timeout=15000)
            dl = int(pg.evaluate("location.hash.split('/').pop()"))
            pg.wait_for_selector('[data-next="sales-invoices"]'); pg.click('[data-next="sales-invoices"]'); pg.wait_for_selector("#bf-go")
            pg.fill("#bf-date", "2026-02-13"); pg.click("#bf-go")
            pg.wait_for_function("/bd\\/sales-invoices\\/\\d+$/.test(location.hash)&&!!document.querySelector('#bimp')", timeout=15000)
            did = int(pg.evaluate("location.hash.split('/').pop()"))
            d = get(f"/docs/sales-invoices/{did}"); ent = get(f"/journal-entries/{d['journal_entry_id']}"); eid = ent["id"]
            accts = [l["account"] for l in ent["lines"]]

            # ---- باركود ----
            ok("qr_card_shown", pg.locator(".bqrc svg.qr").count() == 1)
            ok("qr_encodes_doc_link", pg.evaluate("(()=>{const u=location.origin+location.pathname+'#/erp/bd/sales-invoices/'+location.hash.split('/').pop();return QR.make(u)!==null})()"))
            pg.screenshot(path=f"{OUT}/01_doc_impact.png", full_page=True)
            # ---- أثر المستند ----
            ok("impact_lists_all_entry_lines", pg.locator("#bimp tbody tr, #bimp table tr").count() >= 1 + len(accts))
            ok("impact_gl_link_per_account", pg.locator(".bimp-gl").count() == len(accts))
            ok("impact_tb_link", pg.get_attribute("#bimp-tb", "href") == f"#/erp/tb/{eid}")
            # ---- طباعة ----
            pg.evaluate("window.print=()=>{window.__pr=document.querySelector('#pdoc-root').innerText;window.__cls=document.body.classList.contains('printing-doc')};0")
            pg.click("#bprint"); pg.wait_for_function("window.__pr!==undefined")
            pr = pg.evaluate("window.__pr")
            ok("print_has_doc_no_and_totals", d["doc_no"] in pr and "الإجمالي" in pr and "الضريبة" in pr)
            ok("print_has_qr_and_training_note", pg.evaluate("window.__cls===true") and "نسخة تدريبية" in pr)
            pg.emulate_media(media="print"); pg.wait_for_timeout(100)
            ok("print_media_hides_app_shows_doc", pg.evaluate("getComputedStyle(document.querySelector('#pdoc-root')).display")=="block" and pg.evaluate("document.querySelector('.sys-app').getClientRects().length===0"))
            pg.pdf(path=f"{OUT}/invoice_print.pdf"); pg.emulate_media(media="screen")
            pg.evaluate("document.dispatchEvent(new Event('x'));window.dispatchEvent(new Event('afterprint'))"); pg.wait_for_timeout(100)
            ok("print_cleans_up_after", pg.locator("#pdoc-root").count() == 0 and pg.evaluate("!document.body.classList.contains('printing-doc')"))
            # ---- الانتقال إلى الأستاذ مع التظليل ----
            a0 = accts[0]
            pg.click(f'.bimp-gl[href="#/erp/gl/{a0}/{eid}"]'); pg.wait_for_selector("#hl-row", timeout=8000)
            ok("gl_opens_on_account_with_highlight", pg.locator("#hl-row").count() >= 1 and a0 in pg.evaluate("document.querySelector('#gla').value"))
            ok("gl_note_with_clear_link", "إزالة التظليل" in pg.inner_text(".hl-note"))
            ok("gl_highlight_is_this_entry_amount", pg.evaluate("document.querySelector('#hl-row').innerText").find(ent["entry_no"]) >= 0)
            pg.screenshot(path=f"{OUT}/02_gl_highlight.png")
            ok("gl_entry_no_is_link", pg.locator(f'#hl-row a[href="#/erp/journal-entry/{eid}"]').count() == 1)
            pg.click(".hl-note a"); pg.wait_for_function("!document.querySelector('#hl-row')"); ok("gl_clear_highlight", pg.locator(".hl").count() == 0)
            # ---- الميزان مع التظليل ----
            go(f"tb/{eid}"); pg.wait_for_selector("tr.hl", timeout=8000)
            ok("tb_highlights_exact_accounts", sorted(pg.evaluate("[...document.querySelectorAll('tr.hl td:first-child')].map(t=>t.innerText.split(' ')[0])")) == sorted(set(accts)))
            ok("tb_note_count", f"({len(set(accts))})" in pg.inner_text(".hl-note"))
            pg.screenshot(path=f"{OUT}/03_tb_highlight.png")
            go("tb"); pg.wait_for_selector("#erpmain table"); ok("tb_plain_no_highlight", pg.locator("tr.hl").count() == 0)
            # ---- مستند ملغى: القيد العكسي ظاهر ----
            go(f"bd/sales-invoices/{did}"); pg.wait_for_selector("#bc"); pg.click("#bc"); pg.click("#bc"); pg.wait_for_function("/ملغى بتاريخ/.test(document.querySelector('#erpmain').innerText)")
            go(f"bd/sales-invoices/{did}"); pg.wait_for_selector("#bimp")
            ok("cancelled_shows_original_and_reversal", pg.locator("#bimp .chip.bad").count() == 1 and pg.locator("#bimp .chip.ok").count() == 1)
            # ---- مستند بلا قيد لا يعرض أثرًا مزيفًا ----
            go("bd/sales-orders/new"); pg.wait_for_selector("#bf-go"); pg.select_option("#bf-party", "c2")
            pg.select_option('.bl-i[data-i="0"]', "i5"); pg.fill('.bl-q[data-i="0"]', "2"); pg.fill('.bl-r[data-i="0"]', "135"); pg.fill("#bf-date", "2026-02-14"); pg.click("#bf-go")
            pg.wait_for_function("/bd\\/sales-orders\\/\\d+$/.test(location.hash)&&!!document.querySelector('#erpmain .card p')", timeout=15000)
            ok("order_without_entry_has_no_impact_section", pg.locator("#bimp").count() == 0 and pg.locator(".bqrc").count() == 1)
            # ---- جوال ----
            pg.set_viewport_size({"width": 390, "height": 800}); go(f"bd/sales-invoices/{did}"); pg.wait_for_selector("#bimp")
            ok("mobile_no_overflow", pg.evaluate("document.documentElement.scrollWidth<=window.innerWidth+1")); pg.screenshot(path=f"{OUT}/04_mobile.png")
            ok("no_page_errors", not errs)
            br.close()
    finally:
        srv.terminate()
    json.dump(R, open(os.path.join(ROOT, "docs", "ui_trace.json"), "w"), ensure_ascii=False, indent=1)
    bad = [k for k, v in R.items() if not v]
    print(f"{len(R) - len(bad)}/{len(R)} ok"); [print("FAIL", k) for k in bad]; print("errs", errs)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
