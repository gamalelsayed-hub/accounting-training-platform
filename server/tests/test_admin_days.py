# -*- coding: utf-8 -*-
"""أيام ERP للمالك: صلاحية، تحقق، مسودة/نشر، وفحص اليوم المخصص على الخلفية."""
import os, unittest
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app

OWNER = "owner@x.com"
OWN = [{"a": "5600", "d": 300, "c": 0}, {"a": "1110", "d": 0, "c": 300}]


def day(**k):
    b = {"title": "يوم اختباري", "date": "2026-03-01", "story": "قصة", "att": ["العميل: س"], "tasks": [{"text": "قيد البيع الآجل", "ref": "C-S-01"}, {"text": "قيد خاص", "entries": [OWN]}]}
    b.update(k); return b


class T(unittest.TestCase):
    def setUp(self):
        os.environ["ATP_OWNER_EMAIL"] = OWNER
        self.f = dbh.new_target(); self.app = make_app(self.f)
        self.o, self.u, self.anon = Client(self.app), Client(self.app), Client(self.app)
        self.o.user(OWNER); self.u.user("t@x.com")
        self.cid = self.u.call("POST", "/api/companies", {"template": "trade"})[1]["id"]; self.url = f"/api/companies/{self.cid}"
        self.assertEqual(self.u.call("PATCH", self.url + "/settings", {"allow_manual_control": True})[0], 200)

    def tearDown(self):
        os.environ.pop("ATP_OWNER_EMAIL", None); dbh.drop_target(self.f, self.app)

    def test_only_owner(self):
        for c in (self.u, self.anon):
            self.assertIn(c.call("POST", "/api/admin/days", day())[0], (401, 403))
            self.assertIn(c.call("GET", "/api/admin/days")[0], (401, 403))
            self.assertIn(c.call("PUT", "/api/admin/days/UD-001", {"active": True})[0], (401, 403))

    def test_validation(self):
        bad = [day(title=" "), day(story=""), day(date="2026-13-40"), day(tasks=[]), day(tasks=[{"text": "x"}]),
               day(tasks=[{"text": "x", "ref": "C-S-01", "entries": [OWN]}]), day(tasks=[{"text": "x", "ref": "ZZ-99"}]),
               day(tasks=[{"text": "x", "entries": [[{"a": "5600", "d": 300, "c": 0}, {"a": "1110", "d": 0, "c": 200}]]}]),
               day(tasks=[{"text": "a", "ref": "C-S-01"}, {"text": "b", "ref": "C-S-01"}]), day(att="x")]
        for b in bad: self.assertEqual(self.o.call("POST", "/api/admin/days", b)[0], 422, b)

    def test_draft_publish_and_visibility(self):
        s, r = self.o.call("POST", "/api/admin/days", day()); self.assertEqual(s, 200, r); self.assertEqual(r["id"], "UD-001"); self.assertFalse(r["active"])
        self.assertEqual(self.u.call("GET", "/api/custom-days")[1]["days"], [])
        self.assertEqual(self.u.call("GET", self.url + "/day-check/UD-001")[0], 404)           # المسودة محجوبة حتى عن الفحص
        self.assertTrue(self.o.call("PUT", "/api/admin/days/UD-001", {"active": True})[1]["active"])
        for c in (self.u, self.anon):
            d = c.call("GET", "/api/custom-days")[1]["days"]; self.assertEqual((len(d), d[0]["codes"], len(d[0]["own"])), (1, ["C-S-01"], 1))
        r = self.o.call("PUT", "/api/admin/days/UD-001", day(title="معدّل"))[1]; self.assertEqual((r["title"], r["active"]), ("معدّل", True))

    def test_day_check_on_backend(self):
        self.o.call("POST", "/api/admin/days", day(publish=True))
        chk = lambda: self.u.call("GET", self.url + "/day-check/UD-001")[1]
        self.assertFalse(chk()["ok"])
        post = lambda lines: self.u.call("POST", self.url + "/journal-entries", {"date": "2026-03-01", "memo": "x", "case": "UD-001", "lines": lines})[0]
        self.assertEqual(post([{"account": "1200", "debit": "1150", "credit": "0"}, {"account": "4100", "debit": "0", "credit": "1000"}, {"account": "2200", "debit": "0", "credit": "150"}]), 200)
        self.assertFalse(chk()["gl_ok"])                                                          # ينقص القيد الخاص
        self.assertEqual(post([{"account": "5600", "debit": "300", "credit": "0"}, {"account": "1110", "debit": "0", "credit": "300"}]), 200)
        r = chk(); self.assertTrue(r["ok"] and r["gl_ok"], r)

    def test_custom_case_reference_even_if_draft(self):
        c = {"activity": "trade", "level": "beginner", "situation": "س", "entries": [[{"a": "1200", "d": 115, "c": 0}, {"a": "4100", "d": 0, "c": 100}, {"a": "2200", "d": 0, "c": 15}]]}
        code = self.o.call("POST", "/api/admin/cases", c)[1]["code"]
        r = self.o.call("POST", "/api/admin/days", day(tasks=[{"text": "حالتي", "ref": code}], publish=True)); self.assertEqual(r[0], 200, r)


if __name__ == "__main__": unittest.main()
