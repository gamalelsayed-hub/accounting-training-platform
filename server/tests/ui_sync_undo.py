"""مزامنة جهازين لحساب واحد: إلغاء الإكمال لا يعود بعد المزامنة، تعديلات متزامنة مع انقطاع شبكة تُدمج بلا فقد، والتصفير يمحو عند الجهاز الآخر، وحسابان على جهاز واحد لا يختلطان."""
import os, subprocess, sys, time, urllib.request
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
            errs = []
            def dev():
                ctx = br.new_context(viewport={"width": 1280, "height": 900}); pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); return ctx, pg
            def signup(pg, email, name="سعد"):
                pg.goto(base + "/#/login"); pg.wait_for_selector("#sw"); pg.click("#sw"); pg.wait_for_selector("#un")
                pg.fill("#un", name); pg.fill("#ue", email); pg.fill("#up", "password123"); pg.click("#go"); pg.wait_for_function("location.hash==='#/dash'")
            def signin(pg, email):
                pg.goto(base + "/#/login"); pg.wait_for_selector("#go"); pg.fill("#ue", email); pg.fill("#up", "password123"); pg.click("#go"); pg.wait_for_function("location.hash==='#/dash'")
            def srv_l(pg): return pg.evaluate("API.req('GET','/api/progress').then(r=>Object.keys(r.data.lessons||{}).sort())")
            def push(pg): pg.evaluate("syPush()"); time.sleep(.6)
            ca, A = dev(); signup(A, "s@x.com")
            A.evaluate("lsDone('a1');lsDone('a2');saveP()"); push(A)
            cb, B = dev(); signin(B, "s@x.com"); B.wait_for_function("Object.keys(P.lessons).length>=2")
            # 1) الإلغاء على B ثم مزامنة A: لا يعود
            B.evaluate("lsUndo('a1');saveP()"); push(B)
            ok("undo_reaches_server", srv_l(B) == ["a2"])
            A.evaluate("syPull()"); time.sleep(.5)
            ok("undo_not_resurrected_on_A", A.evaluate("!P.lessons['a1'] && !!P.lessons['a2']"))
            A.evaluate("syPull()"); time.sleep(.4)
            ok("undo_stays_after_second_pull", srv_l(A) == ["a2"])
            # 2) A دون شبكة يُكمل a3، B يُكمل a4، ثم تعود الشبكة: يجتمعان
            ca.set_offline(True)
            A.evaluate("lsDone('a3');saveP();syPush()"); time.sleep(.5)
            B.evaluate("lsDone('a4');saveP()"); push(B)
            ca.set_offline(False)
            A.evaluate("syPush()"); time.sleep(1.0); A.evaluate("syPush()"); time.sleep(1.0)
            ok("offline_edits_merge_no_loss", srv_l(B) == ["a2", "a3", "a4"])
            ok("device_A_has_all", A.evaluate("Object.keys(P.lessons).sort().join()") == "a2,a3,a4")
            # 3) B بنسخة قديمة تحاول الرفع فوق نسخة A: يُرفض ثم يُدمج (لا يطمس)
            A.evaluate("lsDone('a5');saveP()"); push(A)
            B.evaluate("lsDone('a6');saveP()"); push(B); time.sleep(.5)
            ok("stale_push_merged_not_overwritten", srv_l(B) == ["a2", "a3", "a4", "a5", "a6"])
            # 4) التصفير على A يمحو عند B بعد مزامنته
            A.evaluate("P.prog={};P.lessons={};P.tests={};P.nfq={};syReset();saveP();syPush()"); time.sleep(.8)
            B.evaluate("syPull()"); time.sleep(.6)
            ok("reset_propagates", B.evaluate("Object.keys(P.lessons).length===0") and srv_l(B) == [])
            # 5) حسابان على جهاز واحد: الخروج يمسح، والآخر نظيف، والأول يعود له تقدمه كاملًا
            A.evaluate("lsDone('k1');saveP();syPush()"); time.sleep(.8)
            A.evaluate("syLogout().then(()=>{P.user=null;saveP()})"); A.wait_for_function("Object.keys(P.lessons).length===0")
            signup(A, "t@x.com", "تركي"); ok("second_account_clean", A.evaluate("Object.keys(P.lessons).length===0") and srv_l(A) == [])
            A.evaluate("lsDone('t1');saveP();syPush()"); time.sleep(.8)
            A.evaluate("syLogout().then(()=>{P.user=null;saveP()})"); A.wait_for_function("Object.keys(P.lessons).length===0")
            signin(A, "s@x.com"); A.wait_for_function("Object.keys(P.lessons).length>=1")
            ok("first_account_restored_without_mixing", A.evaluate("Object.keys(P.lessons).sort().join()") == "k1")
            ok("no_page_errors", not errs)
    finally:
        srv.terminate(); dbh.drop_target(db)
    bad = [k for k, v in R.items() if not v]
    print(f"{len(R)-len(bad)}/{len(R)} ok", *(["FAIL: " + ",".join(bad)] if bad else []))
    if bad: print(errs)
    sys.exit(1 if bad else 0)
if __name__ == "__main__": main()
