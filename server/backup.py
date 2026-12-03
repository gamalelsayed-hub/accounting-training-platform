# -*- coding: utf-8 -*-
"""نسخ احتياطي مع تحقق. الاستخدام: python -m server.backup [--target T] [--out DIR] [--keep N]
- SQLite: نسخة متسقة عبر واجهة النسخ في sqlite3 ثم التحقق بفتحها وعدّ الجداول.
- PostgreSQL: pg_dump بصيغة custom ثم pg_restore --list للتحقق. يلزم اتصال بدور يتجاوز RLS (superuser أو BYPASSRLS)؛
  وإلا يرفض بدل أن ينتج نسخة فارغة أو ناقصة بصمت (سياسات RLS مفروضة حتى على المالك).
  يلزم pg_dump بإصدار لا يقل عن إصدار الخادم. الهدف الافتراضي: ATP_ADMIN_DB ثم ATP_DB (SQLite).
الاسترجاع: SQLite بنسخ الملف؛ PostgreSQL بـ pg_restore --clean --if-exists -d <قاعدة فارغة أو مستهدفة> الملف."""
import argparse, glob, os, shutil, sqlite3, subprocess, sys, time
from . import db as dbm


def _stamp():
    return time.strftime("%Y%m%d-%H%M%S", time.gmtime())


def _prune(out, pattern, keep):
    files = sorted(glob.glob(os.path.join(out, pattern)))
    for f in files[:-keep] if keep and len(files) > keep else []:
        os.remove(f)


def backup_sqlite(path, out, keep=0):
    os.makedirs(out, exist_ok=True)
    dst = os.path.join(out, f"atp-{_stamp()}.sqlite3")
    src = sqlite3.connect(path); d = sqlite3.connect(dst)
    try:
        src.backup(d)
    finally:
        d.close(); src.close()
    c = sqlite3.connect(dst)
    try:
        ok = c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        n = c.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
    finally:
        c.close()
    if not ok or n == 0:
        os.remove(dst); raise SystemExit("فشل التحقق من نسخة SQLite")
    _prune(out, "atp-*.sqlite3", keep)
    return dst


def backup_pg(conninfo, out, keep=0, pg_dump="pg_dump", pg_restore="pg_restore"):
    os.makedirs(out, exist_ok=True)
    c = dbm.PgDB(conninfo, autocommit=True)
    try:
        bypass = c.execute("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname=current_user").fetchone()[0]
    finally:
        c.close()
    if not bypass:
        raise SystemExit("الدور المتصل لا يتجاوز RLS: النسخة ستكون ناقصة. استخدم superuser أو دورًا بصلاحية BYPASSRLS، أو اعتمد النسخ المُدار من مزوّد القاعدة.")
    dst = os.path.join(out, f"atp-{_stamp()}.dump")
    r = subprocess.run([pg_dump, "--format=custom", "--no-owner", "--file", dst, "--dbname", conninfo], capture_output=True, text=True)
    if r.returncode != 0:
        if os.path.exists(dst): os.remove(dst)
        raise SystemExit("pg_dump فشل: " + r.stderr.strip())
    lst = subprocess.run([pg_restore, "--list", dst], capture_output=True, text=True)
    if lst.returncode != 0 or "TABLE DATA public journal_lines" not in lst.stdout:
        os.remove(dst); raise SystemExit("فشل التحقق من نسخة PostgreSQL (لا بيانات journal_lines)")
    _prune(out, "atp-*.dump", keep)
    return dst


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--target"); ap.add_argument("--out", default="backups"); ap.add_argument("--keep", type=int, default=0)
    a = ap.parse_args(argv)
    t = a.target or os.environ.get("ATP_ADMIN_DB") or os.environ.get("ATP_DB") or os.path.join(os.path.dirname(__file__), "atp.sqlite3")
    f = backup_pg(dbm.pg_conninfo(t), a.out, a.keep) if dbm.is_pg(t) or t.startswith("postgres") else backup_sqlite(t, a.out, a.keep)
    print("backup ok:", f, os.path.getsize(f), "bytes")
    return f


if __name__ == "__main__":
    main()
