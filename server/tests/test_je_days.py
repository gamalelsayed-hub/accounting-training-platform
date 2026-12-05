# -*- coding: utf-8 -*-
"""أيام القيود (T08+): نشر قيود الحالات الثابتة نفسها يجتاز الفحص، ونقص قيد أو خطأ مبلغ يُكتشف، ولا يوجد يوم بحالة غير معتمدة."""
import json, os, unittest
from server import daycheck
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app


class T(unittest.TestCase):
    def setUp(self):
        self.f = dbh.new_target(); self.app = make_app(self.f)
        self.a = Client(self.app); self.a.user("jd@x.com")
        self.cid = self.a.call("POST", "/api/companies", {"template": "trade"})[1]["id"]; self.u = f"/api/companies/{self.cid}"
        self.assertEqual(self.a.call("PATCH", self.u + "/settings", {"allow_manual_control": True})[0], 200)
        self.days = [d for d in daycheck._days().values() if d.get("je_day")]

    def tearDown(self): dbh.drop_target(self.f, self.app)

    def post(self, day, code, scale=1):
        for e in daycheck._cases()[code]["entries"]:
            lines = [{"account": l["account"], "debit": str(l["debit"] * scale), "credit": str(l["credit"] * scale)} for l in e]
            s, r = self.a.call("POST", self.u + "/journal-entries", {"date": day["date"], "memo": code, "case": day["id"], "lines": lines}); self.assertEqual(s, 200, r)

    def test_there_are_je_days_and_none_unapproved(self):
        self.assertEqual(len(self.days), 10); self.assertEqual(sum(len(d['codes']) for d in self.days), 63)
        cases = daycheck._cases()
        for d in self.days:
            self.assertFalse([c for c in d["codes"] if (cases[c].get("assumed") and not cases[c]["approved"]) or cases[c].get("variants") or cases[c].get("no_entry")], d["id"])
        new = [c for d in self.days for c in d["codes"]]; old = {c for d in daycheck._days().values() if not d.get("je_day") for c in d["codes"]}
        self.assertEqual(len(new), len(set(new))); self.assertFalse(set(new) & old)   # لا تكرار ولا تداخل مع T01–T07

    def test_correct_entries_pass_each_day(self):
        for d in self.days:
            for c in d["codes"]: self.post(d, c)
            r = self.a.call("GET", self.u + f"/day-check/{d['id']}")[1]
            self.assertTrue(r["ok"] and r["gl_ok"] and r["approved"], (d["id"], r))

    def test_missing_or_wrong_amount_fails(self):
        d = self.days[2]
        self.assertFalse(self.a.call("GET", self.u + f"/day-check/{d['id']}")[1]["ok"])          # لا قيود
        for c in d["codes"][:-1]: self.post(d, c)
        self.assertFalse(self.a.call("GET", self.u + f"/day-check/{d['id']}")[1]["gl_ok"])        # ينقص قيد
        self.post(d, d["codes"][-1], scale=2)
        self.assertFalse(self.a.call("GET", self.u + f"/day-check/{d['id']}")[1]["gl_ok"])        # مبلغ مضاعف


if __name__ == "__main__": unittest.main()
