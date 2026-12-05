# -*- coding: utf-8 -*-
"""طبقة المستودع: كل وصول إلى بيانات شركة يمر عبر Scope الذي يتحقق من المالك."""
import os, re, json, hashlib, secrets, time
from . import db as dbm
from .db import IntegrityError, DBError
from decimal import Decimal, InvalidOperation

HERE = os.path.dirname(__file__)
SESSION_TTL = 60 * 60 * 24 * 14


class Err(Exception):
    def __init__(self, status, msg):
        self.status, self.msg = status, msg


def connect(target):
    """SQLite: اتصال واحد بالمخطط. PostgreSQL: مجمع اتصالات (المخطط يُنشأ مسبقًا بأداة الترحيل بصلاحية المالك، لا بصلاحية التطبيق)."""
    if dbm.is_pg(target):
        return dbm.PgPool(dbm.pg_conninfo(target))
    return dbm.SqliteDB(target, open(os.path.join(HERE, "schema.sql"), encoding="utf-8").read())


def ins(db, sql, params):
    """إدراج يعيد المعرف (RETURNING محمول بين SQLite ≥3.35 وPostgreSQL)."""
    return db.execute(sql + " RETURNING id", params).fetchone()[0]


def _hash_pw(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return salt.hex() + "$" + h.hex()


def _check_pw(pw, stored):
    s, h = stored.split("$")
    return secrets.compare_digest(_hash_pw(pw, bytes.fromhex(s)).split("$")[1], h)


def _tok(t):
    return hashlib.sha256(t.encode()).hexdigest()


def register(db, email, name, pw):
    email = (email or "").strip().lower()
    if "@" not in email or len(pw or "") < 8 or not (name or "").strip():
        raise Err(422, "بيانات التسجيل غير صالحة (بريد صحيح، اسم، وكلمة مرور 8 أحرف على الأقل)")
    db.set_context(login_email=email)
    try:
        uid = ins(db, "INSERT INTO users(email,name,pw_hash) VALUES(?,?,?)", (email, name.strip(), _hash_pw(pw)))
    except IntegrityError:
        db.rollback(); raise Err(409, "البريد مسجل مسبقًا")
    db.commit()
    return uid


def login(db, email, pw):
    em = (email or "").strip().lower()
    db.set_context(login_email=em)
    r = db.execute("SELECT * FROM users WHERE email=?", (em,)).fetchone()
    if not r or not _check_pw(pw or "", r["pw_hash"]):
        raise Err(401, "بيانات الدخول غير صحيحة")
    db.set_context(user_id=r["id"])
    t = secrets.token_urlsafe(32)
    db.execute("INSERT INTO sessions VALUES(?,?,?)", (_tok(t), r["id"], time.time() + SESSION_TTL))
    db.commit()
    return t


def user_from_token(db, t):
    if not t:
        raise Err(401, "يلزم تسجيل الدخول")
    db.set_context(token_hash=_tok(t))
    r = db.execute("SELECT u.id,u.email,u.name,u.role,s.expires FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=?", (_tok(t),)).fetchone()
    if not r or r["expires"] < time.time():
        db.set_context()
        raise Err(401, "انتهت الجلسة")
    db.set_context(user_id=r["id"])            # هوية الجلسة من رمز مُجزّأ في الخادم، لا من قيمة يرسلها المتصفح
    return dict(r)


def is_admin(u):
    """مدير المنصة: بريده مطابق لـ ATP_OWNER_EMAIL (يضبطه صاحب المنصة على الخادم)، أو دوره admin في القاعدة."""
    owner = (os.environ.get("ATP_OWNER_EMAIL") or "").strip().lower()
    return bool(u) and (u.get("role") == "admin" or (bool(owner) and (u.get("email") or "").strip().lower() == owner))


def logout(db, t):
    db.set_context(token_hash=_tok(t))
    db.execute("DELETE FROM sessions WHERE token_hash=?", (_tok(t),)); db.commit()


def audit(db, company_id, user_id, action, detail=None):
    db.execute("INSERT INTO audit_log(company_id,user_id,action,detail) VALUES(?,?,?,?)", (company_id, user_id, action, json.dumps(detail, ensure_ascii=False) if detail is not None else None))


def templates():
    return sorted(f[:-5] for f in os.listdir(os.path.join(HERE, "templates")) if f.endswith(".json"))


def _load_template(name):
    if name not in templates():
        raise Err(404, "قالب غير موجود")
    return json.load(open(os.path.join(HERE, "templates", name + ".json"), encoding="utf-8"))


def _dec(x, what):
    try:
        v = Decimal(str(x))
    except InvalidOperation:
        raise Err(422, f"قيمة غير صالحة: {what}")
    if not v.is_finite():
        raise Err(422, f"قيمة غير صالحة: {what}")
    return v


def _fill(db, cid, t):
    ctl, una = set(t.get("control_accounts", [])), set(t.get("unapproved_accounts", []))
    for code, nm in t["accounts"].items():
        db.execute("INSERT INTO accounts(company_id,code,name,is_control,unapproved) VALUES(?,?,?,?,?)", (cid, code, nm, 1 if code in ctl else 0, 1 if code in una else 0))
    for r, a in t.get("account_roles", {}).items():
        db.execute("INSERT INTO account_roles VALUES(?,?,?)", (cid, r, a))
    for x in t["tax_templates"]:
        db.execute("INSERT INTO tax_templates VALUES(?,?,?,?,?,?,1)", (cid, x["code"], x["name"], x["rate"], x["output_account"], x["input_account"]))
    bid = {}; wmap = {}
    for b in t["branches"]:
        bid[b["code"]] = ins(db, "INSERT INTO branches(company_id,code,name) VALUES(?,?,?)", (cid, b["code"], b["name"]))
    wb = {w: b["code"] for b in t["branches"] for w in b["warehouses"]}
    for w in t["master"]["warehouses"]:
        wmap[w["id"]] = ins(db, "INSERT INTO warehouses(company_id,branch_id,code,name,stock_account) VALUES(?,?,?,?,?)", (cid, bid[wb[w["id"]]], w["id"], w["name"], w["acct"]))
    from .ledger import ensure_periods
    ensure_periods(db, cid, int(t.get("fiscal_year", 2026)))
    imap = {}
    for i in t["master"]["items"]:
        imap[i["id"]] = (ins(db, "INSERT INTO items(company_id,code,name,unit,price) VALUES(?,?,?,?,?)", (cid, i["id"], i["name"], i["unit"], str(i["price"]))), str(i["cost"]))
    for p in t["master"]["customers"]:
        db.execute("INSERT INTO parties(company_id,kind,code,name,city,opening) VALUES(?,?,?,?,?,?)", (cid, "customer", p["id"], p["name"], p.get("city"), str(p.get("open", 0))))
    for p in t["master"]["suppliers"]:
        db.execute("INSERT INTO parties(company_id,kind,code,name,city,opening) VALUES(?,?,?,?,?,?)", (cid, "supplier", p["id"], p["name"], p.get("city"), str(p.get("open", 0))))
    for s in t["master"]["stock0"]:
        iid, cost = imap[s["i"]]
        db.execute("INSERT INTO opening_stock VALUES(?,?,?,?,?)", (cid, wmap[s["w"]], iid, str(s["q"]), cost))


def create_company(db, user, template, name=None):
    t = _load_template(template)
    d = t["defaults"]
    cid = ins(db, "INSERT INTO companies(owner_user_id,name,template,country,currency,valuation_method,negative_stock,default_tax_code) VALUES(?,?,?,?,?,?,?,?)",
              (user["id"], (name or t["name"]).strip(), template, t["country"], t["currency"], d["valuation_method"], d["negative_stock"], d["tax_template"]))
    _fill(db, cid, t)
    audit(db, cid, user["id"], "company.create", {"template": template})
    db.commit()
    _load_opening(db, user, cid, t)
    return cid


WIPE_ORDER = ("opening_allocations", "payment_allocations", "doc_lines", "doc_amounts", "party_accounts", "stock_moves", "stock_bin", "documents", "journal_lines", "journal_entries", "fiscal_periods", "doc_series", "cashflow_rules", "account_roles", "opening_stock", "items", "parties", "warehouses", "branches", "tax_templates", "accounts")


def wipe(db, cid):
    db.execute("INSERT INTO reset_guard VALUES(?) ON CONFLICT DO NOTHING", (cid,))
    for tb in WIPE_ORDER:
        db.execute(f"DELETE FROM {tb} WHERE company_id=?", (cid,))


def _load_opening(db, user, cid, t):
    from . import stock
    try:
        stock.load_opening(Scope(db, user, cid), t)
    except Exception:
        db.rollback()
        wipe(db, cid)
        db.execute("DELETE FROM companies WHERE id=?", (cid,))
        db.execute("DELETE FROM reset_guard WHERE company_id=?", (cid,))
        db.commit()
        raise


class Scope:
    """نطاق شركة واحدة لمستخدم واحد. أي شركة لا يملكها المستخدم تظهر كأنها غير موجودة."""
    TABLES = ("accounts", "tax_templates", "branches", "warehouses", "parties", "items", "opening_stock")

    def __init__(self, db, user, company_id):
        db.set_context(user_id=user["id"], company_id=company_id)       # RLS: الشركة المطلوبة وحدها، ولمالكها فقط
        r = db.execute("SELECT * FROM companies WHERE id=? AND owner_user_id=?", (company_id, user["id"])).fetchone()
        if not r:
            raise Err(404, "الشركة غير موجودة")
        self.db, self.user, self.cid, self.company = db, user, company_id, dict(r)
        self.warnings = []
        self.case = None

    def set_case(self, body):
        """وسم اختياري لمستند أو قيد بيوم/حالة تدريبية (مثل T01) لتقرير فحص اليوم."""
        c = body.get("case") if isinstance(body, dict) else None
        if c is None:
            return
        if not isinstance(c, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", c):
            raise Err(422, "رمز الحالة غير صالح")
        self.case = c

    ORDER = {"accounts": "code", "tax_templates": "code", "opening_stock": "warehouse_id,item_id"}

    def rows(self, table, order=None):
        """ترتيب حتمي بالمفتاح (بدل rowid الخاص بـ SQLite) فتتطابق النتائج بين المحركين."""
        assert table in self.TABLES
        order = order or self.ORDER.get(table, "id")
        return [dict(r) for r in self.db.execute(f"SELECT * FROM {table} WHERE company_id=? ORDER BY {order}", (self.cid,))]

    def settings(self):
        c = self.company
        return {"valuation_method": c["valuation_method"], "negative_stock": c["negative_stock"], "exam_mode": bool(c["exam_mode"]),
                "default_tax_code": c["default_tax_code"], "fifo_available": False, "allow_manual_control": bool(c["allow_manual_control"]),
                "effective_negative_stock": "block"}

    def update_settings(self, body):
        c, upd = self.company, {}
        if "valuation_method" in body:
            if body["valuation_method"] == "fifo":
                raise Err(422, "FIFO غير مفعّل بعد؛ المتاح حاليًا المتوسط المرجح المتحرك")
            if body["valuation_method"] != "wac":
                raise Err(422, "طريقة تقييم غير معروفة")
            upd["valuation_method"] = "wac"
        if "negative_stock" in body:
            if body["negative_stock"] != "block":
                raise Err(422, "المخزون السالب ممنوع في كل الشركات؛ السياسة الوحيدة المتاحة block")
            upd["negative_stock"] = body["negative_stock"]
        from .ledger import strict_bool
        if "exam_mode" in body:
            upd["exam_mode"] = 1 if strict_bool(body, "exam_mode") else 0
        if "allow_manual_control" in body:
            upd["allow_manual_control"] = 1 if strict_bool(body, "allow_manual_control") else 0
        if "default_tax_code" in body:
            if not self.db.execute("SELECT 1 FROM tax_templates WHERE company_id=? AND code=? AND active=1", (self.cid, body["default_tax_code"])).fetchone():
                raise Err(422, "قالب ضريبة غير موجود أو غير فعال")
            upd["default_tax_code"] = body["default_tax_code"]
        for k, v in upd.items():
            self.db.execute(f"UPDATE companies SET {k}=? WHERE id=?", (v, self.cid))
        audit(self.db, self.cid, self.user["id"], "settings.update", upd); self.db.commit()
        self.company = dict(self.db.execute("SELECT * FROM companies WHERE id=?", (self.cid,)).fetchone())
        return self.settings()

    def upsert_tax(self, body):
        code = (body.get("code") or "").strip()
        if not code or not (body.get("name") or "").strip():
            raise Err(422, "رمز واسم قالب الضريبة مطلوبان")
        rate = _dec(body.get("rate"), "النسبة")
        if rate < 0 or rate > 100:
            raise Err(422, "النسبة بين 0 و100")
        for k in ("output_account", "input_account"):
            a = body.get(k)
            if a and not self.db.execute("SELECT 1 FROM accounts WHERE company_id=? AND code=?", (self.cid, a)).fetchone():
                raise Err(422, f"حساب غير موجود: {a}")
        self.db.execute("INSERT INTO tax_templates VALUES(?,?,?,?,?,?,?) ON CONFLICT(company_id,code) DO UPDATE SET name=excluded.name,rate=excluded.rate,output_account=excluded.output_account,input_account=excluded.input_account,active=excluded.active",
                        (self.cid, code, body["name"].strip(), str(rate), body.get("output_account"), body.get("input_account"), 1 if body.get("active", True) is True else 0 if body.get("active") is False else (_ for _ in ()).throw(Err(422, "الحقل active يجب أن يكون true أو false فقط"))))
        audit(self.db, self.cid, self.user["id"], "tax.upsert", {"code": code, "rate": str(rate)}); self.db.commit()
        return self.rows("tax_templates")

    def add_branch(self, body):
        code, name = (body.get("code") or "").strip(), (body.get("name") or "").strip()
        if not code or not name:
            raise Err(422, "رمز واسم الفرع مطلوبان")
        try:
            self.db.execute("INSERT INTO branches(company_id,code,name) VALUES(?,?,?)", (self.cid, code, name))
        except IntegrityError:
            raise Err(409, "رمز الفرع مكرر")
        audit(self.db, self.cid, self.user["id"], "branch.add", {"code": code}); self.db.commit()
        return self.rows("branches")

    def add_warehouse(self, body):
        code, name = (body.get("code") or "").strip(), (body.get("name") or "").strip()
        br = self.db.execute("SELECT id FROM branches WHERE company_id=? AND code=?", (self.cid, body.get("branch"))).fetchone()
        if not code or not name or not br:
            raise Err(422, "رمز واسم المستودع وفرع موجود مطلوبة")
        acct = body.get("stock_account")
        if acct and not self.db.execute("SELECT 1 FROM accounts WHERE company_id=? AND code=?", (self.cid, acct)).fetchone():
            raise Err(422, "حساب المخزون غير موجود")
        try:
            self.db.execute("INSERT INTO warehouses(company_id,branch_id,code,name,stock_account) VALUES(?,?,?,?,?)", (self.cid, br["id"], code, name, acct))
        except IntegrityError:
            raise Err(409, "رمز المستودع مكرر")
        audit(self.db, self.cid, self.user["id"], "warehouse.add", {"code": code}); self.db.commit()
        return self.rows("warehouses")

    # ---- إضافة وتعديل البيانات الأساسية (الحسابات / الأطراف / الأصناف) ----
    def _dup(self, table, code):
        return self.db.execute(f"SELECT 1 FROM {table} WHERE company_id=? AND code=?", (self.cid, code)).fetchone()

    def add_account(self, body):
        code, name = str(body.get("code") or "").strip(), (body.get("name") or "").strip()
        if not re.fullmatch(r"[1-5]\d{2,5}", code):
            raise Err(422, "رمز الحساب أرقام (3 إلى 6) ويبدأ بـ 1 أصول، 2 خصوم، 3 حقوق ملكية، 4 إيرادات، 5 مصروفات")
        if not name:
            raise Err(422, "اسم الحساب مطلوب")
        if self._dup("accounts", code):
            raise Err(409, "رمز الحساب مكرر")
        self.db.execute("INSERT INTO accounts(company_id,code,name,is_control,unapproved) VALUES(?,?,?,0,0)", (self.cid, code, name))
        audit(self.db, self.cid, self.user["id"], "account.add", {"code": code}); self.db.commit()
        return self.rows("accounts")

    def add_party(self, body):
        kind = body.get("kind")
        code, name = str(body.get("code") or "").strip(), (body.get("name") or "").strip()
        if kind not in ("customer", "supplier"):
            raise Err(422, "نوع الطرف عميل أو مورد")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", code) or not name:
            raise Err(422, "رمز (حروف لاتينية وأرقام) واسم الطرف مطلوبان")
        if self._dup("parties", code):
            raise Err(409, "رمز الطرف مكرر")
        acct = body.get("account")
        if acct and not self.db.execute("SELECT 1 FROM accounts WHERE company_id=? AND code=?", (self.cid, acct)).fetchone():
            raise Err(422, "الحساب غير موجود")
        city = (body.get("city") or "").strip() or None
        # الرصيد الافتتاحي لا يُدخل من هنا (يُسجَّل بقيد/سند عبر الخادم) فيبدأ الطرف برصيد صفر
        self.db.execute("INSERT INTO parties(company_id,kind,code,name,city,opening) VALUES(?,?,?,?,?,'0')", (self.cid, kind, code, name, city))
        if acct:
            pid = self.db.execute("SELECT id FROM parties WHERE company_id=? AND code=?", (self.cid, code)).fetchone()[0]
            self.db.execute("INSERT INTO party_accounts VALUES(?,?,?,?)", (self.cid, pid, "receivable" if kind == "customer" else "payable", acct))
        audit(self.db, self.cid, self.user["id"], "party.add", {"code": code, "kind": kind}); self.db.commit()
        return self.rows("parties")

    def add_item(self, body):
        code, name, unit = str(body.get("code") or "").strip(), (body.get("name") or "").strip(), (body.get("unit") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", code) or not name or not unit:
            raise Err(422, "رمز (حروف لاتينية وأرقام) واسم ووحدة الصنف مطلوبة")
        price = _dec(body.get("price", 0), "السعر")
        if price < 0:
            raise Err(422, "السعر لا يكون سالبًا")
        if self._dup("items", code):
            raise Err(409, "رمز الصنف مكرر")
        self.db.execute("INSERT INTO items(company_id,code,name,unit,price) VALUES(?,?,?,?,?)", (self.cid, code, name, unit, str(price)))
        audit(self.db, self.cid, self.user["id"], "item.add", {"code": code}); self.db.commit()
        return self.rows("items")

    def edit_master(self, t, code, body):
        """تعديل الاسم (والمدينة/السعر) فقط؛ الرمز والنوع والوحدة ثابتة بعد الإنشاء حفاظًا على سلامة المستندات."""
        tbl = {"accounts": "accounts", "parties": "parties", "items": "items", "branches": "branches", "warehouses": "warehouses"}.get(t)
        if not tbl:
            raise Err(404, "غير موجود")
        if not self._dup(tbl, code):
            raise Err(404, "السجل غير موجود")
        upd = {}
        if "name" in body:
            if not (body.get("name") or "").strip():
                raise Err(422, "الاسم مطلوب")
            upd["name"] = body["name"].strip()
        if t == "parties" and "city" in body:
            upd["city"] = (body.get("city") or "").strip() or None
        if t == "items" and "price" in body:
            pr = _dec(body["price"], "السعر")
            if pr < 0:
                raise Err(422, "السعر لا يكون سالبًا")
            upd["price"] = str(pr)
        if not upd:
            raise Err(422, "لا شيء للتعديل")
        for k, v in upd.items():
            self.db.execute(f"UPDATE {tbl} SET {k}=? WHERE company_id=? AND code=?", (v, self.cid, code))
        audit(self.db, self.cid, self.user["id"], t + ".edit", {"code": code, **upd}); self.db.commit()
        return self.rows(tbl, "code" if tbl == "accounts" else "id")

    def reset(self):
        """إعادة الشركة إلى القالب: يُحذف كل ما تحتها ثم يُنسخ القالب من جديد."""
        t = _load_template(self.company["template"])
        wipe(self.db, self.cid)
        d = t["defaults"]
        self.db.execute("UPDATE companies SET allow_manual_control=0,valuation_method=?,negative_stock=?,exam_mode=0,default_tax_code=? WHERE id=?", (d["valuation_method"], d["negative_stock"], d["tax_template"], self.cid))
        _fill(self.db, self.cid, t)
        self.db.execute("DELETE FROM reset_guard WHERE company_id=?", (self.cid,))
        audit(self.db, self.cid, self.user["id"], "company.reset"); self.db.commit()
        _load_opening(self.db, self.user, self.cid, t)
        self.company = dict(self.db.execute("SELECT * FROM companies WHERE id=?", (self.cid,)).fetchone())


def list_companies(db, user):
    return [dict(r) for r in db.execute("SELECT id,name,template,country,currency FROM companies WHERE owner_user_id=? ORDER BY id", (user["id"],))]
