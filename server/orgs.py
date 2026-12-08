"""الجهات المتعاقدة (جامعة، شركة): مقاعد، نطاق دورات، مسؤول جهة يضيف متدربيه ويتابعهم.
الجدولان يُقرآن بصلاحية رفيعة داخل الخادم بعد التحقق من الهوية والدور، ولا يصلهما غير ذلك (RLS)."""
import json, re, time
from contextlib import contextmanager
from .core import Err, ins, is_admin
from . import lms, emailv

EMAIL = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")
DOMAIN = re.compile(r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?\.[a-z]{2,}$")


@contextmanager
def elevated(db, u):
    db.set_context(user_id=u["id"], admin=True)
    try:
        yield
    finally:
        db.set_context(user_id=u["id"])


def _today():
    return time.strftime("%Y-%m-%d")


def _valid(o):
    return bool(o["active"]) and (not o["until"] or str(o["until"]) >= _today())


def _used(db, oid):
    return db.execute("SELECT COUNT(*) FROM org_members WHERE org_id=? AND role='member' AND removed=0", (oid,)).fetchone()[0]


# ---------- العضوية والصلاحية ----------
def memberships(db, u):
    """جهات المستخدم السارية (بالبريد المدعوّ أو بنطاق الانضمام التلقائي)."""
    em = (u.get("email") or "").strip().lower()
    dom = em.split("@")[-1]
    if not emailv.is_verified(db, u):
        return []                                     # الانضمام والصلاحية بالبريد يتطلبان بريدًا مؤكَّدًا
    with elevated(db, u):
        db.commit(); db.begin()                    # فحص المقاعد والإدراج معاملة واحدة فلا يتجاوز الانضمام التلقائي المتزامن الحد
        try:
            db.execute("UPDATE org_members SET user_id=? WHERE lower(email)=? AND user_id IS NULL", (u["id"], em))
            for o in db.execute("SELECT * FROM orgs WHERE auto_join=1 AND active=1 AND lower(domain)=?", (dom,)).fetchall():
                if _valid(o) and not db.execute("SELECT 1 FROM org_members WHERE org_id=? AND lower(email)=?", (o["id"], em)).fetchone() and _used(db, o["id"]) < o["seats"]:
                    db.execute("INSERT INTO org_members(org_id,email,user_id,role) VALUES(?,?,?,'member')", (o["id"], em, u["id"]))
            db.commit()
        except Exception:
            db.rollback(); raise
        rows = db.execute("SELECT o.*,m.role AS mrole FROM orgs o JOIN org_members m ON m.org_id=o.id WHERE lower(m.email)=? AND m.removed=0 ORDER BY o.id", (em,)).fetchall()
    return [dict(r) for r in rows if _valid(r)]


def scope(db, u):
    """None = لا جهة. "ALL" = كل المحتوى المدفوع. وإلا مجموعة أرقام دورات."""
    ms = memberships(db, u)
    if not ms:
        return None
    nodes = lms.list_public(db)
    out = set()
    for o in ms:
        sc = json.loads(o["scope"] or "[]")
        if not sc:
            return "ALL"
        for n in nodes:
            if n["kind"] == "course" and (n["id"] in sc or n["parent_id"] in sc):
                out.add(n["id"])
    return out


# ---------- إدارة المالك ----------
def _clean(db, b, creating):
    name = str((b.get("name") if "name" in b or creating else "") or "").strip()
    if creating and not name:
        raise Err(422, "اسم الجهة مطلوب")
    r = {}
    if name:
        r["name"] = name[:120]
    if "domain" in b or creating:
        d = str(b.get("domain") or "").strip().lower().lstrip("@")
        if d and not DOMAIN.match(d):
            raise Err(422, "نطاق البريد غير صالح (مثل uni.edu.sa)")
        r["domain"] = d or None
    if "seats" in b or creating:
        try:
            sv = int(b.get("seats") or 0)
        except (TypeError, ValueError):
            raise Err(422, "عدد المقاعد غير صالح")
        if not 0 <= sv <= 100000:
            raise Err(422, "عدد المقاعد من 0 إلى 100000")
        r["seats"] = sv
    if "until" in b or creating:
        u_ = str(b.get("until") or "").strip() or None
        if u_ and not re.match(r"^\d{4}-\d{2}-\d{2}$", u_):
            raise Err(422, "تاريخ الانتهاء بصيغة YYYY-MM-DD")
        r["until"] = u_
    if "auto_join" in b or creating:
        r["auto_join"] = 1 if b.get("auto_join") else 0
    if "active" in b or creating:
        r["active"] = 0 if b.get("active") is False else 1
    if "scope" in b or creating:
        sc = b.get("scope") or []
        if not isinstance(sc, list) or any(not isinstance(x, int) for x in sc):
            raise Err(422, "نطاق الدورات غير صالح")
        ok = {n["id"] for n in lms.list_all(db) if n["kind"] in ("section", "course")}
        if any(x not in ok for x in sc):
            raise Err(422, "قسم أو دورة غير موجودة في النطاق")
        r["scope"] = json.dumps(sorted(set(sc)))
    if r.get("auto_join") and not r.get("domain") and creating:
        raise Err(422, "الانضمام التلقائي يحتاج نطاق بريد")
    return r


def _set_admins(db, oid, emails):
    want = []
    for e in emails or []:
        e = str(e).strip().lower()
        if not EMAIL.match(e):
            raise Err(422, "بريد مسؤول غير صالح: " + e)
        want.append(e)
    have = {r["email"].lower(): r for r in db.execute("SELECT * FROM org_members WHERE org_id=? AND role='admin'", (oid,)).fetchall()}
    for e in have:
        if e not in want:
            db.execute("DELETE FROM org_members WHERE id=?", (have[e]["id"],))
    for e in want:
        if e in have:
            continue
        old = db.execute("SELECT id FROM org_members WHERE org_id=? AND lower(email)=?", (oid, e)).fetchone()
        uid = db.execute("SELECT id FROM users WHERE lower(email)=?", (e,)).fetchone()
        if old:
            db.execute("UPDATE org_members SET role='admin',removed=0 WHERE id=?", (old["id"],))
        else:
            db.execute("INSERT INTO org_members(org_id,email,user_id,role) VALUES(?,?,?,'admin')", (oid, e, uid["id"] if uid else None))


def _out(db, o):
    admins = [r["email"] for r in db.execute("SELECT email FROM org_members WHERE org_id=? AND role='admin' ORDER BY id", (o["id"],)).fetchall()]
    return {"id": o["id"], "name": o["name"], "domain": o["domain"] or "", "seats": o["seats"], "used": _used(db, o["id"]), "until": o["until"] or "",
            "auto_join": bool(o["auto_join"]), "scope": json.loads(o["scope"] or "[]"), "active": bool(o["active"]), "admins": admins, "valid": _valid(o)}


def list_all(db, u):
    with elevated(db, u):
        return {"orgs": [_out(db, o) for o in db.execute("SELECT * FROM orgs ORDER BY id DESC").fetchall()]}


def create(db, u, b):
    with elevated(db, u):
        r = _clean(db, b, True)
        cols = list(r)
        oid = ins(db, "INSERT INTO orgs(%s) VALUES(%s)" % (",".join(cols), ",".join("?" * len(cols))), tuple(r[c] for c in cols))
        _set_admins(db, oid, b.get("admins"))
        db.commit()
        return _out(db, db.execute("SELECT * FROM orgs WHERE id=?", (oid,)).fetchone())


def update(db, u, oid, b):
    with elevated(db, u):
        if not db.execute("SELECT 1 FROM orgs WHERE id=?", (oid,)).fetchone():
            raise Err(404, "الجهة غير موجودة")
        r = _clean(db, b, False)
        if r:
            db.execute("UPDATE orgs SET %s WHERE id=?" % ",".join(k + "=?" for k in r), tuple(r.values()) + (oid,))
        if "admins" in b:
            _set_admins(db, oid, b.get("admins"))
        db.commit()
        return _out(db, db.execute("SELECT * FROM orgs WHERE id=?", (oid,)).fetchone())


def delete(db, u, oid):
    with elevated(db, u):
        db.execute("DELETE FROM org_members WHERE org_id=?", (oid,))
        db.execute("DELETE FROM orgs WHERE id=?", (oid,))
        db.commit()
    return {"ok": True}


# ---------- لوحة مسؤول الجهة ----------
def _org_for_admin(db, u, oid):
    """الجهة إذا كان المستخدم مدير المنصة أو مسؤولًا عنها (ساريةً)."""
    o = db.execute("SELECT * FROM orgs WHERE id=?", (oid,)).fetchone()
    if not o:
        raise Err(404, "الجهة غير موجودة")
    if is_admin(u):
        return o
    em = (u.get("email") or "").strip().lower()
    if not emailv.is_verified(db, u):
        raise Err(403, "أكّد بريدك أولًا لتدخل لوحة الجهة")
    if not db.execute("SELECT 1 FROM org_members WHERE org_id=? AND lower(email)=? AND role='admin'", (oid, em)).fetchone():
        raise Err(403, "هذه اللوحة لمسؤول الجهة فقط")
    if not _valid(o):
        raise Err(403, "اشتراك الجهة غير ساري")
    return o


def my_orgs(db, u):
    em = (u.get("email") or "").strip().lower()
    if not emailv.is_verified(db, u):
        return {"orgs": []}
    with elevated(db, u):
        rows = db.execute("SELECT o.* FROM orgs o JOIN org_members m ON m.org_id=o.id WHERE lower(m.email)=? AND m.role='admin' ORDER BY o.id", (em,)).fetchall()
        return {"orgs": [_out(db, o) for o in rows]}


def members(db, u, oid):
    with elevated(db, u):
        o = _org_for_admin(db, u, oid)
        rows = db.execute("""SELECT m.id,m.email,m.role,m.added,u.id AS uid,u.name,t.data,t.updated FROM org_members m LEFT JOIN users u ON lower(u.email)=lower(m.email)
                             LEFT JOIN trainee_progress t ON t.user_id=u.id WHERE m.org_id=? AND m.removed=0 ORDER BY m.role,m.id""", (oid,)).fetchall()
        out = []
        for r in rows:
            d = json.loads(r["data"]) if r["data"] else {}
            passed = certs = 0
            if r["uid"]:
                passed = db.execute("SELECT COUNT(DISTINCT node_id) FROM quiz_attempts WHERE user_id=? AND passed=1", (r["uid"],)).fetchone()[0]
                certs = db.execute("SELECT COUNT(*) FROM certificates WHERE user_id=?", (r["uid"],)).fetchone()[0]
            out.append({"email": r["email"], "role": r["role"], "name": r["name"] or "", "registered": bool(r["uid"]), "added": str(r["added"])[:10], "last": str(r["updated"] or "")[:16],
                        "lessons": len(d.get("lessons") or {}), "quizzes_passed": passed, "certs": certs})
        return {"org": _out(db, o), "members": out}


def add_members(db, u, oid, b):
    raw = (b or {}).get("emails")
    if isinstance(raw, str):
        raw = re.split(r"[\s,;،]+", raw)
    if not isinstance(raw, list) or not raw:
        raise Err(422, "أدخل بريدًا واحدًا على الأقل")
    if len(raw) > 2000:
        raise Err(422, "أقصى عدد في الدفعة الواحدة 2000")
    with elevated(db, u):
        o = _org_for_admin(db, u, oid)
        added, dup, bad, nosl = [], [], [], []
        db.commit(); db.begin()                  # عدّ المقاعد والإدراج في معاملة واحدة
        try:
          for e in raw:
              e = str(e).strip().lower()
              if not e:
                  continue
              if not EMAIL.match(e):
                  bad.append(e); continue
              if o["domain"] and (b or {}).get("domain_only") and e.split("@")[-1] != o["domain"]:
                  bad.append(e); continue
              ex_ = db.execute("SELECT id,removed FROM org_members WHERE org_id=? AND lower(email)=?", (oid, e)).fetchone()
              if ex_ and not ex_["removed"]:
                  dup.append(e); continue
              if _used(db, oid) >= o["seats"]:
                  nosl.append(e); continue
              if ex_:                                   # أُزيل سابقًا: يعيده المسؤول صراحةً
                  db.execute("UPDATE org_members SET removed=0 WHERE id=?", (ex_["id"],)); added.append(e); continue
              uid = db.execute("SELECT id FROM users WHERE lower(email)=?", (e,)).fetchone()
              db.execute("INSERT INTO org_members(org_id,email,user_id,role) VALUES(?,?,?,'member')", (oid, e, uid["id"] if uid else None))
              added.append(e)
          db.commit()
        except Exception:
            db.rollback(); raise
        return {"added": added, "duplicate": dup, "invalid": bad, "no_seats": nosl, "used": _used(db, oid), "seats": o["seats"]}


def remove_member(db, u, oid, email):
    with elevated(db, u):
        _org_for_admin(db, u, oid)
        em = str(email or "").strip().lower()
        r = db.execute("SELECT id,role,removed FROM org_members WHERE org_id=? AND lower(email)=?", (oid, em)).fetchone()
        if not r or r["removed"]:
            raise Err(404, "العضو غير موجود")
        if r["role"] == "admin" and not is_admin(u):
            raise Err(403, "حذف مسؤول الجهة من صلاحية مدير المنصة")
        if r["role"] == "member":                      # علامة إزالة (لا حذف): تمنع عودته بالانضمام التلقائي، ويُعاد بإضافة صريحة
            db.execute("UPDATE org_members SET removed=1 WHERE id=?", (r["id"],))
        else:
            db.execute("DELETE FROM org_members WHERE id=?", (r["id"],))
        db.commit()
    return {"ok": True}
