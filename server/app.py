# -*- coding: utf-8 -*-
import os, json, contextvars, asyncio, random
from starlette.applications import Starlette
from starlette.responses import JSONResponse, HTMLResponse, Response
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.routing import Route
from . import seo, ratelimit, statements, core, ledger, stock, purchase, sales, daycheck, reports, cases_admin, days_admin, lms, progress, quiz, orgs, emailv, opening_add, studio
from .core import Err, Scope
from .db import RetryError

RETRIES = 12
from .prod import app_target
DB_PATH = app_target()


class _DBProxy:
    """يوجّه كل استدعاء إلى اتصال الطلب الحالي (contextvar)؛ كل طلب له اتصاله وسياق RLS الخاص به."""
    def __init__(self, var): self._v = var

    def __getattr__(self, k): return getattr(self._v.get(), k)


def make_app(db_path=None):
    target = db_path or DB_PATH
    store = core.connect(target)
    pooled = hasattr(store, "get")
    cur = contextvars.ContextVar("db")
    db = _DBProxy(cur)

    async def body(req):
        try:
            b = await req.json()
        except Exception:
            raise Err(400, "جسم الطلب ليس JSON")
        if not isinstance(b, dict):
            raise Err(400, "جسم الطلب يجب أن يكون كائنًا")
        return b

    def site(req):
        return (os.environ.get("ATP_PUBLIC_URL") or str(req.base_url)).rstrip("/")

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
            for attempt in range(RETRIES):
                if attempt:
                    await asyncio.sleep(random.uniform(0, 0.02 * 2 ** min(attempt, 6)))      # تراجع أُسّي مع عشوائية
                conn = store.get() if pooled else store
                tok_ = cur.set(conn)
                try:
                    return JSONResponse(await fn(req))
                except Err as e:
                    return JSONResponse({"error": e.msg}, status_code=e.status)
                except RetryError:
                    if attempt == RETRIES - 1:
                        return JSONResponse({"error": "تعذر إتمام العملية بسبب عمليات متزامنة؛ أعد المحاولة"}, status_code=409)
                finally:
                    try:
                        conn.reset()
                    finally:
                        cur.reset(tok_)
                        if pooled:
                            store.put(conn)
        return w

    @h
    async def register(req):
        b = await body(req); uid = core.register(db, b.get("email"), b.get("name"), b.get("password"))
        try:
            emailv.send_verify(db, {"id": uid, "email": (b.get("email") or "").strip().lower(), "name": b.get("name")}, site(req))
        except Exception:
            pass                                          # فشل الإرسال لا يُفشل التسجيل؛ يعيد المتدرب الطلب من حسابه
        db.set_context()
        return {"id": uid}

    @h
    async def login(req):
        b = await body(req); return {"token": core.login(db, b.get("email"), b.get("password"))}

    @h
    async def logout(req):
        user(req); core.logout(db, tok(req)); return {"ok": True}

    @h
    async def me(req):
        u = user(req); r = {k: u[k] for k in ("id", "email", "name", "role")}; r["admin"] = core.is_admin(u); r["plan"] = quiz.plan_of(db, u); r["mail"] = emailv.configured(); r["verified"] = emailv.is_verified(db, u)
        ms = orgs.memberships(db, u); r["orgs"] = [{"id": o["id"], "name": o["name"], "role": o["mrole"]} for o in ms]; r["org_admin"] = [o["id"] for o in ms if o["mrole"] == "admin"]
        return r

    def admin_user(req):
        u = user(req)
        if not core.is_admin(u):
            raise Err(403, "هذه الصفحة لمدير المنصة فقط")
        db.set_context(user_id=u["id"], admin=True)          # سياق RLS لجدول الحالات العامة: يضبطه الخادم بعد التحقق من الهوية
        return u

    @h
    async def pub_cases(req):
        return {"cases": cases_admin.list_public(db)}

    @h
    async def adm_cases(req):
        u = admin_user(req)
        if req.method == "POST":
            return cases_admin.create(db, u, await body(req))
        return {"cases": cases_admin.list_all(db)}

    @h
    async def adm_case(req):
        u = admin_user(req)
        return cases_admin.update(db, u, req.path_params["act"], req.path_params["code"], await body(req))

    @h
    async def pub_overrides(req):
        return cases_admin.overrides_public(db)

    @h
    async def adm_overrides(req):
        admin_user(req)
        return cases_admin.overrides_all(db)

    @h
    async def adm_override(req):
        u = admin_user(req); a, c = req.path_params["act"], req.path_params["code"]
        if req.method == "DELETE":
            return cases_admin.revert_override(db, u, a, c)
        return cases_admin.save_override(db, u, a, c, await body(req))

    @h
    async def adm_approval(req):
        u = admin_user(req)
        return cases_admin.set_approval(db, u, req.path_params["code"], await body(req))

    @h
    async def pub_days(req):
        return {"days": days_admin.list_public(db)}

    @h
    async def adm_days(req):
        u = admin_user(req)
        if req.method == "POST":
            return days_admin.create(db, u, await body(req))
        return {"days": days_admin.list_all(db)}

    @h
    async def adm_day(req):
        u = admin_user(req)
        return days_admin.update(db, u, req.path_params["code"], await body(req))

    @h
    async def my_progress(req):
        u = user(req)
        if req.method == "PUT":
            return progress.put(db, u, await body(req))
        return progress.get(db, u)

    @h
    async def adm_progress(req):
        admin_user(req)
        return progress.admin_list(db)

    @h
    async def adm_orgs(req):
        u = admin_user(req)
        if req.method == "POST":
            return orgs.create(db, u, await body(req))
        return orgs.list_all(db, u)

    @h
    async def adm_org(req):
        u = admin_user(req); oid = int(req.path_params["oid"])
        if req.method == "DELETE":
            return orgs.delete(db, u, oid)
        return orgs.update(db, u, oid, await body(req))

    @h
    async def org_mine(req):
        return orgs.my_orgs(db, user(req))

    @h
    async def org_members(req):
        u = user(req); oid = int(req.path_params["oid"])
        if req.method == "POST":
            return orgs.add_members(db, u, oid, await body(req))
        if req.method == "DELETE":
            return orgs.remove_member(db, u, oid, (await body(req)).get("email"))
        return orgs.members(db, u, oid)

    @h
    async def email_confirm(req):
        return emailv.confirm(db, (await body(req)).get("token"))

    @h
    async def email_resend(req):
        return emailv.resend(db, user(req), site(req))

    @h
    async def forgot_pw(req):
        return emailv.forgot(db, (await body(req)).get("email"), site(req))

    @h
    async def reset_pw(req):
        b = await body(req); return emailv.reset(db, b.get("token"), b.get("password"))

    @h
    async def adm_verify(req):
        admin_user(req)
        return emailv.admin_verify(db, int(req.path_params["uid"]))

    @h
    async def pub_lms(req):
        u = None
        if tok(req):
            try:
                u = user(req)
            except Err:
                u = None
        return {"nodes": quiz.public_nodes(db, u)}

    @h
    async def quiz_status(req):
        return quiz.status(db, user(req), int(req.path_params["nid"]))

    @h
    async def quiz_start(req):
        return quiz.start(db, user(req), int(req.path_params["nid"]))

    @h
    async def quiz_answer(req):
        return quiz.answer(db, user(req), int(req.path_params["aid"]), await body(req))

    @h
    async def quiz_finish(req):
        return quiz.finish(db, user(req), int(req.path_params["aid"]))

    @h
    async def my_cert(req):
        return quiz.my_cert(db, user(req), int(req.path_params["nid"]))

    @h
    async def verify_cert(req):
        ip = ratelimit.ip_of(req)
        if ratelimit.blocked(ip):
            raise Err(429, "محاولات تحقق كثيرة. انتظر عدة دقائق ثم أعد المحاولة.")
        try:
            return quiz.verify(db, req.path_params["code"])
        except Err as e:
            if e.status == 404:
                ratelimit.miss(ip)
            raise

    @h
    async def adm_plan(req):
        u = admin_user(req)
        return quiz.set_plan(db, u, int(req.path_params["uid"]), await body(req))

    @h
    async def adm_lms(req):
        u = admin_user(req)
        if req.method == "POST":
            return lms.create(db, u, await body(req))
        return {"nodes": lms.list_all(db)}

    @h
    async def adm_lms_node(req):
        u = admin_user(req); nid = int(req.path_params["nid"])
        if req.method == "DELETE":
            return lms.delete(db, u, nid)
        return lms.update(db, u, nid, await body(req))

    @h
    async def adm_lms_move(req):
        u = admin_user(req)
        return lms.move(db, u, int(req.path_params["nid"]), await body(req))

    @h
    async def adm_lms_import(req):
        u = admin_user(req)
        return lms.import_legacy(db, u, await body(req))

    @h
    async def adm_lms_pack(req):
        u = admin_user(req)
        return lms.import_pack(db, u, await body(req))

    # ---- ربط استوديو المحاضرات: مفاتيح من لوحة المدير، ومسارات /api/studio/v1 بالمفتاح وحده
    @h
    async def adm_studio_keys(req):
        u = admin_user(req)
        if req.method == "POST":
            return studio.create_key(db, u, await body(req))
        return {"keys": studio.list_keys(db)}

    @h
    async def adm_studio_key(req):
        u = admin_user(req)
        return studio.revoke_key(db, u, int(req.path_params["kid"]))

    @h
    async def st_me(req):
        return studio.me(db, studio.auth(db, tok(req)))

    @h
    async def st_courses(req):
        studio.auth(db, tok(req))
        try:
            page = int(req.query_params.get("page") or 1)
        except ValueError:
            page = 1
        return studio.courses(db, page)

    @h
    async def st_lessons(req):
        u = studio.auth(db, tok(req)); cid = req.path_params["cid"]
        if req.method == "POST":
            return studio.create_lesson(db, u, cid, await body(req), req.headers.get("idempotency-key"))
        return studio.lessons(db, cid)

    @h
    async def st_lesson(req):
        u = studio.auth(db, tok(req))
        return studio.update_lesson(db, u, req.path_params["lid"], await body(req))

    @h
    async def st_uploads(req):
        raise Err(501, "المنصة لا تستقبل ملفات الفيديو؛ ارفع الفيديو على يوتيوب غير مُدرج ثم أرسل رابطه مع الدرس")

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
        m = {"accounts": "code", "tax": "code", "branches": "id", "warehouses": "id", "parties": "id", "items": "id", "opening-stock": "warehouse_id,item_id"}
        if t not in m:
            raise Err(404, "غير موجود")
        tbl = {"tax": "tax_templates", "opening-stock": "opening_stock"}.get(t, t)
        if req.method == "POST":
            fn = {"tax": s.upsert_tax, "branches": s.add_branch, "warehouses": s.add_warehouse, "accounts": s.add_account, "parties": s.add_party, "items": s.add_item}.get(t)
            if not fn:
                raise Err(405, "غير مسموح")
            return {"rows": fn(await body(req))}
        return {"rows": s.rows(tbl, m[t])}

    @h
    async def party_open(req):
        return opening_add.party_opening(scope(req), req.path_params["code"], await body(req))

    @h
    async def item_open(req):
        return opening_add.item_opening(scope(req), req.path_params["code"], await body(req))

    @h
    async def master_edit(req):
        s = scope(req)
        return {"rows": s.edit_master(req.path_params["t"], req.path_params["code"], await body(req))}

    @h
    async def reset(req):
        scope(req).reset(); return {"ok": True}

    @h
    async def journal(req):
        s = scope(req)
        if req.method == "POST":
            b = await body(req); s.set_case(b)
            return ledger.post_entry(s, b.get("date"), b.get("memo"), b.get("lines"), ("manual", None), manual=True)
        return {"rows": ledger.list_entries(s)}

    @h
    async def journal_one(req):
        s = scope(req)
        try:
            eid = int(req.path_params["eid"])
        except ValueError:
            raise Err(404, "القيد غير موجود")
        if req.method == "POST":
            b = await body(req)
            return ledger.cancel_entry(s, eid, b.get("date"))
        return ledger.get_entry(s, eid)

    @h
    async def tb(req):
        q = req.query_params; return ledger.trial_balance(scope(req), q.get("from"), q.get("to"))

    @h
    async def gl(req):
        q = req.query_params; return ledger.account_ledger(scope(req), q.get("account", ""), q.get("from"), q.get("to"))

    @h
    async def periods(req):
        s = scope(req)
        if req.method == "POST":
            b = await body(req); return {"rows": ledger.set_period(s, req.path_params["code"], ledger.strict_bool(b, "closed"))}
        return {"rows": ledger.periods(s)}

    @h
    async def opening_rec(req):
        return stock.opening_reconciliation(scope(req))

    @h
    async def stock_entries(req):
        s = scope(req)
        if req.method != "POST":
            return {"rows": stock.list_docs(s)}
        b = await body(req); s.set_case(b)
        return stock.submit_stock_entry(s, b)

    @h
    async def stock_entry(req):
        s = scope(req)
        try:
            did = int(req.path_params["did"])
        except ValueError:
            raise Err(404, "المستند غير موجود")
        if req.method == "POST":
            return stock.cancel_stock_entry(s, did, (await body(req)).get("date"))
        return stock.get_doc(s, did)

    @h
    async def stock_bal(req):
        return stock.stock_balance(scope(req), req.query_params.get("warehouse"))

    @h
    async def stock_led(req):
        q = req.query_params; return stock.stock_ledger(scope(req), q.get("item"), q.get("warehouse"))

    @h
    async def stock_rec(req):
        return stock.check_reconciliation(scope(req))

    def kind_of(req):
        k = req.path_params["kind"]
        if k not in purchase.KINDS:
            raise Err(404, "نوع مستند غير موجود")
        return k

    @h
    async def docs(req):
        s = scope(req); k = kind_of(req)
        if req.method != "POST":
            return {"rows": purchase.list_kind(s, k)}
        b = await body(req); s.set_case(b)
        return purchase.SUBMIT[k](s, b)

    @h
    async def doc_one(req):
        s = scope(req); kind_of(req)
        try:
            did = int(req.path_params["did"])
        except ValueError:
            raise Err(404, "المستند غير موجود")
        d = purchase.doc_detail(s, did)
        if d["doc_type"] != purchase.KINDS[kind_of(req)][0]:
            raise Err(404, "المستند غير موجود")
        return d

    @h
    async def doc_cancel(req):
        s = scope(req); kind_of(req)
        try:
            did = int(req.path_params["did"])
        except ValueError:
            raise Err(404, "المستند غير موجود")
        k = kind_of(req)
        row = s.db.execute("SELECT doc_type FROM documents WHERE company_id=? AND id=?", (s.cid, did)).fetchone()
        if not row or row["doc_type"] != purchase.KINDS[k][0]:
            raise Err(404, "المستند غير موجود")
        return purchase.cancel(s, did, (await body(req)).get("date"))

    @h
    async def purchase_status(req):
        return purchase.status_report(scope(req))

    @h
    async def grni_rec(req):
        return purchase.check_grni(scope(req))

    @h
    async def ap_rec(req):
        return purchase.check_ap(scope(req))

    @h
    async def sales_status(req):
        return sales.status_report(scope(req))

    @h
    async def cogs_rec(req):
        return sales.check_cogs(scope(req))

    @h
    async def ar_rec(req):
        return sales.check_ar(scope(req))

    @h
    async def receivable_acct(req):
        b = await body(req); return sales.set_receivable_account(scope(req), b.get("customer"), b.get("account"))

    @h
    async def party_bal(req):
        return reports.party_balances(scope(req))

    @h
    async def stock_mv(req):
        q = req.query_params; return reports.stock_movements(scope(req), q.get("item"), q.get("warehouse"))

    @h
    async def inc_stmt(req):
        q = req.query_params; return statements.income_statement(scope(req), q.get("from"), q.get("to"))

    @h
    async def bal_sheet(req):
        return statements.balance_sheet(scope(req), req.query_params.get("as_of"))

    @h
    async def cash_mv(req):
        q = req.query_params; return statements.cash_movement(scope(req), q.get("from"), q.get("to"))

    @h
    async def cf_rules_ep(req):
        s = scope(req)
        return statements.cf_set(s, await body(req)) if req.method == "PUT" else statements.cf_get(s)

    @h
    async def consist(req):
        return reports.consistency(scope(req))

    @h
    async def day_list(req):
        user(req); return {"days": daycheck.days_list()}

    @h
    async def day_check(req):
        return daycheck.check_day(scope(req), req.path_params["day"])

    @h
    async def payable_acct(req):
        b = await body(req); return purchase.set_payable_account(scope(req), b.get("supplier"), b.get("account"))

    page_path = os.path.join(os.path.dirname(__file__), "..", "web", "accounting-training.html")

    async def page(req):
        return HTMLResponse(seo.home(open(page_path, encoding="utf-8").read(), site(req)))

    def legal_route(key):
        async def f(req):
            return HTMLResponse(seo.legal_page(key, site(req)), headers={"Cache-Control": "public, max-age=3600"})
        return f

    async def robots_txt(req):
        return Response(seo.robots(site(req)), media_type="text/plain")

    async def sitemap_xml(req):
        return Response(seo.sitemap(site(req)), media_type="application/xml")

    pwa_dir = os.path.join(os.path.dirname(__file__), "..", "web", "pwa")
    PWA = {"manifest.webmanifest": "application/manifest+json", "sw.js": "text/javascript", "icon-192.png": "image/png", "icon-512.png": "image/png", "icon-maskable-512.png": "image/png"}

    async def pwa_file(req):
        name = req.path_params["name"]
        if name not in PWA:
            return JSONResponse({"error": "غير موجود"}, status_code=404)
        hdr = {"Cache-Control": "no-cache"} if name == "sw.js" else {"Cache-Control": "public, max-age=86400"}
        return Response(open(os.path.join(pwa_dir, name), "rb").read(), media_type=PWA[name], headers=hdr)

    @h
    async def healthz(req):
        db.execute("SELECT 1").fetchone()          # يتأكد أن القاعدة تستجيب (لمراقبة UptimeRobot)
        return {"ok": True}

    origins = [o.strip() for o in os.environ.get("ATP_CORS", "").split(",") if o.strip()]
    mw = [Middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST", "PATCH"], allow_headers=["authorization", "content-type"])] if origins else []

    app = Starlette(middleware=mw, routes=[
        Route("/", page),
        Route("/healthz", healthz),
        Route("/robots.txt", robots_txt),
        Route("/sitemap.xml", sitemap_xml),
        *[Route(p, legal_route(k)) for k, p in seo.PAGES.items()],
        Route("/{name:str}", pwa_file),
        Route("/api/companies/{cid}/docs/{kind}", docs, methods=["GET", "POST"]),
        Route("/api/companies/{cid}/docs/{kind}/{did}", doc_one),
        Route("/api/companies/{cid}/docs/{kind}/{did}/cancel", doc_cancel, methods=["POST"]),
        Route("/api/companies/{cid}/supplier-payable-account", payable_acct, methods=["POST"]),
        Route("/api/companies/{cid}/customer-receivable-account", receivable_acct, methods=["POST"]),
        Route("/api/companies/{cid}/reports/sales-status", sales_status),
        Route("/api/companies/{cid}/reports/cogs-reconciliation", cogs_rec),
        Route("/api/companies/{cid}/reports/ar-reconciliation", ar_rec),
        Route("/api/training-days", day_list),
        Route("/api/companies/{cid}/reports/party-balances", party_bal),
        Route("/api/companies/{cid}/reports/stock-movements", stock_mv),
        Route("/api/companies/{cid}/reports/consistency", consist),
        Route("/api/companies/{cid}/reports/income-statement", inc_stmt),
        Route("/api/companies/{cid}/reports/balance-sheet", bal_sheet),
        Route("/api/companies/{cid}/reports/cash-movement", cash_mv),
        Route("/api/companies/{cid}/cashflow-rules", cf_rules_ep, methods=["GET", "PUT"]),
        Route("/api/companies/{cid}/day-check/{day}", day_check),
        Route("/api/companies/{cid}/reports/purchase-status", purchase_status),
        Route("/api/companies/{cid}/reports/grni-reconciliation", grni_rec),
        Route("/api/companies/{cid}/reports/ap-reconciliation", ap_rec),
        Route("/api/companies/{cid}/stock-entries", stock_entries, methods=["GET", "POST"]),
        Route("/api/companies/{cid}/stock-entries/{did}", stock_entry, methods=["GET", "POST"]),
        Route("/api/companies/{cid}/reports/opening-reconciliation", opening_rec),
        Route("/api/companies/{cid}/reports/stock-balance", stock_bal),
        Route("/api/companies/{cid}/reports/stock-ledger", stock_led),
        Route("/api/companies/{cid}/reports/stock-reconciliation", stock_rec),
        Route("/api/companies/{cid}/journal-entries", journal, methods=["GET", "POST"]),
        Route("/api/companies/{cid}/journal-entries/{eid}", journal_one, methods=["GET", "POST"]),
        Route("/api/companies/{cid}/reports/trial-balance", tb),
        Route("/api/companies/{cid}/reports/ledger", gl),
        Route("/api/companies/{cid}/periods", periods),
        Route("/api/companies/{cid}/periods/{code}", periods, methods=["POST"]),
        Route("/api/register", register, methods=["POST"]),
        Route("/api/login", login, methods=["POST"]),
        Route("/api/logout", logout, methods=["POST"]),
        Route("/api/me", me),
        Route("/api/templates", tmpl),
        Route("/api/custom-cases", pub_cases),
        Route("/api/custom-days", pub_days),
        Route("/api/lms", pub_lms),
        Route("/api/quiz/{nid:int}/status", quiz_status, methods=["GET"]),
        Route("/api/quiz/{nid:int}/start", quiz_start, methods=["POST"]),
        Route("/api/quiz/attempt/{aid:int}/answer", quiz_answer, methods=["POST"]),
        Route("/api/quiz/attempt/{aid:int}/finish", quiz_finish, methods=["POST"]),
        Route("/api/cert/{nid:int}", my_cert, methods=["GET"]),
        Route("/api/verify/{code}", verify_cert, methods=["GET"]),
        Route("/api/admin/users/{uid:int}/plan", adm_plan, methods=["PUT"]),
        Route("/api/admin/orgs", adm_orgs, methods=["GET", "POST"]),
        Route("/api/admin/orgs/{oid:int}", adm_org, methods=["PUT", "DELETE"]),
        Route("/api/org", org_mine, methods=["GET"]),
        Route("/api/org/{oid:int}/members", org_members, methods=["GET", "POST", "DELETE"]),
        Route("/api/email/confirm", email_confirm, methods=["POST"]),
        Route("/api/email/resend", email_resend, methods=["POST"]),
        Route("/api/forgot", forgot_pw, methods=["POST"]),
        Route("/api/reset", reset_pw, methods=["POST"]),
        Route("/api/admin/users/{uid:int}/verify", adm_verify, methods=["PUT"]),
        Route("/api/progress", my_progress, methods=["GET", "PUT"]),
        Route("/api/admin/progress", adm_progress, methods=["GET"]),
        Route("/api/admin/lms", adm_lms, methods=["GET", "POST"]),
        Route("/api/admin/lms/import", adm_lms_import, methods=["POST"]),
        Route("/api/admin/lms/pack", adm_lms_pack, methods=["POST"]),
        Route("/api/admin/lms/{nid:int}", adm_lms_node, methods=["PUT", "DELETE"]),
        Route("/api/admin/lms/{nid:int}/move", adm_lms_move, methods=["POST"]),
        Route("/api/admin/studio-keys", adm_studio_keys, methods=["GET", "POST"]),
        Route("/api/admin/studio-keys/{kid:int}", adm_studio_key, methods=["DELETE"]),
        Route("/api/studio/v1/me", st_me),
        Route("/api/studio/v1/courses", st_courses),
        Route("/api/studio/v1/courses/{cid}/lessons", st_lessons, methods=["GET", "POST"]),
        Route("/api/studio/v1/lessons/{lid}", st_lesson, methods=["PUT"]),
        Route("/api/studio/v1/uploads", st_uploads, methods=["POST"]),
        Route("/api/case-overrides", pub_overrides),
        Route("/api/admin/case-overrides", adm_overrides),
        Route("/api/admin/case-overrides/{act}/{code}", adm_override, methods=["PUT", "DELETE"]),
        Route("/api/admin/approvals/{code}", adm_approval, methods=["PUT"]),
        Route("/api/admin/days", adm_days, methods=["GET", "POST"]),
        Route("/api/admin/days/{code}", adm_day, methods=["PUT"]),
        Route("/api/admin/cases", adm_cases, methods=["GET", "POST"]),
        Route("/api/admin/cases/{act}/{code}", adm_case, methods=["PUT"]),
        Route("/api/companies", companies, methods=["GET", "POST"]),
        Route("/api/companies/{cid}", company),
        Route("/api/companies/{cid}/settings", settings, methods=["GET", "PATCH"]),
        Route("/api/companies/{cid}/reset", reset, methods=["POST"]),
        Route("/api/companies/{cid}/parties/{code}/opening", party_open, methods=["POST"]),
        Route("/api/companies/{cid}/items/{code}/opening", item_open, methods=["POST"]),
        Route("/api/companies/{cid}/{t}/{code}", master_edit, methods=["PUT"]),
        Route("/api/companies/{cid}/{t}", master, methods=["GET", "POST"]),
    ])
    app.state.store = store
    return app


app = None
if os.environ.get("ATP_SERVE"):
    app = make_app()
