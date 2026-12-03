# -*- coding: utf-8 -*-
"""المرحلة 8 — التجهيز للإنتاج: اشتقاق عنوان التطبيق، تهيئة PostgreSQL (bootstrap) الآمنة للتكرار، والنسخ الاحتياطي مع التحقق.
اختبارات PostgreSQL تعمل عند ATP_TEST_BACKEND=pg فقط."""
import os, shutil, sqlite3, subprocess, tempfile, unittest, uuid
from server import prod, backup, bootstrap_pg
from server.tests import dbh


class Target(unittest.TestCase):
    def test_explicit_db_wins(self):
        self.assertEqual(prod.app_target({"ATP_DB": "/tmp/x.db", "ATP_ADMIN_DB": "postgres://a:b@h/d", "ATP_APP_PASSWORD": "p" * 20}), "/tmp/x.db")

    def test_derived_from_admin_uri_uses_app_role_and_keeps_host_db_ssl(self):
        t = prod.app_target({"ATP_ADMIN_DB": "postgres://owner:s%40cret@db.example.com:5433/atp?sslmode=require", "ATP_APP_PASSWORD": "it's a pass\\word"})
        self.assertTrue(t.startswith("pg:"))
        d = prod.parse_conninfo(t[3:])
        self.assertEqual((d["host"], d["port"], d["dbname"], d["user"], d["sslmode"]), ("db.example.com", "5433", "atp", "atp_app", "require"))
        self.assertEqual(d["password"], "it's a pass\\word")          # الهروب ذهابًا وإيابًا سليم
        self.assertNotIn("owner", t); self.assertNotIn("s@cret", t)   # بيانات المالك لا تتسرب إلى اتصال التطبيق

    def test_default_is_sqlite(self):
        self.assertTrue(prod.app_target({}).endswith("atp.sqlite3"))


class SqliteBackup(unittest.TestCase):
    def test_backup_roundtrip_and_retention(self):
        d = tempfile.mkdtemp(); src = os.path.join(d, "s.db")
        c = sqlite3.connect(src); c.execute("CREATE TABLE t(a)"); c.executemany("INSERT INTO t VALUES(?)", [(i,) for i in range(50)]); c.commit(); c.close()
        outs = []
        for i in range(3):
            outs.append(backup.backup_sqlite(src, os.path.join(d, "o"), keep=2))
            os.rename(outs[-1], outs[-1].replace(".sqlite3", f"-{i}.sqlite3")); outs[-1] = outs[-1].replace(".sqlite3", f"-{i}.sqlite3")
        left = os.listdir(os.path.join(d, "o")); self.assertEqual(len(left), 2)       # الاحتفاظ بآخر نسختين
        r = sqlite3.connect(os.path.join(d, "o", sorted(left)[-1])); self.assertEqual(r.execute("SELECT count(*) FROM t").fetchone()[0], 50); r.close()
        shutil.rmtree(d)


@unittest.skipUnless(dbh.BACKEND == "pg", "PostgreSQL فقط")
class PgProd(unittest.TestCase):
    def fresh(self, createrole=True):
        """قاعدة جديدة بمالك مخصص (بلا superuser) ودور تطبيق باسم فريد، كحال مزوّد سحابي."""
        dbh.ensure_template(); u = uuid.uuid4().hex[:10]; name, own, app = "p_" + u, "own_" + u, "app_" + u
        dbh.admin(f"CREATE ROLE {own} LOGIN NOSUPERUSER NOBYPASSRLS " + ("CREATEROLE" if createrole else "NOCREATEROLE"))
        dbh.admin(f"CREATE DATABASE {name} OWNER {own}")
        o = dbh.dbm.PgDB(dbh._ci(name, "postgres"), autocommit=True); o.execute(f"ALTER SCHEMA public OWNER TO {own}", None); o.close()
        def clean():
            dbh.admin(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
            for r in (own, app):
                try: dbh.admin(f"DROP OWNED BY {r}; DROP ROLE IF EXISTS {r}" if False else f"DROP ROLE IF EXISTS {r}")
                except Exception: pass
        self.addCleanup(clean); return name, own, app

    def test_bootstrap_is_idempotent_and_app_runs_under_rls(self):
        name, own, app = self.fresh(); admin = dbh._ci(name, own); pw = "x" * 24
        n1 = bootstrap_pg.bootstrap(admin, pw, out=lambda *_: None, role=app); n2 = bootstrap_pg.bootstrap(admin, pw, out=lambda *_: None, role=app)
        self.assertEqual(n1, n2); self.assertGreaterEqual(n1, 26)
        target = prod.app_target({"ATP_ADMIN_DB": admin, "ATP_APP_PASSWORD": pw, "ATP_APP_ROLE": app}); self.assertIn(f"user='{app}'", target)
        self._run_app(target)
        c = dbh.dbm.PgDB(dbh._ci(name, "postgres"), autocommit=True)
        self.assertFalse(c.execute("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname=?", (app,)).fetchone()[0]); c.close()

    def _run_app(self, target):
        from server.app import make_app
        from starlette.testclient import TestClient
        with TestClient(make_app(target)) as cl:
            self.assertEqual(cl.post("/api/register", json={"email": "p@x.com", "name": "ن", "password": "password123"}).status_code, 200)
            tok = cl.post("/api/login", json={"email": "p@x.com", "password": "password123"}).json()["token"]
            h = {"authorization": "Bearer " + tok}; cid = cl.post("/api/companies", json={"template": "trade"}, headers=h).json()["id"]
            self.assertEqual(cl.get(f"/api/companies/{cid}/reports/consistency", headers=h).json()["ok"], True)

    def test_without_createrole_fails_clearly_then_owner_mode_works(self):
        name, own, app = self.fresh(createrole=False); admin = dbh._ci(name, own)
        with self.assertRaises(SystemExit) as e: bootstrap_pg.bootstrap(admin, "y" * 24, out=lambda *_: None, role=app)
        self.assertIn("ATP_ALLOW_OWNER", str(e.exception))
        bootstrap_pg.bootstrap(admin, "", out=lambda *_: None, allow_owner=True)
        t = prod.app_target({"ATP_ADMIN_DB": admin, "ATP_ALLOW_OWNER": "1"}); self.assertIn(f"user='{own}'", t)
        self._run_app(t)                                           # RLS مفروض (FORCE) فيعمل التطبيق بسياقه كما هو

    def test_bootstrap_rejects_short_password(self):
        n, o, _ = self.fresh()
        with self.assertRaises(SystemExit): bootstrap_pg.bootstrap(dbh._ci(n, o), "short", out=lambda *_: None)

    @unittest.skipUnless(shutil.which("pg_dump") or os.path.exists("/usr/lib/postgresql/16/bin/pg_dump"), "pg_dump غير متاح")
    def test_pg_backup_verified_and_refuses_rls_bound_role(self):
        bin_ = "/usr/lib/postgresql/16/bin/"; dump = shutil.which("pg_dump") or bin_ + "pg_dump"; rest = shutil.which("pg_restore") or bin_ + "pg_restore"
        target = dbh.new_target(); name = dbh.dbname(target)
        self.addCleanup(lambda: dbh.admin(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
        from server.app import make_app
        from starlette.testclient import TestClient
        with TestClient(make_app(target)) as cl:
            cl.post("/api/register", json={"email": "b@x.com", "name": "ن", "password": "password123"})
            tok = cl.post("/api/login", json={"email": "b@x.com", "password": "password123"}).json()["token"]
            cl.post("/api/companies", json={"template": "trade"}, headers={"authorization": "Bearer " + tok})
        out = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, out, True)
        f = backup.backup_pg(dbh._ci(name, "postgres"), out, keep=1, pg_dump=dump, pg_restore=rest)       # superuser: يتجاوز RLS
        self.assertGreater(os.path.getsize(f), 1000)
        with self.assertRaises(SystemExit) as e: backup.backup_pg(dbh._ci(name, "atp_app"), out, pg_dump=dump, pg_restore=rest)   # مقيَّد بـRLS: يرفض
        self.assertIn("RLS", str(e.exception))


if __name__ == "__main__":
    unittest.main()
