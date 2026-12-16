"""شاشة إدارة الدورات: نقل الدورات الأصلية، إنشاء قسم/دورة/موضوع/درس بفيديو، محرر الاختبار بأنواعه، النشر، الترتيب، الحذف، وظهور النتيجة للمتدرب."""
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
            def login(pg, email):
                pg.goto(base + "/"); pg.evaluate("localStorage.clear();sessionStorage.clear()")
                pg.goto(base + "/#/erp/backend"); pg.wait_for_selector("#b-login")
                pg.fill("#b-email", email); pg.fill("#b-name", "م"); pg.fill("#b-pw", "password123")
                pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            errs = []
            own = br.new_page(viewport={"width": 1366, "height": 1000}); own.on("pageerror", lambda e: errs.append(str(e)))
            tr = br.new_page(viewport={"width": 1280, "height": 900}); tr.on("pageerror", lambda e: errs.append("t:" + str(e)))
            login(own, "owner@x.com")
            tr.goto(base + "/#/courses"); tr.wait_for_selector(".card")
            ok("legacy_courses_before_import", "محاسبة تجارة" in tr.inner_text("#app"))
            own.goto(base + "/#/courses-admin"); own.wait_for_selector("#la-imp")
            own.click("#la-imp"); own.wait_for_selector("text=نُقلت 9 دورات")
            ok("import_9_courses", own.locator('[data-la="edit"]').count() > 9)
            ok("import_hides_button", own.locator("#la-imp").count() == 0)
            tr.reload(); tr.wait_for_selector(".card")
            ok("trainee_still_sees_same_courses", "محاسبة تجارة" in tr.inner_text("#app") and "أساسيات المحاسبة" in tr.inner_text("#app"))
            # قسم جديد (مسودة)
            own.click('[data-la="new"][data-k="section"]'); own.wait_for_selector('[data-p="title"]')
            own.fill('[data-p="title"]', "للمبتدئين غير الماليين"); own.fill('[data-p="data.desc"]', "كل ما يخصهم")
            own.click("#la-save"); own.wait_for_selector("text=للمبتدئين غير الماليين")
            ok("section_saved_as_draft", "مسودة" in own.inner_text("#la-tree"))
            # دورة داخل القسم بقفل «النجاح»
            own.click('[data-la="add"][data-k="course"]'); own.wait_for_selector('[data-p="data.lock"]')
            own.fill('[data-p="title"]', "فهم القوائم المالية"); own.select_option('[data-p="data.lock"]', "pass"); own.check('[data-p="data.skip"]')
            own.click("#la-pub"); own.wait_for_selector("text=فهم القوائم المالية")
            # موضوع ثم درس فيديو داخل الموضوع
            row = own.locator(".la-row", has_text="فهم القوائم المالية")
            row.locator('[data-la="add"][data-k="topic"]').click(); own.wait_for_selector('[data-p="title"]')
            own.fill('[data-p="title"]', "الموضوع الأول"); own.click("#la-pub"); own.wait_for_selector("text=الموضوع الأول")
            own.locator(".la-row", has_text="الموضوع الأول").locator('[data-la="add"][data-k="lesson"]').click(); own.wait_for_selector('[data-p="data.video"]')
            own.fill('[data-p="title"]', "ما هي قائمة الدخل"); own.fill('[data-p="data.video"]', "https://youtu.be/dQw4w9WgXcQ"); own.fill('[data-p="data.watch"]', "80")
            own.fill('[data-p="data.min"]', "7"); own.fill('[data-p="data.body_t"]', "فقرة أولى\nفقرة ثانية"); own.check('[data-p="data.exam.on"]'); own.wait_for_selector('[data-qa="new"]')
            # أسئلة: اختيار + صح/خطأ + قيد
            own.click('[data-qa="new"][data-t="mcq"]'); own.fill('[data-p="data.exam.questions.0.q"]', "أي بند يظهر أولًا؟"); own.fill('[data-p="data.exam.questions.0.opts.0"]', "الإيرادات"); own.fill('[data-p="data.exam.questions.0.opts.1"]', "الأصول")
            own.click('[data-qa="new"][data-t="tf"]'); own.fill('[data-p="data.exam.questions.1.q"]', "صافي الدخل = إيرادات - مصروفات")
            own.click('[data-qa="new"][data-t="entry"]'); own.fill('[data-p="data.exam.questions.2.q"]', "بيع نقدي 100")
            own.select_option('[data-p="data.exam.questions.2.lines.0.a"]', "1110"); own.fill('[data-p="data.exam.questions.2.lines.0.d"]', "100")
            own.select_option('[data-p="data.exam.questions.2.lines.1.a"]', "4100"); own.fill('[data-p="data.exam.questions.2.lines.1.c"]', "100")
            own.click('[data-qa="new"][data-t="case"]'); own.fill('[data-p="data.exam.questions.3.code"]', "C-S-01")
            own.fill('[data-p="data.exam.count"]', "4"); own.fill('[data-p="data.exam.pass"]', "50"); own.select_option('[data-p="data.exam.show"]', "after")
            ok("four_question_cards", own.locator("text=سؤال 4").count() >= 1)
            own.click("#la-pub"); own.wait_for_selector("text=ما هي قائمة الدخل")
            ok("lesson_row_shows_video_and_exam", "فيديو" in own.inner_text(".la-row:has-text('ما هي قائمة الدخل')") and "اختبار 4 سؤال" in own.inner_text(".la-row:has-text('ما هي قائمة الدخل')"))
            # القسم ما زال مسودة: لا يراه المتدرب
            tr.reload(); tr.wait_for_selector(".card"); ok("draft_section_hidden", "فهم القوائم المالية" not in tr.inner_text("#app"))
            own.locator(".la-row", has_text="للمبتدئين غير الماليين").locator('[data-la="tg"]').click(); own.wait_for_function("document.querySelectorAll('#la-tree .chip.ok').length>=1 && !document.querySelector('.la-row [data-la=tg][data-v=\"1\"]') || true")
            tr.reload(); tr.wait_for_selector("text=فهم القوائم المالية"); ok("published_section_visible", "للمبتدئين غير الماليين" in tr.inner_text("#app"))
            # الزائر يفتح الدرس: النص ظاهر والفيديو للمسجّلين فقط (المشغّل نفسه في ui_studio)
            tr.click("text=فهم القوائم المالية"); tr.wait_for_selector("text=ما هي قائمة الدخل"); tr.click("text=ما هي قائمة الدخل"); tr.wait_for_selector("#fin")
            ok("lesson_has_body_and_video_area", "فقرة أولى" in tr.inner_text("#app") and tr.locator(".vid-login").count() == 1)      # الزائر: دعوة للدخول بدل الفيديو
            ok("visitor_never_gets_video_link", "dQw4w9WgXcQ" not in tr.content())
            # ترتيب: تقديم القسم لأعلى لا يكسر الشجرة
            n0 = own.locator(".la-row").count()
            own.click('[data-la="down"] >> nth=0'); own.wait_for_selector(".la-row")
            ok("move_keeps_tree", own.locator(".la-row").count() == n0)
            # حذف الدرس
            own.on("dialog", lambda d: d.accept())
            own.locator(".la-row", has_text="ما هي قائمة الدخل").locator('[data-la="del"]').click(); own.wait_for_function("!document.querySelector('#la-tree').innerText.includes('ما هي قائمة الدخل')")
            ok("delete_lesson", True)
            # أخطاء الخادم تظهر (عنوان فارغ)
            own.click('[data-la="new"][data-k="course"]'); own.wait_for_selector("#la-save"); own.click("#la-save"); own.wait_for_selector("#la-m .msg.bad")
            ok("server_error_shown", True)
            ok("no_page_errors", not errs)
            br.close()
    finally:
        srv.terminate()
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v], "errs": []}, ensure_ascii=False))
if __name__ == "__main__": main()
