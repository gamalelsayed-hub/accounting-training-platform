# -*- coding: utf-8 -*-
"""الدورات التي يديرها مالك المنصة: قسم (قائمة تشغيل) ← دورة ← موضوع ← درس، وفي أي مستوى اختبار اختياري.
عقدة واحدة في جدول واحد (lms_nodes) والتفاصيل في data (JSON). المسودة (active=0) لا يراها غير المالك.
تقدّم المتدرب ونتائج اختباراته تبقى في متصفحه كبقية المنصة (لا بيانات متدربين في هذا الجدول)."""
import json, os
from .core import Err, ins, audit
from . import cases_admin

ROOT = os.path.join(os.path.dirname(__file__), "..")
KINDS = ("section", "course", "topic", "lesson")
PARENT = {"section": (None,), "course": ("section", None), "topic": ("course",), "lesson": ("topic", "course")}
LEVELS = ("beginner", "intermediate", "advanced")
MAX_DATA = 400_000


def _s(v, n, what, req=False):
    v = (v if isinstance(v, str) else "").strip()
    if req and not v:
        raise Err(422, f"{what} مطلوب")
    if len(v) > n:
        raise Err(422, f"{what}: حتى {n} حرفًا")
    return v


def _int(v, lo, hi, what, default=0):
    if v in (None, ""):
        return default
    try:
        x = int(v)
    except (TypeError, ValueError):
        raise Err(422, f"{what}: رقم صحيح")
    if not lo <= x <= hi:
        raise Err(422, f"{what}: بين {lo} و{hi}")
    return x


def validate_question(db, q, i):
    if not isinstance(q, dict):
        raise Err(422, f"السؤال {i}: صيغة غير صالحة")
    t = q.get("t")
    why = _s(q.get("why"), 600, f"السؤال {i} الشرح")
    if t == "mcq":
        text = _s(q.get("q"), 600, f"السؤال {i}", True)
        opts = q.get("opts")
        if not isinstance(opts, list) or not 2 <= len(opts) <= 8:
            raise Err(422, f"السؤال {i}: من خيارين إلى 8 خيارات")
        opts = [_s(o, 300, f"السؤال {i} خيار", True) for o in opts]
        ans = q.get("ans")
        if not isinstance(ans, list) or not ans or len(set(ans)) != len(ans) or any(not isinstance(a, int) or not 0 <= a < len(opts) for a in ans):
            raise Err(422, f"السؤال {i}: حدّد الإجابة الصحيحة")
        return {"t": "mcq", "q": text, "opts": opts, "ans": sorted(ans), "why": why}
    if t == "tf":
        if not isinstance(q.get("ans"), bool):
            raise Err(422, f"السؤال {i}: حدّد صح أو خطأ")
        return {"t": "tf", "q": _s(q.get("q"), 600, f"السؤال {i}", True), "ans": q["ans"], "why": why}
    if t == "entry":
        co = q.get("co") or "trade"
        v = cases_admin.validate(co, {"level": "beginner", "situation": q.get("q"), "entries": q.get("entries")})
        return {"t": "entry", "co": co, "q": v["situation"], "entries": v["entries"], "why": why}
    if t == "case":
        co, code = q.get("co") or "trade", _s(q.get("code"), 40, f"السؤال {i} رمز الحالة", True)
        ok = code in cases_admin.static_cases().get(co, {}) or db.execute("SELECT 1 FROM custom_cases WHERE activity=? AND code=?", (co, code)).fetchone()
        if not ok:
            raise Err(422, f"السؤال {i}: الحالة {code} غير موجودة في نشاط {co}")
        return {"t": "case", "co": co, "code": code, "why": why}
    raise Err(422, f"السؤال {i}: نوع غير معروف")


def validate_exam(db, e):
    if e in (None, {}):
        return None
    if not isinstance(e, dict):
        raise Err(422, "إعدادات الاختبار غير صالحة")
    qs = e.get("questions") or []
    if not isinstance(qs, list) or len(qs) > 300:
        raise Err(422, "الأسئلة: حتى 300 سؤال")
    qs = [validate_question(db, q, i) for i, q in enumerate(qs, 1)]
    on = bool(e.get("on"))
    if on and not qs:
        raise Err(422, "فعّلت الاختبار دون أي سؤال")
    show = e.get("show") if e.get("show") in ("after", "end", "never") else "end"
    return {"on": on, "count": min(_int(e.get("count"), 1, 100, "عدد الأسئلة", 10), max(len(qs), 1)), "pass": _int(e.get("pass"), 0, 100, "درجة النجاح", 70),
            "shuffle": bool(e.get("shuffle", True)), "attempts": _int(e.get("attempts"), 0, 50, "عدد المحاولات (0 = بلا حد)", 0),
            "time": _int(e.get("time"), 0, 300, "المدة بالدقائق (0 = بلا حد)", 0), "show": show,
            "title": _s(e.get("title"), 120, "عنوان الاختبار"), "questions": qs}


def validate_data(db, kind, d):
    if not isinstance(d, dict):
        raise Err(422, "بيانات غير صالحة")
    out = {"desc": _s(d.get("desc"), 2000, "الوصف")}
    ex = validate_exam(db, d.get("exam"))
    if ex:
        out["exam"] = ex
    if kind in ("section", "course"):
        out["skip"] = bool(d.get("skip"))
    if kind == "section":
        out["audience"] = _s(d.get("audience"), 80, "الفئة")
    if kind == "course":
        co = d.get("co") or "trade"
        if co not in cases_admin.charts():
            raise Err(422, "نشاط غير معروف")
        lock = d.get("lock") if d.get("lock") in ("none", "done", "pass") else "none"
        lvl = d.get("level") if d.get("level") in LEVELS else "beginner"
        try:
            price = float(d.get("price") or 0)
        except (TypeError, ValueError):
            raise Err(422, "السعر رقم")
        if not 0 <= price <= 100000:
            raise Err(422, "السعر بين 0 و100000")
        out.update({"co": co, "lock": lock, "level": lvl, "price": price, "free": bool(d.get("free")), "cert": bool(d.get("cert", True)),
                    "key": _s(d.get("key"), 60, "المفتاح")})
    if kind == "lesson":
        body = d.get("body") or []
        if not isinstance(body, list) or len(body) > 60:
            raise Err(422, "نص الدرس: حتى 60 فقرة")
        cases = d.get("cases") or []
        if not isinstance(cases, list) or len(cases) > 60:
            raise Err(422, "حالات الدرس: حتى 60 حالة")
        out.update({"min": _int(d.get("min"), 0, 600, "المدة"), "video": _s(d.get("video"), 500, "رابط الفيديو"),
                    "body": [_s(p, 3000, "فقرة") for p in body if str(p).strip()], "cases": [_s(c, 40, "رمز حالة") for c in cases if str(c).strip()],
                    "free": bool(d.get("free")), "watch": _int(d.get("watch"), 0, 100, "نسبة المشاهدة"), "key": _s(d.get("key"), 60, "المفتاح"),
                    "unlock_on_pass": bool(d.get("unlock_on_pass", True))})
    if len(json.dumps(out, ensure_ascii=False)) > MAX_DATA:
        raise Err(422, "حجم البيانات كبير جدًا")
    return out


def _row(r):
    return {"id": r["id"], "kind": r["kind"], "parent_id": r["parent_id"], "title": r["title"], "sort": r["sort"], "active": bool(r["active"]), "data": json.loads(r["data"] or "{}")}


def list_all(db):
    return [_row(r) for r in db.execute("SELECT * FROM lms_nodes ORDER BY sort,id")]


def list_public(db):
    """نشطة وكل آبائها نشطون."""
    allr = list_all(db); by = {n["id"]: n for n in allr}

    def vis(n):
        while n:
            if not n["active"]:
                return False
            if n["parent_id"] is not None and n["parent_id"] not in by:
                return False                       # الأب غير ظاهر (مسودة): لا يظهر الابن
            n = by.get(n["parent_id"])
        return True
    return [n for n in allr if vis(n)]


def _next_sort(db, parent):
    r = db.execute("SELECT COALESCE(MAX(sort),0) FROM lms_nodes WHERE parent_id IS NULL" if parent is None else "SELECT COALESCE(MAX(sort),0) FROM lms_nodes WHERE parent_id=?",
                   () if parent is None else (parent,)).fetchone()
    return r[0] + 10


def _check_parent(db, kind, parent):
    if parent is None:
        if None not in PARENT[kind]:
            raise Err(422, "يجب تحديد العنصر الأب")
        return
    p = db.execute("SELECT kind FROM lms_nodes WHERE id=?", (parent,)).fetchone()
    if not p or p["kind"] not in PARENT[kind]:
        raise Err(422, "العنصر الأب غير مناسب لهذا النوع")


def create(db, user, b):
    kind = b.get("kind")
    if kind not in KINDS:
        raise Err(422, "نوع غير معروف")
    parent = b.get("parent_id")
    if parent is not None and not isinstance(parent, int):
        raise Err(422, "parent_id رقم")
    _check_parent(db, kind, parent)
    title = _s(b.get("title"), 160, "العنوان", True)
    data = validate_data(db, kind, b.get("data") or {})
    nid = ins(db, "INSERT INTO lms_nodes(kind,parent_id,title,sort,active,data,created_by) VALUES(?,?,?,?,?,?,?)",
                    (kind, parent, title, _next_sort(db, parent), 1 if b.get("active") is True else 0, json.dumps(data, ensure_ascii=False), user["id"]))
    audit(db, None, user["id"], "lms.add", {"id": nid, "kind": kind}); db.commit()
    return _row(db.execute("SELECT * FROM lms_nodes WHERE id=?", (nid,)).fetchone())


def _descendants(db, nid):
    out, front = [], [nid]
    while front:
        ids = [r["id"] for p in front for r in db.execute("SELECT id FROM lms_nodes WHERE parent_id=?", (p,))]
        out += ids; front = ids
    return out


def update(db, user, nid, b):
    r = db.execute("SELECT * FROM lms_nodes WHERE id=?", (nid,)).fetchone()
    if not r:
        raise Err(404, "العنصر غير موجود")
    title, data, active, parent = r["title"], json.loads(r["data"] or "{}"), r["active"], r["parent_id"]
    if "title" in b:
        title = _s(b["title"], 160, "العنوان", True)
    if "data" in b:
        data = validate_data(db, r["kind"], b["data"])
    if "active" in b:
        if not isinstance(b["active"], bool):
            raise Err(422, "active قيمة منطقية")
        active = 1 if b["active"] else 0
    if "parent_id" in b and b["parent_id"] != parent:
        np = b["parent_id"]
        if np is not None and (not isinstance(np, int) or np == nid or np in _descendants(db, nid)):
            raise Err(422, "نقل غير صالح")
        _check_parent(db, r["kind"], np)
        parent = np
        db.execute("UPDATE lms_nodes SET sort=? WHERE id=?", (_next_sort(db, parent), nid))
    db.execute("UPDATE lms_nodes SET title=?,data=?,active=?,parent_id=?,updated=CURRENT_TIMESTAMP WHERE id=?",
               (title, json.dumps(data, ensure_ascii=False), active, parent, nid))
    audit(db, None, user["id"], "lms.edit", {"id": nid}); db.commit()
    return _row(db.execute("SELECT * FROM lms_nodes WHERE id=?", (nid,)).fetchone())


def move(db, user, nid, b):
    """تقديم/تأخير بين الإخوة: dir = up | down."""
    r = db.execute("SELECT * FROM lms_nodes WHERE id=?", (nid,)).fetchone()
    if not r:
        raise Err(404, "العنصر غير موجود")
    if b.get("dir") not in ("up", "down"):
        raise Err(422, "dir: up أو down")
    sibs = [x for x in list_all(db) if x["parent_id"] == r["parent_id"] and x["kind"] == r["kind"]]
    sibs.sort(key=lambda x: (x["sort"], x["id"]))
    i = next(k for k, x in enumerate(sibs) if x["id"] == nid)
    j = i - 1 if b["dir"] == "up" else i + 1
    if 0 <= j < len(sibs):
        sibs[i], sibs[j] = sibs[j], sibs[i]
    for k, x in enumerate(sibs):
        db.execute("UPDATE lms_nodes SET sort=? WHERE id=?", ((k + 1) * 10, x["id"]))
    db.commit()
    return {"ok": True}


def delete(db, user, nid):
    if not db.execute("SELECT 1 FROM lms_nodes WHERE id=?", (nid,)).fetchone():
        raise Err(404, "العنصر غير موجود")
    ids = _descendants(db, nid) + [nid]
    for i in ids:
        db.execute("DELETE FROM lms_nodes WHERE id=?", (i,))
    audit(db, None, user["id"], "lms.delete", {"id": nid, "n": len(ids)}); db.commit()
    return {"deleted": len(ids)}


def import_legacy(db, user, b):
    """ينقل الدورات الـ9 الأصلية (web/src/content.json) إلى النظام. مفاتيح الدروس تبقى كما كانت فيحتفظ المتدربون بتقدمهم.
    يتخطى أي دورة نُقلت من قبل. publish=True ينشرها فورًا (المحتوى نفسه)، وإلا مسودة."""
    pub = b.get("publish") is True
    legacy = json.load(open(os.path.join(ROOT, "web", "src", "content.json"), encoding="utf-8"))["courses"]
    have = {n["data"].get("key") for n in list_all(db) if n["kind"] == "course"}
    added = 0
    for c in legacy:
        if c["id"] in have:
            continue
        cd = validate_data(db, "course", {"desc": c["desc"], "co": c.get("co") or "trade", "level": c.get("level"), "price": c.get("price", 0), "free": c.get("free", False), "key": c["id"], "cert": True})
        cid = ins(db, "INSERT INTO lms_nodes(kind,parent_id,title,sort,active,data,created_by) VALUES('course',NULL,?,?,?,?,?)",
                        (c["title"], _next_sort(db, None), 1 if pub else 0, json.dumps(cd, ensure_ascii=False), user["id"]))
        for k, l in enumerate(c["lessons"], 1):
            ld = validate_data(db, "lesson", {"min": l.get("min", 0), "body": l.get("body", []), "cases": l.get("cases", []), "free": l.get("free", False), "key": l["id"]})
            db.execute("INSERT INTO lms_nodes(kind,parent_id,title,sort,active,data,created_by) VALUES('lesson',?,?,?,?,?,?)",
                       (cid, l["title"], k * 10, 1 if pub else 0, json.dumps(ld, ensure_ascii=False), user["id"]))
        added += 1
    audit(db, None, user["id"], "lms.import", {"courses": added}); db.commit()
    return {"imported": added, "skipped": len(legacy) - added}


PACKS = {"fin1": "finance_level1.json"}


def import_pack(db, user, b):
    """يستورد حزمة دورة جاهزة من server/packs (دورة ← مواضيع ← دروس + اختبار). يتخطى ما نُقل من قبل (بمفتاح الدورة).
    تدخل مسودة لا يراها المتدربون حتى ينشرها المالك، إلا لو publish=True."""
    name = b.get("pack")
    if name not in PACKS:
        raise Err(422, "حزمة غير معروفة")
    pk = json.load(open(os.path.join(os.path.dirname(__file__), "packs", PACKS[name]), encoding="utf-8"))
    if any(n["kind"] == "course" and n["data"].get("key") == pk["key"] for n in list_all(db)):
        return {"imported": 0, "skipped": 1}
    pub = 1 if b.get("publish") is True else 0
    cd = validate_data(db, "course", dict(pk["course"], key=pk["key"]))
    cid = ins(db, "INSERT INTO lms_nodes(kind,parent_id,title,sort,active,data,created_by) VALUES('course',NULL,?,?,?,?,?)",
              (_s(pk["course"]["title"], 160, "العنوان", True), _next_sort(db, None), pub, json.dumps(cd, ensure_ascii=False), user["id"]))
    nl = 0
    for ti, t in enumerate(pk["topics"], 1):
        td = validate_data(db, "topic", {"desc": t.get("desc", "")})
        tid = ins(db, "INSERT INTO lms_nodes(kind,parent_id,title,sort,active,data,created_by) VALUES('topic',?,?,?,?,?,?)",
                  (cid, _s(t["title"], 160, "عنوان الموضوع", True), ti * 10, pub, json.dumps(td, ensure_ascii=False), user["id"]))
        for k, l in enumerate(t["lessons"], 1):
            ld = validate_data(db, "lesson", l)
            db.execute("INSERT INTO lms_nodes(kind,parent_id,title,sort,active,data,created_by) VALUES('lesson',?,?,?,?,?,?)",
                       (tid, _s(l["title"], 160, "عنوان الدرس", True), k * 10, pub, json.dumps(ld, ensure_ascii=False), user["id"]))
            nl += 1
    audit(db, None, user["id"], "lms.pack", {"pack": name, "lessons": nl}); db.commit()
    return {"imported": 1, "skipped": 0, "lessons": nl}
