# -*- coding: utf-8 -*-
"""المرحلة 7ب: قائمة التدفقات النقدية غير المباشرة، تقرأ نشاط كل حساب من دليل الحسابات (cf_category).
القيم المتوقعة تُحسب يدويًا أو من ميزان المراجعة وتصنيفات الدليل، لا من كود cash_flow نفسه."""
from decimal import Decimal as D
import re, sqlite3, tempfile, unittest, os
from server.tests import dbh
from server.tests import test_reports as TR
from server.tests.test_phase4c import P4C
from server import core, db as dbm


class CF(P4C):
    def g(self, path, cli=None, cid=None, expect=200):
        st, r = (cli or self.a).call("GET", f"/api/companies/{cid or self.ca}/{path}"); self.assertEqual(st, expect, r); return r

    def cf(self, q=""): return self.g("reports/cash-flow" + q)

    def je(self, date, *lines, memo="x"):
        st, r = self.a.call("POST", self.u + "/journal-entries", {"date": date, "memo": memo, "lines": [{"account": a, ("debit" if d else "credit"): str(v)} for a, d, v in lines]})
        self.assertEqual(st, 200, r); return r

    def cats(self): return {r["code"]: r["cf_category"] for r in self.g("accounts")["rows"]}

    def tb(self, q=""): return {r["account"]: D(r["closing"]) for r in self.g("reports/trial-balance" + q)["rows"]}


class Categories(CF):
    def test_template_categories_as_approved(self):
        c = self.cats()
        self.assertEqual({a for a, v in c.items() if v == "cash"}, {"1100", "1110", "1111"})
        self.assertEqual({a for a, v in c.items() if v == "noncash"}, {"1810", "1821", "1831", "1841", "1260", "1330", "2320", "2330", "2500"})
        self.assertEqual({a for a, v in c.items() if v == "investing"}, {"1800", "1820", "1830", "1840", "1850", "1860", "4160", "5390"})
        self.assertEqual({a for a, v in c.items() if v == "financing"}, {"2150", "1460", "2700", "3100", "3200", "3210", "3220", "3300"})
        self.assertEqual((c["5340"], c["1200"], c["2100"], c["5830"]), ("operating",) * 4)            # تكلفة التمويل تشغيلية بقرارك
        self.assertIsNone(c["3990"])                                                                  # غير المعتمد بلا نشاط
        self.assertTrue(all(v for a, v in c.items() if a != "3990"))                                  # لا حساب معتمد بلا نشاط

    def test_role_accounts_are_cash_category(self):
        c = self.cats(); self.assertEqual((c["1100"], c["1110"]), ("cash", "cash"))
        self.assertTrue(all(x["ok"] for x in self.g("reports/consistency")["checks"] if "دورَي النقدية" in x["check"]))

    def blocked(self, sql, params):
        """هل رفضت قاعدة البيانات العبارة؟ (مع rollback حتى لا تُفسد المحاولة التالية معاملة PostgreSQL)"""
        db = dbh.connect(self.f)
        try:
            db.execute(sql, params); db.commit(); return False
        except dbh.DatabaseError:
            db.rollback(); return True
        finally:
            db.close()

    def test_category_is_locked_in_database(self):
        self.assertTrue(self.blocked("UPDATE accounts SET cf_category='financing' WHERE company_id=? AND code='1200'", (self.ca,)))
        self.assertTrue(self.blocked("UPDATE accounts SET cf_category=NULL WHERE company_id=? AND code='1200'", (self.ca,)))      # ولا إزالته
        self.assertEqual(self.cats()["1200"], "operating")

    def test_invalid_category_value_rejected_by_database(self):
        self.assertTrue(self.blocked("INSERT INTO accounts(company_id,code,name,cf_category) VALUES(?,?,?,?)", (self.ca, "9100", "x", "غلط")))

    def test_null_to_value_allowed_once_then_locked(self):
        db = dbh.connect(self.f)
        db.execute("INSERT INTO accounts(company_id,code,name) VALUES(?,?,?)", (self.ca, "9200", "حساب جديد")); db.commit()
        db.execute("UPDATE accounts SET cf_category='operating' WHERE company_id=? AND code='9200'", (self.ca,)); db.commit(); db.close()
        self.assertTrue(self.blocked("UPDATE accounts SET cf_category='investing' WHERE company_id=? AND code='9200'", (self.ca,)))
        self.assertEqual(self.cats()["9200"], "operating")
        self.assertIn("cf_category", self.g("accounts", self.b, self.cb)["rows"][0])


class Upgrade(unittest.TestCase):
    def test_sqlite_legacy_database_gets_column_and_backfill_on_connect(self):
        if dbh.BACKEND != "sqlite":
            self.skipTest("ترقية SQLite")
        src = open(os.path.join(os.path.dirname(core.__file__), "schema.sql"), encoding="utf-8").read()
        legacy = re.sub(r",\n cf_category TEXT CHECK\(cf_category IN\([^)]*\)\)", "", src)
        legacy = re.sub(r"CREATE TRIGGER IF NOT EXISTS acct_cf_frozen.*?END;", "", legacy, flags=re.S)
        self.assertNotIn("cf_category", legacy)
        f = tempfile.mktemp(suffix=".db"); raw = sqlite3.connect(f); raw.executescript(legacy)
        raw.execute("INSERT INTO users(id,email,name,pw_hash) VALUES(1,'o@x.com','o','x')")
        raw.execute("INSERT INTO companies(id,owner_user_id,name,template,country,currency) VALUES(1,1,'ش','trade','SA','SAR')")
        raw.executemany("INSERT INTO accounts(company_id,code,name,unapproved) VALUES(1,?,?,?)", [("1200", "ذمم", 0), ("1111", "بنك 2", 0), ("1810", "مجمع", 0), ("3990", "فروق", 1)])
        raw.commit(); self.assertNotIn("cf_category", [r[1] for r in raw.execute("PRAGMA table_info(accounts)")]); raw.close()
        try:
            st = core.connect(f)                                        # يضيف العمود ثم يملأه من القالب
            got = {r[0]: r[1] for r in st.execute("SELECT code,cf_category FROM accounts WHERE company_id=1").fetchall()}
            self.assertEqual(got, {"1200": "operating", "1111": "cash", "1810": "noncash", "3990": None})
            self.assertEqual(core.backfill_cf(st), 0)                   # آمن التكرار
            with self.assertRaises(dbm.DBError):                        # والقفل يعمل بعد الترقية
                st.execute("UPDATE accounts SET cf_category='financing' WHERE code='1200'")
            st.close()
        finally:
            os.path.exists(f) and os.remove(f)

    def test_backfill_fills_missing_from_template_idempotently(self):
        from server.app import make_app
        from server.tests.test_phase1 import Client
        f = dbh.new_target(); app = make_app(f)
        try:
            a = Client(app); a.user("up@x.com"); cid = a.call("POST", "/api/companies", {})[1]["id"]
            raw = dbh.connect(f)
            raw.execute("DROP TRIGGER acct_cf_frozen" if dbh.BACKEND != "pg" else "DROP TRIGGER acct_cf_frozen ON accounts"); raw.commit()
            raw.execute("UPDATE accounts SET cf_category=NULL WHERE company_id=?", (cid,)); raw.commit(); raw.close()
            if dbh.BACKEND == "pg":
                adm = dbm.PgDB(dbh._ci(dbh.dbname(f), "postgres")); n, n2 = core.backfill_cf(adm), core.backfill_cf(adm); adm.close()
                self.assertEqual((n, n2), (83, 0))
            else:
                app.state.store.close(); core.connect(f).close()
            app = make_app(f); b = Client(app); b.tok = a.tok
            rows = {r["code"]: r["cf_category"] for r in b.call("GET", f"/api/companies/{cid}/accounts")[1]["rows"]}
            self.assertEqual((rows["1111"], rows["1810"], rows["4160"], rows["3100"], rows["1200"]), ("cash", "noncash", "investing", "financing", "operating"))
            self.assertIsNone(rows["3990"])
        finally:
            dbh.drop_target(f, app)


class Flows(CF):
    def test_opening_only_everything_zero_and_reconciled(self):
        r = self.cf()
        self.assertEqual((r["opening_cash"], r["closing_cash"], r["net_change"]), ("430000.00", "430000.00", "0.00"))
        self.assertEqual((r["operating"]["total"], r["investing"]["total"], r["financing"]["total"]), ("0.00",) * 3)
        self.assertTrue(r["complete"] and r["reconciled"]); self.assertEqual(r["cash_accounts"], ["1100", "1110", "1111"])

    def test_hand_computed_activities(self):
        self.a.call("PATCH", self.u + "/settings", {"allow_manual_control": True})
        self.je("2026-02-02", ("1110", 1, 10000), ("4100", 0, 10000))                                  # بيع نقدي: تشغيلي +10,000
        self.je("2026-02-03", ("5830", 1, 1000), ("1810", 0, 1000))                                    # إهلاك: صافي الدخل −1,000 ويُضاف غير نقدي +1,000
        self.je("2026-02-04", ("1800", 1, 60000), ("1110", 0, 60000))                                  # شراء أصل: استثماري −60,000
        self.je("2026-02-05", ("1110", 1, 100000), ("3100", 0, 100000))                                # زيادة رأس مال: تمويلي +100,000
        self.je("2026-02-06", ("1110", 1, 5000), ("1800", 0, 3000), ("4160", 0, 2000))                 # بيع أصل بربح 2,000: استثماري +5,000
        self.je("2026-02-07", ("5340", 1, 300), ("1110", 0, 300))                                      # تكلفة تمويل: تشغيلية −300
        self.je("2026-02-08", ("1200", 1, 700), ("4100", 0, 700))                                      # بيع آجل: لا نقد؛ ربح +700 يُطرح زيادة العملاء −700
        r = self.cf(); o = r["operating"]
        self.assertEqual(D(o["net_income"]), D("10000") - 1000 + 2000 - 300 + 700)                     # 11,400
        self.assertEqual([(x["account"], x["amount"]) for x in o["non_operating_income_adjustments"]], [("4160", "-2000.00")])   # الربح يُستبعد من التشغيلي
        self.assertEqual([(x["account"], x["amount"]) for x in o["noncash_adjustments"]], [("1810", "1000.00")])
        self.assertEqual([(x["account"], x["amount"]) for x in o["working_capital_changes"]], [("1200", "-700.00")])
        self.assertEqual(D(o["total"]), D("11400") - 2000 + 1000 - 700)                                # 9,700 = 10,000 − 300
        self.assertEqual([(x["account"], x["amount"]) for x in r["investing"]["lines"]], [("1800", "-57000.00"), ("4160", "2000.00")])
        self.assertEqual(r["investing"]["total"], "-55000.00")                                         # شراء −60,000 + متحصلات بيع +5,000 (1800: حركته مدين 57,000 صافيًا)
        self.assertEqual([(x["account"], x["amount"]) for x in r["financing"]["lines"]], [("3100", "100000.00")])
        self.assertEqual(D(r["net_change"]), D("9700") - D("55000") + D("100000"))
        cash_moves = 10000 + (-60000) + 100000 + 5000 - 300
        self.assertEqual(D(r["cash_net_change"]), D(cash_moves)); self.assertEqual(D(r["net_change"]), D(cash_moves))
        self.assertEqual(D(r["closing_cash"]), D("430000") + cash_moves)
        self.assertTrue(r["complete"] and r["reconciled"], r)

    def test_activity_totals_equal_trial_balance_changes_by_category(self):
        TR.Mixed.scenario(self)
        cat = self.cats(); end, base = self.tb(), self.tb("?to=2026-01-31")
        d = {a: end.get(a, D(0)) - base.get(a, D(0)) for a in set(end) | set(base)}
        by = lambda *cs: -sum(v for a, v in d.items() if cat.get(a) in cs)
        r = self.cf(); self.assertTrue(r["complete"] and r["reconciled"], r)
        self.assertEqual(D(r["operating"]["total"]), by("operating", "noncash"))
        self.assertEqual(D(r["investing"]["total"]), by("investing")); self.assertEqual(D(r["financing"]["total"]), by("financing"))
        self.assertEqual(D(r["net_change"]), by("operating", "noncash", "investing", "financing"))
        cash_now = sum(end.get(a, D(0)) for a in ("1100", "1110", "1111"))
        self.assertEqual(D(r["closing_cash"]), cash_now); self.assertEqual(D(r["opening_cash"]), D("430000"))
        self.assertEqual(D(r["operating"]["net_income"]), D(self.g("reports/income-statement")["net_income"]))
        self.assertTrue(self.g("reports/consistency")["ok"], [x for x in self.g("reports/consistency")["checks"] if not x["ok"]])

    def test_periods_chain_and_partition(self):
        TR.Mixed.scenario(self)
        whole, a, b = self.cf(), self.cf("?to=2026-02-04"), self.cf("?from=2026-02-05")
        self.assertEqual(D(a["net_change"]) + D(b["net_change"]), D(whole["net_change"]))
        self.assertEqual(b["opening_cash"], a["closing_cash"]); self.assertEqual(b["closing_cash"], whole["closing_cash"])
        for k in ("operating", "investing", "financing"):
            self.assertEqual(D(a[k]["total"]) + D(b[k]["total"]), D(whole[k]["total"]), k)
        self.assertTrue(a["reconciled"] and b["reconciled"])

    def test_cancelled_documents_do_not_change_cash_flow(self):
        TR.Mixed.scenario(self); before = self.cf()
        so, g, inv = self.cycle(qty="2", price="50", item="i2"); mid = self.cf()
        # بيع آجل بلا نقد: صافي الدخل يتغير، وتتغير معه أرصدة العملاء والمخزون، فيبقى مجموع التشغيلي كما هو
        self.assertNotEqual(mid["operating"]["net_income"], before["operating"]["net_income"])
        self.assertEqual(mid["operating"]["total"], before["operating"]["total"])
        self.assertNotEqual(mid["operating"]["working_capital_changes"], before["operating"]["working_capital_changes"])
        self.cancel("sales-invoices", inv["id"]); self.cancel("deliveries", g["id"])
        after = self.cf(); self.assertEqual(after["operating"]["net_income"], before["operating"]["net_income"])
        self.assertEqual(after["operating"]["working_capital_changes"], before["operating"]["working_capital_changes"])
        for k in ("operating", "investing", "financing"): self.assertEqual(after[k]["total"], before[k]["total"], k)
        self.assertTrue(after["reconciled"])

    def test_invalid_dates_and_isolation(self):
        for p in ("?from=2026-13-01", "?to=غلط"): self.assertEqual(self.a.call("GET", self.u + "/reports/cash-flow" + p)[0], 422, p)
        TR.Mixed.scenario(self)
        self.assertEqual(self.b.call("GET", self.u + "/reports/cash-flow")[0], 404)
        self.assertEqual(self.a.call("GET", self.u + "/reports/cash-flow", token=None)[0], 401)
        o = self.g("reports/cash-flow", self.b, self.cb); self.assertEqual((o["net_change"], o["closing_cash"]), ("0.00", "430000.00"))


class Incomplete(CF):
    def test_account_without_activity_is_listed_and_fails_checks_not_guessed(self):
        db = dbh.connect(self.f)
        db.execute("INSERT INTO accounts(company_id,code,name) VALUES(?,?,?)", (self.ca, "9000", "حساب بلا نشاط")); db.commit(); db.close()
        self.a.call("PATCH", self.u + "/settings", {"allow_manual_control": True})
        self.je("2026-02-11", ("9000", 1, 50), ("1100", 0, 50))
        r = self.cf()
        self.assertFalse(r["complete"]); self.assertEqual([(x["account"], x["movement"]) for x in r["unclassified"]], [("9000", "50.00")])
        self.assertEqual(r["operating"]["working_capital_changes"], [])                      # لم يُوزَّع على نشاط
        self.assertNotEqual(r["net_change"], r["cash_net_change"])                            # والمجموع لا يطابق، فيُكشف
        c = self.g("reports/consistency"); self.assertFalse(c["ok"])
        self.assertTrue(any("نشاط تدفق صالح" in x["check"] for x in c["checks"] if not x["ok"]))

    def test_income_account_with_noncash_or_cash_activity_is_invalid(self):
        db = dbh.connect(self.f)
        db.execute("INSERT INTO accounts(company_id,code,name,cf_category) VALUES(?,?,?,?)", (self.ca, "4900", "إيراد بنشاط غير نقدي", "noncash")); db.commit(); db.close()
        self.a.call("PATCH", self.u + "/settings", {"allow_manual_control": True})
        self.je("2026-02-11", ("1100", 1, 80), ("4900", 0, 80))
        r = self.cf(); self.assertFalse(r["complete"]); self.assertEqual([x["account"] for x in r["invalid"]], ["4900"])


if __name__ == "__main__":
    unittest.main()
