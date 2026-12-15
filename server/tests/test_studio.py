# -*- coding: utf-8 -*-
"""ربط استوديو المحاضرات: المفاتيح (إنشاء يظهر مرة، إلغاء، صلاحية المدير وحده)، ومسارات /api/studio/v1 (الدورات والدروس، الإضافة مسودة، التحديث يعيدها مسودة، منع التكرار، رفض رفع الملفات)."""
import os, unittest
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app

OWNER = "owner@x.com"
LESSON = {"title": "القيد المزدوج", "description": "فقرة أولى\n\nفقرة ثانية", "summary": "ملخص قصير", "durationSec": 754,
          "chapters": [{"t": 0, "title": "مقدمة"}, {"t": 130, "title": "مثال"}], "youtubeUrl": "https://youtu.be/abcdefghijk",
          "captions": [{"lang": "ar", "label": "العربية", "srt": "1\n00:00:00,000 --> 00:00:01,000\nس\n"}], "status": "draft"}


class T(unittest.TestCase):
    def setUp(self):
        os.environ["ATP_OWNER_EMAIL"] = OWNER
        self.f = dbh.new_target(); self.app = make_app(self.f)
        self.o, self.u = Client(self.app), Client(self.app)
        self.o.user(OWNER); self.u.user("trainee@x.com")
        s, k = self.o.call("POST", "/api/admin/studio-keys", {"name": "جهازي"}); self.assertEqual(s, 200, k)
        self.key, self.kid = k["token"], k["id"]
        self.s = Client(self.app); self.s.tok = self.key
        _, c = self.o.call("POST", "/api/admin/lms", {"kind": "course", "title": "أساسيات", "data": {}, "active": True}); self.co = c["id"]
        _, t = self.o.call("POST", "/api/admin/lms", {"kind": "topic", "title": "موضوع", "parent_id": self.co, "data": {}, "active": True}); self.tp = t["id"]

    def tearDown(self):
        os.environ.pop("ATP_OWNER_EMAIL", None); dbh.drop_target(self.f, self.app)

    def test_keys_admin_only_and_shown_once(self):
        self.assertTrue(self.key.startswith("atps_"))
        for c in (self.u, Client(self.app)):
            self.assertIn(c.call("POST", "/api/admin/studio-keys", {})[0], (401, 403))
            self.assertIn(c.call("GET", "/api/admin/studio-keys")[0], (401, 403))
        ks = self.o.call("GET", "/api/admin/studio-keys")[1]["keys"]
        self.assertEqual(len(ks), 1); self.assertNotIn("token", ks[0]); self.assertNotIn(self.key, str(ks))

    def test_me_and_bad_tokens(self):
        s, r = self.s.call("GET", "/api/studio/v1/me")
        self.assertEqual(s, 200, r); self.assertIn("lessons", r["capabilities"]); self.assertNotIn("upload", r["capabilities"])
        self.assertEqual(self.s.call("GET", "/api/studio/v1/me", token="atps_wrong")[0], 401)
        self.assertEqual(self.s.call("GET", "/api/studio/v1/me", token=None)[0], 401)
        self.assertEqual(self.s.call("GET", "/api/studio/v1/me", token=self.o.tok)[0], 401)       # جلسة المتصفح لا تفتح مسارات الاستوديو
        self.assertEqual(self.o.call("GET", "/api/admin/lms", token=self.key)[0], 401)             # والمفتاح لا يفتح لوحة المدير
        self.assertEqual(self.o.call("DELETE", f"/api/admin/studio-keys/{self.kid}")[0], 200)
        self.assertEqual(self.s.call("GET", "/api/studio/v1/me")[0], 401)

    def test_key_dies_when_owner_loses_admin(self):
        os.environ["ATP_OWNER_EMAIL"] = "someone-else@x.com"
        self.assertEqual(self.s.call("GET", "/api/studio/v1/me")[0], 403)

    def test_courses_and_lessons(self):
        s, r = self.s.call("GET", "/api/studio/v1/courses")
        self.assertEqual(s, 200, r)
        c = [x for x in r["items"] if x["id"] == str(self.co)][0]
        self.assertEqual(c["topics"], [{"id": str(self.tp), "title": "موضوع"}]); self.assertEqual(c["lessonsCount"], 0)
        s, r = self.s.call("POST", f"/api/studio/v1/courses/{self.co}/lessons", dict(LESSON, topicId=str(self.tp)))
        self.assertEqual(s, 200, r); self.assertEqual(r["status"], "draft")
        n = [x for x in self.o.call("GET", "/api/admin/lms")[1]["nodes"] if x["id"] == int(r["id"])][0]
        self.assertEqual(n["parent_id"], self.tp); self.assertFalse(n["active"])
        d = n["data"]
        self.assertEqual(d["video"], LESSON["youtubeUrl"]); self.assertEqual(d["min"], 13)
        self.assertEqual(d["body"][:3], ["ملخص قصير", "فقرة أولى", "فقرة ثانية"]); self.assertIn("02:10 مثال", d["body"][-1])
        self.assertTrue(d["key"].startswith("studio-"))
        self.assertNotIn(int(r["id"]), [x["id"] for x in self.u.call("GET", "/api/lms")[1]["nodes"]])      # المسودة لا يراها المتدرب
        ls = self.s.call("GET", f"/api/studio/v1/courses/{self.co}/lessons")[1]["items"]
        self.assertEqual([(x["title"], x["status"], x["hasVideo"], x["topicId"]) for x in ls], [("القيد المزدوج", "draft", True, str(self.tp))])

    def test_update_returns_to_draft_and_keeps_admin_fields(self):
        lid = self.s.call("POST", f"/api/studio/v1/courses/{self.co}/lessons", LESSON)[1]["id"]
        self.o.call("PUT", f"/api/admin/lms/{lid}", {"active": True, "data": {"free": False, "watch": 80, "cases": ["C-S-01"], "key": "my-key", "min": 5}})
        s, r = self.s.call("PUT", f"/api/studio/v1/lessons/{lid}", dict(LESSON, title="نسخة ثانية", videoUrl="https://youtu.be/zzzzzzzzzzz"))
        self.assertEqual(s, 200, r)
        n = [x for x in self.o.call("GET", "/api/admin/lms")[1]["nodes"] if x["id"] == int(lid)][0]
        self.assertFalse(n["active"]); self.assertEqual(n["title"], "نسخة ثانية")
        self.assertEqual((n["data"]["watch"], n["data"]["cases"], n["data"]["key"], n["data"]["free"]), (80, ["C-S-01"], "my-key", False))
        self.assertEqual(n["data"]["video"], "https://youtu.be/zzzzzzzzzzz")
        self.assertEqual(self.s.call("PUT", f"/api/studio/v1/lessons/{self.co}", LESSON)[0], 404)       # الدورة ليست درسًا

    def test_idempotency_and_validation(self):
        p = f"/api/studio/v1/courses/{self.co}/lessons"
        a = self.call_idem(p, "k1"); b = self.call_idem(p, "k1"); c = self.call_idem(p, "k2")
        self.assertEqual(a["id"], b["id"]); self.assertNotEqual(a["id"], c["id"])
        bad = [dict(LESSON, title=""), dict(LESSON, youtubeUrl="javascript:alert(1)"), dict(LESSON, youtubeUrl=None, fileId="f1"),
               dict(LESSON, topicId="99999"), dict(LESSON, chapters=[{"t": "x", "title": "a"}]), dict(LESSON, durationSec="10")]
        for x in bad:
            self.assertEqual(self.s.call("POST", p, x)[0], 422, x)
        self.assertEqual(self.s.call("POST", "/api/studio/v1/courses/99999/lessons", LESSON)[0], 404)
        self.assertEqual(self.s.call("POST", f"/api/studio/v1/courses/{self.tp}/lessons", LESSON)[0], 404)
        self.assertEqual(self.s.call("POST", "/api/studio/v1/uploads", {"fileName": "a.mp4"})[0], 501)

    def test_video_link_only_for_signed_in(self):
        lid = int(self.s.call("POST", f"/api/studio/v1/courses/{self.co}/lessons", dict(LESSON, topicId=str(self.tp)))[1]["id"])
        self.o.call("PUT", f"/api/admin/lms/{lid}", {"active": True})
        anon = [n for n in Client(self.app).call("GET", "/api/lms", token=None)[1]["nodes"] if n["id"] == lid][0]
        self.assertNotIn("video", anon["data"]); self.assertTrue(anon["data"]["_vlogin"])
        self.assertNotIn("youtu", str(anon))
        me = [n for n in self.u.call("GET", "/api/lms")[1]["nodes"] if n["id"] == lid][0]
        self.assertEqual(me["data"]["video"], LESSON["youtubeUrl"]); self.assertNotIn("_vlogin", me["data"])

    def call_idem(self, path, k):
        from server.tests.test_phase1 import Client as C
        import asyncio, json
        hdr = [(b"content-type", b"application/json"), (b"authorization", ("Bearer " + self.key).encode()), (b"idempotency-key", k.encode())]
        scope = {"type": "http", "method": "POST", "path": path, "raw_path": path.encode(), "query_string": b"", "headers": hdr, "server": ("t", 80), "scheme": "http", "http_version": "1.1", "client": ("c", 1), "root_path": ""}
        out = {"b": b""}; data = json.dumps(LESSON).encode(); sent = [False]

        async def receive():
            if not sent[0]:
                sent[0] = True; return {"type": "http.request", "body": data, "more_body": False}
            return {"type": "http.disconnect"}

        async def send(m):
            if m["type"] == "http.response.body": out["b"] += m.get("body", b"")
        asyncio.run(self.app(scope, receive, send))
        return json.loads(out["b"])


if __name__ == "__main__":
    unittest.main()
