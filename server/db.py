# -*- coding: utf-8 -*-
"""طبقة اتصال موحّدة: SQLite (التطوير والمقارنة) وPostgreSQL (الإنتاج) بالواجهة نفسها.

- الكود يكتب SQL محمولًا بعلامة ? للمعاملات؛ في PostgreSQL تُحوَّل إلى $1..$n.
- PostgreSQL عبر libpq الرسمية (ctypes) لأن بيئة العمل بلا إنترنت لتثبيت psycopg. في الإنتاج يُستبدل الموصِّل بـ psycopg
  دون تغيير بقية الكود، لأن كل الاستدعاءات تمر من هذه الطبقة.
- المعاملات: begin() صريحة (SQLite: BEGIN IMMEDIATE، PostgreSQL: SERIALIZABLE). جمل التعديل خارجها تفتح معاملة ضمنية
  كما يفعل sqlite3 في بايثون، وcommit()/rollback() تُنهيانها.
- سياق الأمان (PostgreSQL): set_context(user_id, company_id) يضبط app.user_id وapp.company_id لسياسات RLS على هذا الاتصال."""
import ctypes, ctypes.util, re, sqlite3, threading, queue
from decimal import Decimal


class DBError(Exception):
    def __init__(self, msg, sqlstate=None):
        super().__init__(msg); self.sqlstate = sqlstate


class IntegrityError(DBError):
    pass


class RetryError(Exception):
    """تعارض تسلسل أو قفل ميت في PostgreSQL: تُعاد العملية كاملة.
    ليست فرعًا من DBError عمدًا: حتى لا تحوّلها معالجات الأخطاء في منطق المحاسبة إلى رفض 422، فتصل إلى معيد المحاولة."""
    def __init__(self, msg, sqlstate=None):
        super().__init__(msg); self.sqlstate = sqlstate


# ---------------------------------------------------------------- SQLite
class _SqliteCursor:
    def __init__(self, cur): self._c = cur

    def fetchone(self): return self._c.fetchone()
    def fetchall(self): return self._c.fetchall()
    def __iter__(self): return iter(self._c)

    @property
    def rowcount(self): return self._c.rowcount


class SqliteDB:
    kind = "sqlite"

    def __init__(self, path, schema_sql=None):
        self.c = sqlite3.connect(path, check_same_thread=False)
        self.c.row_factory = sqlite3.Row
        self.c.execute("PRAGMA foreign_keys=ON")
        if schema_sql:
            self.c.executescript(schema_sql)
            try:                                                   # قواعد SQLite قائمة قبل عمود الإزالة (إضافة فقط)
                self.c.execute("ALTER TABLE org_members ADD COLUMN removed INTEGER NOT NULL DEFAULT 0"); self.c.commit()
            except sqlite3.OperationalError:
                pass

    def execute(self, sql, params=()):
        try:
            return _SqliteCursor(self.c.execute(sql, params))
        except sqlite3.IntegrityError as e:
            raise IntegrityError(str(e)) from None
        except sqlite3.DatabaseError as e:
            raise DBError(str(e)) from None

    def begin(self): self.execute("BEGIN IMMEDIATE")
    def commit(self): self.c.commit()
    def rollback(self): self.c.rollback()
    def close(self): self.c.close()
    def set_context(self, user_id=None, company_id=None, token_hash=None, login_email=None, admin=False): pass
    def reset(self):
        if self.c.in_transaction:
            self.c.rollback()


# ---------------------------------------------------------------- PostgreSQL (libpq)
_lib = None


def _libpq():
    global _lib
    if _lib is None:
        L = ctypes.CDLL(ctypes.util.find_library("pq") or "libpq.so.5")
        V, I, C, CP = ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p, ctypes.POINTER(ctypes.c_char_p)
        for n, a, r in (("PQconnectdb", [C], V), ("PQstatus", [V], I), ("PQerrorMessage", [V], C), ("PQfinish", [V], None),
                        ("PQexecParams", [V, C, I, V, CP, V, V, I], V), ("PQexec", [V, C], V), ("PQresultStatus", [V], I),
                        ("PQntuples", [V], I), ("PQnfields", [V], I), ("PQfname", [V, I], C), ("PQftype", [V, I], ctypes.c_uint),
                        ("PQgetvalue", [V, I, I], C), ("PQgetisnull", [V, I, I], I), ("PQclear", [V], None), ("PQcmdTuples", [V], C),
                        ("PQresultErrorField", [V, I], C), ("PQresultErrorMessage", [V], C), ("PQtransactionStatus", [V], I)):
            f = getattr(L, n); f.argtypes = a; f.restype = r
        _lib = L
    return _lib


_INT = {20, 21, 23, 26}
_FLOAT = {700, 701}


def _conv(v, oid):
    if v is None:
        return None
    if oid in _INT:
        return int(v)
    if oid == 1700:
        return int(v) if "." not in v else Decimal(v)
    if oid in _FLOAT:
        return float(v)
    if oid == 16:
        return v == "t"
    return v


class Row(tuple):
    """صف يُقرأ بالرقم أو بالاسم، ويقبل dict(row) مثل sqlite3.Row."""
    def __new__(cls, vals, names):
        r = super().__new__(cls, vals); r._n = names; r._i = {k: i for i, k in enumerate(names)}; return r

    def __getitem__(self, k):
        return tuple.__getitem__(self, self._i[k] if isinstance(k, str) else k)

    def keys(self): return list(self._n)


class _PgCursor:
    def __init__(self, rows, rowcount): self._rows, self.rowcount, self._p = rows, rowcount, 0

    def fetchone(self):
        if self._p >= len(self._rows):
            return None
        self._p += 1; return self._rows[self._p - 1]

    def fetchall(self):
        r = self._rows[self._p:]; self._p = len(self._rows); return r

    def __iter__(self): return iter(self.fetchall())


def _qmarks(sql):
    """? ← $n خارج النصوص المقتبسة."""
    out, n, q = [], 0, None
    for ch in sql:
        if q:
            out.append(ch)
            if ch == q:
                q = None
        elif ch in ("'", '"'):
            q = ch; out.append(ch)
        elif ch == "?":
            n += 1; out.append(f"${n}")
        else:
            out.append(ch)
    return "".join(out), n


_DML = re.compile(r"^\s*(INSERT|UPDATE|DELETE)\b", re.I)
_RETRY = {"40001", "40P01"}


class PgDB:
    kind = "pg"

    def __init__(self, conninfo, autocommit=False, stmt_savepoints=False):
        L = _libpq()
        self.L, self.conn = L, L.PQconnectdb(conninfo.encode())
        if L.PQstatus(self.conn) != 0:
            m = L.PQerrorMessage(self.conn).decode(errors="replace"); L.PQfinish(self.conn); raise DBError("تعذر الاتصال بـ PostgreSQL: " + m)
        self.autocommit, self.in_tx, self.sp = autocommit, False, stmt_savepoints   # sp: فشل جملة لا يُفسد المعاملة (سلوك SQLite)
        self._exec("SET client_encoding='UTF8'")

    def _exec(self, sql, params=None):
        L = self.L
        if params:
            arr = (ctypes.c_char_p * len(params))(*[None if p is None else (("t" if p else "f") if isinstance(p, bool) else str(p)).encode() for p in params])
            res = L.PQexecParams(self.conn, sql.encode(), len(params), None, arr, None, None, 0)
        elif params is not None:
            res = L.PQexecParams(self.conn, sql.encode(), 0, None, None, None, None, 0)
        else:
            res = L.PQexec(self.conn, sql.encode())
        try:
            st = L.PQresultStatus(res)
            if st in (5, 7, 11):     # BAD_RESPONSE / FATAL_ERROR / PIPELINE_ABORTED
                code = (L.PQresultErrorField(res, ord("C")) or b"").decode()
                msg = (L.PQresultErrorField(res, ord("M")) or L.PQresultErrorMessage(res) or b"").decode(errors="replace")
                # P0001 (RAISE في trigger) يقابل RAISE(ABORT) في SQLite وهو قيد سلامة هناك أيضًا
                raise (RetryError if code in _RETRY else IntegrityError if code.startswith("23") or code == "P0001" else DBError)(msg, code)
            if st != 2:
                ct = (L.PQcmdTuples(res) or b"").decode()
                return _PgCursor([], int(ct) if ct else -1)
            nf, nt = L.PQnfields(res), L.PQntuples(res)
            names = [L.PQfname(res, i).decode() for i in range(nf)]; types = [L.PQftype(res, i) for i in range(nf)]
            rows = []
            for r in range(nt):
                rows.append(Row([None if L.PQgetisnull(res, r, i) else _conv(L.PQgetvalue(res, r, i).decode(), types[i]) for i in range(nf)], names))
            return _PgCursor(rows, nt)
        finally:
            L.PQclear(res)

    def execute(self, sql, params=()):
        if sql.strip().upper().startswith("PRAGMA"):
            return _PgCursor([], 0)
        q, n = _qmarks(sql)
        if not self.autocommit and not self.in_tx and _DML.match(q):
            self._exec("BEGIN"); self.in_tx = True
        args = list(params) if n else ([] if params is not None else None)
        if self.sp and self.in_tx:
            self._exec("SAVEPOINT s1")
            try:
                r = self._exec(q, args)
            except DBError:
                self._exec("ROLLBACK TO SAVEPOINT s1"); raise
            self._exec("RELEASE SAVEPOINT s1")
            return r
        return self._exec(q, args)

    def executescript(self, sql):
        self._exec(sql)

    def begin(self):
        if self.in_tx:
            raise DBError("cannot start a transaction within a transaction")
        self._exec("BEGIN ISOLATION LEVEL SERIALIZABLE"); self.in_tx = True

    def commit(self):
        if self.in_tx:
            self.in_tx = False; self._exec("COMMIT")

    def rollback(self):
        if self.in_tx:
            self.in_tx = False; self._exec("ROLLBACK")

    def set_context(self, user_id=None, company_id=None, token_hash=None, login_email=None, admin=False):
        """سياق RLS لهذا الاتصال؛ كل استدعاء يضبط القيم معًا (ما لم يُذكر يُمسح). admin يُضبط من الخادم بعد التحقق من الهوية."""
        v = ["" if x is None else str(x) for x in (user_id, company_id, token_hash, login_email)] + ["1" if admin else ""]
        self._exec("SELECT set_config('app.user_id',$1,false),set_config('app.company_id',$2,false),set_config('app.token_hash',$3,false),set_config('app.login_email',$4,false),set_config('app.is_admin',$5,false)", v)

    def reset(self):
        if self.L.PQtransactionStatus(self.conn) != 0:
            self.in_tx = True; self.rollback()
        self.set_context(None, None)

    def close(self):
        self.L.PQfinish(self.conn)


class PgPool:
    """اتصال مستقل لكل طلب؛ يُعاد إلى المجمع بعد مسح سياق الأمان والتراجع عن أي معاملة معلّقة."""
    def __init__(self, conninfo, size=8):
        self.conninfo, self.q, self.all = conninfo, queue.LifoQueue(), []
        self.lock = threading.Lock(); self.size = size

    def get(self):
        try:
            return self.q.get_nowait()
        except queue.Empty:
            c = PgDB(self.conninfo)
            with self.lock:
                self.all.append(c)
            return c

    def put(self, c):
        try:
            c.reset(); self.q.put(c)
        except DBError:
            c.close()

    def close(self):
        for c in self.all:
            try:
                c.close()
            except Exception:
                pass


def is_pg(target):
    return isinstance(target, str) and (target.startswith("postgresql://") or target.startswith("postgres://") or target.startswith("pg:"))


def pg_conninfo(target):
    return target[3:] if target.startswith("pg:") else target
