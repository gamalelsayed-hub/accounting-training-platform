# -*- coding: utf-8 -*-
"""أيام ERP يضيفها مالك المنصة (الشركة التجارية): قصة + مرفقات + مهام قيود يومية. كل مهمة إما مرتبطة بحالة (ثابتة أو مخصصة)
أو بقيد خاص بها. تُحفظ مسودة ولا يراها غير المالك حتى «نشر». رموزها UD-NNN ولا تمسّ T01–T17."""
import datetime, json, os
from .core import Err
from . import cases_admin

ROOT = os.path.join(os.path.dirname(__file__), "..")


def _fixed():
    return {c["code"] for c in json.load(open(os.path.join(ROOT, "engine", "data", "trade_cases.json"), encoding="utf-8"))["cases"]}


def _acts(db):
    return {r["code"]: r["activity"] for r in db.execute("SELECT code,activity FROM custom_day_meta")}


def _refs_for(db, act):
    if act == "trade":
        fixed = _fixed()
    else:
        fixed = set(cases_admin.static_cases()[act])
    return fixed | {r["code"] for r in db.execute("SELECT code FROM custom_cases WHERE activity=?", (act,))}


def validate(db, b, act=None):
    act = act or b.get("activity") or "trade"
    if act not in cases_admin.charts():
        raise Err(422, "نشاط غير معروف")
    title = (b.get("title") or "").strip(); story = (b.get("story") or "").strip()
    if not title or len(title) > 120:
        raise Err(422, "عنوان اليوم مطلوب (حتى 120 حرفًا)")
    if not story or len(story) > 1500:
        raise Err(422, "قصة اليوم مطلوبة (حتى 1500 حرف)")
    try:
        date = datetime.date.fromisoformat(str(b.get("date")))
    except ValueError:
        raise Err(422, "تاريخ اليوم غير صالح (YYYY-MM-DD)")
    att = b.get("att") or []
    if not isinstance(att, list) or len(att) > 12 or any(not isinstance(x, str) or len(x) > 200 for x in att):
        raise Err(422, "المرفقات: حتى 12 سطرًا، كل سطر حتى 200 حرف")
    att = [x.strip() for x in att if x.strip()]
    tasks = b.get("tasks")
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= 12:
        raise Err(422, "أضف مهمة واحدة على الأقل (حتى 12)")
    allowed = _refs_for(db, act)
    out = []
    for i, t in enumerate(tasks, 1):
        if not isinstance(t, dict):
            raise Err(422, f"المهمة {i} غير صالحة")
        text = (t.get("text") or "").strip()
        if not text or len(text) > 300:
            raise Err(422, f"المهمة {i}: نص المهمة مطلوب (حتى 300 حرف)")
        ref, ents = t.get("ref") or None, t.get("entries") or None
        if bool(ref) == bool(ents):
            raise Err(422, f"المهمة {i}: اربطها بحالة أو أدخل قيدًا خاصًا (واحدًا منهما)")
        if ref:
            if ref not in allowed:
                raise Err(422, f"المهمة {i}: الحالة {ref} غير موجودة")
            out.append({"text": text, "ref": ref})
        else:
            if not isinstance(ents, list) or len(ents) != 1:
                raise Err(422, f"المهمة {i}: قيد خاص واحد")
            v = cases_admin.validate(act, {"level": "beginner", "situation": text, "entries": ents})
            out.append({"text": text, "entries": v["entries"]})
    refs = [t["ref"] for t in out if "ref" in t]
    if len(refs) != len(set(refs)):
        raise Err(422, "حالة مكررة في مهمتين")
    return {"activity": act, "title": title, "story": story, "date": date.isoformat(), "att": att, "tasks": out}


def public_day(r, n, act="trade"):
    """الشكل الذي تفهمه الواجهة وفاحص اليوم: مثل أيام T08+ مع own للقيود الخاصة."""
    tasks = json.loads(r["tasks"]); att = json.loads(r["att"])
    return {"id": r["code"], "n": n, "date": r["date"], "title": r["title"], "story": r["story"], "att": [{"t": "مرفقات اليوم", "rows": att}] if att else [],
            "tasks": [{"type": "journal-entry", "text": t["text"]} for t in tasks], "codes": [t["ref"] for t in tasks if "ref" in t],
            "own": [e for t in tasks if "entries" in t for e in t["entries"]], "je_day": True, "custom": True, "activity": act, "active": bool(r["active"])}


def list_public(db):
    am = _acts(db)
    return [public_day(r, 17 + i, am.get(r["code"], "trade")) for i, r in enumerate(db.execute("SELECT * FROM custom_days WHERE active=1 ORDER BY id"), 1)]


def list_all(db):
    out = []; am = _acts(db)
    for i, r in enumerate(db.execute("SELECT * FROM custom_days ORDER BY id"), 1):
        d = public_day(r, 17 + i, am.get(r["code"], "trade")); d["raw_tasks"] = json.loads(r["tasks"]); d["raw_att"] = json.loads(r["att"]); out.append(d)
    return out


def get(db, code):
    r = db.execute("SELECT * FROM custom_days WHERE code=? AND active=1", (code,)).fetchone()   # المسودة لا تُفحص (ولا ترى في RLS)
    return public_day(r, 0, _acts(db).get(code, "trade")) if r else None


def create(db, user, b):
    v = validate(db, b)
    n = 0
    for r in db.execute("SELECT code FROM custom_days"):
        try: n = max(n, int(r["code"].split("-")[1]))
        except (ValueError, IndexError): pass
    code = f"UD-{n + 1:03d}"
    db.execute("INSERT INTO custom_days(code,title,date,story,att,tasks,active,created_by) VALUES(?,?,?,?,?,?,?,?)",
               (code, v["title"], v["date"], v["story"], json.dumps(v["att"], ensure_ascii=False), json.dumps(v["tasks"], ensure_ascii=False), 1 if b.get("publish") is True else 0, user["id"]))
    if v["activity"] != "trade":
        db.execute("INSERT INTO custom_day_meta(code,activity) VALUES(?,?)", (code, v["activity"]))
    from .core import audit
    audit(db, None, user["id"], "day.add", {"code": code, "activity": v["activity"]}); db.commit()
    return _one(db, code)


def _one(db, code):
    return next(d for d in list_all(db) if d["id"] == code)


def update(db, user, code, b):
    r = db.execute("SELECT * FROM custom_days WHERE code=?", (code,)).fetchone()
    if not r:
        raise Err(404, "اليوم غير موجود")
    if set(b) <= {"active"}:
        if not isinstance(b.get("active"), bool):
            raise Err(422, "active قيمة منطقية")
        db.execute("UPDATE custom_days SET active=? WHERE code=?", (1 if b["active"] else 0, code))
    else:
        v = validate(db, b, _acts(db).get(code, "trade"))          # نشاط اليوم لا يتغير بعد الإنشاء
        db.execute("UPDATE custom_days SET title=?,date=?,story=?,att=?,tasks=? WHERE code=?", (v["title"], v["date"], v["story"], json.dumps(v["att"], ensure_ascii=False), json.dumps(v["tasks"], ensure_ascii=False), code))
    from .core import audit
    audit(db, None, user["id"], "day.edit", {"code": code}); db.commit()
    return _one(db, code)
