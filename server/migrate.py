# -*- coding: utf-8 -*-
"""ترحيل قاعدة SQLite إلى PostgreSQL مع إثبات السلامة.

الخطوات:
1) نسخ كل الجداول بترتيب المخطط مع الحفاظ على المعرفات كما هي (session_replication_role=replica حتى لا تُعاد تنفيذ
   قواعد الترحيل على بيانات مرحّلة أصلًا، ولا تُرفض المراجع الذاتية بسبب الترتيب).
2) ضبط عدادات المعرفات على أكبر معرف منقول.
3) التحقق: عدد الصفوف، وبصمة كل جدول (كل صف بكل أعمدته)، وعدم وجود أي مرجع أجنبي يتيم (لأن وضع النسخ يتجاوز فحصها)،
   ثم مطابقة التقارير المحاسبية لكل شركة على المحركين: الميزان، الأستاذ لكل حساب، أرصدة العملاء والموردين، المخزون وحركته،
   الاستلام غير المفوتر، الموردون، العملاء، تكلفة المبيعات، التناسق، الافتتاحي، وقوائم المستندات.
لا يُعدَّل أي صف: البيانات تُنقل كما هي حرفيًا.

التشغيل: python3 -m server.migrate SQLITE_PATH "host=... dbname=TARGET user=postgres" [REPORT.json]
القاعدة الهدف يجب أن تكون منشأة بالمخطط (server/pg_schema.py) وفارغة."""
import hashlib, json, os, sqlite3, sys
from . import db as dbm, core, ledger, stock, purchase, sales, reports
from .pg_schema import build


def _tables():
    _, _, tables = build()
    return list(tables)                           # بترتيب الإنشاء في المخطط (آمن للمراجع)


def _canon(v):
    if v is None:
        return "∅"
    if isinstance(v, float):
        return repr(v)
    return str(v)


def _digest(rows):
    h = hashlib.sha256()
    for r in sorted("\x1f".join(_canon(x) for x in r) for r in rows):
        h.update(r.encode()); h.update(b"\x1e")
    return h.hexdigest()


def copy(sqlite_path, pg_admin):
    src = sqlite3.connect(sqlite_path)
    dst = dbm.PgDB(pg_admin)
    rep = {"tables": {}, "missing_columns": {}}
    pg_cols = {}
    for r in dst.execute("SELECT table_name,column_name FROM information_schema.columns WHERE table_schema='public' ORDER BY ordinal_position", None):
        pg_cols.setdefault(r[0], []).append(r[1])
    dst.begin()
    try:
        dst.execute("SET LOCAL session_replication_role = replica", None)
        for t in _tables():
            if dst.execute(f"SELECT count(*) FROM {t}", None).fetchone()[0]:
                raise dbm.DBError(f"الجدول الهدف {t} ليس فارغًا")
            scols = [c[1] for c in src.execute(f"PRAGMA table_info({t})")]
            if not scols:
                rep["tables"][t] = 0; continue
            cols = [c for c in pg_cols[t] if c in scols]
            miss = [c for c in pg_cols[t] if c not in scols]
            if miss:
                rep["missing_columns"][t] = miss          # أعمدة أضيفت بعد إنشاء القاعدة القديمة: تبقى فارغة (NULL أو الافتراضي)
            n = 0
            for row in src.execute(f"SELECT {','.join(cols)} FROM {t}"):
                dst.execute(f"INSERT INTO {t}({','.join(cols)}) OVERRIDING SYSTEM VALUE VALUES({','.join('?' * len(cols))})" if "id" in cols else
                            f"INSERT INTO {t}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", list(row)); n += 1
            rep["tables"][t] = n
            if "id" in pg_cols[t]:
                dst.execute(f"SELECT setval(pg_get_serial_sequence('{t}','id'), COALESCE((SELECT max(id) FROM {t}),1), (SELECT max(id) FROM {t}) IS NOT NULL)", None)
        dst.commit()
    except Exception:
        dst.rollback(); raise
    finally:
        src.close()
    return rep, dst


def verify_rows(sqlite_path, dst):
    src = sqlite3.connect(sqlite_path); out = {}
    for t in _tables():
        scols = [c[1] for c in src.execute(f"PRAGMA table_info({t})")]
        pcols = [r[0] for r in dst.execute("SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name=? ORDER BY ordinal_position", (t,))]
        cols = [c for c in pcols if c in scols]
        a = [tuple(r) for r in src.execute(f"SELECT {','.join(cols)} FROM {t}")] if cols else []
        b = [tuple(r) for r in dst.execute(f"SELECT {','.join(cols)} FROM {t}", None)] if cols else []
        out[t] = {"sqlite_rows": len(a), "pg_rows": len(b), "digest_equal": _digest(a) == _digest(b)}
    src.close()
    return out


def orphan_fks(dst):
    q = """SELECT c.conname, c.conrelid::regclass::text, c.confrelid::regclass::text,
        ARRAY(SELECT a.attname FROM unnest(c.conkey) WITH ORDINALITY k(n,o) JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=k.n ORDER BY k.o),
        ARRAY(SELECT a.attname FROM unnest(c.confkey) WITH ORDINALITY k(n,o) JOIN pg_attribute a ON a.attrelid=c.confrelid AND a.attnum=k.n ORDER BY k.o)
        FROM pg_constraint c WHERE c.contype='f' AND c.connamespace='public'::regnamespace"""
    out = {}
    for name, child, parent, ccols, pcols in dst.execute(q, None):
        cc, pc = ccols.strip("{}").split(","), pcols.strip("{}").split(",")
        notnull = " AND ".join(f"ch.{c} IS NOT NULL" for c in cc)
        join = " AND ".join(f"p.{p}=ch.{c}" for c, p in zip(cc, pc))
        n = dst.execute(f"SELECT count(*) FROM {child} ch WHERE {notnull} AND NOT EXISTS(SELECT 1 FROM {parent} p WHERE {join})", None).fetchone()[0]
        out[f"{child}.{name}"] = n
    return out


def business_snapshot(db, user, cid):
    """كل التقارير المحاسبية لشركة واحدة عبر منطق التطبيق نفسه (لا SQL خاص)، على أي محرك."""
    s = core.Scope(db, user, cid)
    accts = [r["account"] for r in ledger.trial_balance(s)["rows"]]
    snap = {"trial_balance": ledger.trial_balance(s),
            "ledgers": {a: ledger.account_ledger(s, a) for a in accts},
            "party_balances": reports.party_balances(s), "stock_balance": stock.stock_balance(s), "stock_movements": reports.stock_movements(s),
            "stock_reconciliation": stock.check_reconciliation(s), "grni": purchase.check_grni(s), "ap": purchase.check_ap(s), "ar": sales.check_ar(s),
            "cogs": sales.check_cogs(s), "consistency": reports.consistency(s), "opening": stock.opening_reconciliation(s),
            "purchase_status": purchase.status_report(s), "sales_status": sales.status_report(s), "periods": ledger.periods(s),
            "journal": ledger.list_entries(s), "documents": stock.list_docs(s)}
    return json.loads(json.dumps(snap, ensure_ascii=False, default=str, sort_keys=True))


def verify_business(sqlite_path, pg_app):
    sq = dbm.SqliteDB(sqlite_path)
    owners = [(r[0], r[1]) for r in sq.execute("SELECT id,owner_user_id FROM companies ORDER BY id")]
    users = {r["id"]: dict(r) for r in sq.execute("SELECT id,email,name,role FROM users")}
    pg = dbm.PgDB(pg_app); out = {}
    for cid, uid in owners:
        a = business_snapshot(sq, users[uid], cid)
        pg.set_context(user_id=uid)
        b = business_snapshot(pg, users[uid], cid)
        diff = sorted(k for k in a if a[k] != b[k])
        out[str(cid)] = {"equal": not diff, "differing_reports": diff, "trial_balance_total_debit": a["trial_balance"]["total_debit"],
                         "consistency_ok_sqlite": a["consistency"]["ok"], "consistency_ok_pg": b["consistency"]["ok"]}
    sq.close(); pg.close()
    return out


def migrate(sqlite_path, pg_admin, pg_app, report_path=None):
    rep, dst = copy(sqlite_path, pg_admin)
    rep["rows"] = verify_rows(sqlite_path, dst)
    rep["orphan_foreign_keys"] = {k: v for k, v in orphan_fks(dst).items() if v}
    dst.close()
    rep["business"] = verify_business(sqlite_path, pg_app)
    rep["ok"] = (all(v["digest_equal"] and v["sqlite_rows"] == v["pg_rows"] for v in rep["rows"].values())
                 and not rep["orphan_foreign_keys"] and all(v["equal"] and v["consistency_ok_pg"] for v in rep["business"].values()))
    if report_path:
        json.dump(rep, open(report_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return rep


if __name__ == "__main__":
    a = sys.argv[1:]
    r = migrate(a[0], a[1], a[1].replace("user=postgres", "user=atp_app"), a[2] if len(a) > 2 else None)
    print(json.dumps({"ok": r["ok"], "tables": r["tables"], "orphans": r["orphan_foreign_keys"], "business": r["business"]}, ensure_ascii=False, indent=1))
    sys.exit(0 if r["ok"] else 1)
