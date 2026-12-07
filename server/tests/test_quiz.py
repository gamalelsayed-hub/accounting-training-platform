# -*- coding: utf-8 -*-
"""الاختبارات على الخادم: لا تسرّب إجابات، تصحيح فعلي، محاولات ومدة، شهادات قابلة للتحقق، وباقات تحجب المحتوى."""
import os, time, unittest
from unittest import mock
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app

OWNER = "owner@x.com"
MCQ = {"t": "mcq", "q": "طبيعة حساب العملاء؟", "opts": ["مدين", "دائن", "لا شيء"], "ans": [0], "why": "ذمم مدينة"}
MULTI = {"t": "mcq", "q": "أيها أصول؟", "opts": ["الصندوق", "الموردون", "المخزون"], "ans": [0, 2]}
TF = {"t": "tf", "q": "الصندوق حساب أصول", "ans": True}
ENT = {"t": "entry", "co": "trade", "q": "بيع نقدي 100", "entries": [[{"a": "1110", "d": 100, "c": 0}, {"a": "4100", "d": 0, "c": 100}]]}
CASE = {"t": "case", "co": "trade", "code": "C-S-01"}


def ex(**k):
    d = {"on": True, "count": 3, "pass": 60, "shuffle": False, "attempts": 0, "time": 0, "show": "end", "questions": [MCQ, TF, ENT]}
    if "pass_" in k: k["pass"] = k.pop("pass_")
    d.update(k); return d


class T(unittest.TestCase):
    def setUp(self):
        os.environ["ATP_OWNER_EMAIL"] = OWNER
        self.f = dbh.new_target(); self.app = make_app(self.f)
        self.o, self.u, self.v, self.anon = Client(self.app), Client(self.app), Client(self.app), Client(self.app)
        self.o.user(OWNER); self.u.user("t@x.com", "ترف"); self.v.user("v@x.com")
        c = lambda *a, **k: self.o.call(*a, **k)
        self.sec = c("POST", "/api/admin/lms", {"kind": "section", "title": "قسم", "data": {"skip": True}, "active": True})[1]["id"]
        self.co = c("POST", "/api/admin/lms", {"kind": "course", "title": "دورة", "parent_id": self.sec, "active": True, "data": {"free": True, "skip": True, "cert": True, "lock": "pass"}})[1]["id"]

    def tearDown(self):
        os.environ.pop("ATP_OWNER_EMAIL", None); dbh.drop_target(self.f, self.app)

    def mk(self, kind, title, parent, data=None):
        s, r = self.o.call("POST", "/api/admin/lms", {"kind": kind, "title": title, "parent_id": parent, "data": data or {}, "active": True}); self.assertEqual(s, 200, r); return r["id"]

    def set_exam(self, nid, e):
        s, r = self.o.call("PUT", f"/api/admin/lms/{nid}", {"data": {"free": True, "skip": True, "cert": True, "lock": "pass", "exam": e}}); self.assertEqual(s, 200, r)

    def run_quiz(self, cl, nid, answers):
        """answers: دالة (i,view)->إجابة"""
        s, r = cl.call("POST", f"/api/quiz/{nid}/start"); self.assertEqual(s, 200, r)
        for i, q in enumerate(r["questions"]):
            a = answers(i, q)
            if a is not None:
                self.assertEqual(cl.call("POST", f"/api/quiz/attempt/{r['attempt']}/answer", {"i": i, "a": a})[0], 200)
        s, f = cl.call("POST", f"/api/quiz/attempt/{r['attempt']}/finish"); self.assertEqual(s, 200, f); return r, f

    def right(self, i, q):
        if q["t"] == "mcq": return [q["opts"].index("مدين")]
        if q["t"] == "tf": return True
        return [{"a": "1110", "d": 100, "c": 0}, {"a": "4100", "d": 0, "c": 100}]

    def test_public_has_no_answers(self):
        self.set_exam(self.co, ex())
        nodes = self.anon.call("GET", "/api/lms")[1]["nodes"]
        c = [n for n in nodes if n["id"] == self.co][0]
        self.assertNotIn("questions", c["data"]["exam"]); self.assertEqual(c["data"]["exam"]["n"], 3)
        self.assertNotIn("ans", str(c["data"]["exam"]))
        s, r = self.u.call("POST", f"/api/quiz/{self.co}/start")
        for q in r["questions"]: self.assertFalse({"ans", "why", "entries", "variants"} & set(q))

    def test_grading_and_cert(self):
        self.set_exam(self.co, ex())
        r, f = self.run_quiz(self.u, self.co, self.right)
        self.assertEqual((f["score"], f["pass"], f["skip"]), (100, True, True)); self.assertTrue(f["cert"].startswith("ATP-"))
        self.assertEqual(self.u.call("GET", f"/api/cert/{self.co}")[1]["holder"], "ترف")
        v = self.anon.call("GET", "/api/verify/" + f["cert"])[1]; self.assertTrue(v["valid"]); self.assertEqual(v["title"], "دورة")
        self.assertEqual(self.anon.call("GET", "/api/verify/ATP-000000-000000")[0], 404)
        self.assertEqual(self.v.call("GET", f"/api/cert/{self.co}")[0], 404)
        _, f2 = self.run_quiz(self.u, self.co, self.right); self.assertEqual(f2["cert"], f["cert"])
        s, p = self.u.call("GET", "/api/progress"); self.assertTrue(p["data"]["lms"]["quiz"][f"q{self.co}"]["pass"])
        wrong = self.run_quiz(self.v, self.co, lambda i, q: None)[1]
        self.assertEqual((wrong["score"], wrong["pass"], wrong["cert"]), (0, False, None))

    def test_multi_partial_and_entry_variants(self):
        self.set_exam(self.co, ex(questions=[MULTI], count=1, pass_=100))
        mid = lambda q, idx: [q["opts"].index(x) for x in idx]
        self.assertTrue(self.run_quiz(self.u, self.co, lambda i, q: mid(q, ["الصندوق", "المخزون"]))[1]["pass"])
        self.assertFalse(self.run_quiz(self.u, self.co, lambda i, q: mid(q, ["الصندوق"]))[1]["pass"])
        self.assertFalse(self.run_quiz(self.u, self.co, lambda i, q: mid(q, ["الصندوق", "المخزون", "الموردون"]))[1]["pass"])
        self.set_exam(self.co, ex(questions=[ENT], count=1, pass_=100))
        flip = lambda i, q: [{"a": "4100", "d": 0, "c": 100}, {"a": "1110", "d": 100, "c": 0}]
        self.assertTrue(self.run_quiz(self.u, self.co, flip)[1]["pass"])
        bad = lambda i, q: [{"a": "1110", "d": 100, "c": 0}, {"a": "4100", "d": 0, "c": 90}]
        self.assertFalse(self.run_quiz(self.u, self.co, bad)[1]["pass"])
        self.assertFalse(self.run_quiz(self.u, self.co, lambda i, q: [{"a": "1110", "d": 100, "c": 0}, {"a": "5100", "d": 0, "c": 100}])[1]["pass"])

    def test_case_question_resolved_server_side(self):
        self.set_exam(self.co, ex(questions=[CASE], count=1, pass_=100))
        s, r = self.u.call("POST", f"/api/quiz/{self.co}/start")
        self.assertEqual(r["questions"][0]["t"], "entry"); self.assertIn("بيع آجل", r["questions"][0]["q"])
        self.assertNotIn("entries", r["questions"][0])
        a = r["attempt"]
        self.u.call("POST", f"/api/quiz/attempt/{a}/answer", {"i": 0, "a": [{"a": "1200", "d": 1150, "c": 0}, {"a": "4100", "d": 0, "c": 1000}, {"a": "2310", "d": 0, "c": 150}]})
        f = self.u.call("POST", f"/api/quiz/attempt/{a}/finish")[1]
        self.assertIn("score", f)

    def test_attempts_limit_and_resume(self):
        self.set_exam(self.co, ex(attempts=2))
        s, r1 = self.u.call("POST", f"/api/quiz/{self.co}/start"); s, r1b = self.u.call("POST", f"/api/quiz/{self.co}/start")
        self.assertEqual(r1["attempt"], r1b["attempt"], "نفس المحاولة المفتوحة تُستأنف ولا تستهلك محاولة جديدة")
        self.u.call("POST", f"/api/quiz/attempt/{r1['attempt']}/finish")
        self.run_quiz(self.u, self.co, self.right)
        self.assertEqual(self.u.call("POST", f"/api/quiz/{self.co}/start")[0], 403)
        st = self.u.call("GET", f"/api/quiz/{self.co}/status")[1]; self.assertEqual((st["att"], st["left"]), (2, 0))

    def test_answer_once_and_foreign_attempt(self):
        self.set_exam(self.co, ex())
        s, r = self.u.call("POST", f"/api/quiz/{self.co}/start"); a = r["attempt"]
        self.assertEqual(self.u.call("POST", f"/api/quiz/attempt/{a}/answer", {"i": 1, "a": True})[0], 200)
        self.assertEqual(self.u.call("POST", f"/api/quiz/attempt/{a}/answer", {"i": 1, "a": False})[0], 409)
        self.assertEqual(self.u.call("POST", f"/api/quiz/attempt/{a}/answer", {"i": 9, "a": True})[0], 422)
        self.assertEqual(self.u.call("POST", f"/api/quiz/attempt/{a}/answer", {"i": 0, "a": [99]})[0], 422)
        self.assertEqual(self.v.call("POST", f"/api/quiz/attempt/{a}/answer", {"i": 0, "a": [0]})[0], 404)
        self.assertEqual(self.v.call("POST", f"/api/quiz/attempt/{a}/finish")[0], 404)
        self.assertIn(self.anon.call("POST", f"/api/quiz/{self.co}/start")[0], (401, 403))
        f = self.u.call("POST", f"/api/quiz/attempt/{a}/finish")[1]
        self.assertEqual(self.u.call("POST", f"/api/quiz/attempt/{a}/answer", {"i": 0, "a": [0]})[0], 409)
        self.assertEqual(self.u.call("POST", f"/api/quiz/attempt/{a}/finish")[1]["score"], f["score"])

    def test_show_after_feedback_only_when_enabled(self):
        self.set_exam(self.co, ex(show="after"))
        s, r = self.u.call("POST", f"/api/quiz/{self.co}/start")
        fb = self.u.call("POST", f"/api/quiz/attempt/{r['attempt']}/answer", {"i": 1, "a": False})[1]
        self.assertEqual(fb["ok"], False); self.assertIn("صح", fb["sol"])
        self.set_exam(self.co, ex(show="never"))
        self.u.call("POST", f"/api/quiz/attempt/{r['attempt']}/finish")
        s, r = self.v.call("POST", f"/api/quiz/{self.co}/start")
        self.assertEqual(self.v.call("POST", f"/api/quiz/attempt/{r['attempt']}/answer", {"i": 1, "a": False})[1], {"recorded": True})
        self.assertNotIn("review", self.v.call("POST", f"/api/quiz/attempt/{r['attempt']}/finish")[1])

    def test_time_limit(self):
        self.set_exam(self.co, ex(time=1))
        s, r = self.u.call("POST", f"/api/quiz/{self.co}/start"); a = r["attempt"]
        self.assertTrue(0 < r["seconds_left"] <= 60)
        self.u.call("POST", f"/api/quiz/attempt/{a}/answer", {"i": 1, "a": True})
        real = time.time
        with mock.patch("server.quiz.time.time", lambda: real() + 120):
            s, e = self.u.call("POST", f"/api/quiz/attempt/{a}/answer", {"i": 0, "a": [0]})
            self.assertEqual(s, 409)
        f = self.u.call("POST", f"/api/quiz/attempt/{a}/finish")[1]
        self.assertEqual(f["score"], 33, "الإجابة المسلّمة قبل الوقت فقط تُحتسب")

    def test_paid_content_stripped_and_sequential_lock(self):
        paid = self.mk("course", "مدفوعة", self.sec, {"free": False, "lock": "none"})
        pl = self.mk("lesson", "درس مدفوع", paid, {"video": "https://youtu.be/abc", "body": ["سر"], "free": False})
        fl = self.mk("lesson", "درس مجاني", paid, {"video": "https://youtu.be/xyz", "body": ["مفتوح"], "free": True})
        gl = lambda c: {n["id"]: n for n in c.call("GET", "/api/lms")[1]["nodes"]}
        n = gl(self.u)
        self.assertNotIn("video", n[pl]["data"]); self.assertNotIn("body", n[pl]["data"]); self.assertEqual(n[pl]["data"]["_lk"], "plan")
        self.assertEqual(n[fl]["data"]["body"], ["مفتوح"])
        self.assertEqual(gl(self.anon)[pl]["data"].get("_lk"), "plan")
        self.assertEqual(self.o.call("PUT", f"/api/admin/users/{self.u.call('GET', '/api/me')[1]['id']}/plan", {"plan": "pro"})[0], 200)
        self.assertEqual(self.u.call("GET", "/api/me")[1]["plan"], "pro")
        self.assertEqual(gl(self.u)[pl]["data"]["body"], ["سر"]); self.assertEqual(gl(self.v)[pl]["data"].get("_lk"), "plan")
        self.assertIn(self.v.call("PUT", "/api/admin/users/1/plan", {"plan": "pro"})[0], (401, 403))
        self.assertEqual(self.o.call("PUT", "/api/admin/users/1/plan", {"plan": "gold"})[0], 422)
        # قفل التسلسل بالنجاح
        a = self.mk("lesson", "أ", self.co, {"video": "v1", "body": ["1"], "exam": ex(questions=[TF], count=1, pass_=100)}); b = self.mk("lesson", "ب", self.co, {"video": "v2", "body": ["2"]})
        self.assertEqual(gl(self.v)[b]["data"]["_lk"], "seq"); self.assertNotIn("body", gl(self.v)[b]["data"])
        self.run_quiz(self.v, a, lambda i, q: True)
        self.assertEqual(gl(self.v)[b]["data"]["body"], ["2"])
        self.assertEqual(gl(self.u)[b]["data"]["_lk"], "seq")
        # اجتياز اختبار الدورة (تخطّي) يفتح الدروس
        self.set_exam(self.co, ex(questions=[TF], count=1, pass_=100))
        self.run_quiz(self.u, self.co, lambda i, q: True)
        self.assertEqual(gl(self.u)[b]["data"]["body"], ["2"])

    def test_paid_quiz_blocked_without_plan(self):
        paid = self.mk("course", "مدفوعة", self.sec, {"free": False})
        self.set_exam(paid, ex()) if False else None
        s, r = self.o.call("PUT", f"/api/admin/lms/{paid}", {"data": {"free": False, "exam": ex()}}); self.assertEqual(s, 200, r)
        self.assertEqual(self.u.call("POST", f"/api/quiz/{paid}/start")[0], 403)
        self.assertEqual(self.o.call("POST", f"/api/quiz/{paid}/start")[0], 200)


if __name__ == "__main__":
    unittest.main()
