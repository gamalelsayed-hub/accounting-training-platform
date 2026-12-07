# -*- coding: utf-8 -*-
"""تعديل الحالات الثابتة واعتماد المفترضة من شاشة المالك: صلاحية، مسودة/نشر، استرجاع الأصل، أثر الاعتماد على فحص الأيام."""
import json, os, unittest
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app
from server import cases_admin

OWNER = "owner@x.com"
BODY = {"level": "advanced", "situation": "بيع آجل معدّل", "screen": "فاتورة", "explanation": "شرح معدّل",
        "entries": [[{"a": "1200", "d": 230, "c": 0}, {"a": "4100", "d": 0, "c": 200}, {"a": "2200", "d": 0, "c": 30}]]}


class T(unittest.TestCase):
    def setUp(self):
        os.environ["ATP_OWNER_EMAIL"] = OWNER
        self.f = dbh.new_target(); self.app = make_app(self.f)
        self.o, self.u, self.anon = Client(self.app), Client(self.app), Client(self.app)
        self.o.user(OWNER); self.u.user("trainee@x.com")

    def tearDown(self):
        os.environ.pop("ATP_OWNER_EMAIL", None); dbh.drop_target(self.f, self.app)

    def test_only_owner_can_manage(self):
        for c in (self.u, self.anon):
            self.assertIn(c.call("GET", "/api/admin/case-overrides")[0], (401, 403))
            self.assertIn(c.call("PUT", "/api/admin/case-overrides/trade/C-S-05", BODY)[0], (401, 403))
            self.assertIn(c.call("DELETE", "/api/admin/case-overrides/trade/C-S-05")[0], (401, 403))
            self.assertIn(c.call("PUT", "/api/admin/approvals/TR-02", {"approved": False})[0], (401, 403))

    def test_draft_publish_revert(self):
        s, r = self.o.call("PUT", "/api/admin/case-overrides/trade/C-S-05", BODY)
        self.assertEqual(s, 200, r); self.assertFalse(r["active"])
        for c in (self.u, self.anon):
            self.assertEqual(c.call("GET", "/api/case-overrides")[1]["overrides"], [])          # المسودة لا يراها أحد
        self.assertEqual(len(self.o.call("GET", "/api/admin/case-overrides")[1]["overrides"]), 1)
        self.assertTrue(self.o.call("PUT", "/api/admin/case-overrides/trade/C-S-05", {"active": True})[1]["active"])
        for c in (self.u, self.anon):
            ov = c.call("GET", "/api/case-overrides")[1]["overrides"]
            self.assertEqual([(x["code"], x["situation"]) for x in ov], [("C-S-05", "بيع آجل معدّل")])
        s, r = self.o.call("PUT", "/api/admin/case-overrides/trade/C-S-05", {**BODY, "situation": "نص ثانٍ", "publish": True})
        self.assertEqual(s, 200); self.assertTrue(r["active"])
        self.assertEqual(len(self.o.call("GET", "/api/admin/case-overrides")[1]["overrides"]), 1)   # تحديث لا تكرار
        self.assertEqual(self.o.call("DELETE", "/api/admin/case-overrides/trade/C-S-05")[0], 200)
        self.assertEqual(self.u.call("GET", "/api/case-overrides")[1]["overrides"], [])

    def test_validation_and_unknown_case(self):
        self.assertEqual(self.o.call("PUT", "/api/admin/case-overrides/trade/ZZ-99", BODY)[0], 404)
        self.assertEqual(self.o.call("PUT", "/api/admin/case-overrides/nope/C-S-05", BODY)[0], 404)
        self.assertEqual(self.o.call("PUT", "/api/admin/case-overrides/trade/C-S-05", {**BODY, "entries": [[{"a": "1200", "d": 100, "c": 0}, {"a": "4100", "d": 0, "c": 90}]]})[0], 422)
        self.assertEqual(self.o.call("PUT", "/api/admin/case-overrides/trade/C-S-05", {"active": True})[0], 404)   # لا تعديل لنشره
        self.assertEqual(self.o.call("DELETE", "/api/admin/case-overrides/trade/ZZ-99")[0], 404)

    def test_approvals_merge_file_and_db(self):
        r = self.o.call("GET", "/api/admin/case-overrides")[1]["assumed"]
        self.assertEqual(len(r), 16); self.assertTrue(all(a["approved"] for a in r))               # الأساس من الملف
        self.assertEqual(self.o.call("PUT", "/api/admin/approvals/TR-02", {"approved": False})[1], {"code": "TR-02", "approved": False})
        r = {a["code"]: a["approved"] for a in self.o.call("GET", "/api/admin/case-overrides")[1]["assumed"]}
        self.assertFalse(r["TR-02"]); self.assertTrue(r["TR-05"])
        self.assertTrue(self.o.call("PUT", "/api/admin/approvals/TR-02", {"approved": True})[1]["approved"])
        self.assertEqual(self.o.call("PUT", "/api/admin/approvals/C-S-05", {"approved": True})[0], 404)   # ليست مفترضة
        self.assertEqual(self.o.call("PUT", "/api/admin/approvals/TR-02", {"approved": "x"})[0], 422)

    def test_daycheck_uses_approvals_and_overrides(self):
        from server import daycheck
        if dbh.BACKEND == "pg":
            self.skipTest("الأثر على PG مغطى عبر مسارات API أعلاه")
        from server import core
        db = core.connect(self.f)
        self.assertTrue(daycheck._cases(db)["TR-02"]["approved"])
        self.o.call("PUT", "/api/admin/approvals/TR-02", {"approved": False})
        self.assertFalse(daycheck._cases(db)["TR-02"]["approved"])
        self.o.call("PUT", "/api/admin/case-overrides/trade/C-S-05", {**BODY, "publish": True})
        self.assertEqual(daycheck._cases(db)["C-S-05"]["entries"][0][0], {"account": "1200", "debit": 230, "credit": 0})

    def test_entries_of_document_day_cases_are_locked(self):
        # C-S-01 تستخدمه T01 (يوم مستندات: النظام يولّد القيد)؛ تعديل النص مسموح وتعديل القيود مرفوض
        r = self.o.call("PUT", "/api/admin/case-overrides/trade/C-S-01", BODY)
        self.assertEqual(r[0], 422); self.assertIn("T01", r[1]["error"] if "error" in r[1] else str(r[1]))
        orig = cases_admin.static_cases()["trade"]["C-S-01"]
        same = {"level": orig["level"], "situation": "موقف أوضح", "screen": orig["screen"], "explanation": orig["explanation"],
                "entries": [[{"a": l["a"], "d": l["d"], "c": l["c"]} for l in e] for e in orig["entries"]], "publish": True}
        self.assertEqual(self.o.call("PUT", "/api/admin/case-overrides/trade/C-S-01", same)[0], 200)
        # حالة يوم قيود (T08) تُعدَّل قيودها بحرية
        je = json.load(open(os.path.join(os.path.dirname(cases_admin.__file__), "..", "web", "src", "erp_trade.json"), encoding="utf-8"))["days"]
        code = [d for d in je if d.get("je_day")][0]["codes"][0]
        c = cases_admin.static_cases()["trade"][code]
        self.assertEqual(self.o.call("PUT", f"/api/admin/case-overrides/trade/{code}", {**BODY, "level": c["level"], "publish": False})[0], 200)

    def test_static_originals_untouched(self):
        before = json.dumps(cases_admin.static_cases()["trade"]["C-S-05"], sort_keys=True)
        self.o.call("PUT", "/api/admin/case-overrides/trade/C-S-05", {**BODY, "publish": True})
        self.assertEqual(json.dumps(cases_admin.static_cases()["trade"]["C-S-05"], sort_keys=True), before)


if __name__ == "__main__":
    unittest.main()
