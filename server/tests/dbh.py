# -*- coding: utf-8 -*-
"""مساعد الاختبارات: نفس الاختبارات على SQLite أو PostgreSQL.
ATP_TEST_BACKEND=pg يجعل كل اختبار يعمل على قاعدة PostgreSQL مستقلة منسوخة من قالب فيه المخطط وRLS،
والتطبيق يتصل بدور atp_app (غير مالك، بلا BYPASSRLS). الاتصال «الخام» في الاختبارات يمثل مدير قاعدة البيانات (postgres)
لمحاكاة العبث المباشر واختبار القيود؛ واختبارات RLS المباشرة تستخدم app_connect()."""
import os, sqlite3, tempfile, uuid, hashlib
from server import db as dbm
from server.pg_schema import full_sql

BACKEND = os.environ.get("ATP_TEST_BACKEND", "sqlite")
HOST, PORT = os.environ.get("PGHOST", "/tmp"), os.environ.get("PGPORT", "55432")
DatabaseError = (sqlite3.DatabaseError, dbm.DBError)
IntegrityError = (sqlite3.IntegrityError, dbm.IntegrityError)
_TPL = {"ready": False}


def _ci(db, user):
    return f"host={HOST} port={PORT} dbname={db} user={user}"


def admin(sql, db="postgres"):
    c = dbm.PgDB(_ci(db, "postgres"), autocommit=True)
    try:
        return c.executescript(sql) if ";" in sql.strip()[:-1] else c.execute(sql, None)
    finally:
        c.close()


def ensure_template():
    if _TPL["ready"]:
        return
    sql, _, _ = full_sql()
    h = hashlib.sha256(sql.encode()).hexdigest()[:12]; name = f"atp_tpl_{h}"
    c = dbm.PgDB(_ci("postgres", "postgres"), autocommit=True)
    try:
        exists = c.execute("SELECT 1 FROM pg_database WHERE datname=?", (name,)).fetchone()
        if not exists:
            c.execute("""DO $$ BEGIN
              IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='atp_owner') THEN CREATE ROLE atp_owner LOGIN NOSUPERUSER NOBYPASSRLS; END IF;
              IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='atp_app') THEN CREATE ROLE atp_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE; END IF; END $$""", None)
            c.execute(f"CREATE DATABASE {name} OWNER atp_owner", None)
            o = dbm.PgDB(_ci(name, "postgres"), autocommit=True); o.execute("ALTER SCHEMA public OWNER TO atp_owner", None); o.close()
            o = dbm.PgDB(_ci(name, "atp_owner"), autocommit=True); o.executescript(sql); o.close()
    finally:
        c.close()
    _TPL.update(ready=True, name=name)


def new_target():
    if BACKEND != "pg":
        return tempfile.mktemp(suffix=".db")
    ensure_template(); name = "t_" + uuid.uuid4().hex[:16]
    admin(f"CREATE DATABASE {name} TEMPLATE {_TPL['name']} OWNER atp_owner")
    return "pg:" + _ci(name, "atp_app")


def dbname(t): return t.split("dbname=")[1].split()[0]


def drop_target(t, app=None):
    if app is not None:
        try:
            app.state.store.close()
        except Exception:
            pass
    if BACKEND != "pg":
        os.path.exists(t) and os.remove(t); return
    admin(f"DROP DATABASE IF EXISTS {dbname(t)} WITH (FORCE)")


def connect(t):
    """اتصال مباشر بصلاحية مدير قاعدة البيانات (يتجاوز RLS) لمحاكاة العبث واختبار القيود."""
    if BACKEND != "pg":
        return sqlite3.connect(t)
    return dbm.PgDB(_ci(dbname(t), "postgres"), stmt_savepoints=True)


def app_db(t, email):
    """اتصال بصلاحية التطبيق لاستدعاء الدوال الداخلية مباشرة، مع مستخدم البريد المعطى (هوية الجلسة)."""
    from server import core
    if BACKEND != "pg":
        db = core.connect(t)
    else:
        db = dbm.PgDB("" + _ci(dbname(t), "atp_app"))
    db.set_context(login_email=email)
    u = dict(db.execute("SELECT id,email,name,role FROM users WHERE email=?", (email,)).fetchone())
    db.set_context(user_id=u["id"])
    return db, u


def fk_list(conn):
    """[(الجدول، الجدول الأب، أعمدة المفتاح)] لكل مفتاح أجنبي، من فهرس المحرك نفسه."""
    if BACKEND != "pg":
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        out = []
        for t in tables:
            fks = {}
            for x in conn.execute(f"PRAGMA foreign_key_list({t})"):
                fks.setdefault(x[0], [x[2], []])[1].append(x[3])
            out += [(t, p, cols) for p, cols in fks.values()]
        return out
    q = """SELECT c.conrelid::regclass::text, c.confrelid::regclass::text, array_to_string(ARRAY(SELECT a.attname FROM unnest(c.conkey) k JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=k),',')
           FROM pg_constraint c WHERE c.contype='f' AND c.connamespace='public'::regnamespace"""
    return [(r[0], r[1], r[2].split(",")) for r in conn.execute(q, None)]


def table_cols(conn):
    if BACKEND != "pg":
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {t: [c[1] for c in conn.execute(f"PRAGMA table_info({t})")] for t in tables}
    out = {}
    for r in conn.execute("SELECT table_name,column_name FROM information_schema.columns WHERE table_schema='public' ORDER BY ordinal_position", None):
        out.setdefault(r[0], []).append(r[1])
    return out


def app_connect(t):
    """اتصال بدور التطبيق atp_app كما يتصل الخادم (يخضع لـ RLS)."""
    return dbm.PgDB(_ci(dbname(t), "atp_app"), autocommit=True)
