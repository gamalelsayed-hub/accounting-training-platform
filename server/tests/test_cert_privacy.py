# -*- coding: utf-8 -*-
"""الشهادات: لا تُصدر إلا من نتيجة محفوظة في الخادم، والإصدار لا يتكرر، والتحقق العام برقم الشهادة لا يكشف غيرها،
واسم الحامل لقطة وقت الإصدار، وعلى PostgreSQL لا يقرأ مستخدمٌ شهادة غيره مباشرة من الجدول."""
import unittest
from server.tests import dbh
from server.tests import test_quiz as tq


class C(unittest.TestCase):
    setUp, tearDown, set_exam, run_quiz, right = tq.T.setUp, tq.T.tearDown, tq.T.set_exam, tq.T.run_quiz, tq.T.right

    def wrong(self, i, q):
        return None

    def issue(self, cl):
        self.set_exam(self.co, tq.ex())
        r, f = self.run_quiz(cl, self.co, self.right); self.assertTrue(f.get("cert"), f); return f["cert"]

    def test_no_cert_without_server_pass_and_no_forgery(self):
        self.set_exam(self.co, tq.ex())
        self.assertEqual(self.u.call("GET", f"/api/cert/{self.co}")[0], 404)
        s, r = self.u.call("POST", f"/api/quiz/{self.co}/start")
        self.u.call("POST", f"/api/quiz/attempt/{r['attempt']}/finish")                  # صفر إجابات = رسوب
        self.assertEqual(self.u.call("GET", f"/api/cert/{self.co}")[0], 404, "الرسوب لا يصدر شهادة")
        for forged in ({"score": 100, "passed": True}, {"data": {"lms": {"quiz": {str(self.co): {"pass": True, "best": 100}}}}}):
            self.u.call("PUT", "/api/progress", forged)                                  # تلاعب من المتصفح
        self.assertEqual(self.u.call("GET", f"/api/cert/{self.co}")[0], 404)
        self.assertEqual(self.u.call("POST", f"/api/quiz/attempt/{r['attempt']}/answer", {"i": 0, "a": True})[0], 409, "المحاولة المنتهية مغلقة")

    def test_issue_is_idempotent_and_holder_is_snapshot(self):
        code = self.issue(self.u)
        self.assertEqual(self.u.call("GET", f"/api/cert/{self.co}")[1]["code"], code)
        self.run_quiz(self.u, self.co, self.right)
        self.assertEqual(self.u.call("GET", f"/api/cert/{self.co}")[1]["code"], code, "إعادة النجاح لا تصدر شهادة ثانية")
        self.o.call("PUT", f"/api/admin/lms/{self.co}", {"title": "دورة معدّلة"})
        v = self.anon.call("GET", "/api/verify/" + code.lower())[1]
        self.assertEqual((v["valid"], v["holder"], v["title"]), (True, "ترف", "دورة"), "الاسم والعنوان لقطة وقت الإصدار")

    def test_public_verify_exposes_only_that_certificate(self):
        a = self.issue(self.u); b = self.issue(self.v)
        va, vb = [self.anon.call("GET", "/api/verify/" + c)[1] for c in (a, b)]
        self.assertNotEqual(a, b)
        for v in (va, vb):
            self.assertEqual(sorted(v), ["code", "holder", "issued", "kind", "score", "title", "valid"], "لا بريد ولا رقم مستخدم")
        self.assertEqual(self.anon.call("GET", "/api/verify/%25")[0], 404)
        self.assertEqual(self.anon.call("GET", "/api/verify/ATP-%27%20OR%201=1--")[0], 404)

    @unittest.skipUnless(dbh.BACKEND == "pg", "PostgreSQL فقط")
    def test_rls_user_reads_only_own_certificate(self):
        a = self.issue(self.u); b = self.issue(self.v)
        sup = dbh.connect(self.f)
        ua, ub = [sup.execute("SELECT id FROM users WHERE email=?", (e,)).fetchone()[0] for e in ("t@x.com", "v@x.com")]; sup.close()
        c = dbh.app_connect(self.f)
        try:
            c.set_context(user_id=ub)
            self.assertEqual([r[0] for r in c.execute("SELECT code FROM certificates").fetchall()], [b])
            c.set_context(user_id=ua)
            self.assertEqual([r[0] for r in c.execute("SELECT code FROM certificates").fetchall()], [a])
            c.set_context()
            self.assertEqual(c.execute("SELECT count(*) FROM certificates").fetchone()[0], 0, "بلا سياق لا شيء")
            c.set_context(user_id=ua)
            c.execute("UPDATE certificates SET score=0 WHERE code=?", (b,))
            c.set_context(user_id=ub)
            self.assertEqual(c.execute("SELECT score FROM certificates WHERE code=?", (b,)).fetchone()[0], 100, "لا تعديل لشهادة غيره")
        finally:
            c.close()


if __name__ == "__main__":
    unittest.main()
