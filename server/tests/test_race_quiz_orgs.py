# -*- coding: utf-8 -*-
"""تزامن فعلي: (1) لا محاولتان مفتوحتان لنفس المستخدم/الاختبار ولا تجاوز لحد المحاولات، (2) لا تجاوز لمقاعد الجهة بالانضمام التلقائي ولا بالإضافة اليدوية.
تعمل على SQLite وعلى PostgreSQL (ATP_TEST_BACKEND=pg حيث السباق حقيقي بين اتصالات مستقلة)."""
import os, threading, unittest
from collections import Counter
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app

OWNER = "owner@x.com"
TF = {"t": "tf", "q": "س", "ans": True}


def race(n, fn):
    res = [None] * n; go = threading.Barrier(n)
    def run(i):
        go.wait(); res[i] = fn(i)
    th = [threading.Thread(target=run, args=(i,)) for i in range(n)]
    [t.start() for t in th]; [t.join() for t in th]
    return res


PG = dbh.BACKEND == "pg"


@unittest.skipUnless(PG, "السباق الحقيقي بين اتصالات مستقلة: PostgreSQL فقط (SQLite اتصال واحد متسلسل)")
class R(unittest.TestCase):
    def setUp(self):
        os.environ["ATP_OWNER_EMAIL"] = OWNER
        self.f = dbh.new_target(); self.app = make_app(self.f)
        self.o, self.u, self.adm = Client(self.app), Client(self.app), Client(self.app)
        self.o.user(OWNER); self.u.user("t@x.com", "م"); self.adm.user("boss@uni.edu.sa", "م")
        mk = lambda kind, t, par=None, d=None: self.o.call("POST", "/api/admin/lms", {"kind": kind, "title": t, "parent_id": par, "data": d or {}, "active": True})[1]["id"]
        self.sec = mk("section", "ق")
        self.co = mk("course", "د", self.sec, {"free": True, "exam": {"on": True, "count": 1, "pass": 50, "shuffle": False, "attempts": 1, "questions": [TF]}})

    def tearDown(self):
        os.environ.pop("ATP_OWNER_EMAIL", None); dbh.drop_target(self.f, self.app)

    def used(self, oid):
        r = self.o.call("GET", "/api/admin/orgs")[1]
        r = r.get("orgs", r) if isinstance(r, dict) else r
        return next(x for x in r if x["id"] == oid)

    def test_parallel_starts_make_one_open_attempt_and_respect_limit(self):
        res = race(8, lambda i: self.u.call("POST", f"/api/quiz/{self.co}/start"))
        ok = [r for r in res if r[0] == 200]
        self.assertTrue(ok, res)
        self.assertEqual(len({r[1]["attempt"] for r in ok}), 1, "محاولة مفتوحة واحدة فقط")
        self.assertTrue(all(r[0] in (200, 409) for r in res), Counter(r[0] for r in res))
        a = ok[0][1]["attempt"]
        self.u.call("POST", f"/api/quiz/attempt/{a}/finish")
        self.assertEqual(self.u.call("POST", f"/api/quiz/{self.co}/start")[0], 403, "الحد = محاولة واحدة")
        st = self.u.call("GET", f"/api/quiz/{self.co}/status")[1]; self.assertEqual((st["att"], st["left"]), (1, 0))

    def test_last_attempt_race_does_not_exceed_limit(self):
        self.o.call("PUT", f"/api/admin/lms/{self.co}", {"data": {"free": True, "exam": {"on": True, "count": 1, "pass": 50, "shuffle": False, "attempts": 2, "questions": [TF]}}})
        a1 = self.u.call("POST", f"/api/quiz/{self.co}/start")[1]["attempt"]; self.u.call("POST", f"/api/quiz/attempt/{a1}/finish")
        res = race(8, lambda i: self.u.call("POST", f"/api/quiz/{self.co}/start"))
        self.assertEqual(len({r[1]["attempt"] for r in res if r[0] == 200}), 1)
        st = self.u.call("GET", f"/api/quiz/{self.co}/status")[1]; self.assertEqual(st["att"], 2, "المحاولات المستهلكة لا تتجاوز الحد")

    def test_auto_join_never_exceeds_seats(self):
        s, o = self.o.call("POST", "/api/admin/orgs", {"name": "ج", "domain": "uni.edu.sa", "seats": 2, "scope": [], "auto_join": True, "admins": []}); self.assertEqual(s, 200, o)
        cs = [Client(self.app) for _ in range(6)]
        for i, c in enumerate(cs): c.user(f"s{i}@uni.edu.sa", "م")
        race(6, lambda i: cs[i].call("GET", "/api/lms"))
        used = self.used(o["id"])
        self.assertLessEqual(used["used"], 2, used)
        self.assertEqual(used["used"], 2)

    def test_manual_add_never_exceeds_seats(self):
        s, o = self.o.call("POST", "/api/admin/orgs", {"name": "ج", "domain": "uni.edu.sa", "seats": 3, "scope": [], "admins": ["boss@uni.edu.sa"]}); self.assertEqual(s, 200, o)
        res = race(5, lambda i: self.adm.call("POST", f"/api/org/{o['id']}/members", {"emails": [f"m{i}a@uni.edu.sa", f"m{i}b@uni.edu.sa"]}))
        used = self.used(o["id"])
        self.assertLessEqual(used["used"], 3, (used, res))


if __name__ == "__main__":
    unittest.main()
