# -*- coding: utf-8 -*-
"""الدورات: صلاحية المالك، قواعد الأب والابن، التحقق من الاختبارات وأسئلتها، المسودة والنشر، الترتيب، الحذف المتسلسل، ونقل الدورات الأصلية."""
import os, unittest
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app

OWNER = "owner@x.com"
MCQ = {"t": "mcq", "q": "ما طبيعة حساب العملاء؟", "opts": ["مدين", "دائن", "لا شيء"], "ans": [0]}
TF = {"t": "tf", "q": "الصندوق حساب أصول", "ans": True}
ENT = {"t": "entry", "co": "trade", "q": "بيع نقدي 100", "entries": [[{"a": "1110", "d": 100, "c": 0}, {"a": "4100", "d": 0, "c": 100}]]}
EXAM = {"on": True, "count": 2, "pass": 60, "questions": [MCQ, TF, ENT]}


class T(unittest.TestCase):
    def setUp(self):
        os.environ["ATP_OWNER_EMAIL"] = OWNER
        self.f = dbh.new_target(); self.app = make_app(self.f)
        self.o, self.u, self.anon = Client(self.app), Client(self.app), Client(self.app)
        self.o.user(OWNER); self.u.user("trainee@x.com")

    def tearDown(self):
        os.environ.pop("ATP_OWNER_EMAIL", None); dbh.drop_target(self.f, self.app)

    def mk(self, kind, title, parent=None, data=None, active=False):
        s, r = self.o.call("POST", "/api/admin/lms", {"kind": kind, "title": title, "parent_id": parent, "data": data or {}, "active": active})
        self.assertEqual(s, 200, r); return r["id"]

    def pub(self):
        return self.u.call("GET", "/api/lms")[1]["nodes"]

    def test_only_owner_manages(self):
        for c in (self.u, self.anon):
            self.assertIn(c.call("POST", "/api/admin/lms", {"kind": "section", "title": "x"})[0], (401, 403))
            self.assertIn(c.call("GET", "/api/admin/lms")[0], (401, 403))
            self.assertIn(c.call("POST", "/api/admin/lms/import", {})[0], (401, 403))

    def test_parent_rules(self):
        sec = self.mk("section", "قسم"); co = self.mk("course", "دورة", sec); tp = self.mk("topic", "موضوع", co)
        self.mk("lesson", "درس", tp); self.mk("lesson", "درس مباشر", co); self.mk("course", "دورة بلا قسم")
        for kind, par in (("topic", None), ("topic", sec), ("lesson", sec), ("section", co), ("course", tp)):
            self.assertEqual(self.o.call("POST", "/api/admin/lms", {"kind": kind, "title": "x", "parent_id": par})[0], 422, (kind, par))
        self.assertEqual(self.o.call("POST", "/api/admin/lms", {"kind": "lesson", "title": "x", "parent_id": 9999})[0], 422)

    def test_exam_validation(self):
        les = self.mk("lesson", "درس", self.mk("course", "د"))
        put = lambda ex: self.o.call("PUT", f"/api/admin/lms/{les}", {"data": {"exam": ex}})
        self.assertEqual(put(EXAM)[0], 200)
        bad = [{"on": True, "questions": []},
               {"on": True, "questions": [{**MCQ, "ans": [5]}]},
               {"on": True, "questions": [{**MCQ, "opts": ["واحد"]}]},
               {"on": True, "questions": [{"t": "tf", "q": "س", "ans": "yes"}]},
               {"on": True, "questions": [{**ENT, "entries": [[{"a": "1110", "d": 100, "c": 0}, {"a": "4100", "d": 0, "c": 90}]]}]},
               {"on": True, "questions": [{"t": "case", "co": "trade", "code": "NOPE-1"}]},
               {"on": True, "pass": 150, "questions": [MCQ]}, {"on": True, "questions": [{"t": "zzz"}]}]
        for ex in bad:
            self.assertEqual(put(ex)[0], 422, ex)
        self.assertEqual(put({"on": True, "questions": [{"t": "case", "co": "trade", "code": "C-S-01"}]})[0], 200)
        d = self.o.call("GET", "/api/admin/lms")[1]["nodes"]
        self.assertEqual([n for n in d if n["id"] == les][0]["data"]["exam"]["count"], 1)       # لا يتجاوز عدد الأسئلة

    def test_draft_publish_and_ancestors(self):
        sec = self.mk("section", "قسم"); co = self.mk("course", "دورة", sec, active=True); les = self.mk("lesson", "درس", co, active=True)
        self.assertEqual(self.pub(), [])                                   # القسم مسودة فيخفي أبناءه المنشورين
        self.assertEqual(self.o.call("PUT", f"/api/admin/lms/{sec}", {"active": True})[0], 200)
        self.assertEqual({n["id"] for n in self.pub()}, {sec, co, les})
        self.o.call("PUT", f"/api/admin/lms/{co}", {"active": False})
        self.assertEqual({n["id"] for n in self.pub()}, {sec})
        self.assertEqual(len(self.o.call("GET", "/api/admin/lms")[1]["nodes"]), 3)

    def test_move_order_reparent_and_cascade_delete(self):
        a, b, c = (self.mk("section", t, active=True) for t in "abc")
        order = lambda: [n["title"] for n in self.pub() if n["kind"] == "section"]
        self.assertEqual(order(), ["a", "b", "c"])
        self.o.call("POST", f"/api/admin/lms/{c}/move", {"dir": "up"}); self.assertEqual(order(), ["a", "c", "b"])
        self.o.call("POST", f"/api/admin/lms/{a}/move", {"dir": "up"}); self.assertEqual(order(), ["a", "c", "b"])
        self.o.call("POST", f"/api/admin/lms/{a}/move", {"dir": "down"}); self.assertEqual(order(), ["c", "a", "b"])
        self.assertEqual(self.o.call("POST", f"/api/admin/lms/{a}/move", {"dir": "left"})[0], 422)
        co = self.mk("course", "د", a, active=True); les = self.mk("lesson", "ل", co, active=True)
        self.assertEqual(self.o.call("PUT", f"/api/admin/lms/{co}", {"parent_id": b})[0], 200)
        self.assertEqual(self.o.call("PUT", f"/api/admin/lms/{a}", {"parent_id": co})[0], 422)          # لا تعشيش دائري
        self.assertEqual(self.o.call("PUT", f"/api/admin/lms/{co}", {"parent_id": les})[0], 422)
        self.assertEqual(self.o.call("DELETE", f"/api/admin/lms/{b}")[1]["deleted"], 3)
        self.assertEqual({n["id"] for n in self.o.call("GET", "/api/admin/lms")[1]["nodes"]}, {a, c})
        self.assertEqual(self.o.call("DELETE", "/api/admin/lms/99999")[0], 404)

    def test_import_legacy_courses(self):
        r = self.o.call("POST", "/api/admin/lms/import", {})[1]; self.assertEqual(r["imported"], 9)
        self.assertEqual(self.pub(), [])                                    # مسودة: لا شيء يتغير للمتدربين
        r2 = self.o.call("POST", "/api/admin/lms/import", {"publish": True})[1]; self.assertEqual((r2["imported"], r2["skipped"]), (0, 9))
        nodes = self.o.call("GET", "/api/admin/lms")[1]["nodes"]
        courses = [n for n in nodes if n["kind"] == "course"]; lessons = [n for n in nodes if n["kind"] == "lesson"]
        import json; n_leg = sum(len(c["lessons"]) for c in json.load(open("web/src/content.json", encoding="utf-8"))["courses"])
        self.assertEqual(len(courses), 9); self.assertEqual(len(lessons), n_leg)
        keys = {c["data"]["key"] for c in courses}; self.assertIn("trade", keys)
        self.assertIn("trade-1", {l["data"]["key"] for l in lessons})
        self.assertEqual([c["data"]["price"] for c in courses if c["data"]["key"] == "trade"], [249.0])

    def test_import_pack_fin1_is_idempotent_draft(self):
        self.assertIn(self.u.call("POST", "/api/admin/lms/pack", {"pack": "fin1"})[0], (401, 403))
        self.assertEqual(self.o.call("POST", "/api/admin/lms/pack", {"pack": "x"})[0], 422)
        r = self.o.call("POST", "/api/admin/lms/pack", {"pack": "fin1"})[1]
        self.assertEqual((r["imported"], r["lessons"]), (1, 9))
        self.assertEqual(self.pub(), [])                                    # مسودة
        r2 = self.o.call("POST", "/api/admin/lms/pack", {"pack": "fin1"})[1]; self.assertEqual((r2["imported"], r2["skipped"]), (0, 1))
        nodes = self.o.call("GET", "/api/admin/lms")[1]["nodes"]
        self.assertEqual([n["kind"] for n in nodes].count("topic"), 3); self.assertEqual([n["kind"] for n in nodes].count("lesson"), 9)
        c = [n for n in nodes if n["kind"] == "course"][0]
        self.assertTrue(c["data"]["free"]); self.assertEqual(len(c["data"]["exam"]["questions"]), 11); self.assertFalse(c["active"])
        les = [n for n in nodes if n["kind"] == "lesson"][0]                # قابلة للتعديل كأي درس
        r3 = self.o.call("PUT", "/api/admin/lms/%d" % les["id"], {"title": "عنوان معدّل", "data": dict(les["data"], video="https://youtu.be/dQw4w9WgXcQ", body=["فقرة جديدة"])})
        self.assertEqual(r3[0], 200); self.assertEqual(r3[1]["title"], "عنوان معدّل"); self.assertEqual(r3[1]["data"]["body"], ["فقرة جديدة"])

    def test_trainee_gets_exam_metadata_without_questions(self):
        co = self.mk("course", "د", None, {"exam": EXAM}, active=True)
        n = [x for x in self.pub() if x["id"] == co][0]
        self.assertNotIn("questions", n["data"]["exam"]); self.assertEqual(n["data"]["exam"]["n"], 3)


if __name__ == "__main__":
    unittest.main()
