"""تقدّم المتدرب على الخادم: نسخة JSON لكل حساب (دروس، حالات، اختبارات، دورات). الدمج بين الأجهزة يتم في المتصفح، والخادم يخزّن آخر نسخة مدموجة."""
import json
from .core import Err
from . import quiz, orgs

KEYS = ("prog", "lessons", "tests", "nfq", "lms", "erp", "start", "lrm", "rst")   # lrm: شواهد حذف الدروس، rst: وقت آخر تصفير
MAX = 400_000


def _clean(d):
    if not isinstance(d, dict):
        raise Err(422, "صيغة التقدّم غير صالحة")
    out = {k: d[k] for k in KEYS if k in d and isinstance(d[k], (dict, list))}
    if isinstance(out.get("lms"), dict):
        out["lms"] = {k: v for k, v in out["lms"].items() if k != "quiz"}      # نتائج الاختبارات يملكها الخادم فقط
    if len(json.dumps(out, ensure_ascii=False)) > MAX:
        raise Err(413, "حجم التقدّم أكبر من المسموح")
    return out


def get(db, u):
    r = db.execute("SELECT data,updated FROM trainee_progress WHERE user_id=?", (u["id"],)).fetchone()
    data = json.loads(r["data"]) if r else {}
    lm = data.setdefault("lms", {}) if isinstance(data.get("lms", {}), dict) else {}
    lm["quiz"] = quiz.all_stats(db, u["id"])
    lm.setdefault("watch", {}); lm.setdefault("skip", {})
    return {"data": data, "rev": int(data.get("rev", 0) or 0), "updated": r["updated"] if r else None, "exists": bool(r), "plan": quiz.plan_of(db, u), "orgs": [o["name"] for o in orgs.memberships(db, u)]}


def put(db, u, body):
    """حفظ التقدّم بمقارنة-وتبديل: يرفض الحفظ (409) إن كانت للحساب نسخة أحدث على الخادم من التي بنى عليها الجهاز، فلا يطمس جهازٌ عمل جهاز آخر."""
    body = body or {}
    new = _clean(body.get("data"))
    row = db.execute("SELECT data FROM trainee_progress WHERE user_id=?", (u["id"],)).fetchone()
    cur_raw = row["data"] if row else None
    try:
        cur = json.loads(cur_raw) if cur_raw else {}
    except ValueError:
        cur = {}
    rev = int(cur.get("rev", 0)) if isinstance(cur, dict) and str(cur.get("rev", 0)).lstrip("-").isdigit() else 0
    base = body.get("base")
    if base is not None and row and str(base) != str(rev):
        raise Err(409, "للحساب نسخة أحدث على الخادم")
    new["rev"] = rev + 1
    data = json.dumps(new, ensure_ascii=False)
    if row:
        r = db.execute("UPDATE trainee_progress SET data=?,updated=CURRENT_TIMESTAMP WHERE user_id=? AND data=?", (data, u["id"], cur_raw))
        if r.rowcount == 0:
            db.rollback()
            raise Err(409, "للحساب نسخة أحدث على الخادم")
    else:
        try:
            db.execute("INSERT INTO trainee_progress(user_id,data) VALUES(?,?)", (u["id"], data))
        except Exception:
            db.rollback()
            raise Err(409, "للحساب نسخة أحدث على الخادم")
    db.commit()
    return {"ok": True, "rev": rev + 1}


def _count(o):
    return len(o) if isinstance(o, (dict, list)) else 0


def admin_list(db):
    vset = {x["user_id"] for x in db.execute("SELECT user_id FROM email_verified").fetchall()}
    rows = db.execute("SELECT u.id,u.email,u.name,u.created,t.data,t.updated FROM users u LEFT JOIN trainee_progress t ON t.user_id=u.id WHERE u.role='trainee' ORDER BY COALESCE(t.updated,u.created) DESC").fetchall()
    plan = {x["user_id"]: x["plan"] for x in db.execute("SELECT user_id,plan FROM user_plans").fetchall()}
    qp = {}
    for x in db.execute("SELECT user_id,COUNT(DISTINCT node_id) c FROM quiz_attempts WHERE passed=1 GROUP BY user_id").fetchall():
        qp[x["user_id"]] = x["c"]
    out = []
    for r in rows:
        d = json.loads(r["data"]) if r["data"] else {}
        lms = d.get("lms") or {}
        passed = qp.get(r["id"], 0)
        cases = sum(_count((v or {}).get("done")) for v in (d.get("prog") or {}).values() if isinstance(v, dict))
        tests = [t.get("best", 0) for t in (d.get("tests") or {}).values() if isinstance(t, dict)]
        out.append({"id": r["id"], "email": r["email"], "name": r["name"], "joined": str(r["created"])[:10], "last": str(r["updated"] or "")[:16], "plan": plan.get(r["id"], "free"), "verified": r["id"] in vset,
                    "lessons": _count(d.get("lessons")), "cases": cases, "quizzes_passed": passed, "best_test": max(tests) if tests else 0})
    return {"trainees": out}
