# -*- coding: utf-8 -*-
"""تأكيد البريد واستعادة كلمة المرور: الرسائل والروابط، الاستخدام مرة واحدة، الانتهاء، التهدئة، وربط الصلاحيات (جهة/شهادة) بالتأكيد."""
import os, re, time, unittest
from unittest import mock
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app
from server import emailv

OWNER = "owner@x.com"
TF = {"t": "tf", "q": "س", "ans": True}


class T(unittest.TestCase):
    def setUp(self):
        os.environ["ATP_OWNER_EMAIL"] = OWNER; os.environ["ATP_MAIL_FAKE"] = "1"; os.environ["ATP_PUBLIC_URL"] = "https://site.test"
        emailv.OUTBOX.clear()
        self.f = dbh.new_target(); self.app = make_app(self.f)
        self.o, self.u, self.adm, self.anon = Client(self.app), Client(self.app), Client(self.app), Client(self.app)

    def tearDown(self):
        for k in ("ATP_OWNER_EMAIL", "ATP_MAIL_FAKE", "ATP_PUBLIC_URL"): os.environ.pop(k, None)
        dbh.drop_target(self.f, self.app)

    def reg(self, c, email, name="م"):
        s, r = c.call("POST", "/api/register", {"email": email, "name": name, "password": "password123"}, token=None); self.assertEqual(s, 200, r)
        c.tok = c.call("POST", "/api/login", {"email": email, "password": "password123"}, token=None)[1]["token"]

    def test_email_escapes_name_and_states_ignore_note(self):
        self.reg(self.u, "esc@uni.edu.sa", name="<b>x</b>&")
        self.u.call("POST", "/api/email/resend", {})
        m = [x for x in emailv.OUTBOX if x["to"] == "esc@uni.edu.sa"][-1]
        self.assertNotIn("<b>x</b>", m["html"]); self.assertIn("&lt;b&gt;x&lt;/b&gt;", m["html"])
        self.assertIn("فلا حاجة لأي إجراء", m["html"]); self.assertIn("أكاديمية جمال إتقان", m["html"])

    def last_token(self, to, kind):
        for m in reversed(emailv.OUTBOX):
            if m["to"] == to and f"/#/{kind}/" in m["html"]:
                return re.search(r"/#/%s/([\w-]+)" % kind, m["html"]).group(1)

    def test_register_sends_link_and_confirm_once(self):
        self.reg(self.u, "t@uni.edu.sa")
        self.assertEqual(len(emailv.OUTBOX), 1); m = emailv.OUTBOX[0]
        self.assertIn("https://site.test/#/confirm/", m["html"]); self.assertEqual(m["to"], "t@uni.edu.sa")
        me = self.u.call("GET", "/api/me")[1]; self.assertEqual((me["mail"], me["verified"]), (True, False))
        tk = self.last_token("t@uni.edu.sa", "confirm")
        self.assertEqual(self.anon.call("POST", "/api/email/confirm", {"token": "bad"}, token=None)[0], 400)
        self.assertEqual(self.anon.call("POST", "/api/email/confirm", {"token": tk}, token=None)[0], 200)
        self.assertTrue(self.u.call("GET", "/api/me")[1]["verified"])
        self.assertEqual(self.anon.call("POST", "/api/email/confirm", {"token": tk}, token=None)[0], 400, "الرابط مرة واحدة")

    def test_resend_cooldown_and_expiry(self):
        self.reg(self.u, "t@x.com")
        self.assertEqual(self.u.call("POST", "/api/email/resend")[0], 429)
        real = time.time
        with mock.patch("server.emailv.time.time", lambda: real() + 120):
            self.assertEqual(self.u.call("POST", "/api/email/resend")[0], 200)
        self.assertEqual(len(emailv.OUTBOX), 2)
        tk = self.last_token("t@x.com", "confirm")
        with mock.patch("server.emailv.time.time", lambda: real() + 4 * 86400):
            self.assertEqual(self.anon.call("POST", "/api/email/confirm", {"token": tk}, token=None)[0], 400)

    def test_org_access_and_cert_wait_for_verification(self):
        self.o.user(OWNER)
        mk = lambda kind, t, par=None, d=None: self.o.call("POST", "/api/admin/lms", {"kind": kind, "title": t, "parent_id": par, "data": d or {}, "active": True})[1]["id"]
        co = mk("course", "مدفوعة", None, {"free": False, "cert": True, "exam": {"on": True, "count": 1, "pass": 50, "shuffle": False, "questions": [TF]}}); ls = mk("lesson", "د", co, {"free": False, "body": ["سر"]})
        oid = self.o.call("POST", "/api/admin/orgs", {"name": "ج", "domain": "uni.edu.sa", "seats": 3, "admins": ["boss@uni.edu.sa"]})[1]["id"]
        self.o.call("POST", f"/api/org/{oid}/members", {"emails": ["t@uni.edu.sa"]})
        self.reg(self.u, "t@uni.edu.sa")
        node = lambda: {n["id"]: n for n in self.u.call("GET", "/api/lms")[1]["nodes"]}[ls]["data"]
        self.assertEqual(node().get("_lk"), "plan", "عضو بلا تأكيد لا يفتح له شيء")
        self.reg(self.adm, "boss@uni.edu.sa")
        self.assertEqual(self.adm.call("GET", "/api/org")[1]["orgs"], [])
        self.assertEqual(self.adm.call("GET", f"/api/org/{oid}/members")[0], 403)
        self.assertEqual(self.u.call("POST", f"/api/quiz/{co}/start")[0], 403)
        # شهادة: اجتياز بلا تأكيد لا تُصدر، وبعده تُصدر عند الطلب
        self.o.call("PUT", f"/api/admin/lms/{co}", {"data": {"free": True, "cert": True, "exam": {"on": True, "count": 1, "pass": 50, "shuffle": False, "questions": [TF]}}})
        r = self.u.call("POST", f"/api/quiz/{co}/start")[1]; self.u.call("POST", f"/api/quiz/attempt/{r['attempt']}/answer", {"i": 0, "a": True})
        f = self.u.call("POST", f"/api/quiz/attempt/{r['attempt']}/finish")[1]
        self.assertEqual((f["pass"], f["cert"], f.get("need_verify")), (True, None, True))
        self.assertEqual(self.u.call("GET", f"/api/cert/{co}")[0], 403)
        self.anon.call("POST", "/api/email/confirm", {"token": self.last_token("t@uni.edu.sa", "confirm")}, token=None)
        self.assertTrue(self.u.call("GET", f"/api/cert/{co}")[1]["code"].startswith("ATP-"))
        self.o.call("PUT", f"/api/admin/lms/{co}", {"data": {"free": False, "cert": True}})
        self.assertEqual(node()["body"], ["سر"], "بعد التأكيد: عضو الجهة")
        self.anon.call("POST", "/api/email/confirm", {"token": self.last_token("boss@uni.edu.sa", "confirm")}, token=None)
        self.assertEqual(len(self.adm.call("GET", "/api/org")[1]["orgs"]), 1)

    def test_forgot_and_reset(self):
        self.reg(self.u, "t@x.com"); emailv.OUTBOX.clear()
        self.assertEqual(self.anon.call("POST", "/api/forgot", {"email": "nobody@x.com"}, token=None)[0], 200); self.assertEqual(emailv.OUTBOX, [])
        self.assertEqual(self.anon.call("POST", "/api/forgot", {"email": "T@x.com"}, token=None)[0], 200); self.assertEqual(len(emailv.OUTBOX), 1)
        self.assertEqual(self.anon.call("POST", "/api/forgot", {"email": "t@x.com"}, token=None)[0], 200); self.assertEqual(len(emailv.OUTBOX), 1, "تهدئة")
        tk = self.last_token("t@x.com", "reset")
        self.assertEqual(self.anon.call("POST", "/api/reset", {"token": tk, "password": "short"}, token=None)[0], 422)
        self.assertEqual(self.anon.call("POST", "/api/reset", {"token": "x", "password": "newpassword1"}, token=None)[0], 400)
        self.assertEqual(self.anon.call("POST", "/api/reset", {"token": tk, "password": "newpassword1"}, token=None)[0], 200)
        self.assertEqual(self.anon.call("POST", "/api/reset", {"token": tk, "password": "another-one1"}, token=None)[0], 400)
        self.assertIn(self.u.call("GET", "/api/me")[0], (401, 403), "الجلسات القديمة تُلغى")
        self.assertEqual(self.anon.call("POST", "/api/login", {"email": "t@x.com", "password": "password123"}, token=None)[0], 401)
        self.assertEqual(self.anon.call("POST", "/api/login", {"email": "t@x.com", "password": "newpassword1"}, token=None)[0], 200)

    def test_send_failure_is_reported_not_called_cooldown(self):
        self.reg(self.u, "t@x.com")
        real = time.time
        with mock.patch("server.emailv.send", lambda *a, **k: False), mock.patch("server.emailv.time.time", lambda: real() + 120):
            s, r = self.u.call("POST", "/api/email/resend")
        self.assertEqual(s, 502, r)

    def test_owner_always_verified_and_manual_verify(self):
        self.reg(self.o, OWNER); self.assertTrue(self.o.call("GET", "/api/me")[1]["verified"])
        self.reg(self.u, "t@x.com"); uid = self.u.call("GET", "/api/me")[1]["id"]
        self.assertIn(self.u.call("PUT", f"/api/admin/users/{uid}/verify")[0], (401, 403))
        self.assertEqual(self.o.call("PUT", f"/api/admin/users/{uid}/verify")[0], 200); self.assertTrue(self.u.call("GET", "/api/me")[1]["verified"])
        row = [t for t in self.o.call("GET", "/api/admin/progress")[1]["trainees"] if t["email"] == "t@x.com"][0]; self.assertTrue(row["verified"])
        self.assertEqual(self.o.call("PUT", "/api/admin/users/9999/verify")[0], 404)

    def test_not_configured_means_not_enforced(self):
        os.environ.pop("ATP_MAIL_FAKE")
        self.reg(self.u, "t@x.com"); me = self.u.call("GET", "/api/me")[1]
        self.assertEqual((me["mail"], me["verified"]), (False, True)); self.assertEqual(emailv.OUTBOX, [])
        self.assertEqual(self.u.call("POST", "/api/email/resend")[0], 503)


if __name__ == "__main__":
    unittest.main()
