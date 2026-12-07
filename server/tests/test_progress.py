# -*- coding: utf-8 -*-
"""تقدّم المتدرب على الخادم: عزل الحسابات، تنقية المفاتيح، حد الحجم، وملخص المالك."""
import os, unittest
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app

OWNER = "owner@x.com"


class T(unittest.TestCase):
    def setUp(self):
        os.environ["ATP_OWNER_EMAIL"] = OWNER
        self.f = dbh.new_target(); self.app = make_app(self.f)
        self.o, self.a, self.b, self.anon = Client(self.app), Client(self.app), Client(self.app), Client(self.app)
        self.o.user(OWNER); self.a.user("a@x.com"); self.b.user("b@x.com")

    def tearDown(self):
        os.environ.pop("ATP_OWNER_EMAIL", None); dbh.drop_target(self.f, self.app)

    def test_roundtrip_isolation_and_whitelist(self):
        s, r = self.a.call("GET", "/api/progress"); self.assertEqual((s, r["exists"], r["data"]), (200, False, {"lms": {"quiz": {}, "watch": {}, "skip": {}}}))
        self.assertEqual(self.a.call("PUT", "/api/progress", {"data": {"lessons": {"x": 1}, "lms": {"quiz": {"q1": {"pass": True}}}, "junk": {"a": 1}, "theme": "dark"}})[0], 200)
        r = self.a.call("GET", "/api/progress")[1]
        self.assertEqual(r["data"]["lms"]["quiz"], {}, "نتائج الاختبارات من الخادم فقط")
        self.assertEqual(r["data"]["lessons"], {"x": 1}); self.assertNotIn("junk", r["data"]); self.assertNotIn("theme", r["data"])
        self.assertNotIn("lessons", self.b.call("GET", "/api/progress")[1]["data"])
        self.a.call("PUT", "/api/progress", {"data": {"lessons": {"y": 1}}})
        self.assertEqual(self.a.call("GET", "/api/progress")[1]["data"]["lessons"], {"y": 1})
        self.assertIn(self.anon.call("GET", "/api/progress")[0], (401, 403))
        self.assertIn(self.anon.call("PUT", "/api/progress", {"data": {}})[0], (401, 403))

    def test_validation(self):
        self.assertEqual(self.a.call("PUT", "/api/progress", {"data": [1]})[0], 422)
        self.assertEqual(self.a.call("PUT", "/api/progress", {"data": {"lessons": {"k": "x" * 500000}}})[0], 413)

    def test_owner_summary_only_for_owner(self):
        self.a.call("PUT", "/api/progress", {"data": {"lessons": {"a": 1, "b": 1}, "prog": {"trade": {"done": {"C1": 1}}}, "tests": {"trade": {"best": 80}}}})
        for c in (self.a, self.anon):
            self.assertIn(c.call("GET", "/api/admin/progress")[0], (401, 403))
        s, r = self.o.call("GET", "/api/admin/progress"); self.assertEqual(s, 200, r)
        row = [t for t in r["trainees"] if t["email"] == "a@x.com"][0]
        self.assertEqual((row["lessons"], row["cases"], row["quizzes_passed"], row["best_test"]), (2, 1, 0, 80))
        self.assertEqual(row["plan"], "free")
        self.assertTrue(any(t["email"] == "b@x.com" for t in r["trainees"]))


if __name__ == "__main__":
    unittest.main()
