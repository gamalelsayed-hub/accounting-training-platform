# -*- coding: utf-8 -*-
"""اختبار قبول للواجهة في وضع الخلفية: أسبوع T01–T07 كاملًا عبر الشاشات نفسها (نقر وتعبئة حقول)، ثم «تحقق من عملي» لكل يوم.
لا تُستدعى واجهة الخادم مباشرة لإنشاء المستندات؛ كل مستند يُنشأ من نموذجه في المتصفح.
التشغيل: python3 -m server.tests.ui_docs   (يحتاج playwright وChrome)"""
import json, os, subprocess, sys, tempfile, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import free_port, ROOT

OUT = os.path.join(ROOT, "docs", "ui_docs" + ("_pg" if dbh.BACKEND == "pg" else "") + ".json")


def main():
    port = free_port(); db = dbh.new_target(); base = f"http://127.0.0.1:{port}"
    subprocess.run([sys.executable, "web/src/build.py"], cwd=ROOT, check=True, capture_output=True)
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env={**os.environ, "ATP_SERVE": "1", "ATP_DB": db})
    rep = {"days": {}, "extra": {}}
    try:
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            pg = br.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base + "/"); pg.evaluate("localStorage.clear()")
            pg.goto(base + "/#/erp/backend"); pg.wait_for_selector("#b-login")
            pg.fill("#b-email", "ui-docs@x.com"); pg.fill("#b-name", "متدرب"); pg.fill("#b-pw", "password123")
            pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            pg.click("#b-new"); pg.wait_for_selector("#b-on"); pg.check("#b-on"); pg.wait_for_selector("a.chip.ok")

            def go(h): pg.goto(base + "/#/erp/" + h)
            def saved(kind): pg.wait_for_function(f"/bd\\/{kind}\\/\\d+$/.test(location.hash)&&!!document.querySelector('#erpmain .card p')")
            def submit(kind):
                pg.click("#bf-go"); saved(kind)
            def start(day):
                go("file/" + day); pg.wait_for_selector("#startd"); pg.click("#startd"); pg.wait_for_selector("#erpmain")
            def lines(rows):
                for i, (item, q, r, *w) in enumerate(rows):
                    if i: pg.click("#bf-add")
                    pg.select_option(f'.bl-i[data-i="{i}"]', item); pg.fill(f'.bl-q[data-i="{i}"]', q); pg.fill(f'.bl-r[data-i="{i}"]', r)
                    if w: pg.select_option(f'.bl-w[data-i="{i}"]', w[0])
            def nxt(kind):
                pg.click(f'[data-next="{kind}"]'); pg.wait_for_selector("#bf-go")
            def pay(kind, party, method):
                go(f"bd/{kind}/new"); pg.wait_for_selector("#bf-party"); pg.select_option("#bf-party", party); pg.wait_for_selector(".bp-all")
                pg.click(".bp-all"); pg.wait_for_function("document.querySelector('.bp-a').value!==''")
                pg.select_option("#bf-method", method); submit(kind)
            def check(day):
                go("home"); pg.wait_for_selector("#chkd"); pg.click("#chkd"); pg.wait_for_selector("#cres .msg")
                t = pg.inner_text("#cres"); rep["days"][day] = {"ok": "أحسنت" in t, "server": "فُحص في الخادم" in t, "text": t[:300]}

            start("T01"); go("home"); pg.wait_for_selector("#chkd"); pg.click("#chkd"); pg.wait_for_selector("#cres .msg")
            rep["extra"]["empty_day_reported_incomplete"] = "نقص" in pg.inner_text("#cres") and "أحسنت" not in pg.inner_text("#cres")
            go("bd/sales-orders/new"); pg.wait_for_selector("#bf-party")
            pg.select_option("#bf-party", "c1"); lines([("i1", "50", "20")]); submit("sales-orders")
            nxt("deliveries"); submit("deliveries"); nxt("sales-invoices"); submit("sales-invoices"); check("T01")

            start("T02"); pay("receipt-vouchers", "c1", "bank"); check("T02")

            start("T03"); go("bd/purchase-orders/new"); pg.wait_for_selector("#bf-party")
            pg.select_option("#bf-party", "s1"); lines([("i6", "200", "25")]); submit("purchase-orders")
            nxt("receipts"); submit("receipts"); nxt("purchase-invoices"); submit("purchase-invoices"); check("T03")

            start("T04"); pay("payments", "s1", "bank"); check("T04")

            start("T05"); go("bd/deliveries/new"); pg.wait_for_selector('input[name="bf-mode"][value="direct"]')
            pg.check('input[name="bf-mode"][value="direct"]'); pg.wait_for_selector("#bf-party")
            pg.select_option("#bf-party", "c4"); lines([("i1", "50", "20", "w0")]); submit("deliveries")
            nxt("sales-invoices"); submit("sales-invoices"); pay("receipt-vouchers", "c4", "cash"); check("T05")

            start("T06"); go("bd/transfer/new"); pg.wait_for_selector("#bt-go")
            pg.select_option("#bt-item", "i6"); pg.select_option("#bt-from", "w1"); pg.select_option("#bt-to", "w2"); pg.fill("#bt-qty", "32")
            pg.click("#bt-go"); pg.wait_for_function("/bd\\/transfer\\/\\d+$/.test(location.hash)"); check("T06")

            start("T07"); go("journal-entry/new"); pg.wait_for_function("E.f&&E.f.type==='journal-entry'&&!!document.querySelector('#fmsg')")
            pg.evaluate("""()=>{E.f.date=sysDate();E.f.rows=[{a:'5820',d:400},{a:'1400',d:60},{a:'1100',c:460}];submitDoc()}""")
            pg.wait_for_function("/journal-entry\\/\\d+$/.test(location.hash)"); check("T07")

            # المطابقات كلها سليمة بعد الأسبوع
            go("bd/checks"); pg.wait_for_selector("#erpmain table"); t = pg.inner_text("#erpmain")
            rep["extra"]["checks_screen"] = t.count("مطابق") >= 6 and "غير مطابق" not in t
            # رفض خادم يظهر في النموذج: تسليم بأكثر من المخزون
            go("bd/deliveries/new"); pg.wait_for_selector('input[name="bf-mode"][value="direct"]'); pg.check('input[name="bf-mode"][value="direct"]'); pg.wait_for_selector("#bf-party")
            pg.select_option("#bf-party", "c1"); lines([("i2", "99999", "1", "w0")]); pg.click("#bf-go"); pg.wait_for_selector("#bf-msg .msg.bad")
            rep["extra"]["server_rejection_shown"] = "لا يكفي" in pg.inner_text("#bf-msg")
            # إلغاء من الواجهة بتاريخ لاحق
            go("bd/receipt-vouchers"); pg.wait_for_selector("#erpmain table a"); pg.click("#erpmain table a >> nth=0"); pg.wait_for_selector("#bc")
            pg.fill("#bcd", "2026-02-01"); pg.click("#bc"); pg.click("#bc"); pg.wait_for_selector("text=ملغى بتاريخ 2026-02-01")
            rep["extra"]["cancel_with_later_date"] = True
            go("bd/stock"); pg.wait_for_selector("#erpmain table"); rep["extra"]["stock_screen"] = "متوسط التكلفة" in pg.inner_text("#erpmain")
            # القوائم المالية من الخادم (لا من المحرك المحلي): الأرقام المعروضة تساوي ردّ الـAPI، والميزانية متوازنة
            go("fs"); pg.wait_for_selector("#fs-is"); money = lambda e: pg.evaluate(f"API.req('GET',API.co('{e[0]}')).then(r=>money(r['{e[1]}']))")
            last = lambda sel: pg.locator(sel + " tr.tot").last.locator("td.n").inner_text().strip()
            rep["extra"]["fs_served_from_server"] = "الخادم" in pg.inner_text("#erpmain h2") and "لم تُنقل" not in pg.inner_text("#erpmain")
            rep["extra"]["fs_income_net_matches_api"] = last("#fs-is") == money(("/reports/income-statement", "net_income"))
            pg.click('#fs-tabs button[data-t="bs"]'); pg.wait_for_selector("#fs-bs")
            rep["extra"]["fs_balance_sheet_balanced_in_ui"] = "الأصول = الخصوم" in pg.inner_text("#fs-ok")
            rep["extra"]["fs_balance_sheet_total_matches_api"] = pg.locator("#fs-bs tr.tot").last.locator("td.n").inner_text().strip() == money(("/reports/balance-sheet", "total_liabilities_and_equity"))
            pg.click('#fs-tabs button[data-t="cf"]'); pg.wait_for_selector("#fs-cf")
            rep["extra"]["fs_cashflow_closing_matches_api"] = last("#fs-cf") == money(("/reports/cash-flow", "closing_cash"))
            rep["extra"]["fs_cashflow_sections_match_api"] = all(money(("/reports/cash-flow", k)) in pg.inner_text("#fs-cf") for k in ("net_change", "closing_cash", "opening_cash")) and "مجموع الأنشطة = التغير في النقدية" in pg.inner_text("#fs-cf-ok")
            rep["extra"]["fs_cashflow_has_indirect_sections"] = all(x in pg.inner_text("#fs-cf") for x in ("صافي الدخل", "الأنشطة التشغيلية", "الأنشطة الاستثمارية", "الأنشطة التمويلية"))
            pg.click('#fs-tabs button[data-t="cm"]'); pg.wait_for_selector("#fs-cm")
            rep["extra"]["fs_cash_closing_matches_api"] = last("#fs-cm") == money(("/reports/cash-movement", "closing_balance"))
            go("coa"); pg.wait_for_selector("#coa-srv")
            cats = pg.evaluate("[...document.querySelectorAll('#coa-srv tr')].slice(1).map(r=>[r.cells[0].innerText.trim(),r.cells[2].dataset.cf])")
            api_cats = pg.evaluate("API.req('GET',API.co('/accounts')).then(r=>r.rows.map(x=>[x.code,x.cf_category||'']))")
            rep["extra"]["coa_shows_cf_category_from_server"] = cats == api_cats and len(cats) == 84 and dict(cats)["1111"] == "cash" and dict(cats)["3990"] == ""
            rep["extra"]["coa_cf_column_read_only"] = pg.locator("#coa-srv select, #coa-srv input").count() == 0
            # إيقاف الوضع يعيد المحرك المحلي وشاشاته كما كانت
            go("backend"); pg.wait_for_selector("#b-on"); pg.uncheck("#b-on"); go("sales-invoice"); pg.wait_for_selector("#erpmain h2")
            rep["extra"]["local_engine_back_when_off"] = "الخادم" not in pg.inner_text("#erpmain h2")
            rep["page_errors"] = errs; br.close()
    finally:
        srv.terminate(); srv.wait(); dbh.drop_target(db)
    rep["summary"] = {"days_passed_via_ui": sum(1 for d in rep["days"].values() if d["ok"] and d["server"]), "days_total": 7,
                      "extra_ok": all(rep["extra"].values()), "page_errors": len(rep["page_errors"])}
    os.makedirs(os.path.dirname(OUT), exist_ok=True); json.dump(rep, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({"summary": rep["summary"], "extra": rep["extra"], "failed": {k: v["text"] for k, v in rep["days"].items() if not v["ok"]}}, ensure_ascii=False, indent=1))
    s = rep["summary"]; return 0 if s["days_passed_via_ui"] == 7 and s["extra_ok"] and not s["page_errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
