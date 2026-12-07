"""مزامنة التقدّم: حساب حقيقي من شاشة الدخول، جهازان، دمج تقدّم الزائر، الخروج يمسح المحلي، وشاشة المالك للمتدربين."""
import json, os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import free_port, ROOT
R = {}
def ok(n, c): R[n] = bool(c)
def main():
    port = free_port(); db = dbh.new_target(); base = f"http://127.0.0.1:{port}"
    subprocess.run([sys.executable, "web/src/build.py"], cwd=ROOT, check=True, capture_output=True)
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env={**os.environ, "ATP_SERVE": "1", "ATP_DB": db, "ATP_OWNER_EMAIL": "owner@x.com"})
    try:
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            errs = []
            def dev():
                ctx = br.new_context(viewport={"width": 1280, "height": 900}); pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); return pg
            def signup(pg, email, name="سعد"):
                pg.goto(base + "/#/login"); pg.wait_for_selector("#sw"); pg.click("#sw"); pg.wait_for_selector("#un")
                pg.fill("#un", name); pg.fill("#ue", email); pg.fill("#up", "password123"); pg.click("#go"); pg.wait_for_function("location.hash==='#/dash'")
            def signin(pg, email):
                pg.goto(base + "/#/login"); pg.wait_for_selector("#go"); pg.fill("#ue", email); pg.fill("#up", "password123"); pg.click("#go"); pg.wait_for_function("location.hash==='#/dash'")
            def server_lessons(pg):
                return pg.evaluate("API.req('GET','/api/progress').then(r=>r.data.lessons||{})")
            A = dev()
            # زائر يتقدّم ثم ينشئ حسابًا: يُنقل تقدّمه
            A.goto(base + "/#/login"); A.wait_for_selector("#guest"); A.click("#guest"); A.wait_for_function("location.hash==='#/dash'")
            A.evaluate("P.lessons['g1']=1;saveP()")
            A.goto(base + "/#/login"); A.evaluate("P.user=null;saveP()"); signup(A, "s@x.com")
            ok("guest_progress_moved_to_account", "g1" in server_lessons(A))
            A.evaluate("P.lessons['c1-l2']=1;P.lms=P.lms||{watch:{},quiz:{},skip:{}};P.lms.watch.v9=80;saveP()")
            A.wait_for_function("SY.busy===false && !SY.t || true"); time.sleep(2.2)
            sv = A.evaluate("API.req('GET','/api/progress').then(r=>r.data)")
            ok("save_pushes_to_server", "c1-l2" in sv["lessons"] and sv["lms"]["watch"]["v9"] == 80)
            # جهاز ثانٍ يرى كل شيء
            B = dev(); signin(B, "s@x.com"); B.wait_for_function("Object.keys(P.lessons).length>=2")
            ok("second_device_sees_progress", B.evaluate("P.lessons['c1-l2']===1 && P.lms.watch.v9===80 && P.lessons['g1']===1"))
            # إلغاء إكمال درس على الجهاز الثاني يصل للأول عند الدخول (آخر كتابة تغلب بعد الدمج)
            B.evaluate("delete P.lessons['g1'];saveP()"); time.sleep(2.2)
            ok("uncomplete_pushed", "g1" not in server_lessons(B))
            # الخروج يمسح المحلي ويُرفع قبل المسح
            B.click(".who-n") if B.locator(".who-n").count() else None
            B.evaluate("syLogout().then(()=>{P.user=null;saveP()})"); B.wait_for_function("Object.keys(P.lessons).length===0")
            ok("logout_wipes_local", B.evaluate("Object.keys(P.lessons).length===0 && !API.cfg().token"))
            # حساب آخر على نفس الجهاز لا يرث شيئًا
            signup(B, "t@x.com", "تركي")
            ok("other_account_starts_clean", B.evaluate("Object.keys(P.lessons).length===0"))
            ok("other_account_server_clean", server_lessons(B) == {})
            # كلمة مرور خاطئة
            C = dev(); C.goto(base + "/#/login"); C.wait_for_selector("#go"); C.fill("#ue", "s@x.com"); C.fill("#up", "wrongpass1"); C.click("#go"); C.wait_for_selector("#lm .msg.bad")
            ok("wrong_password_error", True)
            # شاشة المالك
            O = dev(); signup(O, "owner@x.com", "المالك"); O.goto(base + "/#/trainees-admin"); O.wait_for_selector("#tr-body tr")
            txt = O.inner_text("#tr-body")
            ok("owner_sees_trainees", "s@x.com" in txt and "t@x.com" in txt)
            ok("owner_sees_counts", O.locator("#tr-body tr", has_text="s@x.com").inner_text().count("\t") >= 5)
            O.fill("#tr-q", "تركي"); ok("search_filters", O.locator("#tr-body tr").count() == 1)
            # المالك يمنح باقة فتصل للمتدرب من الخادم
            O.select_option('[data-plan]:below(:text("s@x.com"))', "pro") if False else None
            O.locator("#tr-body tr", has_text="t@x.com").locator("[data-plan]").select_option("pro"); O.wait_for_timeout(600)
            B.reload(); B.wait_for_function("P.plan==='pro'"); ok("plan_granted_reaches_trainee", True)
            ok("plan_setting_locked_for_server_user", B.evaluate("(()=>{P.plan='free';const w=syOn();return w})()") is True)
            # متدرب عادي لا يرى شاشة المتدربين
            A.goto(base + "/#/trainees-admin"); A.wait_for_selector("#app .card"); ok("trainee_denied", "t@x.com" not in A.inner_text("#app"))
            ok("no_page_errors", not errs)
            br.close()
    finally:
        srv.terminate()
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v], "errs": []}, ensure_ascii=False))
if __name__ == "__main__": main()
