# -*- coding: utf-8 -*-
"""الجهات المتعاقدة: صلاحيات المالك ومسؤول الجهة، المقاعد، الانضمام بالنطاق، نطاق الدورات، الانتهاء، وفتح المحتوى المدفوع للأعضاء."""
import os, unittest
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app

OWNER = "owner@x.com"
TF = {"t": "tf", "q": "س", "ans": True}


class T(unittest.TestCase):
    def setUp(self):
        os.environ["ATP_OWNER_EMAIL"] = OWNER
        self.f = dbh.new_target(); self.app = make_app(self.f)
        self.o, self.adm, self.s1, self.s2, self.s3, self.out, self.anon = [Client(self.app) for _ in range(7)]
        self.o.user(OWNER); self.adm.user("boss@uni.edu.sa", "المسؤول"); self.s1.user("a@uni.edu.sa"); self.s2.user("b@uni.edu.sa"); self.s3.user("c@uni.edu.sa"); self.out.user("z@gmail.com")
        mk = lambda kind, t, par=None, d=None: self.o.call("POST", "/api/admin/lms", {"kind": kind, "title": t, "parent_id": par, "data": d or {}, "active": True})[1]["id"]
        self.sec = mk("section", "قسم")
        self.c1 = mk("course", "مدفوعة 1", self.sec, {"free": False}); self.l1 = mk("lesson", "د1", self.c1, {"free": False, "body": ["سر1"], "video": "v"})
        self.c2 = mk("course", "مدفوعة 2", self.sec, {"free": False, "exam": {"on": True, "count": 1, "pass": 50, "questions": [TF]}}); self.l2 = mk("lesson", "د2", self.c2, {"free": False, "body": ["سر2"]})

    def tearDown(self):
        os.environ.pop("ATP_OWNER_EMAIL", None); dbh.drop_target(self.f, self.app)

    def org(self, **k):
        b = {"name": "جامعة", "domain": "uni.edu.sa", "seats": 2, "scope": [], "admins": ["boss@uni.edu.sa"]}; b.update(k)
        s, r = self.o.call("POST", "/api/admin/orgs", b); self.assertEqual(s, 200, r); return r

    def body(self, c, lid):
        return {n["id"]: n for n in c.call("GET", "/api/lms")[1]["nodes"]}[lid]["data"]

    def test_owner_only_manages_orgs(self):
        for c in (self.adm, self.s1, self.anon):
            self.assertIn(c.call("GET", "/api/admin/orgs")[0], (401, 403))
            self.assertIn(c.call("POST", "/api/admin/orgs", {"name": "x"})[0], (401, 403))
        for bad in ({"name": ""}, {"name": "x", "domain": "bad domain"}, {"name": "x", "seats": -1}, {"name": "x", "until": "غد"}, {"name": "x", "scope": [99999]}, {"name": "x", "admins": ["no-at"]}):
            self.assertEqual(self.o.call("POST", "/api/admin/orgs", bad)[0], 422, bad)
        o = self.org(); self.assertEqual((o["seats"], o["used"], o["admins"]), (2, 0, ["boss@uni.edu.sa"]))
        self.assertEqual(self.o.call("PUT", f"/api/admin/orgs/{o['id']}", {"seats": 5})[1]["seats"], 5)
        self.assertEqual(self.o.call("PUT", "/api/admin/orgs/999", {"seats": 5})[0], 404)

    def test_member_gets_paid_content_others_do_not(self):
        o = self.org()
        self.assertEqual(self.body(self.s1, self.l1).get("_lk"), "plan")
        self.assertEqual(self.adm.call("POST", f"/api/org/{o['id']}/members", {"emails": ["a@uni.edu.sa"]})[0], 200)
        self.assertEqual(self.body(self.s1, self.l1)["body"], ["سر1"]); self.assertEqual(self.body(self.out, self.l1).get("_lk"), "plan")
        self.assertEqual(self.s1.call("GET", "/api/me")[1]["orgs"][0]["name"], "جامعة")
        self.assertEqual(self.s1.call("GET", "/api/progress")[1]["orgs"], ["جامعة"])
        self.assertEqual(self.s2.call("POST", f"/api/quiz/{self.c2}/start")[0], 403)
        self.assertEqual(self.s1.call("POST", f"/api/quiz/{self.c2}/start")[0], 200)

    def test_admin_panel_permissions_seats_and_report(self):
        o = self.org(); oid = o["id"]; m = f"/api/org/{oid}/members"
        for c in (self.s1, self.out, self.anon):
            self.assertIn(c.call("GET", m)[0], (401, 403)); self.assertIn(c.call("POST", m, {"emails": ["q@q.com"]})[0], (401, 403))
        o2 = self.org(name="أخرى", domain="", admins=["other@x.com"]); self.adm.call("GET", "/api/org")
        self.assertEqual(self.adm.call("GET", f"/api/org/{o2['id']}/members")[0], 403)
        self.assertEqual([x["id"] for x in self.adm.call("GET", "/api/org")[1]["orgs"]], [oid])
        s, r = self.adm.call("POST", m, {"emails": "a@uni.edu.sa, B@uni.edu.sa\nc@uni.edu.sa;bad;a@uni.edu.sa"})
        self.assertEqual((s, r["added"], r["invalid"], r["no_seats"], r["duplicate"]), (200, ["a@uni.edu.sa", "b@uni.edu.sa"], ["bad"], ["c@uni.edu.sa"], ["a@uni.edu.sa"]))
        self.s1.call("PUT", "/api/progress", {"data": {"lessons": {"x": 1, "y": 1}}})
        rep = self.adm.call("GET", m)[1]
        row = [x for x in rep["members"] if x["email"] == "a@uni.edu.sa"][0]
        self.assertEqual((row["lessons"], row["registered"], rep["org"]["used"]), (2, True, 2)); self.assertEqual(rep["members"][0]["role"], "admin")
        self.assertEqual(self.adm.call("DELETE", m, {"email": "a@uni.edu.sa"})[0], 200)
        self.assertEqual(self.body(self.s1, self.l1).get("_lk"), "plan")
        self.assertEqual(self.adm.call("POST", m, {"emails": ["c@uni.edu.sa"]})[1]["added"], ["c@uni.edu.sa"])
        self.assertEqual(self.adm.call("DELETE", m, {"email": "boss@uni.edu.sa"})[0], 403)

    def test_auto_join_by_domain_respects_seats(self):
        self.org(auto_join=True, admins=[])
        self.assertEqual(self.body(self.s1, self.l1)["body"], ["سر1"]); self.assertEqual(self.body(self.s2, self.l1)["body"], ["سر1"])
        self.assertEqual(self.body(self.s3, self.l1).get("_lk"), "plan", "المقاعد انتهت")
        self.assertEqual(self.body(self.out, self.l1).get("_lk"), "plan")
        self.assertEqual(self.org(name="بلا انضمام", domain="gmail.com", seats=5, admins=[])["used"], 0)
        self.assertEqual(self.body(self.out, self.l1).get("_lk"), "plan", "بلا انضمام تلقائي")

    def test_scope_limits_courses(self):
        o = self.org(scope=[self.c1], admins=["boss@uni.edu.sa"]); self.adm.call("POST", f"/api/org/{o['id']}/members", {"emails": ["a@uni.edu.sa"]})
        self.assertEqual(self.body(self.s1, self.l1)["body"], ["سر1"]); self.assertEqual(self.body(self.s1, self.l2).get("_lk"), "plan")
        self.assertEqual(self.o.call("PUT", f"/api/admin/orgs/{o['id']}", {"scope": [self.sec]})[0], 200)
        self.assertEqual(self.body(self.s1, self.l2)["body"], ["سر2"])

    def test_expiry_and_deactivation(self):
        o = self.org(admins=[]); oid = o["id"]
        self.o.call("POST", f"/api/org/{oid}/members", {"emails": ["a@uni.edu.sa"]})
        self.assertEqual(self.body(self.s1, self.l1)["body"], ["سر1"])
        self.o.call("PUT", f"/api/admin/orgs/{oid}", {"until": "2020-01-01"}); self.assertEqual(self.body(self.s1, self.l1).get("_lk"), "plan")
        self.o.call("PUT", f"/api/admin/orgs/{oid}", {"until": "2099-01-01"}); self.assertEqual(self.body(self.s1, self.l1)["body"], ["سر1"])
        self.o.call("PUT", f"/api/admin/orgs/{oid}", {"active": False}); self.assertEqual(self.body(self.s1, self.l1).get("_lk"), "plan")
        self.o.call("PUT", f"/api/admin/orgs/{oid}", {"active": True}); self.o.call("DELETE", f"/api/admin/orgs/{oid}")
        self.assertEqual(self.body(self.s1, self.l1).get("_lk"), "plan")


if __name__ == "__main__":
    unittest.main()
