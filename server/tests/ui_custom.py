# -*- coding: utf-8 -*-
"""المرحلة 8 (واجهة): نقل السندات والقيود إلى «الحسابات»، تخصيص اختصارات الرئيسية، وتصنيف التدفق النقدي القابل للتعديل.
التشغيل: python3 -m server.tests.ui_custom   (يحتاج playwright وChrome)"""
import json, os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import free_port, ROOT

OUT = os.path.join(ROOT, "docs", "ui_custom"); R = {}
SUFFIX = "_pg" if dbh.BACKEND == "pg" else ""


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
            pg.fill("#b-email", "cust@x.com"); pg.fill("#b-name", "متدرب"); pg.fill("#b-pw", "password123")
            pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            pg.click("#b-new"); pg.wait_for_selector("#b-on"); pg.check("#b-on"); pg.wait_for_selector("a.chip.ok")
            go = lambda h: pg.goto(base + "/#/erp/" + h)
            links = lambda g: pg.evaluate("g=>[...document.querySelectorAll('[data-sub=\"'+g+'\"] a')].map(a=>a.getAttribute('href'))", g)

            # ---- 1) نقل السندات والقيود إلى الحسابات ----
            go("home"); pg.wait_for_selector(".kp2")
            acc, sell, buy = links("accounts"), links("selling"), links("buying")
            ok("vouchers_and_journal_in_accounts", all(h in acc for h in ("#/erp/bd/receipt-vouchers", "#/erp/bd/payments", "#/erp/journal-entry")))
            ok("vouchers_removed_from_selling_buying", "#/erp/bd/receipt-vouchers" not in sell and "#/erp/bd/payments" not in buy)
            ok("accounts_group_open", pg.get_attribute('.grp[data-g="accounts"]', "aria-expanded") == "true" and pg.evaluate("!document.querySelector('[data-sub=accounts]').hidden"))
            ok("other_sales_buying_links_kept", all(h in sell for h in ("#/erp/bd/sales-orders", "#/erp/bd/sales-invoices", "#/erp/bd/sales-returns")) and all(h in buy for h in ("#/erp/bd/purchase-orders", "#/erp/bd/purchase-invoices", "#/erp/bd/purchase-returns")))
            go("bd/receipt-vouchers"); pg.wait_for_selector("#ls-t")
            ok("voucher_list_active_under_accounts", "on" in (pg.get_attribute('[data-sub=accounts] a[href="#/erp/bd/receipt-vouchers"]', "class") or "") and "الحسابات" in pg.inner_text(".crumb"))
            go("bd/payments"); pg.wait_for_selector("#ls-t"); ok("payments_list_opens", "سندات الصرف" in pg.inner_text("h2"))
            go("bd/receipt-vouchers/new"); pg.wait_for_selector("#bf-party"); ok("voucher_form_still_opens", True)
            pg.keyboard.press("Control+k"); pg.fill("#cmd-q", "سندات"); ok("command_palette_finds_voucher", "سندات القبض" in pg.inner_text("#cmd-l")); pg.keyboard.press("Escape")

            # ---- 2) تخصيص اختصارات الرئيسية ----
            go("home"); pg.wait_for_selector(".kp2")
            n0 = pg.locator(".sc-t").count()
            ok("default_shortcuts_present", n0 >= 10 and pg.locator('.sc-t[href="#/erp/bd/sales-orders"]').count() == 1)
            pg.click("#sc-ed"); pg.wait_for_selector("#sc-pk")
            ok("picker_lists_all_modules", all(t in pg.inner_text("#sc-pk") for t in ("المبيعات", "المشتريات", "المخزون", "الحسابات", "سندات القبض", "جديد: فاتورة مبيعات", "القوائم المالية")))
            # فاتورة ثم سند ثم أمر بيع بالترتيب المطلوب: نفرّغ القائمة ثم نضيف
            while pg.locator(".sc-t,.sc-sec").count(): pg.click(".sc-ctl button[data-a=rm] >> nth=0")
            ok("can_empty_list", "لا اختصارات" in pg.inner_text("#sc-grid"))
            for t in ("فواتير المبيعات", "سندات القبض", "أوامر البيع"): pg.click(f'#sc-pk .sc-o:text-is("+ {t}")')
            order = lambda: pg.evaluate("[...document.querySelectorAll('#sc-grid .sc-t')].map(a=>a.getAttribute('href').replace('#/erp/',''))")
            ok("custom_order_invoice_voucher_order", order() == ["bd/sales-invoices", "bd/receipt-vouchers", "bd/sales-orders"])
            ok("added_item_disabled_in_picker", pg.is_disabled('#sc-pk .sc-o:has-text("سندات القبض")'))
            pg.click('.sc-ctl button[data-a=nx][data-i="0"]'); ok("move_later_with_arrow", order()[:2] == ["bd/receipt-vouchers", "bd/sales-invoices"])
            pg.click('.sc-ctl button[data-a=pv][data-i="2"]'); ok("move_earlier_with_arrow", order() == ["bd/receipt-vouchers", "bd/sales-orders", "bd/sales-invoices"])
            pg.drag_and_drop('#sc-grid .sc-t >> nth=2', '#sc-grid .sc-t >> nth=0'); ok("drag_drop_reorders", order()[0] == "bd/sales-invoices")
            pg.fill("#sc-sec", "يوميتي"); pg.click("#sc-addsec"); ok("section_heading_added", "يوميتي" in pg.inner_text("#sc-grid"))
            pg.click('#sc-pk .sc-o:text-is("+ جديد: قيد يومية")'); pg.click("#sc-ed"); pg.wait_for_selector(".sc-t")
            ok("counts_shown_only_for_countable", pg.locator('.sc-t[href="#/erp/bd/sales-invoices"] b').count() == 1 and pg.locator('.sc-t[href="#/erp/journal-entry/new"] b.pl').count() == 1)
            pg.screenshot(path=os.path.join(OUT, "01_custom_home.png"))
            saved = order(); pg.reload(); pg.wait_for_selector(".sc-t"); ok("custom_shortcuts_persist_after_reload", order() == saved and "يوميتي" in pg.inner_text("#sc-grid"))
            pg.click('.sc-t[href="#/erp/bd/receipt-vouchers"]'); pg.wait_for_selector("#ls-t"); ok("shortcut_opens_module", "سندات القبض" in pg.inner_text("h2"))
            go("home"); pg.wait_for_selector(".sc-t"); pg.click("#sc-ed"); pg.wait_for_selector("#sc-rs"); pg.click("#sc-rs"); pg.wait_for_selector(".sc-t")
            ok("reset_restores_default", pg.locator(".sc-t").count() == n0 and pg.locator(".sc-sec").count() == 0); pg.click("#sc-ed")

            # ---- 3) تصنيف التدفق النقدي القابل للتعديل ----
            for dr, cr, amt in (("1820", "1100", "1000"), ("1110", "3100", "2000"), ("1100", "2700", "500"), ("1100", "4100", "300")):
                pg.evaluate("a=>API.req('POST',API.co('/journal-entries'),{date:'2026-03-01',lines:[{account:a[0],debit:a[2]},{account:a[1],credit:a[2]}]})", [dr, cr, amt])
            go("fs"); pg.wait_for_selector("#fs-tabs"); pg.click('#fs-tabs button[data-t=cf]'); pg.wait_for_selector("#fs-cf")
            net = lambda k: pg.inner_text(f'#fs-cf tr[data-cat={k}] td.n').replace(",", "").strip()
            ok("three_sections_shown", all(t in pg.inner_text("#fs-cf") for t in ("الأنشطة التشغيلية", "الأنشطة الاستثمارية", "الأنشطة التمويلية")))
            ok("default_class_investing_financing", float(net("investing")) == -1000 and float(net("financing")) == 2500 and float(net("operating")) != 0)
            ok("rules_editor_shows_defaults", pg.locator("#cf-t tr.cfr").count() == 3 and "افتراضي" in pg.inner_text("#cf-t"))
            pg.screenshot(path=os.path.join(OUT, "02_cashflow.png"))
            tot_before = pg.inner_text('#fs-cf tr.tot:last-child')
            pg.select_option('#cf-t tr.cfr:has(input[value="18"]) .cf-c', "operating"); pg.click("#cf-add")
            pg.fill("#cf-t tr.cfr >> nth=-1 >> .cf-p", "4"); pg.select_option("#cf-t tr.cfr >> nth=-1 >> .cf-c", "financing")
            pg.click("#cf-save"); pg.wait_for_selector("#fs-cf"); pg.wait_for_function("document.querySelectorAll('#cf-t .chip.gold').length===2")
            ok("edited_rules_applied", float(net("investing")) == 0 and float(net("financing")) == 2800 and "مخصص" in pg.inner_text("#cf-t"))
            ok("closing_balance_unchanged_by_classification", pg.inner_text('#fs-cf tr.tot:last-child') == tot_before)
            pg.reload(); pg.wait_for_selector("#fs-tabs"); pg.click('#fs-tabs button[data-t=cf]'); pg.wait_for_selector("#cf-t"); ok("edited_rules_persist", float(net("financing")) == 2800)
            pg.fill("#cf-t tr.cfr >> nth=-1 >> .cf-p", "xx"); pg.click("#cf-save"); pg.wait_for_function("document.querySelector('#cf-msg').textContent.length>0"); ok("invalid_rule_rejected_with_message", "أرقام" in pg.inner_text("#cf-msg"))
            pg.click("#cf-reset"); pg.wait_for_function("document.querySelectorAll('#cf-t tr.cfr').length===3"); ok("reset_returns_defaults", float(net("investing")) == -1000)
            go("bd/checks"); pg.wait_for_selector("#erpmain table"); ok("consistency_includes_cash_classification", "تصنيف حركة النقد" in pg.inner_text("#erpmain") and pg.locator("#erpmain .chip.bad").count() == 0)
            # ---- 4) تحسين النماذج ----
            go("bd/sales-orders/new"); pg.wait_for_selector("#bf-party")
            pg.click("#bf-go"); pg.wait_for_selector("#bf-pre")
            ok("form_blocks_empty_submit_with_message", "اختر العميل" in pg.inner_text("#bf-pre") and pg.get_attribute("#bf-party", "aria-invalid") == "true" and "sales-orders/new" in pg.url)
            pg.select_option("#bf-party", "c1"); pg.keyboard.press("Control+Enter"); pg.wait_for_selector("#bf-pre"); ok("ctrl_enter_submits_and_validates_lines", "صنف" in pg.inner_text("#bf-pre"))
            ok("single_line_has_no_delete", pg.locator(".bl-x").count() == 0)
            pg.click("#bf-add"); pg.wait_for_selector('.bl-i[data-i="1"]'); ok("add_line_shows_delete_buttons", pg.locator(".bl-x").count() == 2)
            pg.click('.bl-x[data-i="1"]'); pg.wait_for_function("document.querySelectorAll('.bl-i').length===1"); ok("delete_line_works", pg.locator(".bl-x").count() == 0)
            pg.select_option('.bl-i[data-i="0"]', "i1"); pg.fill('.bl-q[data-i="0"]', "7"); pg.fill('.bl-r[data-i="0"]', "20"); ok("live_filled_lines_summary", "1" in pg.inner_text("#bf-sum"))
            pg.click("#bf-go"); pg.wait_for_function("/bd\\/sales-orders\\/\\d+$/.test(location.hash)"); ok("valid_form_still_posts", True)
            go("bd/deliveries/new"); pg.wait_for_selector("#bf-src"); pg.select_option("#bf-src", index=1); pg.wait_for_selector(".bf-q")
            pg.click("#bf-clear"); pg.wait_for_function("document.querySelector('.bf-q').value===''"); pg.click("#bf-fill")
            pg.wait_for_function("document.querySelector('.bf-q').value!==''"); ok("fill_all_uses_remaining", pg.input_value(".bf-q") == "7")
            go("bd/count/new"); pg.wait_for_selector("#bk-t .bk-c")
            pg.fill("#bk-t .bk-c >> nth=0", "5"); ok("count_shows_live_difference", pg.inner_text("#bk-t .bk-d >> nth=0").strip() not in ("", "—"))
            pg.click("#bk-fill"); ok("count_fill_with_system_balance", all(v != "" for v in pg.eval_on_selector_all(".bk-c", "es=>es.map(e=>e.value)")))
            pg.fill("#bk-q", "zzzz-none"); ok("count_search_filters_rows", pg.evaluate("[...document.querySelectorAll('#bk-t tr.bk-r0')].every(r=>r.hidden)")); pg.fill("#bk-q", "")
            go("bd/checks"); pg.wait_for_selector("#ck-sum"); ok("checks_summary_and_filter", "من" in pg.inner_text("#ck-sum") and (pg.check("#ck-bad"), pg.evaluate("[...document.querySelectorAll('#erpmain tr[data-ok]')].every(r=>r.hidden)"))[1])
            pg.screenshot(path=os.path.join(OUT, "03_checks.png"))
            # ---- 5) شاشة البداية ----
            pg.goto(base + "/#/start"); pg.wait_for_selector("#st-courses")
            ok("start_two_choices", pg.locator("#st-courses").count() == 1 and pg.locator("#st-practical").count() == 1 and "الدورات" in pg.inner_text("#st-courses") and "التطبيق العملي" in pg.inner_text("#st-practical"))
            pg.click("#st-practical"); pg.wait_for_selector("[data-act]")
            ok("eight_activities_listed", pg.locator("[data-act]").count() == 8)
            ok("only_trade_opens_erp", pg.locator(".act.on").count() == 1 and pg.get_attribute(".act.on", "href") == "#/erp/home" and pg.locator('.act.off a[href*="#/erp"]').count() == 0 and pg.locator(".act.off").count() == 7)
            ok("unready_activities_marked_and_quick_entries_work", all("قيد التجهيز" in t for t in pg.eval_on_selector_all(".act.off", "es=>es.map(e=>e.innerText)")) and pg.locator('.act.off a[href^="#/practice/"]').count() == 7)
            pg.click(".act.off a >> nth=0"); pg.wait_for_selector("#co"); ok("quick_entries_open_for_other_activity", "#/practice/" in pg.url)
            pg.goto(base + "/#/start/practical"); pg.wait_for_selector(".act.on"); pg.click(".act.on"); pg.wait_for_selector(".sys-app")
            pg.goto(base + "/#/start"); pg.wait_for_selector("#st-last"); ok("start_remembers_last_activity", "تجارة" in pg.inner_text("#st-last") and "erp/home" in pg.get_attribute("#st-last", "href"))
            pg.click("#st-courses"); pg.wait_for_function("location.hash==='#/courses'"); ok("courses_choice_goes_to_courses", True)
            pg.goto(base + "/#/home"); pg.wait_for_selector(".hero"); ok("old_home_kept_as_about", True)
            ok("sidebar_back_link_works", (pg.goto(base + "/#/erp/home"), pg.wait_for_selector(".sys-app"), pg.locator('.sys-sb a[href="#/"]').count())[2] == 1)

            # ---- 6) تخزين الرمز ----
            go("backend"); pg.wait_for_selector("#b-out")
            ok("token_in_session_not_in_saved_settings", bool(pg.evaluate("sessionStorage.getItem('atp-token')")) and not pg.evaluate("localStorage.getItem('atp-token')") and pg.evaluate("(()=>{const t=sessionStorage.getItem('atp-token');return !localStorage.getItem('atp-v2').includes(t)})()"))
            p2 = ctx.new_page(); p2.goto(base + "/#/erp/backend"); p2.wait_for_selector("#b-login")
            ok("new_tab_not_signed_in_by_default", p2.evaluate("API.cfg().token") is None and not p2.evaluate("API.on()"))
            p2.fill("#b-pw", "password123"); p2.check("#b-rem"); p2.click("#b-login"); p2.wait_for_selector("#b-out")
            ok("remember_stores_in_local_storage", bool(p2.evaluate("localStorage.getItem('atp-token')")))
            p3 = ctx.new_page(); p3.goto(base + "/#/erp/backend"); p3.wait_for_selector("#b-out"); ok("remembered_token_survives_new_tab", bool(p3.evaluate("API.cfg().token")))
            p3.click("#b-out"); p3.wait_for_selector("#b-login"); p3.wait_for_function("!(localStorage.getItem('atp-token')||sessionStorage.getItem('atp-token'))", timeout=3000); ok("logout_clears_both_stores", not p3.evaluate("localStorage.getItem('atp-token')||sessionStorage.getItem('atp-token')"))
            p2.close(); p3.close()
            # ---- الخروج من الحالة بزر ✕ ----
            did = pg.evaluate("days()[0].id"); pg.goto(base + "/#/erp/file/" + did); pg.wait_for_selector("#startd"); pg.click("#startd"); pg.wait_for_selector("#casep .casep")
            ok("case_panel_has_exit_button", pg.locator("#cpx").count() == 1 and pg.get_attribute("#cpx", "aria-label") == "الخروج من الحالة")
            pg.click("#cpx"); pg.wait_for_function("!document.querySelector('#casep .casep')")
            ok("exit_case_closes_panel", pg.evaluate("!document.body.classList.contains('cp-open')") and pg.evaluate("eP().active===null"))
            ok("exit_case_stays_in_system", pg.locator(".sys-app").count() == 1)
            pg.reload(); pg.wait_for_selector(".sys-app"); ok("exit_case_persists_after_reload", pg.locator("#casep .casep").count() == 0)
            ok("no_page_errors", not errs)
    finally:
        srv.terminate()
    bad = [k for k, v in R.items() if not v]
    json.dump({"results": R, "failed": bad, "page_errors": errs}, open(os.path.join(ROOT, "docs", f"ui_custom{SUFFIX}.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps({"passed": len(R) - len(bad), "total": len(R), "failed": bad, "errs": errs}, ensure_ascii=False))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
