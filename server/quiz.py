"""اختبارات الدورات على الخادم: السحب العشوائي والتصحيح والمحاولات والمدة والشهادات والباقات.
المتصفح لا يرى الإجابات الصحيحة قبل التسليم، ولا يحسب الدرجة."""
import json, random, secrets, time
from . import lms, cases_admin, orgs, emailv
from .core import Err, ins, is_admin

EPS = 0.005
GRACE = 15          # ثوانٍ سماحًا لزمن الشبكة


# ---------- الباقة ----------
def entitled(db, u):
    if not u:
        return False
    if is_admin(u):
        return True
    r = db.execute("SELECT plan,until FROM user_plans WHERE user_id=?", (u["id"],)).fetchone()
    if not r or r["plan"] != "pro":
        return False
    return not r["until"] or str(r["until"]) >= time.strftime("%Y-%m-%d")


def plan_of(db, u):
    return "pro" if entitled(db, u) else "free"


def set_plan(db, admin, uid, b):
    plan = (b or {}).get("plan")
    until = (b or {}).get("until") or None
    if plan not in ("free", "pro"):
        raise Err(422, "الباقة: free أو pro")
    if until and (len(str(until)) != 10 or str(until)[4] != "-"):
        raise Err(422, "تاريخ الانتهاء بصيغة YYYY-MM-DD")
    if not db.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
        raise Err(404, "المستخدم غير موجود")
    if db.execute("SELECT 1 FROM user_plans WHERE user_id=?", (uid,)).fetchone():
        db.execute("UPDATE user_plans SET plan=?,until=?,updated=CURRENT_TIMESTAMP WHERE user_id=?", (plan, until, uid))
    else:
        db.execute("INSERT INTO user_plans(user_id,plan,until) VALUES(?,?,?)", (uid, plan, until))
    db.commit()
    return {"ok": True}


# ---------- التصحيح ----------
def _net(lines):
    m = {}
    for l in lines:
        m[l["a"]] = m.get(l["a"], 0) + l["d"] - l["c"]
    return {k: v for k, v in m.items() if abs(v) >= EPS}


def _same(a, b):
    return all(abs(a.get(k, 0) - b.get(k, 0)) <= EPS for k in set(a) | set(b))


def _flat(entries):
    return [l for e in entries for l in e]


def _num(x):
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def grade_entry(q, rows):
    lines = []
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict) and r.get("a"):
            lines.append({"a": str(r["a"]), "d": _num(r.get("d")), "c": _num(r.get("c"))})
    lines = [l for l in lines if l["d"] or l["c"]]
    if q.get("no_entry"):
        return not lines
    if not lines:
        return False
    if abs(sum(l["d"] for l in lines) - sum(l["c"] for l in lines)) > EPS:
        return False
    sub = _net(lines)
    if _same(sub, _net([{"a": l["a"], "d": _num(l.get("d")), "c": _num(l.get("c"))} for l in _flat(q["entries"])])):
        return True
    return any(_same(sub, _net([{"a": l["a"], "d": _num(l.get("d")), "c": _num(l.get("c"))} for l in _flat(v)])) for v in q.get("variants") or [])


def grade(q, a):
    if q["t"] == "mcq":
        return isinstance(a, list) and sorted(set(a)) == sorted(q["ans"]) and len(a) == len(set(a))
    if q["t"] == "tf":
        return a is q["ans"]
    return grade_entry(q, a)


def solution(q):
    if q["t"] == "mcq":
        return "، ".join(q["opts"][i] for i in q["ans"])
    if q["t"] == "tf":
        return "صح" if q["ans"] else "خطأ"
    if q.get("no_entry"):
        return "لا يوجد قيد محاسبي لهذه الحالة."
    ch = cases_admin.charts().get(q.get("co") or "trade", {})
    out = []
    for i, e in enumerate(q["entries"]):
        out.append(("قيد %d: " % (i + 1) if len(q["entries"]) > 1 else "") + "، ".join(
            ("مدين " if _num(l.get("d")) else "دائن ") + ch.get(l["a"], l["a"]) + " " + ("%g" % (_num(l.get("d")) or _num(l.get("c")))) for l in e))
    return "\n".join(out)


# ---------- بناء الأسئلة ----------
def _case(db, co, code):
    r = db.execute("SELECT * FROM case_overrides WHERE activity=? AND code=? AND active=1", (co, code)).fetchone()
    if r:
        return {"situation": r["situation"], "entries": json.loads(r["entries"]), "variants": [], "no_entry": False, "explanation": r["explanation"]}
    r = db.execute("SELECT * FROM custom_cases WHERE activity=? AND code=? AND active=1", (co, code)).fetchone()
    if r:
        return {"situation": r["situation"], "entries": json.loads(r["entries"]), "variants": [], "no_entry": False, "explanation": r["explanation"]}
    c = cases_admin.static_cases().get(co, {}).get(code)
    if c:
        return {"situation": c["situation"], "entries": c["entries"], "variants": c.get("variants") or [], "no_entry": bool(c.get("no_entry")), "explanation": c.get("explanation", "")}
    return None


def _resolve(db, q):
    if q["t"] != "case":
        return dict(q)
    c = _case(db, q["co"], q["code"])
    if not c:
        return None
    return {"t": "entry", "co": q["co"], "q": c["situation"], "entries": c["entries"], "variants": c["variants"], "no_entry": c["no_entry"], "why": q.get("why") or c["explanation"]}


def _view(q):
    """ما يُرسل للمتصفح: بلا إجابات ولا شرح."""
    if q["t"] == "mcq":
        return {"t": "mcq", "q": q["q"], "opts": [q["opts"][i] for i in q["perm"]], "multi": len(q["ans"]) > 1}
    if q["t"] == "tf":
        return {"t": "tf", "q": q["q"]}
    return {"t": "entry", "co": q.get("co") or "trade", "q": q["q"], "no_entry": bool(q.get("no_entry"))}


# ---------- الوصول ----------
def _nodes(db, u):
    return {n["id"]: n for n in lms.list_public(db)}


def _course_of(by, n):
    while n and n["kind"] != "course":
        n = by.get(n["parent_id"])
    return n


def _course_ok(c, ent, org):
    return ent or org == "ALL" or (isinstance(org, set) and c["id"] in org)


def _gate(db, u, by, n):
    if entitled(db, u):
        return
    org = orgs.scope(db, u)
    if n["kind"] == "section":
        if any(not c["data"].get("free") and not _course_ok(c, False, org) for c in by.values() if c["kind"] == "course" and c["parent_id"] == n["id"]):
            raise Err(403, "هذا الاختبار ضمن محتوى للمشتركين")
        return
    c = _course_of(by, n)
    if c and not (c["data"].get("free") or n["data"].get("free") or _course_ok(c, False, org)):
        raise Err(403, "هذا الاختبار ضمن محتوى للمشتركين")


def _find(db, u, nid):
    by = _nodes(db, u)
    n = by.get(nid)
    ex = n and (n["data"] or {}).get("exam")
    if not n or not ex or not ex.get("on"):
        raise Err(404, "لا يوجد اختبار هنا")
    _gate(db, u, by, n)
    return n, ex, by


def _stat(db, uid, nid):
    rows = db.execute("SELECT finished,score,passed,ended FROM quiz_attempts WHERE user_id=? AND node_id=?", (uid, nid)).fetchall()
    fin = [r for r in rows if r["finished"]]
    return {"att": len(rows), "best": max([r["score"] for r in fin] or [0]), "pass": any(r["passed"] for r in fin),
            "date": max([str(r["ended"] or "")[:10] for r in fin] or [""])}


def status(db, u, nid):
    n, ex, _ = _find(db, u, nid)
    s = _stat(db, u["id"], nid)
    s["left"] = (max(0, ex["attempts"] - s["att"]) if ex.get("attempts") else None)
    return s


def all_stats(db, uid):
    out = {}
    for r in db.execute("SELECT node_id,finished,score,passed,ended FROM quiz_attempts WHERE user_id=?", (uid,)).fetchall():
        o = out.setdefault("q%d" % r["node_id"], {"att": 0, "best": 0, "pass": False, "date": ""})
        o["att"] += 1
        if r["finished"]:
            o["best"] = max(o["best"], r["score"]); o["pass"] = o["pass"] or bool(r["passed"]); o["date"] = max(o["date"], str(r["ended"] or "")[:10])
    return out


def _load(db, u, aid):
    r = db.execute("SELECT * FROM quiz_attempts WHERE id=? AND user_id=?", (aid, u["id"])).fetchone()
    if not r:
        raise Err(404, "المحاولة غير موجودة")
    return r


def _exam_of(db, u, r):
    by = _nodes(db, u)
    n = by.get(r["node_id"])
    return n, ((n or {}).get("data") or {}).get("exam") or {}


def _deadline(ex, r):
    return r["started"] + ex["time"] * 60 + GRACE if ex.get("time") else None


def start(db, u, nid):
    """بدء محاولة: فحص المحاولة المفتوحة وحد المحاولات وإنشاء الجديدة في معاملة واحدة (تسلسل كتّاب SQLite / SERIALIZABLE مع إعادة المحاولة في PostgreSQL)،
    فلا تُنشأ محاولتان مفتوحتان معًا ولا يُتجاوز الحد بطلبين متزامنين."""
    n, ex, _ = _find(db, u, nid)
    db.commit(); db.begin()
    try:
        op = db.execute("SELECT * FROM quiz_attempts WHERE user_id=? AND node_id=? AND finished=0 ORDER BY id DESC", (u["id"], nid)).fetchone()
        if op:
            dl = _deadline(ex, op)
            if dl and time.time() > dl:
                finish(db, u, op["id"])          # يُنهي المنتهية ويثبّت (commit)
                db.begin()
            else:
                db.commit()
                return _attempt_view(op, ex)
        used = db.execute("SELECT COUNT(*) FROM quiz_attempts WHERE user_id=? AND node_id=?", (u["id"], nid)).fetchone()[0]
        if ex.get("attempts") and used >= ex["attempts"]:
            raise Err(403, "استنفدت محاولات هذا الاختبار")
        pool = [x for x in (_resolve(db, q) for q in ex["questions"]) if x]
        if not pool:
            raise Err(422, "لا أسئلة صالحة في هذا الاختبار")
        if ex.get("shuffle", True):
            random.shuffle(pool)
        pool = pool[:min(ex.get("count") or len(pool), len(pool))]
        for q in pool:
            if q["t"] == "mcq":
                q["perm"] = list(range(len(q["opts"])))
                if ex.get("shuffle", True):
                    random.shuffle(q["perm"])
        aid = ins(db, "INSERT INTO quiz_attempts(user_id,node_id,qs,started) VALUES(?,?,?,?)", (u["id"], nid, json.dumps(pool, ensure_ascii=False), time.time()))
        db.commit()
    except Exception:
        db.rollback(); raise
    return _attempt_view(_load(db, u, aid), ex)


def _attempt_view(r, ex):
    qs = json.loads(r["qs"])
    return {"attempt": r["id"], "questions": [_view(q) for q in qs], "answered": sorted(int(k) for k in json.loads(r["answers"])),
            "seconds_left": max(0, int(r["started"] + ex["time"] * 60 - time.time())) if ex.get("time") else None,
            "show": ex.get("show", "end"), "pass": ex.get("pass", 70), "title": ex.get("title", "")}


def _norm_answer(q, a):
    if q["t"] == "mcq":
        if not isinstance(a, list) or any(not isinstance(i, int) or not 0 <= i < len(q["perm"]) for i in a):
            raise Err(422, "إجابة غير صالحة")
        return sorted({q["perm"][i] for i in a})
    if q["t"] == "tf":
        if not isinstance(a, bool):
            raise Err(422, "إجابة غير صالحة")
        return a
    if not isinstance(a, list) or len(a) > 30:
        raise Err(422, "إجابة غير صالحة")
    return [{"a": str(r.get("a") or "")[:20], "d": _num(r.get("d")), "c": _num(r.get("c"))} for r in a if isinstance(r, dict)]


def answer(db, u, aid, b):
    r = _load(db, u, aid)
    n, ex = _exam_of(db, u, r)
    if r["finished"]:
        raise Err(409, "انتهت هذه المحاولة")
    dl = _deadline(ex, r)
    if dl and time.time() > dl:
        finish(db, u, aid)
        raise Err(409, "انتهى الوقت")
    qs = json.loads(r["qs"]); ans = json.loads(r["answers"])
    i = (b or {}).get("i")
    if not isinstance(i, int) or not 0 <= i < len(qs):
        raise Err(422, "رقم السؤال غير صالح")
    if str(i) in ans:
        raise Err(409, "أُجيب هذا السؤال مسبقًا")
    ans[str(i)] = _norm_answer(qs[i], (b or {}).get("a"))
    db.execute("UPDATE quiz_attempts SET answers=? WHERE id=?", (json.dumps(ans, ensure_ascii=False), aid))
    db.commit()
    if ex.get("show") == "after":
        q = qs[i]
        return {"ok": grade(q, ans[str(i)]), "sol": solution(q), "why": q.get("why", "")}
    return {"recorded": True}


def finish(db, u, aid):
    r = _load(db, u, aid)
    n, ex = _exam_of(db, u, r)
    qs = json.loads(r["qs"]); ans = json.loads(r["answers"])
    if not r["finished"]:
        ok = sum(1 for i, q in enumerate(qs) if str(i) in ans and grade(q, ans[str(i)]))
        sc = round(ok * 100 / len(qs)) if qs else 0
        ps = 1 if sc >= (ex.get("pass") or 0) else 0
        db.execute("UPDATE quiz_attempts SET finished=1,score=?,passed=?,ended=CURRENT_TIMESTAMP WHERE id=?", (sc, ps, aid))
        db.commit()
        r = _load(db, u, aid)
    st = _stat(db, u["id"], r["node_id"])
    out = {"score": r["score"], "pass": bool(r["passed"]), "att": st["att"], "best": st["best"], "passed_ever": st["pass"],
           "left": (max(0, ex["attempts"] - st["att"]) if ex.get("attempts") else None), "kind": (n or {}).get("kind"), "skip": False, "cert": None}
    if r["passed"] and n:
        if n["kind"] in ("course", "section") and n["data"].get("skip"):
            out["skip"] = True
        if n["kind"] in ("course", "section") and n["data"].get("cert", True) is not False:
            if emailv.is_verified(db, u):
                out["cert"] = _issue(db, u, n, r["score"])
            else:
                out["need_verify"] = True
    if ex.get("show", "end") != "never":
        out["review"] = [{"ok": str(i) in ans and grade(q, ans[str(i)]), "sol": solution(q), "why": q.get("why", ""), "answered": str(i) in ans} for i, q in enumerate(qs)]
    return out


# ---------- الشهادات ----------
def _issue(db, u, n, score):
    r = db.execute("SELECT code,score FROM certificates WHERE user_id=? AND node_id=?", (u["id"], n["id"])).fetchone()
    if r:
        if score > r["score"]:
            db.execute("UPDATE certificates SET score=? WHERE code=?", (score, r["code"])); db.commit()
        return r["code"]
    code = "ATP-" + secrets.token_hex(3).upper() + "-" + secrets.token_hex(3).upper()
    db.execute("INSERT INTO certificates(code,user_id,node_id,kind,title,holder,score) VALUES(?,?,?,?,?,?,?)", (code, u["id"], n["id"], n["kind"], n["title"], u["name"], score))
    db.commit()
    return code


def _cert(r):
    return {"code": r["code"], "holder": r["holder"], "title": r["title"], "kind": r["kind"], "score": r["score"], "issued": str(r["issued"])[:10]}


def my_cert(db, u, nid):
    r = db.execute("SELECT * FROM certificates WHERE user_id=? AND node_id=?", (u["id"], nid)).fetchone()
    if not r:
        n = _nodes(db, u).get(nid)
        best = db.execute("SELECT MAX(score) FROM quiz_attempts WHERE user_id=? AND node_id=? AND passed=1", (u["id"], nid)).fetchone()[0]
        if not n or best is None or n["kind"] not in ("course", "section") or n["data"].get("cert", True) is False:
            raise Err(404, "لا توجد شهادة بعد")
        if not emailv.is_verified(db, u):
            raise Err(403, "نجحت في الاختبار. أكّد بريدك الإلكتروني لتصدر شهادتك الموثّقة.")
        _issue(db, u, n, best)
        r = db.execute("SELECT * FROM certificates WHERE user_id=? AND node_id=?", (u["id"], nid)).fetchone()
    return _cert(r)


def verify(db, code):
    db.set_context(admin=True)                        # التحقق العام: قراءة شهادة واحدة بالرقم فقط، دون فتح الجدول لأي مستخدم
    try:
        r = db.execute("SELECT * FROM certificates WHERE code=?", (str(code).strip().upper(),)).fetchone()
    finally:
        db.set_context()
    if not r:
        raise Err(404, "رقم الشهادة غير صحيح")
    return dict(_cert(r), valid=True)


# ---------- المحتوى العام: بلا أسئلة ولا محتوى مقفل ----------
def _san_exam(ex):
    if not ex:
        return ex
    pool = len(ex.get("questions") or [])
    e = {k: v for k, v in ex.items() if k != "questions"}
    e["n"] = pool
    return e


def public_nodes(db, u):
    nodes = json.loads(json.dumps(lms.list_public(db)))
    by = {n["id"]: n for n in nodes}
    ent = entitled(db, u)
    org = orgs.scope(db, u) if u and not ent else None
    passed = set()
    if u:
        passed = {r[0] for r in db.execute("SELECT DISTINCT node_id FROM quiz_attempts WHERE user_id=? AND passed=1", (u["id"],)).fetchall()}
    kids = {}
    for n in nodes:
        kids.setdefault(n["parent_id"], []).append(n)
    for c in [n for n in nodes if n["kind"] == "course"]:
        d = c["data"]; skipped = (c["id"] in passed and d.get("skip")) or (c["parent_id"] in passed and (by.get(c["parent_id"]) or {"data": {}})["data"].get("skip"))
        lessons = []                               # بنفس ترتيب المتصفح: دروس مباشرة ثم المواضيع
        direct = [x for x in kids.get(c["id"], []) if x["kind"] == "lesson"]
        for x in direct:
            lessons.append((x, None))
        for t in [x for x in kids.get(c["id"], []) if x["kind"] == "topic"]:
            for x in [y for y in kids.get(t["id"], []) if y["kind"] == "lesson"]:
                lessons.append((x, t))
        prev_locked = False
        for i, (l, t) in enumerate(lessons):
            lk = ""
            if not _course_ok(c, ent, org) and not (l["data"].get("free") or d.get("free")):
                lk = "plan"
            elif d.get("lock") == "pass" and not skipped and i > 0:
                p, pt = lessons[i - 1]
                pe = p["data"].get("exam")
                need = bool(pe and pe.get("on") and p["data"].get("unlock_on_pass", True) and p["id"] not in passed)
                if pt is not None and not need:
                    last = [y for y in kids.get(pt["id"], []) if y["kind"] == "lesson"][-1]
                    te = pt["data"].get("exam")
                    need = bool(last["id"] == p["id"] and te and te.get("on") and pt["id"] not in passed)
                if need or prev_locked:
                    lk = "seq"
            prev_locked = bool(lk) and lk == "seq"
            if lk:
                dd = l["data"]
                for k in ("video", "body", "cases"):
                    dd.pop(k, None)
                dd["_lk"] = lk
    for n in nodes:
        if (n["data"] or {}).get("exam"):
            n["data"]["exam"] = _san_exam(n["data"]["exam"])
        if not u and n["kind"] == "lesson" and (n["data"] or {}).get("video"):
            n["data"].pop("video"); n["data"]["_vlogin"] = True      # الفيديو للمسجّلين فقط: الزائر لا يصله الرابط أصلًا
    return nodes
