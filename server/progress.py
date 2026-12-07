"""تقدّم المتدرب على الخادم: نسخة JSON لكل حساب (دروس، حالات، اختبارات، دورات). الدمج بين الأجهزة يتم في المتصفح، والخادم يخزّن آخر نسخة مدموجة."""
import json
from .core import Err

KEYS = ("prog", "lessons", "tests", "nfq", "lms", "erp", "start")
MAX = 400_000


def _clean(d):
    if not isinstance(d, dict):
        raise Err(422, "صيغة التقدّم غير صالحة")
    out = {k: d[k] for k in KEYS if k in d and isinstance(d[k], (dict, list))}
    if len(json.dumps(out, ensure_ascii=False)) > MAX:
        raise Err(413, "حجم التقدّم أكبر من المسموح")
    return out


def get(db, u):
    r = db.execute("SELECT data,updated FROM trainee_progress WHERE user_id=?", (u["id"],)).fetchone()
    return {"data": json.loads(r["data"]) if r else {}, "updated": r["updated"] if r else None, "exists": bool(r)}


def put(db, u, body):
    data = json.dumps(_clean((body or {}).get("data")), ensure_ascii=False)
    if db.execute("SELECT 1 FROM trainee_progress WHERE user_id=?", (u["id"],)).fetchone():
        db.execute("UPDATE trainee_progress SET data=?,updated=CURRENT_TIMESTAMP WHERE user_id=?", (data, u["id"]))
    else:
        db.execute("INSERT INTO trainee_progress(user_id,data) VALUES(?,?)", (u["id"], data))
    db.commit()
    return {"ok": True}


def _count(o):
    return len(o) if isinstance(o, (dict, list)) else 0


def admin_list(db):
    rows = db.execute("SELECT u.id,u.email,u.name,u.created,t.data,t.updated FROM users u LEFT JOIN trainee_progress t ON t.user_id=u.id WHERE u.role='trainee' ORDER BY COALESCE(t.updated,u.created) DESC").fetchall()
    out = []
    for r in rows:
        d = json.loads(r["data"]) if r["data"] else {}
        lms = d.get("lms") or {}
        quiz = lms.get("quiz") or {}
        passed = sum(1 for v in quiz.values() if isinstance(v, dict) and v.get("pass"))
        cases = sum(_count((v or {}).get("done")) for v in (d.get("prog") or {}).values() if isinstance(v, dict))
        tests = [t.get("best", 0) for t in (d.get("tests") or {}).values() if isinstance(t, dict)]
        out.append({"id": r["id"], "email": r["email"], "name": r["name"], "joined": str(r["created"])[:10], "last": str(r["updated"] or "")[:16],
                    "lessons": _count(d.get("lessons")), "cases": cases, "quizzes_passed": passed, "best_test": max(tests) if tests else 0})
    return {"trainees": out}
