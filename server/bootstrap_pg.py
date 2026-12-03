# -*- coding: utf-8 -*-
"""تهيئة PostgreSQL للإنتاج (آمنة للتكرار): تنشئ/تحدّث المخطط وRLS بصلاحية المالك، وتضبط كلمة مرور دور التطبيق atp_app.
تُشغَّل قبل الخادم في كل نشر: python -m server.bootstrap_pg
المتغيرات: ATP_ADMIN_DB (عنوان المالك) وATP_APP_PASSWORD. لا يُمسّ أي صف بيانات؛ فقط CREATE ... IF NOT EXISTS وسياسات RLS."""
import os, sys
from . import db as dbm
from .pg_schema import full_sql
from .prod import APP_ROLE


def bootstrap(admin_conninfo, app_password, out=print, role=None, allow_owner=False):
    role = role or APP_ROLE
    if not allow_owner and (not app_password or len(app_password) < 16):
        raise SystemExit("ATP_APP_PASSWORD مطلوبة (16 حرفًا على الأقل)")
    c = dbm.PgDB(admin_conninfo, autocommit=True)
    try:
        sql, _, tables = full_sql(None if allow_owner else role)
        try:
            c.executescript(sql)
        except dbm.DBError as e:
            raise SystemExit(f"تعذر إنشاء المخطط أو الدور {role}: {e}\nيحتاج المستخدم صلاحية CREATEROLE. إن كان مزوّدك لا يتيحها فاضبط ATP_ALLOW_OWNER=1 (بديل أضعف: يتصل التطبيق بالمالك، وRLS مفروض عليه).")
        if not allow_owner:
            try:
                pw = app_password.replace("'", "''")
                c.execute(f"ALTER ROLE {role} WITH PASSWORD '{pw}'", None)
                db = c.execute("SELECT current_database()").fetchone()[0]
                c.execute(f'GRANT CONNECT ON DATABASE "{db}" TO {role}', None)
            except dbm.DBError as e:
                raise SystemExit(f"تعذر ضبط الدور {role}: {e}\nأنشئه بصلاحية أعلى مرة واحدة (CREATE ROLE {role} LOGIN NOSUPERUSER NOBYPASSRLS) أو اضبط ATP_ALLOW_OWNER=1.")
            bad = c.execute("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname=?", (role,)).fetchone()[0]
            if bad:
                raise SystemExit(f"الدور {role} يتجاوز RLS؛ مرفوض")
        n = c.execute("SELECT count(*) FROM pg_tables WHERE schemaname='public'").fetchone()[0]
        out(f"bootstrap ok: {n} جدولًا، RLS مفروض، " + ("وضع المالك (أضعف)" if allow_owner else f"الدور {role} جاهز"))
        return n
    finally:
        c.close()


if __name__ == "__main__":
    admin = os.environ.get("ATP_ADMIN_DB")
    if not admin:
        print("ATP_ADMIN_DB غير مضبوط: لا شيء يُفعل (وضع SQLite)"); sys.exit(0)
    bootstrap(admin, os.environ.get("ATP_APP_PASSWORD", ""), allow_owner=os.environ.get("ATP_ALLOW_OWNER") == "1")
