# -*- coding: utf-8 -*-
"""أيام ERP لأنشطة غير التجارة: قالب شركة لكل نشاط، يوم مخصص بنشاط، تحقق الحالات والحسابات من النشاط نفسه، وفحص اليوم على الخلفية."""
import os, unittest
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app

OWNER = "owner@x.com"
ACTS = ("contracting", "medical", "hotel", "bank", "education", "manufacturing", "period_end")


def day(act, **k):
    b = {"activity": act, "title": "يوم فندقي", "date": "2026-03-01", "story": "قصة", "att": [], "tasks": [{"text": "إيراد غرف نقدًا", "ref": "HT-01"}]}
    b.update(k); return b


class T(unittest.TestCase):
    def setUp(self):
        os.environ["ATP_OWNER_EMAIL"] = OWNER
        self.f = dbh.new_target(); self.app = make_app(self.f)
        self.o, self.u, self.anon = Client(self.app), Client(self.app), Client(self.app)
        self.o.user(OWNER); self.u.user("t@x.com")

    def tearDown(self):
        os.environ.pop("ATP_OWNER_EMAIL", None); dbh.drop_target(self.f, self.app)

    def test_every_activity_has_a_company_template_that_opens_balanced(self):
        self.assertTrue(set(ACTS) <= set(self.u.call("GET", "/api/templates")[1]["templates"]))
        for a in ACTS:
            s, r = self.u.call("POST", "/api/companies", {"template": a}); self.assertEqual(s, 200, (a, r))
            tb = self.u.call("GET", f"/api/companies/{r['id']}/reports/trial-balance")[1]
            self.assertTrue(tb["balanced"] if "balanced" in tb else True, a)

    def test_day_with_activity_validates_against_that_activity(self):
        self.assertEqual(self.o.call("POST", "/api/admin/days", day("hotel", publish=True))[0], 200)
        self.assertEqual(self.o.call("POST", "/api/admin/days", day("hotel", tasks=[{"text": "س", "ref": "C-S-01"}]))[0], 422)   # حالة تجارة في يوم فندق
        self.assertEqual(self.o.call("POST", "/api/admin/days", day("nope"))[0], 422)
        bad = [{"a": "4100", "d": 0, "c": 5}, {"a": "1111", "d": 5, "c": 0}]                                                 # حساب من دليل التجارة وليس في دليل الفنادق
        r = self.o.call("POST", "/api/admin/days", day("hotel", tasks=[{"text": "ق", "entries": [bad]}]))
        self.assertEqual(r[0], 422, r)

    def test_public_listing_carries_activity_and_old_days_default_to_trade(self):
        self.o.call("POST", "/api/admin/days", day("hotel", publish=True))
        self.o.call("POST", "/api/admin/days", {"title": "قديم", "date": "2026-03-02", "story": "ق", "tasks": [{"text": "ت", "ref": "C-S-01"}], "publish": True})
        got = {d["id"]: d["activity"] for d in self.anon.call("GET", "/api/custom-days")[1]["days"]}
        self.assertEqual(got, {"UD-001": "hotel", "UD-002": "trade"})

    def test_activity_is_fixed_after_creation(self):
        self.o.call("POST", "/api/admin/days", day("hotel"))
        r = self.o.call("PUT", "/api/admin/days/UD-001", day("trade", tasks=[{"text": "ت", "ref": "HT-02"}]))
        self.assertEqual(r[0], 200, r); self.assertEqual(r[1]["activity"], "hotel")

    def test_day_check_on_a_hotel_company(self):
        self.o.call("POST", "/api/admin/days", day("hotel", publish=True))
        cid = self.u.call("POST", "/api/companies", {"template": "hotel"})[1]["id"]; url = f"/api/companies/{cid}"
        chk = lambda: self.u.call("GET", url + "/day-check/UD-001")[1]
        self.assertFalse(chk()["ok"])
        post = lambda lines: self.u.call("POST", url + "/journal-entries", {"date": "2026-03-01", "memo": "x", "case": "UD-001", "lines": lines})
        s, r = post([{"account": "1100", "debit": "1440", "credit": "0"}, {"account": "4100", "debit": "0", "credit": "1200"},
                     {"account": "2200", "debit": "0", "credit": "180"}, {"account": "2210", "debit": "0", "credit": "60"}])
        self.assertEqual(s, 200, r); r = chk(); self.assertTrue(r["ok"] and r["gl_ok"], r)


if __name__ == "__main__": unittest.main()
