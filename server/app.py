# -*- coding: utf-8 -*-
import os, json
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
from . import core
from .core import Err, Scope

DB_PATH = os.environ.get("ATP_DB", os.path.join(os.path.dirname(__file__), "atp.sqlite3"))


def make_app(db_path=None):
    db = core.connect(db_path or DB_PATH)

    async def body(req):
        try:
            b = await req.json()
        except Exception:
            raise Err(400, "جسم الطلب ليس JSON")
        if not isinstance(b, dict):
            raise Err(400, "جسم الطلب يجب أن يكون كائنًا")
        return b

    def tok(req):
        a = req.headers.get("authorization", "")
        return a[7:] if a.startswith("Bearer ") else None

    def user(req):
        return core.user_from_token(db, tok(req))

    def scope(req):
        try:
            cid = int(req.path_params["cid"])
        except ValueError:
            raise Err(404, "الشركة غير موجودة")
        return Scope(db, user(req), cid)

    def h(fn):
        async def w(req):
            try:
                return JSONResponse(await fn(req))
            except Err as e:
                return JSONResponse({"error": e.msg}, status_code=e.status)
        return w

    @h
    async def register(req):
        b = await body(req); return {"id": core.register(db, b.get("email"), b.get("name"), b.get("password"))}

    @h
    async def login(req):
        b = await body(req); return {"token": core.login(db, b.get("email"), b.get("password"))}

    @h
    async def logout(req):
        user(req); core.logout(db, tok(req)); return {"ok": True}

    @h
    async def me(req):
        u = user(req); return {k: u[k] for k in ("id", "email", "name", "role")}

    @h
    async def tmpl(req):
        user(req); return {"templates": core.templates()}

    @h
    async def companies(req):
        u = user(req)
        if req.method == "POST":
            b = await body(req)
            return {"id": core.create_company(db, u, b.get("template", "trade"), b.get("name"))}
        return {"companies": core.list_companies(db, u)}

    @h
    async def company(req):
        s = scope(req); return {"company": {k: s.company[k] for k in ("id", "name", "template", "country", "currency")}, "settings": s.settings()}

    @h
    async def settings(req):
        s = scope(req)
        return s.update_settings(await body(req)) if req.method == "PATCH" else s.settings()

    @h
    async def master(req):
        s = scope(req); t = req.path_params["t"]
        m = {"accounts": "code", "tax": "code", "branches": "id", "warehouses": "id", "parties": "id", "items": "id", "opening-stock": "rowid"}
        if t not in m:
            raise Err(404, "غير موجود")
        tbl = {"tax": "tax_templates", "opening-stock": "opening_stock"}.get(t, t)
        if req.method == "POST":
            fn = {"tax": s.upsert_tax, "branches": s.add_branch, "warehouses": s.add_warehouse}.get(t)
            if not fn:
                raise Err(405, "غير مسموح")
            return {"rows": fn(await body(req))}
        return {"rows": s.rows(tbl, m[t])}

    @h
    async def reset(req):
        scope(req).reset(); return {"ok": True}

    return Starlette(routes=[
        Route("/api/register", register, methods=["POST"]),
        Route("/api/login", login, methods=["POST"]),
        Route("/api/logout", logout, methods=["POST"]),
        Route("/api/me", me),
        Route("/api/templates", tmpl),
        Route("/api/companies", companies, methods=["GET", "POST"]),
        Route("/api/companies/{cid}", company),
        Route("/api/companies/{cid}/settings", settings, methods=["GET", "PATCH"]),
        Route("/api/companies/{cid}/reset", reset, methods=["POST"]),
        Route("/api/companies/{cid}/{t}", master, methods=["GET", "POST"]),
    ])


app = None
if os.environ.get("ATP_SERVE"):
    app = make_app()
