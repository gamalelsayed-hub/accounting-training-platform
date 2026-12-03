# -*- coding: utf-8 -*-
"""إعداد الإنتاج: اشتقاق عنوان قاعدة التطبيق من متغيرات البيئة.
- ATP_DB: عنوان صريح (SQLite مسار، أو pg:conninfo، أو postgresql://…) ويُستخدم كما هو.
- وإلا ATP_ADMIN_DB (عنوان مالك القاعدة، مثل connectionString في Render) + ATP_APP_PASSWORD:
  يتصل التطبيق بدور atp_app (غير مالك ولا BYPASSRLS) على نفس الخادم والقاعدة، فتسري سياسات RLS عليه.
المالك لا يُستخدم في الطلبات إلا بخيار صريح ATP_ALLOW_OWNER=1 لمزوّد لا يتيح إنشاء الأدوار (أضعف: المالك قادر على تعديل السياسات)."""
import os
from urllib.parse import urlparse, parse_qs, unquote

APP_ROLE = os.environ.get("ATP_APP_ROLE", "atp_app")


def q(v):
    """قيمة conninfo بين علامتي اقتباس مع هروب \\ و'."""
    return "'" + str(v).replace("\\", "\\\\").replace("'", "\\'") + "'"


def parse_conninfo(s):
    """يقبل URI (postgres://user:pass@host:port/db?sslmode=…) أو key=value، ويعيد قاموسًا."""
    s = s.strip()
    if s.startswith(("postgres://", "postgresql://")):
        u = urlparse(s)
        d = {"host": u.hostname or "", "port": str(u.port or 5432), "dbname": unquote((u.path or "/").lstrip("/")), "user": unquote(u.username or ""), "password": unquote(u.password or "")}
        for k, v in parse_qs(u.query).items():
            d[k] = v[0]
        return {k: v for k, v in d.items() if v != ""}
    out, i, n = {}, 0, len(s)
    while i < n:
        while i < n and s[i].isspace(): i += 1
        j = s.find("=", i)
        if j < 0: break
        k = s[i:j].strip(); i = j + 1
        while i < n and s[i].isspace(): i += 1
        if i < n and s[i] == "'":
            i += 1; v = ""
            while i < n and s[i] != "'":
                if s[i] == "\\" and i + 1 < n: i += 1
                v += s[i]; i += 1
            i += 1
        else:
            j = i
            while j < n and not s[j].isspace(): j += 1
            v = s[i:j]; i = j
        out[k] = v
    return out


def to_conninfo(d):
    return " ".join(f"{k}={q(v)}" for k, v in d.items())


def app_target(env=None):
    env = os.environ if env is None else env
    if env.get("ATP_DB"):
        return env["ATP_DB"]
    admin, pw = env.get("ATP_ADMIN_DB"), env.get("ATP_APP_PASSWORD")
    if admin and env.get("ATP_ALLOW_OWNER") == "1":       # بديل أضعف: مزوّد لا يمنح صلاحية إنشاء الأدوار؛ RLS ما زال مفروضًا على المالك (FORCE)
        return "pg:" + to_conninfo(parse_conninfo(admin))
    if admin and pw:
        d = parse_conninfo(admin); d["user"] = env.get("ATP_APP_ROLE", APP_ROLE); d["password"] = pw
        return "pg:" + to_conninfo(d)
    return os.path.join(os.path.dirname(__file__), "atp.sqlite3")
