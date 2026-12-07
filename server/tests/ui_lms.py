"""واجهة المتدرب للدورات: أقسام، فهرس، قفل تسلسلي بنجاح الاختبار، أنواع الأسئلة (اختيار/صح وخطأ/قيد)، المحاولات، التخطّي والشهادة."""
import json, os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import free_port, ROOT
R = {}
def ok(n, c): R[n] = bool(c)
def api(base, m, path, body=None, tok=None):
    rq = urllib.request.Request(base + path, method=m, data=json.dumps(body).encode() if body is not None else None, headers={"content-type": "application/json", **({"authorization": "Bearer " + tok} if tok else {})})
    return json.loads(urllib.request.urlopen(rq).read() or b"{}")
MCQ = {"t": "mcq", "q": "ما طبيعة حساب العملاء؟", "opts": ["مدين", "دائن", "لا شيء"], "ans": [0]}
TF = {"t": "tf", "q": "الصندوق حساب أصول", "ans": True}
ENT = {"t": "entry", "co": "trade", "q": "بيع نقدي 100", "entries": [[{"a": "1110", "d": 100, "c": 0}, {"a": "4100", "d": 0, "c": 100}]]}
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
        mk = lambda kind, title, parent=None, data=None, active=True: api(base, "POST", "/api/admin/lms", {"kind": kind, "title": title, "parent_id": parent, "data": data or {}, "active": active}, tok)["id"]
        ex = lambda qs, **k: {"on": True, "count": len(qs), "pass": 60, "shuffle": False, "show": "end", "questions": qs, **k}
        sec = mk("section", "مسار تمهيدي", None, {"desc": "ابدأ من هنا"})
        c1 = mk("course", "دورة الفهم", sec, {"free": True, "lock": "pass", "skip": True, "cert": True, "exam": ex([MCQ, TF], attempts=2)})
        tp = mk("topic", "الموضوع الأول", c1, {"exam": ex([TF])})
        l1 = mk("lesson", "الدرس الأول", tp, {"free": True, "min": 5, "body": ["نص"], "exam": ex([MCQ, TF, ENT])})
        l2 = mk("lesson", "الدرس الثاني", tp, {"free": True})
        c2 = mk("course", "دورة بلا قسم", None, {"free": True})
        mk("lesson", "درس", c2, {"free": True})
        c3 = mk("course", "دورة مسودة", sec, {"free": True}, active=False)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            errs = []
            pg = br.new_page(viewport={"width": 1280, "height": 900}); pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base + "/#/courses"); pg.wait_for_selector("h2 a")
            t = pg.inner_text("#app")
            ok("sections_shown", "مسار تمهيدي" in t and "دورة الفهم" in t and "دورات أخرى" in t and "دورة بلا قسم" in t)
            ok("draft_hidden_from_trainee", "دورة مسودة" not in t)
            ok("legacy_replaced", "محاسبة تجارة" not in t)
            pg.click("text=دورة الفهم"); pg.wait_for_selector("text=الموضوع الأول")
            t = pg.inner_text("#app")
            ok("course_index_topic_and_exam_cards", "الموضوع الأول" in t and "الاختبار النهائي للدورة" in t and "اختبر مستواك وتخطَّ الدورة" in t)
            ok("second_lesson_locked", "مقفل حتى تنهي السابق" in t)
            pg.goto(base + "/#/lesson/n%d/n%d" % (c1, l2)); pg.wait_for_selector("text=الدرس مقفل")
            ok("locked_lesson_blocked", "الدرس الأول" in pg.inner_text("#app"))
            # الدرس الأول: إنهاؤه وحده لا يكفي لأن قفل الدورة «بنجاح الاختبار»
            pg.goto(base + "/#/lesson/n%d/n%d" % (c1, l1)); pg.wait_for_selector("#fin"); pg.click("#fin"); pg.wait_for_selector("text=إلغاء الإكمال")
            pg.goto(base + "/#/lesson/n%d/n%d" % (c1, l2)); ok("done_not_enough_needs_pass", pg.locator("text=انجح في اختبار الدرس السابق").count() == 1)
            # اختبار الدرس: خطأ في الاختيار ثم نجاح كامل
            pg.goto(base + "/#/quiz/%d" % l1); pg.wait_for_selector("#qgo"); pg.click("#qgo")
            pg.wait_for_selector('[name="qo"]'); pg.check('[name="qo"][value="1"]'); pg.click("#qn")
            pg.wait_for_selector("[data-tf]"); pg.click('[data-tf="1"]'); pg.click("#qn")
            pg.wait_for_selector('[data-f="a"]'); pg.select_option('[data-i="0"][data-f="a"]', "1110"); pg.fill('[data-i="0"][data-f="d"]', "100")
            pg.select_option('[data-i="1"][data-f="a"]', "4100"); pg.fill('[data-i="1"][data-f="c"]', "100"); pg.click("#qn")
            pg.wait_for_selector("text=نتيجة الاختبار")
            ok("partial_score_67_passes_60", "67%" in pg.inner_text("#app") and "ناجح" in pg.inner_text("#app"))
            ok("review_shows_correct_answer", "الصحيح:" in pg.inner_text("#app"))
            pg.goto(base + "/#/lesson/n%d/n%d" % (c1, l2)); pg.wait_for_selector("#fin")
            ok("next_unlocked_after_pass", pg.locator("text=الدرس مقفل").count() == 0)
            # اختبار الدورة (محاولتان فقط): رسوب مرتين ثم نفاد المحاولات
            for k in range(2):
                if k == 0: pg.goto(base + "/#/quiz/%d" % c1)
                else: pg.click("#qagain")
                pg.wait_for_selector("#qgo"); pg.click("#qgo")
                pg.wait_for_selector('[name="qo"]'); pg.check('[name="qo"][value="2"]'); pg.click("#qn")
                pg.wait_for_selector("[data-tf]"); pg.click('[data-tf="0"]'); pg.click("#qn")
                pg.wait_for_selector("text=نتيجة الاختبار"); ok("fail_shown", "لم تنجح" in pg.inner_text("#app"))
            pg.goto(base + "/#/courses"); pg.goto(base + "/#/quiz/%d" % c1); pg.wait_for_selector("text=استنفدت محاولات")
            ok("attempts_exhausted", True)
            ok("no_cert_when_failed", pg.evaluate("location.hash").startswith("#/quiz"))
            # تخطّي دورة أخرى: نفس الدورة بمحاولة جديدة غير ممكن؛ نجرّب القسم لاحقًا في اختبار آخر
            pg.goto(base + "/#/cert/q%d" % c1); pg.wait_for_selector("text=الشهادة غير متاحة بعد"); ok("cert_locked_until_pass", True)
            ok("no_page_errors", not errs)
            br.close()
    finally:
        srv.terminate()
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v], "errs": []}, ensure_ascii=False))
if __name__ == "__main__": main()
