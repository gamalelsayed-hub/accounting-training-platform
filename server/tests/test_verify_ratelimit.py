# -*- coding: utf-8 -*-
"""التحقق العام من الشهادات: التخمين الخاطئ المتكرر من عنوان واحد يُحجب مؤقتًا، ولا يتأثر عنوان آخر."""
import unittest
from server import ratelimit
from server.tests import test_cert_privacy as tc


class R(tc.C):
    def setUp(self):
        super().setUp(); ratelimit.reset()

    def test_guessing_is_throttled_then_window_expires(self):
        code = self.issue(self.u)
        for i in range(ratelimit.MAX_MISS):
            self.assertEqual(self.anon.call("GET", f"/api/verify/ATP-NOPE{i:04d}")[0], 404)
        self.assertEqual(self.anon.call("GET", "/api/verify/ATP-ZZZZ")[0], 429, "بعد الحد يُحجب العنوان")
        self.assertEqual(self.anon.call("GET", "/api/verify/" + code)[0], 429, "حتى الرمز الصحيح أثناء الحجب")
        for k in list(ratelimit._MISS):
            ratelimit._MISS[k] = [t - ratelimit.WINDOW - 1 for t in ratelimit._MISS[k]]
        self.assertEqual(self.anon.call("GET", "/api/verify/" + code)[0], 200, "ينتهي الحجب بعد النافذة")

    def test_valid_codes_do_not_count_as_misses(self):
        code = self.issue(self.u)
        for _ in range(ratelimit.MAX_MISS * 2):
            self.assertEqual(self.anon.call("GET", "/api/verify/" + code)[0], 200)

    def test_other_ip_unaffected(self):
        for ip in ("1.1.1.1",):
            for _ in range(ratelimit.MAX_MISS):
                ratelimit.miss(ip)
        self.assertTrue(ratelimit.blocked("1.1.1.1")); self.assertFalse(ratelimit.blocked("2.2.2.2"))


del tc.C
if __name__ == "__main__":
    unittest.main()
