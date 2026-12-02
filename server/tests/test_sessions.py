# -*- coding: utf-8 -*-
"""الجلسات والصلاحيات وتحديد الشركة من الجلسة الموثوقة (على SQLite وPostgreSQL)."""
import time, unittest
from server.tests import dbh
from server.tests.test_phase4a import P4


class Sessions(P4):
    def raw(self): return dbh.connect(self.f)

    def test_expired_session_rejected(self):
        db = self.raw(); db.execute("UPDATE sessions SET expires=? WHERE user_id=(SELECT id FROM users WHERE email='a@x.com')", (time.time() - 1,)); db.commit(); db.close()
        st, r = self.a.call("GET", self.u + "/reports/trial-balance"); self.assertEqual(st, 401); self.assertIn("انتهت", r["error"])
        self.assertEqual(self.a.call("GET", "/api/me")[0], 401)
        self.assertEqual(self.b.call("GET", f"/api/companies/{self.cb}/reports/trial-balance")[0], 200)     # جلسة غيره سليمة

    def test_token_stored_only_as_hash_and_login_creates_new_session(self):
        db = self.raw(); hashes = [r[0] for r in db.execute("SELECT token_hash FROM sessions")]; db.close()
        self.assertNotIn(self.a.tok, hashes); self.assertTrue(all(len(h) == 64 for h in hashes))
        t2 = self.a.call("POST", "/api/login", {"email": "a@x.com", "password": "password123"}, token=None)[1]["token"]
        self.assertNotEqual(t2, self.a.tok)
        self.assertEqual(self.a.call("GET", "/api/me", token=t2)[0], 200)

    def test_bad_tokens_and_headers(self):
        for tok in ("", "x", self.a.tok[:-1] + ("A" if self.a.tok[-1] != "A" else "B"), "Bearer " + self.a.tok):
            self.assertEqual(self.a.call("GET", "/api/me", token=tok)[0], 401, tok[:10])
        self.assertEqual(self.a.call("GET", "/api/me", token=None)[0], 401)

    def test_logout_then_reuse_and_other_session_survives(self):
        t2 = self.a.call("POST", "/api/login", {"email": "a@x.com", "password": "password123"}, token=None)[1]["token"]
        self.assertEqual(self.a.call("POST", "/api/logout", {})[0], 200)
        self.assertEqual(self.a.call("GET", "/api/me")[0], 401)
        self.assertEqual(self.a.call("GET", "/api/me", token=t2)[0], 200)

    def test_role_cannot_be_chosen_by_client(self):
        st, r = self.a.call("POST", "/api/register", {"email": "c@x.com", "name": "c", "password": "password123", "role": "admin"}, token=None)
        self.assertEqual(st, 200)
        t = self.a.call("POST", "/api/login", {"email": "c@x.com", "password": "password123"}, token=None)[1]["token"]
        self.assertEqual(self.a.call("GET", "/api/me", token=t)[1]["role"], "trainee")

    def test_company_comes_from_trusted_session_not_from_body(self):
        # جسم الطلب يحاول تحديد شركة أخرى: يُتجاهل، والمستند يُنشأ في شركة المسار المملوكة للجلسة فقط
        po = self.d("purchase-orders", {"date": "2026-02-01", "supplier": "s1", "company_id": self.cb, "lines": [{"item": "i1", "qty": "1", "rate": "1"}]})
        self.assertEqual(self.a.call("GET", f"{self.u}/docs/purchase-orders/{po['id']}")[0], 200)
        self.assertEqual(self.b.call("GET", f"/api/companies/{self.cb}/docs/purchase-orders")[1]["rows"], [])
        # مسار بشركة غيره يُرفض كأنها غير موجودة، وكذلك أرقام غير صالحة
        for cid in (self.cb, 999999, "x", "-1", "1;DROP TABLE users"):
            self.assertIn(self.a.call("GET", f"/api/companies/{cid}/reports/trial-balance")[0], (404,), cid)

    def test_password_rules_and_wrong_password(self):
        self.assertEqual(self.a.call("POST", "/api/login", {"email": "a@x.com", "password": "wrong-password"}, token=None)[0], 401)
        self.assertEqual(self.a.call("POST", "/api/login", {"email": "nobody@x.com", "password": "password123"}, token=None)[0], 401)
        self.assertEqual(self.a.call("POST", "/api/register", {"email": "d@x.com", "name": "d", "password": "short"}, token=None)[0], 422)
        self.assertEqual(self.a.call("POST", "/api/register", {"email": "A@X.com", "name": "d", "password": "password123"}, token=None)[0], 409)


if __name__ == "__main__":
    unittest.main()
