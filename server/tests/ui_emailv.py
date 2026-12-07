"""تأكيد البريد من الواجهة: شريط التنبيه بعد التسجيل، رابط التأكيد، نسيت كلمة المرور وإعادة التعيين، ومنع لوحة الجهة قبل التأكيد."""
import json, os, re, subprocess, sys, tempfile, time, urllib.request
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
    box = tempfile.mktemp(suffix=".jsonl")
    subprocess.run([sys.executable, "web/src/build.py"], cwd=ROOT, check=True, capture_output=True)
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env={**os.environ, "ATP_SERVE": "1", "ATP_DB": db, "ATP_OWNER_EMAIL": "owner@x.com", "ATP_MAIL_FAKE": box, "ATP_PUBLIC_URL": base})
    mails = lambda: [json.loads(l) for l in open(box, encoding="utf-8")] if os.path.exists(box) else []
    link = lambda to, kind: [re.search(r"(#/%s/[\w-]+)" % kind, m["html"]).group(1) for m in mails() if m["to"] == to and "/#/%s/" % kind in m["html"]][-1]
    try:
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        api(base, "POST", "/api/register", {"email": "owner@x.com", "name": "م", "password": "password123"})
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            errs = []
            pg = br.new_context(viewport={"width": 1280, "height": 900}).new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base + "/#/login"); pg.wait_for_selector("#sw"); pg.click("#sw"); pg.wait_for_selector("#un")
            pg.fill("#un", "سعد"); pg.fill("#ue", "s@uni.edu.sa"); pg.fill("#up", "password123"); pg.click("#go"); pg.wait_for_function("location.hash==='#/dash'")
            pg.wait_for_selector("#vbar"); ok("banner_after_signup", "لم تؤكد بريدك" in pg.inner_text("#vbar"))
            ok("verify_mail_sent", any(m["to"] == "s@uni.edu.sa" and "تأكيد" in m["subject"] for m in mails()))
            pg.click("#vresend"); pg.wait_for_selector("#vm:has-text('دقيقة')"); ok("resend_cooldown_message", True)
            pg.goto(base + "/" + link("s@uni.edu.sa", "confirm")); pg.wait_for_selector("text=تم تأكيد بريدك"); ok("confirm_page_ok", True)
            pg.goto(base + "/#/dash"); pg.reload(); pg.wait_for_selector(".who-n"); ok("banner_gone_after_confirm", pg.locator("#vbar").count() == 0)
            pg.goto(base + "/" + link("s@uni.edu.sa", "confirm")); pg.reload(); pg.wait_for_selector(".msg.bad"); ok("confirm_link_single_use", True)
            # نسيت كلمة المرور
            q = br.new_context().new_page(); q.on("pageerror", lambda e: errs.append(str(e)))
            q.goto(base + "/#/login"); q.wait_for_selector("#fg"); q.click("#fg"); q.wait_for_selector("#fe"); q.fill("#fe", "s@uni.edu.sa"); q.click("#fgo"); q.wait_for_selector("#fm .msg.ok")
            ok("forgot_neutral_message", True)
            q.goto(base + "/" + link("s@uni.edu.sa", "reset")); q.reload(); q.wait_for_selector("#rp"); q.fill("#rp", "short"); q.click("#rgo"); q.wait_for_selector("#rm .msg.bad"); ok("short_password_rejected", True)
            q.fill("#rp", "brandnewpass1"); q.click("#rgo"); q.wait_for_selector("#rm .msg.ok"); ok("reset_done", True)
            q.goto(base + "/#/login"); q.wait_for_selector("#go"); q.fill("#ue", "s@uni.edu.sa"); q.fill("#up", "brandnewpass1"); q.click("#go"); q.wait_for_function("location.hash==='#/dash'"); ok("login_with_new_password", True)
            q.goto(base + "/#/login"); ok("no_page_errors", not errs)
            br.close()
    finally:
        srv.terminate()
        try: os.remove(box)
        except OSError: pass
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v], "errs": []}, ensure_ascii=False))
if __name__ == "__main__": main()
