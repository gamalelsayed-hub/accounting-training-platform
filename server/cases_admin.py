# -*- coding: utf-8 -*-
"""حالات تدريب يضيفها مالك المنصة لأي نشاط. الحالة: موقف + قيود متوقعة (كل قيد متوازن وحساباته من دليل النشاط).
لا تمسّ الحالات الثابتة؛ رموزها U-… وتُعلَّم «مخصصة» ولا تدخل الاختبارات والشهادات."""
import json, os
from decimal import Decimal, InvalidOperation
from .core import Err

ROOT = os.path.join(os.path.dirname(__file__), "..")
LEVELS = ("beginner", "intermediate", "advanced")
_chart = {}


def charts():
    if not _chart:
        d = json.load(open(os.path.join(ROOT, "web", "data.json"), encoding="utf-8"))
        _chart.update({k: v["chart"] for k, v in d.items()})
    return _chart


def _num(x, what):
    try:
        v = Decimal(str(x if x not in (None, "") else 0))
    except InvalidOperation:
        raise Err(422, f"{what}: رقم غير صالح")
    if not v.is_finite() or v < 0 or v > Decimal("1000000000"):
        raise Err(422, f"{what}: يجب أن يكون رقمًا بين 0 ومليار")
    return v


def validate(activity, b):
    ch = charts().get(activity)
    if ch is None:
        raise Err(422, "نشاط غير معروف")
    level = b.get("level")
    if level not in LEVELS:
        raise Err(422, "المستوى مبتدئ أو متوسط أو متقدم")
    sit = (b.get("situation") or "").strip()
    if not sit or len(sit) > 600:
        raise Err(422, "وصف الموقف مطلوب (حتى 600 حرف)")
    scr, exp = (b.get("screen") or "").strip(), (b.get("explanation") or "").strip()
    if len(scr) > 120 or len(exp) > 1200:
        raise Err(422, "الشاشة حتى 120 حرفًا والشرح حتى 1200")
    ents = b.get("entries")
    if not isinstance(ents, list) or not 1 <= len(ents) <= 6:
        raise Err(422, "أضف قيدًا واحدًا على الأقل (حتى 6)")
    out = []
    for i, e in enumerate(ents, 1):
        if not isinstance(e, list) or not 2 <= len(e) <= 14:
            raise Err(422, f"القيد {i}: من سطرين إلى 14 سطرًا")
        td = tc = Decimal(0); lines = []
        for j, l in enumerate(e, 1):
            if not isinstance(l, dict) or l.get("a") not in ch:
                raise Err(422, f"القيد {i} السطر {j}: حساب غير موجود في دليل هذا النشاط")
            d, c = _num(l.get("d"), f"القيد {i} السطر {j} مدين"), _num(l.get("c"), f"القيد {i} السطر {j} دائن")
            if (d > 0) == (c > 0):
                raise Err(422, f"القيد {i} السطر {j}: مبلغ في المدين أو الدائن (واحد فقط)")
            td += d; tc += c; lines.append({"a": l["a"], "d": float(d), "c": float(c)})
        if td != tc:
            raise Err(422, f"القيد {i} غير متوازن: المدين {td} والدائن {tc}")
        out.append(lines)
    return {"level": level, "situation": sit, "screen": scr, "explanation": exp, "entries": out}


def _exam(db):
    return {(r["activity"], r["code"]) for r in db.execute("SELECT activity,code FROM custom_case_meta WHERE in_exam=1")}


def _set_exam(db, act, code, b):
    if "in_exam" not in b:
        return
    if not isinstance(b["in_exam"], bool):
        raise Err(422, "in_exam قيمة منطقية")
    db.execute("DELETE FROM custom_case_meta WHERE activity=? AND code=?", (act, code))
    db.execute("INSERT INTO custom_case_meta(activity,code,in_exam) VALUES(?,?,?)", (act, code, 1 if b["in_exam"] else 0))


def _row(r, ex=()):
    return {"in_exam": (r["activity"], r["code"]) in ex, **{"activity": r["activity"], "code": r["code"], "level": r["level"], "situation": r["situation"], "screen": r["screen"], "explanation": r["explanation"],
            "no_entry": False, "entries": json.loads(r["entries"]), "variants": [], "custom": True, "active": bool(r["active"])}}


def list_public(db):
    ex = _exam(db)
    return [_row(r, ex) for r in db.execute("SELECT * FROM custom_cases WHERE active=1 ORDER BY activity,code")]


def list_all(db):
    ex = _exam(db)
    return [_row(r, ex) for r in db.execute("SELECT * FROM custom_cases ORDER BY activity,code")]


def create(db, user, b):
    act = b.get("activity")
    v = validate(act, b)
    pre = "U-" + act.replace("_", "")[:3].upper() + "-"
    n = 0
    for r in db.execute("SELECT code FROM custom_cases WHERE activity=?", (act,)):
        try:
            n = max(n, int(r["code"].rsplit("-", 1)[1]))
        except ValueError:
            pass
    code = f"{pre}{n + 1:03d}"
    db.execute("INSERT INTO custom_cases(activity,code,level,situation,screen,explanation,entries,active,created_by) VALUES(?,?,?,?,?,?,?,?,?)",
               (act, code, v["level"], v["situation"], v["screen"], v["explanation"], json.dumps(v["entries"], ensure_ascii=False), 1 if b.get("publish") is True else 0, user["id"]))
    _set_exam(db, act, code, b)
    from .core import audit
    audit(db, None, user["id"], "case.add", {"activity": act, "code": code}); db.commit()
    return _row(db.execute("SELECT * FROM custom_cases WHERE activity=? AND code=?", (act, code)).fetchone(), _exam(db))


def update(db, user, act, code, b):
    r = db.execute("SELECT * FROM custom_cases WHERE activity=? AND code=?", (act, code)).fetchone()
    if not r:
        raise Err(404, "الحالة غير موجودة")
    if set(b) <= {"active", "in_exam"}:           # تفعيل/إيقاف أو إدراج في الاختبار فقط
        if "active" in b:
            if not isinstance(b.get("active"), bool):
                raise Err(422, "active قيمة منطقية")
            db.execute("UPDATE custom_cases SET active=? WHERE activity=? AND code=?", (1 if b["active"] else 0, act, code))
    else:
        v = validate(act, b)
        act_flag = r["active"] if "active" not in b else (1 if b["active"] is True else 0)
        db.execute("UPDATE custom_cases SET level=?,situation=?,screen=?,explanation=?,entries=?,active=? WHERE activity=? AND code=?",
                   (v["level"], v["situation"], v["screen"], v["explanation"], json.dumps(v["entries"], ensure_ascii=False), act_flag, act, code))
    _set_exam(db, act, code, b)
    from .core import audit
    audit(db, None, user["id"], "case.edit", {"activity": act, "code": code}); db.commit()
    return _row(db.execute("SELECT * FROM custom_cases WHERE activity=? AND code=?", (act, code)).fetchone(), _exam(db))


# ===== تعديل الحالات الثابتة واعتماد المفترضة =====
_static = {}


def static_cases():
    """{activity: {code: case}} من web/data.json (الأصل الثابت)."""
    if not _static:
        d = json.load(open(os.path.join(ROOT, "web", "data.json"), encoding="utf-8"))
        _static.update({k: {c["code"]: c for c in v["cases"]} for k, v in d.items()})
    return _static


def assumed_trade():
    """حالات التجارة المفترضة (رقم لم يرد في المستند) مع اعتماد الأساس من الملف."""
    cs = json.load(open(os.path.join(ROOT, "engine", "data", "trade_cases.json"), encoding="utf-8"))["cases"]
    return [{"code": c["code"], "assumed": c["assumed"], "text": c.get("text", "")} for c in cs if c.get("assumed")]


def approved_codes(db):
    base = set(json.load(open(os.path.join(ROOT, "engine", "data", "approved_assumed.json"), encoding="utf-8"))["codes"])
    for r in db.execute("SELECT code,approved FROM case_approvals"):
        (base.add if r["approved"] else base.discard)(r["code"])
    return base


def _ov(r):
    return {"activity": r["activity"], "code": r["code"], "level": r["level"], "situation": r["situation"], "screen": r["screen"],
            "explanation": r["explanation"], "entries": json.loads(r["entries"]), "active": bool(r["active"])}


def overrides_public(db):
    return {"overrides": [_ov(r) for r in db.execute("SELECT * FROM case_overrides WHERE active=1 ORDER BY activity,code")]}


def overrides_all(db):
    ap = approved_codes(db)
    return {"overrides": [_ov(r) for r in db.execute("SELECT * FROM case_overrides ORDER BY activity,code")],
            "assumed": [dict(a, approved=a["code"] in ap) for a in assumed_trade()]}


def _need_static(act, code):
    if code not in static_cases().get(act, {}):
        raise Err(404, "الحالة الثابتة غير موجودة")


def doc_days_using(code):
    """أيام المستندات (T01–T07) التي تستخدم الحالة: النظام نفسه يولّد قيودها، فلا يجوز تغيير قيودها."""
    days = json.load(open(os.path.join(ROOT, "web", "src", "erp_trade.json"), encoding="utf-8"))["days"]
    return [d["id"] for d in days if not d.get("je_day") and code in d["codes"]]


def _norm(entries):
    return [[(str(l["a"]), round(float(l["d"] or 0), 2), round(float(l["c"] or 0), 2)) for l in e] for e in entries]


def save_override(db, user, act, code, b):
    _need_static(act, code)
    if act == "trade" and "entries" in b:
        used = doc_days_using(code)
        if used and _norm(b["entries"]) != _norm(static_cases()[act][code]["entries"]):
            raise Err(422, "قيود هذه الحالة مرتبطة بيوم مستندات (%s) يولّد النظام قيوده تلقائيًا، فلا تُعدَّل. عدّل النص فقط." % "، ".join(used))
    if set(b) <= {"active"}:
        if not isinstance(b.get("active"), bool):
            raise Err(422, "active قيمة منطقية")
        if not db.execute("SELECT 1 FROM case_overrides WHERE activity=? AND code=?", (act, code)).fetchone():
            raise Err(404, "لا يوجد تعديل لهذه الحالة")
        db.execute("UPDATE case_overrides SET active=?,updated_by=?,updated=CURRENT_TIMESTAMP WHERE activity=? AND code=?", (1 if b["active"] else 0, user["id"], act, code))
    else:
        v = validate(act, b)
        pub = 1 if b.get("publish") is True else 0
        ent = json.dumps(v["entries"], ensure_ascii=False)
        if db.execute("SELECT 1 FROM case_overrides WHERE activity=? AND code=?", (act, code)).fetchone():
            db.execute("UPDATE case_overrides SET level=?,situation=?,screen=?,explanation=?,entries=?,active=?,updated_by=?,updated=CURRENT_TIMESTAMP WHERE activity=? AND code=?",
                       (v["level"], v["situation"], v["screen"], v["explanation"], ent, pub, user["id"], act, code))
        else:
            db.execute("INSERT INTO case_overrides(activity,code,level,situation,screen,explanation,entries,active,updated_by) VALUES(?,?,?,?,?,?,?,?,?)",
                       (act, code, v["level"], v["situation"], v["screen"], v["explanation"], ent, pub, user["id"]))
    from .core import audit
    audit(db, None, user["id"], "case.override", {"activity": act, "code": code}); db.commit()
    return _ov(db.execute("SELECT * FROM case_overrides WHERE activity=? AND code=?", (act, code)).fetchone())


def revert_override(db, user, act, code):
    _need_static(act, code)
    db.execute("DELETE FROM case_overrides WHERE activity=? AND code=?", (act, code))
    from .core import audit
    audit(db, None, user["id"], "case.revert", {"activity": act, "code": code}); db.commit()
    return {"ok": True, "code": code}


def set_approval(db, user, code, b):
    if code not in {a["code"] for a in assumed_trade()}:
        raise Err(404, "ليست حالة مفترضة")
    if not isinstance(b.get("approved"), bool):
        raise Err(422, "approved قيمة منطقية")
    a = 1 if b["approved"] else 0
    if db.execute("SELECT 1 FROM case_approvals WHERE code=?", (code,)).fetchone():
        db.execute("UPDATE case_approvals SET approved=?,updated_by=?,updated=CURRENT_TIMESTAMP WHERE code=?", (a, user["id"], code))
    else:
        db.execute("INSERT INTO case_approvals(code,approved,updated_by) VALUES(?,?,?)", (code, a, user["id"]))
    from .core import audit
    audit(db, None, user["id"], "case.approval", {"code": code, "approved": bool(a)}); db.commit()
    return {"code": code, "approved": bool(a)}
