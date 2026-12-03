# -*- coding: utf-8 -*-
"""المرحلة 9 (واجهة): طرق عرض البيانات الأساسية (قائمة/شجري/بطاقات/تقرير) لدليل الحسابات والأطراف والأصناف والمستودعات.
التشغيل: python3 -m server.tests.ui_views   (يحتاج playwright وChrome)"""
import json, os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import free_port, ROOT

OUT = os.path.join(ROOT, "docs", "ui_views"); R = {}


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
            pg.fill("#b-email", "vw@x.com"); pg.fill("#b-name", "متدرب"); pg.fill("#b-pw", "password123")
            pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            pg.click("#b-new"); pg.wait_for_selector("#b-on"); pg.check("#b-on"); pg.wait_for_selector("a.chip.ok")
            go = lambda h: pg.goto(base + "/#/erp/" + h)
            mode = lambda m: pg.click(f'.vw-sw button[data-m="{m}"]')
            api = lambda path: pg.evaluate("async p=>{const r=await fetch(p,{headers:{Authorization:'Bearer '+P.api.token}});return r.json()}", path)
            cid = pg.evaluate("API.cfg().cid")
            accts = api(f"/api/companies/{cid}/accounts")["rows"]
            ok("has_accounts", len(accts) > 5)

            # ---- دليل الحسابات ----
            go("coa"); pg.wait_for_selector(".vw-sw")
            ok("coa_switcher_4_modes", pg.locator(".vw-sw button").count() == 4)
            ok("coa_default_list_all_rows", pg.locator(".vw-t tbody tr:not(.tot)").count() == len(accts))
            mode("tree"); pg.wait_for_selector(".vw-tree")
            ok("coa_tree_has_all_nodes", pg.locator(".vw-n").count() > len(accts))
            has_parent = pg.locator(".vw-n[aria-expanded]").count() > 0
            if has_parent:
                n0 = pg.locator(".vw-n").count(); pg.click(".vw-tg[data-k] >> nth=0")
                ok("coa_tree_collapse", pg.locator(".vw-n").count() < n0)
                pg.click("#vw-ex"); ok("coa_tree_expand_all", pg.locator(".vw-n").count() == n0)
                pg.click("#vw-co"); ok("coa_tree_collapse_all", pg.locator(".vw-n").count() < n0)
            else:
                ok("coa_tree_collapse", True); ok("coa_tree_expand_all", True); ok("coa_tree_collapse_all", True)
            pg.click("#vw-ex")
            pg.screenshot(path=f"{OUT}/01_coa_tree.png")
            mode("cards"); pg.wait_for_selector(".vw-card"); ok("coa_cards_count", pg.locator(".vw-card").count() == len(accts))
            mode("report"); pg.wait_for_selector(".vw-g"); ok("coa_report_groups", pg.locator(".vw-g").count() >= 1)
            pg.screenshot(path=f"{OUT}/02_coa_report.png")
            # البحث والاستمرارية
            mode("list"); pg.fill("#vw-q", accts[0]["code"]); ok("coa_search_filters", 1 <= pg.locator(".vw-t tbody tr:not(.tot)").count() < len(accts))
            mode("tree"); ok("coa_search_in_tree", pg.locator(".vw-n").count() >= 1)
            pg.fill("#vw-q", ""); mode("report")
            go("customers"); pg.wait_for_selector(".vw-sw"); go("coa"); pg.wait_for_selector(".vw-sw")
            ok("mode_remembered", pg.get_attribute('.vw-sw button[data-m="report"]', "aria-pressed") == "true")
            pg.reload(); pg.wait_for_selector(".vw-sw")
            ok("mode_remembered_after_reload", pg.get_attribute('.vw-sw button[data-m="report"]', "aria-pressed") == "true")
            # التصدير
            mode("list")
            with pg.expect_download() as dl: pg.click("#vw-csv")
            p = dl.value.path(); txt = open(p, encoding="utf-8-sig").read()
            ok("coa_csv_export", txt.count("\n") >= len(accts) and accts[0]["code"] in txt)

            # ---- الأطراف والأصناف والمستودعات ----
            parties = api(f"/api/companies/{cid}/parties")["rows"]
            for h, kind in (("customers", "customer"), ("suppliers", "supplier")):
                go(h); pg.wait_for_selector(".vw-sw"); n = sum(1 for x in parties if x["kind"] == kind)
                ok(f"{h}_list", pg.locator(".vw-t tbody tr:not(.tot)").count() == n)
                mode("cards"); ok(f"{h}_cards", pg.locator(".vw-card").count() == n); mode("report"); ok(f"{h}_report", pg.locator(".vw-g").count() >= 1)
            items = api(f"/api/companies/{cid}/items")["rows"]
            go("items"); pg.wait_for_selector(".vw-sw"); ok("items_list", pg.locator(".vw-t tbody tr:not(.tot)").count() == len(items))
            mode("cards"); ok("items_cards", pg.locator(".vw-card").count() == len(items)); mode("report"); ok("items_report", pg.locator(".vw-g").count() >= 1)
            go("warehouses"); pg.wait_for_selector(".vw-sw")
            whs = api(f"/api/companies/{cid}/warehouses")["rows"]; brs = api(f"/api/companies/{cid}/branches")["rows"]
            mode("tree"); ok("wh_tree_branch_and_wh", pg.locator(".vw-n").count() == len(whs) + len(brs) and pg.locator(".vw-n[aria-expanded]").count() == len([b for b in brs if any(w["branch_id"] == b["id"] for w in whs)]))
            ok("wh_link_in_sidebar", pg.locator('[data-sub="stock"] a[href="#/erp/warehouses"]').count() == 1)

            # ---- تجاوب الجوال ----
            pg.set_viewport_size({"width": 390, "height": 800}); go("coa"); pg.wait_for_selector(".vw-sw"); mode("tree")
            ok("mobile_no_overflow", pg.evaluate("document.documentElement.scrollWidth<=window.innerWidth+1"))
            pg.screenshot(path=f"{OUT}/03_mobile_tree.png")
            ok("no_page_errors", not errs)
            br.close()
    finally:
        srv.terminate()
    json.dump(R, open(os.path.join(ROOT, "docs", "ui_views.json"), "w"), ensure_ascii=False, indent=1)
    bad = [k for k, v in R.items() if not v]
    print(f"{len(R) - len(bad)}/{len(R)} ok"); [print("FAIL", k) for k in bad]; print("errs", errs)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
