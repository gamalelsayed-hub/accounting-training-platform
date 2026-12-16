# -*- coding: utf-8 -*-
"""ربط «استوديو المحاضرات» بالمنصة: /api/studio/v1.
- مفتاح استوديو يُنشئه المدير من لوحة الدورات، يظهر مرة واحدة، ويُحفظ مُجزّأً فقط، ويُلغى في أي وقت.
- المفتاح لا يفتح إلا هذه المسارات: قراءة الدورات ودروسها، وإضافة درس أو تحديثه **مسودة** (النشر يبقى بيد المدير).
- الفيديو لا يُرفع إلى المنصة (الاستضافة المجانية لا تحفظ الملفات): الاستوديو يرفعه إلى يوتيوب «غير مُدرج» ويرسل الرابط."""
import json, re, secrets, hashlib
from .core import Err, ins, audit, is_admin
from . import lms

PREFIX = "atps_"
CAPS = ["lessons", "chapters", "video-url"]
MAX_KEYS = 20


def _h(t):
    return hashlib.sha256(t.encode()).hexdigest()


# ---------------------------------------------------------------- مفاتيح (لوحة المدير)
def _key_row(r):
    return {"id": r["id"], "name": r["name"], "hint": r["hint"], "created": str(r["created"]), "last_used": str(r["last_used"]) if r["last_used"] else None}


def list_keys(db):
    return [_key_row(r) for r in db.execute("SELECT * FROM studio_keys WHERE revoked=0 ORDER BY id")]


def create_key(db, user, b):
    name = lms._s(b.get("name"), 60, "اسم المفتاح") or "استوديو المحاضرات"
    if db.execute("SELECT COUNT(*) FROM studio_keys WHERE revoked=0").fetchone()[0] >= MAX_KEYS:
        raise Err(422, f"حتى {MAX_KEYS} مفتاحًا؛ ألغِ مفتاحًا قديمًا أولًا")
    t = PREFIX + secrets.token_urlsafe(32)
    kid = ins(db, "INSERT INTO studio_keys(token_hash,user_id,name,hint) VALUES(?,?,?,?)", (_h(t), user["id"], name, t[:9] + "…" + t[-4:]))
    audit(db, None, user["id"], "studio.key", {"id": kid}); db.commit()
    r = _key_row(db.execute("SELECT * FROM studio_keys WHERE id=?", (kid,)).fetchone())
    r["token"] = t                                   # يظهر مرة واحدة فقط
    return r


def revoke_key(db, user, kid):
    if not db.execute("SELECT 1 FROM studio_keys WHERE id=? AND revoked=0", (kid,)).fetchone():
        raise Err(404, "المفتاح غير موجود")
    db.execute("UPDATE studio_keys SET revoked=1 WHERE id=?", (kid,))
    audit(db, None, user["id"], "studio.revoke", {"id": kid}); db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- هوية الطلب
def auth(db, tok):
    if not tok or not tok.startswith(PREFIX):
        raise Err(401, "مفتاح الاستوديو مطلوب - أنشئه من لوحة الدورات ثم ألصقه في البرنامج")
    th = _h(tok)
    db.set_context(token_hash=th)
    k = db.execute("SELECT id,user_id FROM studio_keys WHERE token_hash=? AND revoked=0", (th,)).fetchone()
    if not k:
        db.set_context()
        raise Err(401, "مفتاح الاستوديو غير صحيح أو أُلغي")
    db.set_context(user_id=k["user_id"])
    u = db.execute("SELECT id,email,name,role FROM users WHERE id=?", (k["user_id"],)).fetchone()
    if not u or not is_admin(dict(u)):
        db.set_context()
        raise Err(403, "صاحب المفتاح لم يعد مدير المنصة")
    db.set_context(user_id=u["id"], admin=True)
    db.execute("UPDATE studio_keys SET last_used=CURRENT_TIMESTAMP WHERE id=?", (k["id"],)); db.commit()
    return dict(u)


# ---------------------------------------------------------------- القراءة
def me(db, u):
    return {"id": str(u["id"]), "name": u["name"], "platform": "جمال إتقان", "capabilities": CAPS}


def _nodes(db):
    return lms.list_all(db)


def _course(nodes, cid):
    c = next((n for n in nodes if str(n["id"]) == str(cid) and n["kind"] == "course"), None)
    if not c:
        raise Err(404, "الدورة غير موجودة")
    return c


def _lessons_of(nodes, c):
    """دروس الدورة بترتيب العرض: المباشرة ثم دروس كل موضوع بترتيبه."""
    key = lambda n: (n["sort"], n["id"])
    direct = sorted((n for n in nodes if n["parent_id"] == c["id"] and n["kind"] == "lesson"), key=key)
    out = [(None, n) for n in direct]
    for t in sorted((n for n in nodes if n["parent_id"] == c["id"] and n["kind"] == "topic"), key=key):
        out += [(t, n) for n in sorted((n for n in nodes if n["parent_id"] == t["id"] and n["kind"] == "lesson"), key=key)]
    return out


def courses(db, page=1):
    nodes = _nodes(db)
    cs = sorted((n for n in nodes if n["kind"] == "course"), key=lambda n: (n["sort"], n["id"]))
    per = 50; page = max(1, page)
    chunk = cs[(page - 1) * per: page * per]
    items = [{"id": str(c["id"]), "title": c["title"], "status": "published" if c["active"] else "draft", "lessonsCount": len(_lessons_of(nodes, c)),
              "topics": [{"id": str(t["id"]), "title": t["title"]} for t in sorted((n for n in nodes if n["parent_id"] == c["id"] and n["kind"] == "topic"), key=lambda n: (n["sort"], n["id"]))]}
             for c in chunk]
    return {"items": items, "next": page + 1 if len(cs) > page * per else None}


def _lesson_out(t, n, pos=None):
    d = n["data"]
    r = {"id": str(n["id"]), "title": n["title"], "status": "published" if n["active"] else "draft", "hasVideo": bool(d.get("video")),
         "videoUrl": d.get("video") or "", "topicId": str(t["id"]) if t else None}
    if pos is not None:
        r["position"] = pos
    return r


def lessons(db, cid):
    nodes = _nodes(db)
    return {"items": [_lesson_out(t, n, i) for i, (t, n) in enumerate(_lessons_of(nodes, _course(nodes, cid)), 1)]}


# ---------------------------------------------------------------- الكتابة (مسودة دائمًا)
def _ts(sec):
    sec = int(max(0, sec)); h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _num(v, what):
    if v in (None, ""):
        return 0.0
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise Err(422, f"{what}: رقم")
    return float(v)


def lesson_data(b, old=None):
    """يحوّل بيانات الاستوديو إلى بيانات درس المنصة. الحقول التي يضبطها المدير (الحالات، الاختبار، المجانية، المفتاح...) تبقى كما هي عند التحديث."""
    if b.get("fileId") and not (b.get("videoUrl") or b.get("youtubeUrl")):
        raise Err(422, "المنصة لا تستقبل ملفات الفيديو؛ ارفع الفيديو على يوتيوب غير مُدرج ثم أرسل رابطه")
    video = lms._s(b.get("videoUrl") or b.get("youtubeUrl"), 500, "رابط الفيديو")
    if video and not re.match(r"^https://[^\s<>\"']+$", video):
        raise Err(422, "رابط الفيديو يجب أن يبدأ بـ https://")
    paras = [p.strip() for p in re.split(r"\n\s*\n", lms._s(b.get("description"), 20000, "الوصف")) if p.strip()]
    summ = lms._s(b.get("summary"), 3000, "الملخص")
    chs = b.get("chapters") or []
    if not isinstance(chs, list) or len(chs) > 200:
        raise Err(422, "الفصول: حتى 200 فصل")
    ch_txt = []
    for i, c in enumerate(chs, 1):
        if not isinstance(c, dict):
            raise Err(422, f"الفصل {i}: صيغة غير صالحة")
        ch_txt.append(_ts(_num(c.get("t"), f"الفصل {i} الوقت")) + " " + lms._s(c.get("title"), 120, f"الفصل {i} العنوان", True))
    body = ([summ] if summ else []) + paras
    body = [p[:3000] for p in body][:58]
    if ch_txt:
        body.append(("فصول الفيديو: " + " · ".join(ch_txt))[:3000])
    dur = _num(b.get("durationSec"), "المدة")
    d = dict(old or {"free": True, "watch": 0, "cases": [], "unlock_on_pass": True, "key": "studio-" + secrets.token_hex(5)})
    d.update({"video": video, "body": body, "min": min(600, max(1, round(dur / 60))) if dur > 0 else (old or {}).get("min", 0)})
    return d


def _idem(db, k):
    if not k:
        return None
    k = str(k)[:200]
    r = db.execute("SELECT node_id FROM studio_idem WHERE idem=?", (k,)).fetchone()
    return r["node_id"] if r else None


def create_lesson(db, u, cid, b, idem=None):
    nodes = _nodes(db); c = _course(nodes, cid)
    ik = f"c{c['id']}:{idem}" if idem else None
    prev = _idem(db, ik)
    if prev and any(n["id"] == prev for n in nodes):
        n = next(n for n in nodes if n["id"] == prev)
        return dict(_lesson_out(None, n), url=f"#/admin/lms/{prev}", repeated=True)
    parent = c["id"]
    if b.get("topicId") not in (None, ""):
        t = next((n for n in nodes if str(n["id"]) == str(b["topicId"]) and n["kind"] == "topic" and n["parent_id"] == c["id"]), None)
        if not t:
            raise Err(422, "الموضوع ليس داخل هذه الدورة")
        parent = t["id"]
    r = lms.create(db, u, {"kind": "lesson", "parent_id": parent, "title": b.get("title"), "data": lesson_data(b), "active": False})
    if ik:
        db.execute("INSERT INTO studio_idem(idem,node_id) VALUES(?,?)", (ik, r["id"]))
    audit(db, None, u["id"], "studio.lesson", {"id": r["id"], "course": c["id"]}); db.commit()
    return {"id": str(r["id"]), "status": "draft", "url": f"#/admin/lms/{r['id']}"}


def update_lesson(db, u, lid, b):
    n = next((n for n in _nodes(db) if str(n["id"]) == str(lid) and n["kind"] == "lesson"), None)
    if not n:
        raise Err(404, "الدرس غير موجود")
    patch = {"data": lesson_data(b, n["data"]), "active": False}
    if "title" in b:
        patch["title"] = b.get("title")
    r = lms.update(db, u, n["id"], patch)
    audit(db, None, u["id"], "studio.lesson.update", {"id": r["id"]}); db.commit()
    return {"id": str(r["id"]), "status": "draft", "url": f"#/admin/lms/{r['id']}"}
