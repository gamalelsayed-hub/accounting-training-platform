# -*- coding: utf-8 -*-
"""حالات المالك المخصصة: صلاحية الأدمن، التحقق من القيود، العزل، ولا تأثير على الحالات الثابتة."""
import json, os, unittest
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app

OWNER = "owner@x.com"
GOOD = {"activity": "trade", "level": "beginner", "situation": "بيع آجل اختباري", "screen": "فاتورة مبيعات", "explanation": "مدين ذمم / دائن مبيعات",
        "entries": [[{"a": "1200", "d": 115, "c": 0}, {"a": "4100", "d": 0, "c": 100}, {"a": "2200", "d": 0, "c": 15}]]}


class T(unittest.TestCase):
    def setUp(self):
        os.environ["ATP_OWNER_EMAIL"] = OWNER
        self.f = dbh.new_target(); self.app = make_app(self.f)
        self.o, self.u, self.anon = Client(self.app), Client(self.app), Client(self.app)
        self.o.user(OWNER); self.u.user("trainee@x.com")

    def tearDown(self):
        os.environ.pop("ATP_OWNER_EMAIL", None); dbh.drop_target(self.f, self.app)

    def test_in_exam_flag(self):
        r = self.o.call("POST", "/api/admin/cases", {**GOOD, "publish": True})[1]
        self.assertFalse(r["in_exam"])
        pub = lambda: self.u.call("GET", "/api/custom-cases")[1]["cases"][0]["in_exam"]
        self.assertFalse(pub())
        self.assertEqual(self.o.call("PUT", f"/api/admin/cases/trade/{r['code']}", {"in_exam": True})[0], 200)
        self.assertTrue(pub())
        self.assertEqual(self.o.call("PUT", f"/api/admin/cases/trade/{r['code']}", {"in_exam": "x"})[0], 422)
        self.assertEqual(self.o.call("PUT", f"/api/admin/cases/trade/{r['code']}", {**GOOD, "publish": True, "in_exam": False})[0], 200)
        self.assertFalse(pub())

    def test_me_flags_admin_only_for_owner(self):
        self.assertTrue(self.o.call("GET", "/api/me")[1]["admin"]); self.assertFalse(self.u.call("GET", "/api/me")[1]["admin"])

    def test_non_admin_and_anonymous_cannot_manage(self):
        for c in (self.u, self.anon):
            self.assertIn(c.call("POST", "/api/admin/cases", GOOD)[0], (401, 403))
            self.assertIn(c.call("GET", "/api/admin/cases")[0], (401, 403))
            self.assertIn(c.call("PUT", "/api/admin/cases/trade/U-TRA-001", {"active": False})[0], (401, 403))

    def test_no_owner_env_means_nobody_is_admin(self):
        os.environ.pop("ATP_OWNER_EMAIL")
        self.assertFalse(self.o.call("GET", "/api/me")[1]["admin"])
        self.assertEqual(self.o.call("POST", "/api/admin/cases", GOOD)[0], 403)

    def test_create_and_public_visibility(self):
        s, r = self.o.call("POST", "/api/admin/cases", GOOD)
        self.assertEqual(s, 200, r); self.assertEqual(r["code"], "U-TRA-001"); self.assertTrue(r["custom"])
        s, r2 = self.o.call("POST", "/api/admin/cases", {**GOOD, "activity": "period_end", "level": "advanced", "entries": [[{"a": "1110", "d": 10, "c": 0}, {"a": "1300", "d": 0, "c": 10}]]})
        self.assertEqual(s, 200, r2); self.assertEqual(r2["code"], "U-PER-001")
        self.assertEqual(self.o.call("POST", "/api/admin/cases", GOOD)[1]["code"], "U-TRA-002")
        self.assertFalse(r["active"])                                       # تُنشأ مسودة
        for c in (self.u, self.anon):
            self.assertEqual(c.call("GET", "/api/custom-cases")[1]["cases"], [])   # المسودة لا يراها أحد
        for a, cd in (("trade", "U-TRA-001"), ("period_end", "U-PER-001"), ("trade", "U-TRA-002")):
            self.assertTrue(self.o.call("PUT", f"/api/admin/cases/{a}/{cd}", {"active": True})[1]["active"])   # نشر
        for c in (self.u, self.anon):
            s, p = c.call("GET", "/api/custom-cases"); self.assertEqual(s, 200); self.assertEqual(len(p["cases"]), 3)
        s, r4 = self.o.call("POST", "/api/admin/cases", {**GOOD, "publish": True}); self.assertTrue(r4["active"])

    def test_validation(self):
        bad = [({**GOOD, "activity": "nope"}, "نشاط"), ({**GOOD, "level": "x"}, "المستوى"), ({**GOOD, "situation": " "}, "الموقف"), ({**GOOD, "entries": []}, "قيد"),
               ({**GOOD, "entries": [[{"a": "1200", "d": 100, "c": 0}, {"a": "4100", "d": 0, "c": 90}]]}, "متوازن"),
               ({**GOOD, "entries": [[{"a": "9999", "d": 100, "c": 0}, {"a": "4100", "d": 0, "c": 100}]]}, "حساب غير موجود"),
               ({**GOOD, "entries": [[{"a": "1200", "d": 100, "c": 100}, {"a": "4100", "d": 0, "c": 100}]]}, "واحد فقط"),
               ({**GOOD, "entries": [[{"a": "1200", "d": 0, "c": 0}, {"a": "4100", "d": 0, "c": 0}]]}, "واحد فقط"),
               ({**GOOD, "entries": [[{"a": "1200", "d": -5, "c": 0}, {"a": "4100", "d": 0, "c": -5}]]}, "رقمًا"),
               ({**GOOD, "entries": [[{"a": "1200", "d": 100, "c": 0}]]}, "سطرين"),
               ({**GOOD, "entries": [[{"a": "1200", "d": "abc", "c": 0}, {"a": "4100", "d": 0, "c": 1}]]}, "غير صالح")]
        for b, word in bad:
            s, r = self.o.call("POST", "/api/admin/cases", b)
            self.assertEqual(s, 422, (b, r)); self.assertIn(word, json.dumps(r, ensure_ascii=False))
        self.assertEqual(len(self.anon.call("GET", "/api/custom-cases")[1]["cases"]), 0)

    def test_account_must_belong_to_that_activity(self):
        # 2150 حساب موجود في التجارة؛ نختار حسابًا غير موجود في نشاط آخر
        import server.cases_admin as ca
        only_trade = sorted(set(ca.charts()["trade"]) - set(ca.charts()["bank"]))[0]
        b = {**GOOD, "activity": "bank", "entries": [[{"a": only_trade, "d": 5, "c": 0}, {"a": "1100", "d": 0, "c": 5}]]}
        self.assertEqual(self.o.call("POST", "/api/admin/cases", b)[0], 422)

    def test_disable_enable_and_edit(self):
        code = self.o.call("POST", "/api/admin/cases", GOOD)[1]["code"]
        self.assertEqual(self.o.call("PUT", f"/api/admin/cases/trade/{code}", {"active": False})[1]["active"], False)
        self.assertEqual(len(self.u.call("GET", "/api/custom-cases")[1]["cases"]), 0)
        self.assertEqual(len(self.o.call("GET", "/api/admin/cases")[1]["cases"]), 1)       # الأدمن يرى المعطّل
        self.o.call("PUT", f"/api/admin/cases/trade/{code}", {"active": True})
        s, r = self.o.call("PUT", f"/api/admin/cases/trade/{code}", {**GOOD, "situation": "موقف معدّل", "level": "advanced"})
        self.assertEqual((s, r["situation"], r["level"], r["code"]), (200, "موقف معدّل", "advanced", code))
        self.assertEqual(self.o.call("PUT", "/api/admin/cases/trade/U-TRA-999", {"active": False})[0], 404)
        self.assertEqual(self.o.call("PUT", f"/api/admin/cases/trade/{code}", {"active": "no"})[0], 422)

    def test_fixed_cases_untouched(self):
        d = json.load(open(os.path.join(os.path.dirname(__file__), "..", "..", "web", "data.json"), encoding="utf-8"))
        self.assertEqual(len(d["trade"]["cases"]), 77)
        self.o.call("POST", "/api/admin/cases", GOOD)
        self.assertFalse(any(c["code"].startswith("U-") for c in d["trade"]["cases"]))

    @unittest.skipUnless(dbh.BACKEND == "pg", "RLS مباشر يخص PostgreSQL")
    def test_rls_in_database_itself(self):
        self.o.call("POST", "/api/admin/cases", {**GOOD, "publish": True})
        code = self.o.call("POST", "/api/admin/cases", GOOD)[1]["code"]
        self.o.call("PUT", f"/api/admin/cases/trade/{code}", {"active": False})
        c = dbh.app_connect(self.f)
        try:
            ins = "INSERT INTO custom_cases(activity,code,level,situation,entries) VALUES('trade','U-HACK-1','beginner','x','[]')"
            for ctx in ({}, {"user_id": 1}):                               # بلا هوية، ومستخدم عادي: ممنوع
                c.set_context(**ctx)
                with self.assertRaises(dbh.DatabaseError): c.execute(ins, None)
            c.set_context(user_id=1)
            self.assertEqual(c.execute("SELECT count(*) FROM custom_cases", None).fetchone()[0], 1)   # يرى المفعّلة فقط
            c.execute("UPDATE custom_cases SET situation='عبث'", None)                                   # لا يطابق أي صف
            c.set_context(user_id=1, admin=True)
            self.assertEqual(c.execute("SELECT count(*) FROM custom_cases", None).fetchone()[0], 2)
            self.assertEqual(c.execute("SELECT count(*) FROM custom_cases WHERE situation='عبث'", None).fetchone()[0], 0)
            c.set_context(user_id=1)
            c.execute("DELETE FROM custom_cases", None)
            c.set_context(user_id=1, admin=True)
            self.assertEqual(c.execute("SELECT count(*) FROM custom_cases", None).fetchone()[0], 2)
        finally:
            c.close()


if __name__ == "__main__":
    unittest.main()
