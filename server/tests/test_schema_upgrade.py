# -*- coding: utf-8 -*-
"""ترقية قاعدة قائمة بلا عمود org_members.removed: تشغيل bootstrap (كما يفعل Dockerfile عند كل إقلاع) يضيف العمود دون فقد صفوف، ويعمل التطبيق بعده. PostgreSQL وSQLite."""
import os, sqlite3, tempfile, unittest
from server.tests import dbh
from server import bootstrap_pg


class Up(unittest.TestCase):
    @unittest.skipUnless(dbh.BACKEND == "pg", "PostgreSQL فقط")
    def test_pg_bootstrap_adds_column_keeping_rows(self):
        t = dbh.new_target(); name = dbh.dbname(t); self.addCleanup(dbh.drop_target, t)
        c = dbh.dbm.PgDB(dbh._ci(name, "postgres"), autocommit=True)
        c.execute("INSERT INTO orgs(name,seats) VALUES('ج',5)", None)
        c.execute("INSERT INTO org_members(org_id,email,role) VALUES((SELECT max(id) FROM orgs),'x@y.com','member')", None)
        c.execute("ALTER TABLE org_members DROP COLUMN removed", None)
        bootstrap_pg.bootstrap(dbh._ci(name, "postgres"), "x" * 24, out=lambda *_: None)
        bootstrap_pg.bootstrap(dbh._ci(name, "postgres"), "x" * 24, out=lambda *_: None)     # آمن للتكرار
        r = c.execute("SELECT email,removed FROM org_members", None).fetchall(); c.close()
        self.assertEqual([(x[0], x[1]) for x in r], [("x@y.com", 0)])

    @unittest.skipUnless(dbh.BACKEND != "pg", "SQLite فقط")
    def test_sqlite_old_db_gets_column(self):
        from server.core import connect
        p = tempfile.mktemp(suffix=".db"); self.addCleanup(lambda: os.path.exists(p) and os.remove(p))
        s = sqlite3.connect(p); s.executescript("CREATE TABLE orgs(id INTEGER PRIMARY KEY,name TEXT,seats INTEGER);CREATE TABLE org_members(id INTEGER PRIMARY KEY,org_id INTEGER,email TEXT,user_id INTEGER,role TEXT DEFAULT 'member',added TEXT);INSERT INTO org_members(org_id,email) VALUES(1,'x@y.com');"); s.commit(); s.close()
        db = connect(p)
        self.assertEqual(db.execute("SELECT email,removed FROM org_members").fetchone()[1], 0)


if __name__ == "__main__":
    unittest.main()
