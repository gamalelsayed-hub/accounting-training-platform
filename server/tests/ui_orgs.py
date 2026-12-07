"""الجهات: المالك ينشئ جهة من الواجهة، مسؤول الجهة يضيف متدربين ضمن المقاعد، العضو يفتح المحتوى المدفوع وغير العضو لا، والإزالة تعيد المقعد."""
import json, os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import free_port, ROOT
R = {}
def ok(n, c): R[n] = bool(c)
def api(base, m, path, body=None, tok=None):
    rq = urllib.request.Request(base + path, method=m, data=json.dumps(body).encode() if body is not None else None, headers={"content-type": "application/json", **({"authorization": "Bearer " + tok} if tok else {})})
    return json.loads(urllib.request.urlopen(rq).read() or b"{}")
def main():
    port = free_port(); db = dbh.new_target(); base = f"http://127.0.0.1:{port}"
    subprocess.run([sys.executable, "web/src/build.py"], cwd=ROOT, check=True, capture_output=True)
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env={**os.environ, "ATP_SERVE": "1", "ATP_DB": db, "ATP_OWNER_EMAIL": "owner@x.com"})
    try:
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        api(base, "POST", "/api/register", {"email": "owner@x.com", "name": "م", "password": "password123"})
        tok = api(base, "POST", "/api/login", {"email": "owner@x.com", "password": "password123"})["token"]
        mk = lambda kind, title, parent=None, data=None: api(base, "POST", "/api/admin/lms", {"kind": kind, "title": title, "parent_id": parent, "data": data or {}, "active": True}, tok)["id"]
        co = mk("course", "دورة مدفوعة", None, {"free": False}); ls = mk("lesson", "درس مدفوع", co, {"free": False, "body": ["محتوى سري للمشتركين"]})
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            errs = []
            def dev():
                pg = br.new_context(viewport={"width": 1366, "height": 1000}).new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); return pg
            def signup(pg, email, name):
                pg.goto(base + "/#/login"); pg.wait_for_selector("#sw"); pg.click("#sw"); pg.wait_for_selector("#un")
                pg.fill("#un", name); pg.fill("#ue", email); pg.fill("#up", "password123"); pg.click("#go"); pg.wait_for_function("location.hash==='#/dash'")
            O, B, A, C = dev(), dev(), dev(), dev()
            O.goto(base + "/#/login"); O.wait_for_selector("#go"); O.fill("#ue", "owner@x.com"); O.fill("#up", "password123"); O.click("#go"); O.wait_for_function("location.hash==='#/dash'")
            O.goto(base + "/#/orgs-admin"); O.wait_for_selector("#o-new"); O.click("#o-new"); O.wait_for_selector("#of-name")
            O.fill("#of-name", "جامعة تجريبية"); O.fill("#of-dom", "uni.edu.sa"); O.fill("#of-seats", "1"); O.fill("#of-adm", "boss@uni.edu.sa")
            ok("scope_tree_lists_courses", "دورة مدفوعة" in O.inner_text("#app"))
            O.click("#of-save"); O.wait_for_selector("text=جامعة تجريبية"); t = O.inner_text("#app")
            ok("org_listed_with_seats", "0 / 1" in t and "boss@uni.edu.sa" in t and "كل المحتوى" in t)
            O.click("#o-new"); O.wait_for_selector("#of-name"); O.click("#of-save"); O.wait_for_selector("#of-m .msg"); ok("empty_name_rejected", True)
            signup(B, "boss@uni.edu.sa", "المسؤول")
            B.goto(base + "/#/dash"); B.reload(); B.wait_for_selector(".who-n"); B.click(".who-n")
            ok("org_panel_link_for_admin", B.locator('a[href="#/org"]').count() == 1)
            B.goto(base + "/#/org"); B.wait_for_selector("#og-em"); ok("seats_kpi", "0 / 1" in B.inner_text("#app"))
            B.fill("#og-em", "a@uni.edu.sa\nb@uni.edu.sa\nnot-an-email"); B.click("#og-add"); B.wait_for_selector("text=لا مقاعد كافية")
            t = B.inner_text("#app")
            ok("added_and_limits_reported", "أُضيف" in t and "a@uni.edu.sa" in t and "بريد غير صالح" in t and "b@uni.edu.sa" in t and "1 / 1" in t)
            ok("not_registered_yet_chip", "لم يسجّل بعد" in B.inner_text("#og-body"))
            signup(A, "a@uni.edu.sa", "طالب أ"); A.goto(base + "/#/lesson/n%d/n%d" % (co, ls)); A.reload(); A.wait_for_selector("#fin")
            ok("member_sees_paid_content", "محتوى سري للمشتركين" in A.inner_text("#app"))
            signup(C, "b@uni.edu.sa", "طالب ب"); C.goto(base + "/#/lesson/n%d/n%d" % (co, ls)); C.reload(); C.wait_for_selector("#app .card")
            ok("non_member_blocked", "محتوى سري للمشتركين" not in C.inner_text("#app") and C.locator("#fin").count() == 0)
            B.reload(); B.wait_for_selector("#og-body tr")
            ok("registered_member_shown", "مسجّل" in B.locator("#og-body tr", has_text="a@uni.edu.sa").inner_text())
            B.fill("#og-q", "a@uni"); ok("search_filters_members", B.locator("#og-body tr").count() == 1)
            B.on("dialog", lambda d: d.accept()); B.locator("#og-body tr", has_text="a@uni.edu.sa").locator("[data-rm]").click(); B.wait_for_selector("text=0 / 1")
            A.reload(); A.wait_for_selector("#app .card"); ok("removed_member_loses_access", "محتوى سري للمشتركين" not in A.inner_text("#app"))
            # غير المسؤول لا يرى اللوحة
            C.goto(base + "/#/org"); C.wait_for_selector("#app .card"); ok("trainee_has_no_org_panel", "لا توجد جهة تديرها" in C.inner_text("#app"))
            ok("no_page_errors", not errs)
            br.close()
    finally:
        srv.terminate()
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v], "errs": []}, ensure_ascii=False))
if __name__ == "__main__": main()
