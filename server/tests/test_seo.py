# -*- coding: utf-8 -*-
"""ظهور البحث: وسوم الصفحة الرئيسية، صفحات قانونية بمسارات حقيقية، robots وsitemap، وعامل الخدمة لا يخلط الصفحات."""
import os, re, unittest
from server.tests import dbh
from server.app import make_app
from starlette.testclient import TestClient


class S(unittest.TestCase):
    def setUp(self):
        os.environ["ATP_PUBLIC_URL"] = "https://academy.test"
        self.f = dbh.new_target(); self.app = make_app(self.f); self.c = TestClient(self.app)

    def tearDown(self):
        os.environ.pop("ATP_PUBLIC_URL", None); dbh.drop_target(self.f, self.app)

    def test_home_has_meta_and_jsonld(self):
        r = self.c.get("/"); h = r.text
        self.assertEqual(r.status_code, 200)
        for x in ('name="description"', 'rel="canonical" href="https://academy.test/"', 'property="og:title"', "application/ld+json", "<noscript>"):
            self.assertIn(x, h)
        self.assertNotIn("<!--SEO-->", h)

    def test_legal_pages_real_paths(self):
        for p, t in (("/privacy", "سياسة الخصوصية"), ("/terms", "شروط الاستخدام"), ("/subscription", "سياسة الاشتراك والإلغاء")):
            r = self.c.get(p); self.assertEqual(r.status_code, 200); self.assertIn(t, r.text)
            self.assertIn(f'href="https://academy.test{p}"', r.text); self.assertGreater(len(r.text), 1500)

    def test_robots_and_sitemap(self):
        r = self.c.get("/robots.txt"); self.assertIn("Sitemap: https://academy.test/sitemap.xml", r.text); self.assertIn("Disallow: /api/", r.text)
        s = self.c.get("/sitemap.xml").text
        for u in ("/", "/privacy", "/terms", "/subscription"):
            self.assertIn(f"<loc>https://academy.test{u}</loc>", s)

    def test_service_worker_caches_shell_only_for_home(self):
        sw = open(os.path.join(os.path.dirname(__file__), "..", "..", "web", "pwa", "sw.js"), encoding="utf-8").read()
        self.assertIn("test(u.pathname)", sw)


if __name__ == "__main__":
    unittest.main()
