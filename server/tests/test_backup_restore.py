# -*- coding: utf-8 -*-
"""استعادة فعلية: نسخة pg_dump (مع تحققها) تُستعاد في قاعدة منفصلة، ثم يُقارن عدد صفوف كل جدول والمفاتيح الأجنبية وRLS والسياسات،
ويُشغَّل التطبيق على القاعدة المستعادة (دخول، تقارير تناسق، عزل بين حسابين). PostgreSQL فقط."""
import os, shutil, subprocess, tempfile, time, unittest, uuid
from server.tests import dbh, test_phase4c as p4c
from server.tests.test_phase1 import Client
from server.app import make_app
from server import backup


@unittest.skipUnless(dbh.BACKEND == "pg" and shutil.which("pg_dump"), "PostgreSQL وpg_dump فقط")
class Restore(p4c.P4C):
    def snapshot(self, db):
        c = dbh.dbm.PgDB(dbh._ci(db, "postgres"), autocommit=True)
        try:
            tables = sorted(r[0] for r in c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'", None).fetchall())
            cnt = {t: c.execute(f"SELECT count(*) FROM {t}", None).fetchone()[0] for t in tables}
            fk = c.execute("SELECT count(*) FROM pg_constraint WHERE contype='f' AND connamespace='public'::regnamespace", None).fetchone()[0]
            rls = sorted((r[0], r[1], r[2]) for r in c.execute("SELECT relname,relrowsecurity,relforcerowsecurity FROM pg_class WHERE relkind='r' AND relnamespace='public'::regnamespace", None).fetchall())
            pol = sorted((r[0], r[1]) for r in c.execute("SELECT tablename,policyname FROM pg_policies WHERE schemaname='public'", None).fetchall())
            return cnt, fk, rls, pol
        finally:
            c.close()

    def test_restore_into_separate_db_is_complete_and_rls_holds(self):
        src = dbh.dbname(self.f); out = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, out, True)
        t0 = time.time(); dump = backup.backup_pg(dbh._ci(src, "postgres"), out, keep=1); t_dump = time.time() - t0
        new = "r_" + uuid.uuid4().hex[:12]
        dbh.admin(f"CREATE DATABASE {new} OWNER atp_owner")
        self.addCleanup(lambda: dbh.admin(f"DROP DATABASE IF EXISTS {new} WITH (FORCE)"))
        t1 = time.time()
        r = subprocess.run(["pg_restore", "--clean", "--if-exists", "--no-owner", "--exit-on-error", "-h", dbh.HOST, "-p", str(dbh.PORT), "-U", "postgres", "-d", new, dump], capture_output=True, text=True)
        t_rest = time.time() - t1
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        a, b = self.snapshot(src), self.snapshot(new)
        self.assertEqual(a[0], b[0], "عدد صفوف كل جدول")
        self.assertGreater(sum(a[0].values()), 50)
        self.assertEqual(a[1], b[1], "المفاتيح الأجنبية"); self.assertEqual(a[2], b[2], "RLS مفعّل ومفروض"); self.assertEqual(a[3], b[3], "السياسات")
        self.assertTrue(all(e and f for _, e, f in b[2]))
        # التطبيق يعمل على المستعاد بدور بلا تجاوز RLS، ويعزل الحسابين
        tgt = "pg:" + dbh._ci(new, "atp_app"); app = make_app(tgt)
        try:
            x, y = Client(app), Client(app)
            for cl, em in ((x, "a@x.com"), (y, "b@x.com")):
                s, rr = cl.call("POST", "/api/login", {"email": em, "password": "password123"}, token=None); self.assertEqual(s, 200, rr); cl.tok = rr["token"]
            ca = {c["id"] for c in x.call("GET", "/api/companies")[1]["companies"]}; cb = {c["id"] for c in y.call("GET", "/api/companies")[1]["companies"]}
            self.assertTrue(ca and cb and not (ca & cb), (ca, cb))
            self.assertEqual(y.call("GET", f"/api/companies/{next(iter(ca))}/reports/consistency")[0] in (403, 404), True, "عزل الحسابين بعد الاستعادة")
            self.assertEqual(x.call("GET", f"/api/companies/{next(iter(ca))}/reports/consistency")[1]["ok"], True)
        finally:
            app.state.store.close()
        print(f"\n[restore] dump={t_dump:.2f}s restore={t_rest:.2f}s tables={len(a[0])} rows={sum(a[0].values())} fk={a[1]} policies={len(a[3])}")


if __name__ == "__main__":
    unittest.main()
