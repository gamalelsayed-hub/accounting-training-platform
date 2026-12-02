# -*- coding: utf-8 -*-
"""فاحص الحالات التدريبية (للمدرّب): يتحقق من ملف الحالات وينفّذه على شركة تجارية جديدة ويقارن بالمتوقع.
لا يغيّر الملف ولا يعدّل أي رقم؛ يعرض بالعربية ما يرفضه النظام وما يختلف عن قيودك المتوقعة.
التشغيل:  PYTHONPATH=. python3 server/tests/check_cases.py [مسار الملف]     (ATP_TEST_BACKEND=pg لـPostgreSQL)
رمز الخروج 0 عند سلامة كل الحالات، و1 وإلا."""
import json, os, sys
from server import casecheck, core
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app


def run(path=None, quiet=False):
    if path: os.environ["ATP_CASES"] = os.path.abspath(path)          # الخادم يقارن بالملف نفسه الممرَّر
    doc = casecheck.load(path); template = json.load(open(os.path.join(os.path.dirname(core.__file__), "templates", doc.get("template", "trade") + ".json"), encoding="utf-8"))
    out = {"static": casecheck.validate(doc, template), "cases": []}
    if out["static"]:
        return out
    f = dbh.new_target(); app = make_app(f)
    try:
        a = Client(app); a.user("cases@x.com"); cid = a.call("POST", "/api/companies", {"template": doc.get("template", "trade")})[1]["id"]; base = f"/api/companies/{cid}"
        ids = {}
        for c in doc["cases"]:
            ok, msgs = casecheck.run_case(a.call, base, c, ids)
            r = a.call("GET", base + f"/case-check/{c['code']}")[1] if ok else {"ok": False, "diffs": [], "missing_docs": []}
            out["cases"].append({"code": c["code"], "title": c["title"], "executed": ok, "errors": msgs, "check": r})
            if not ok:                                  # الحالات اللاحقة تعتمد غالبًا على ما قبلها: نكمل لنعرض كل ما يمكن عرضه
                continue
        out["statements"] = {k: a.call("GET", base + f"/reports/{k}")[1] for k in ("consistency",)}
        out["consistency_ok"] = out["statements"]["consistency"].get("ok")
        out["consistency_failed"] = [x for x in out["statements"]["consistency"].get("checks", []) if not x.get("ok")]
    finally:
        dbh.drop_target(f, app)
    return out


def main():
    out = run(sys.argv[1] if len(sys.argv) > 1 else None)
    if out["static"]:
        print("مشاكل في ملف الحالات:"); [print(" -", m) for m in out["static"]]; return 1
    bad = 0
    for c in out["cases"]:
        k = c["check"]
        if c["executed"] and k["ok"]:
            print(f"✓ {c['code']}  {c['title']}"); continue
        bad += 1; print(f"✗ {c['code']}  {c['title']}")
        for m in c["errors"]: print("    ", m)
        for d in k.get("diffs", []): print(f"     فرق في {d['account']}: المتوقع {d['expected']} والفعلي {d['actual']} (الفرق {d['diff']})")
        for d in k.get("missing_docs", []): print(f"     مستند ناقص {d['doc_type']}: مطلوب {d['required']} ومنفَّذ {d['done']}")
    print(f"\nنجحت {len(out['cases']) - bad} من {len(out['cases'])}. فحوص الاتساق: {'سليمة' if out.get('consistency_ok') else 'فيها خلل'}")
    for x in out.get("consistency_failed", []): print("   ✗", x.get("name") or x)
    return 1 if bad or not out.get("consistency_ok") else 0


if __name__ == "__main__":
    sys.exit(main())
