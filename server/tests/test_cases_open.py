# -*- coding: utf-8 -*-
"""الحالات التدريبية المفتوحة: الملف سليم، كل حالة تُنفَّذ بمستندات النظام وتطابق المتوقع، والفاحص يكشف الخطأ، والمدرّب يضيف حالته بنفسه."""
import copy, hashlib, json, os, tempfile, unittest
from server import casecheck, core
from server.tests import dbh
from server.tests.check_cases import run
from server.tests.test_phase1 import Client
from server.app import make_app

TPL = json.load(open(os.path.join(os.path.dirname(core.__file__), "templates", "trade.json"), encoding="utf-8"))
SRC = casecheck.PATH


def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self._env = os.environ.pop("ATP_CASES", None); self.tmp = []

    def tearDown(self):
        os.environ.pop("ATP_CASES", None)
        if self._env: os.environ["ATP_CASES"] = self._env
        for f in self.tmp: os.path.exists(f) and os.remove(f)

    def file(self, doc):
        f = tempfile.mktemp(suffix=".json"); json.dump(doc, open(f, "w", encoding="utf-8"), ensure_ascii=False); self.tmp.append(f); return f


class FileAndRun(Base):
    def test_file_is_statically_valid_and_has_twelve_cases(self):
        d = casecheck.load(SRC)
        self.assertEqual(casecheck.validate(d, TPL), [])
        self.assertEqual([c["code"] for c in d["cases"]], [f"TC-{i:02d}" for i in range(1, 13)])
        for c in d["cases"]:
            self.assertTrue(c["text"] and c["title"] and c["steps"] and c["expected"], c["code"])

    def test_all_cases_run_through_real_documents_and_match(self):
        before = sha(SRC); out = run()
        self.assertEqual(out["static"], [])
        for c in out["cases"]:
            self.assertTrue(c["executed"] and c["check"]["ok"], (c["code"], c["errors"], c["check"]["diffs"], c["check"]["missing_docs"]))
        self.assertTrue(out["consistency_ok"], out["consistency_failed"])
        self.assertEqual(sha(SRC), before)                      # الفاحص لا يغيّر الملف

    def test_statements_close_after_all_cases(self):
        f = dbh.new_target(); app = make_app(f)
        try:
            a = Client(app); a.user("st@x.com"); cid = a.call("POST", "/api/companies", {"template": "trade"})[1]["id"]; u = f"/api/companies/{cid}"; ids = {}
            for c in casecheck.load()["cases"]:
                ok, m = casecheck.run_case(a.call, u, c, ids); self.assertTrue(ok, m)
            g = lambda k: a.call("GET", u + "/reports/" + k)[1]
            bs, cf, cons = g("balance-sheet"), g("cash-flow"), g("consistency")
            self.assertTrue(bs["balanced"]); self.assertTrue(cf["reconciled"] and cf["complete"], cf["unclassified"]); self.assertTrue(cons["ok"], [x for x in cons["checks"] if not x["ok"]])
            ni = g("income-statement")["net_income"]; self.assertEqual(cf["operating"]["net_income"], ni)
        finally:
            dbh.drop_target(f, app)

    def test_two_companies_are_isolated(self):
        f = dbh.new_target(); app = make_app(f)
        try:
            a, b = Client(app), Client(app); a.user("a1@x.com"); b.user("b1@x.com")
            ca = a.call("POST", "/api/companies", {"template": "trade"})[1]["id"]; cb = b.call("POST", "/api/companies", {"template": "trade"})[1]["id"]
            ids = {}
            for c in casecheck.load()["cases"][:3]: self.assertTrue(casecheck.run_case(a.call, f"/api/companies/{ca}", c, ids)[0])
            ra = a.call("GET", f"/api/companies/{ca}/case-check")[1]; rb = b.call("GET", f"/api/companies/{cb}/case-check")[1]
            self.assertEqual((ra["done"], rb["done"]), (3, 0)); self.assertFalse(any(r["started"] for r in rb["rows"]))
            self.assertIn(a.call("GET", f"/api/companies/{cb}/case-check")[0], (403, 404))          # لا يقرأ شركة غيره
            self.assertEqual(Client(app).call("GET", "/api/training-cases", token=None)[0], 401)
            self.assertEqual(len(a.call("GET", "/api/training-cases")[1]["cases"]), 12)
        finally:
            dbh.drop_target(f, app)


class CheckerCatchesMistakes(Base):
    def doc(self): return copy.deepcopy(casecheck.load(SRC))

    def case(self, d, code): return next(c for c in d["cases"] if c["code"] == code)

    def test_wrong_expected_amount_is_reported_not_adjusted(self):
        d = self.doc(); c = self.case(d, "TC-04"); c["expected"][3]["debit"] = 87000; c["expected"][4]["credit"] = 87000
        out = run(self.file(d)); r = next(x for x in out["cases"] if x["code"] == "TC-04")["check"]
        self.assertFalse(r["ok"]); self.assertEqual({x["account"]: x["diff"] for x in r["diffs"]}, {"5100": "800.00", "1300": "-800.00"})
        self.assertTrue(next(x for x in out["cases"] if x["code"] == "TC-05")["check"]["ok"])      # ما بعدها لا يتأثر

    def test_stock_shortage_is_the_systems_own_message(self):
        d = self.doc(); self.case(d, "TC-08")["steps"][1]["lines"][0]["qty"] = 900
        out = run(self.file(d)); r = next(x for x in out["cases"] if x["code"] == "TC-08")
        self.assertFalse(r["executed"]); self.assertIn("المخزون لا يكفي", r["errors"][0])

    def test_incomplete_documents_are_listed(self):
        """المتدرب نفّذ أمر الشراء فقط: الفاحص يعدّد الاستلام والفاتورة الناقصين ولا يعدّ الحالة منجزة."""
        f = dbh.new_target(); app = make_app(f)
        try:
            a = Client(app); a.user("inc@x.com"); cid = a.call("POST", "/api/companies", {"template": "trade"})[1]["id"]; u = f"/api/companies/{cid}"
            full = self.case(self.doc(), "TC-01"); part = dict(full, steps=full["steps"][:1])
            self.assertTrue(casecheck.run_case(a.call, u, part, {})[0])
            r = a.call("GET", u + "/case-check/TC-01")[1]
            self.assertFalse(r["ok"]); self.assertTrue(r["started"])
            self.assertEqual(sorted(m["doc_type"] for m in r["missing_docs"]), ["purchase-invoice", "receipt"])
            self.assertEqual(r["diffs"][0]["account"], "1300")                                  # قيود لم تُرحَّل بعد
        finally:
            dbh.drop_target(f, app)

    def test_static_validation_messages(self):
        d = self.doc(); self.case(d, "TC-09")["steps"][0]["lines"][0]["item"] = "i99"
        self.case(d, "TC-12")["expected"][0]["debit"] = 11000
        self.case(d, "TC-02")["steps"][0]["pay"][0]["invoice"] = "nope"
        self.case(d, "TC-05")["steps"][0]["party"] = "c99"
        self.case(d, "TC-07")["steps"][0]["lines"][0]["from"] = "tc01_pi.1"
        d["cases"].append(copy.deepcopy(self.case(d, "TC-12")))
        m = "\n".join(casecheck.validate(d, TPL))
        for frag in ("الصنف «i99» غير موجود", "غير متوازنة", "الفاتورة «nope»", "العميل «c99»", "لا تناسب هذا النوع", "مكرر"):
            self.assertIn(frag, m)

    def test_static_errors_stop_execution(self):
        d = self.doc(); self.case(d, "TC-09")["steps"][0]["lines"][0]["item"] = "i99"
        out = run(self.file(d)); self.assertTrue(out["static"]); self.assertEqual(out["cases"], [])


class TrainerAddsOwnCase(Base):
    def test_added_case_runs_and_matches_without_code_changes(self):
        d = copy.deepcopy(casecheck.load(SRC)); n = 1000 * 4
        d["cases"].append({"code": "TC-13", "title": "بيع بلك لورشة السلام", "date": "2026-02-02", "level": "beginner", "needs": [], "text": "بيع 1,000 بلك أسمنتي لورشة السلام آجلًا.",
            "steps": [{"ref": "tc13_dlv", "doc": "delivery", "party": "c3", "lines": [{"item": "i4", "qty": 1000, "rate": 4, "warehouse": "w0"}]},
                      {"doc": "sales-invoice", "party": "c3", "lines": [{"from": "tc13_dlv.1", "qty": 1000}]}],
            "expected": [{"account": "1200", "debit": 4600, "credit": 0}, {"account": "4100", "debit": 0, "credit": n}, {"account": "2200", "debit": 0, "credit": 600},
                         {"account": "5100", "debit": 2500, "credit": 0}, {"account": "1300", "debit": 0, "credit": 2500}]})
        out = run(self.file(d)); self.assertEqual(out["static"], [])
        r = next(x for x in out["cases"] if x["code"] == "TC-13"); self.assertTrue(r["executed"] and r["check"]["ok"], (r["errors"], r["check"]))
        self.assertTrue(out["consistency_ok"])

    def test_added_case_with_wrong_expectation_shows_the_difference(self):
        d = copy.deepcopy(casecheck.load(SRC))
        d["cases"].append({"code": "TC-14", "title": "x", "date": "2026-02-02", "text": "x", "steps": [{"doc": "journal-entry", "lines": [{"account": "5840", "debit": 100}, {"account": "1100", "credit": 100}]}],
                           "expected": [{"account": "5840", "debit": 90, "credit": 0}, {"account": "1100", "debit": 0, "credit": 90}]})
        r = next(x for x in run(self.file(d))["cases"] if x["code"] == "TC-14")["check"]
        self.assertFalse(r["ok"]); self.assertEqual({x["account"]: x["diff"] for x in r["diffs"]}, {"5840": "10.00", "1100": "-10.00"})


if __name__ == "__main__":
    unittest.main()
