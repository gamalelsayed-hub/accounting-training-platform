# -*- coding: utf-8 -*-
"""تتمة دورة الجهة: إزالة عضو لا تحذف حسابه ولا تقدّمه، مسؤول جهة لا يلمس جهة أخرى (إضافة/حذف)، وتوثيق خطر معروف (إعادة الانضمام التلقائي بعد الإزالة)."""
import unittest
from server.tests import test_orgs as to


class C(unittest.TestCase):
    setUp, tearDown, org, body = to.T.setUp, to.T.tearDown, to.T.org, to.T.body

    def test_remove_member_keeps_account_and_progress(self):
        o = self.org(admins=["boss@uni.edu.sa"]); m = f"/api/org/{o['id']}/members"
        self.adm.call("POST", m, {"emails": ["a@uni.edu.sa"]})
        self.s1.call("PUT", "/api/progress", {"data": {"lessons": {"x": 5, "y": 6}}})
        self.assertEqual(self.adm.call("DELETE", m, {"email": "a@uni.edu.sa"})[0], 200)
        self.assertEqual(self.body(self.s1, self.l1).get("_lk"), "plan", "فقد صلاحية الجهة")
        self.assertEqual(self.s1.call("GET", "/api/me")[0], 200, "الحساب باقٍ")
        self.assertEqual(self.s1.call("GET", "/api/progress")[1]["data"]["lessons"], {"x": 5, "y": 6}, "التقدم باقٍ")
        self.assertEqual(self.adm.call("GET", m)[1]["org"]["used"], 0, "المقعد عاد")

    def test_org_admin_cannot_touch_other_org(self):
        a = self.org(admins=["boss@uni.edu.sa"]); b = self.org(name="ب", domain="", admins=["other@x.com"], seats=5)
        self.o.call("POST", f"/api/org/{b['id']}/members", {"emails": ["z@q.com"]})
        mb = f"/api/org/{b['id']}/members"
        self.assertEqual(self.adm.call("POST", mb, {"emails": ["q@q.com"]})[0], 403)
        self.assertEqual(self.adm.call("DELETE", mb, {"email": "z@q.com"})[0], 403)
        self.assertEqual(self.adm.call("GET", mb)[0], 403)
        self.assertEqual(self.o.call("GET", mb)[1]["org"]["used"], 1, "لم يتغير شيء")

    def test_removed_member_does_not_auto_rejoin_until_readded(self):
        """علامة إزالة (removed) تمنع العودة التلقائية؛ وإعادته بإضافة صريحة من المسؤول تعيده."""
        o = self.org(auto_join=True, admins=["boss@uni.edu.sa"]); m = f"/api/org/{o['id']}/members"
        self.assertEqual(self.body(self.s1, self.l1)["body"], ["سر1"])
        self.adm.call("DELETE", m, {"email": "a@uni.edu.sa"})
        self.assertEqual(self.body(self.s1, self.l1).get("_lk"), "plan")
        self.assertEqual(self.adm.call("GET", m)[1]["org"]["used"], 0)
        self.assertEqual(self.adm.call("POST", m, {"emails": ["a@uni.edu.sa"]})[1]["added"], ["a@uni.edu.sa"])
        self.assertEqual(self.body(self.s1, self.l1)["body"], ["سر1"])


if __name__ == "__main__":
    unittest.main()
