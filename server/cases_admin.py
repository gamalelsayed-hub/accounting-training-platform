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


def _row(r):
    return {"activity": r["activity"], "code": r["code"], "level": r["level"], "situation": r["situation"], "screen": r["screen"], "explanation": r["explanation"],
            "no_entry": False, "entries": json.loads(r["entries"]), "variants": [], "custom": True, "active": bool(r["active"])}


def list_public(db):
    return [_row(r) for r in db.execute("SELECT * FROM custom_cases WHERE active=1 ORDER BY activity,code")]


def list_all(db):
    return [_row(r) for r in db.execute("SELECT * FROM custom_cases ORDER BY activity,code")]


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
    from .core import audit
    audit(db, None, user["id"], "case.add", {"activity": act, "code": code}); db.commit()
    return _row(db.execute("SELECT * FROM custom_cases WHERE activity=? AND code=?", (act, code)).fetchone())


def update(db, user, act, code, b):
    r = db.execute("SELECT * FROM custom_cases WHERE activity=? AND code=?", (act, code)).fetchone()
    if not r:
        raise Err(404, "الحالة غير موجودة")
    if set(b) <= {"active"}:                      # تفعيل/إيقاف فقط
        if not isinstance(b.get("active"), bool):
            raise Err(422, "active قيمة منطقية")
        db.execute("UPDATE custom_cases SET active=? WHERE activity=? AND code=?", (1 if b["active"] else 0, act, code))
    else:
        v = validate(act, b)
        act_flag = r["active"] if "active" not in b else (1 if b["active"] is True else 0)
        db.execute("UPDATE custom_cases SET level=?,situation=?,screen=?,explanation=?,entries=?,active=? WHERE activity=? AND code=?",
                   (v["level"], v["situation"], v["screen"], v["explanation"], json.dumps(v["entries"], ensure_ascii=False), act_flag, act, code))
    from .core import audit
    audit(db, None, user["id"], "case.edit", {"activity": act, "code": code}); db.commit()
    return _row(db.execute("SELECT * FROM custom_cases WHERE activity=? AND code=?", (act, code)).fetchone())
