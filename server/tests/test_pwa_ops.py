# -*- coding: utf-8 -*-
"""التشغيل: فحص الصحة لـUptimeRobot، وملفات PWA (manifest وعامل الخدمة والأيقونات) تُخدم بأنواعها الصحيحة، وعامل الخدمة لا يمسّ /api."""
import json, os, unittest
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app
from starlette.testclient import TestClient


class T(unittest.TestCase):
    def setUp(self):
        self.f = dbh.new_target(); self.app = make_app(self.f); self.c = TestClient(self.app)

    def tearDown(self):
        dbh.drop_target(self.f, self.app)

    def test_healthz_get_and_head(self):
        r = self.c.get("/healthz"); self.assertEqual((r.status_code, r.json()), (200, {"ok": True}))
        self.assertEqual(self.c.head("/healthz").status_code, 200)

    def test_pwa_files_and_types(self):
        r = self.c.get("/manifest.webmanifest"); self.assertEqual(r.status_code, 200); self.assertIn("manifest+json", r.headers["content-type"])
        m = r.json(); self.assertEqual(m["display"], "standalone"); self.assertTrue(any(i["purpose"] == "maskable" for i in m["icons"]))
        for i in m["icons"]:
            ri = self.c.get("/" + i["src"]); self.assertEqual(ri.status_code, 200); self.assertEqual(ri.content[:8], b"\x89PNG\r\n\x1a\n")
        sw = self.c.get("/sw.js"); self.assertEqual(sw.status_code, 200); self.assertIn("javascript", sw.headers["content-type"]); self.assertEqual(sw.headers["cache-control"], "no-cache")
        self.assertIn("/api/", sw.text)                                           # لا يخزّن مسارات الـAPI
        self.assertEqual(self.c.get("/anything-else").status_code, 404)

    def test_page_links_manifest_and_registers_worker(self):
        h = self.c.get("/").text
        self.assertIn('rel="manifest"', h); self.assertIn('serviceWorker', h)


if __name__ == "__main__": unittest.main()
