# -*- coding: utf-8 -*-
"""لوحة فحص يوم تدريبي على الخلفية: تقارن مستندات الشركة الموسومة بالحالة (case) بمهام اليوم، وأثرها في الأستاذ بقيود الحالات.
لا تغيّر أي رقم ولا قيد: تقرأ المستندات والأستاذ كما هي. الحالات ذات assumed تُعلَّم غير معتمدة ولا يُعدّ اجتيازها اعتمادًا لها.
الأرصدة التقييمية (تكلفة المبيعات وحسابات المخزون) تُعرض منفصلة: المتوسط المرجح في الخلفية قد يختلف عن التكلفة الثابتة في نص الحالة."""
import json, os
from decimal import Decimal
from .core import Err
from . import ledger, stock

ROOT = os.path.join(os.path.dirname(__file__), "..")
EPS = Decimal("0.005")


def _days():
    return {d["id"]: d for d in json.load(open(os.path.join(ROOT, "web", "src", "erp_trade.json"), encoding="utf-8"))["days"]}


def _cases(db=None):
    """حالات التجارة من الملف، مع اعتماد المالك (الملف + ما سجّله في القاعدة) وتعديلاته المنشورة على القيود."""
    from . import cases_admin
    appr = cases_admin.approved_codes(db) if db is not None else set(json.load(open(os.path.join(ROOT, "engine", "data", "approved_assumed.json"), encoding="utf-8"))["codes"])
    out = {c["code"]: dict(c, approved=c["code"] in appr) for c in json.load(open(os.path.join(ROOT, "engine", "data", "trade_cases.json"), encoding="utf-8"))["cases"]}
    if db is not None:
        for r in db.execute("SELECT code,entries FROM case_overrides WHERE activity='trade' AND active=1"):
            if r["code"] in out:
                out[r["code"]]["entries"] = [[{"account": l["a"], "debit": l["d"], "credit": l["c"]} for l in e] for e in json.loads(r["entries"])]
    return out


def days_list():
    return [{"id": d["id"], "date": d["date"], "title": d["title"], "codes": d["codes"]} for d in _days().values()]


def _expected_net(day, cases):
    net = {}
    for c in day["codes"]:
        for e in cases[c]["entries"]:
            for l in e:
                net[l["account"]] = net.get(l["account"], Decimal(0)) + Decimal(str(l["debit"])) - Decimal(str(l["credit"]))
    return {k: v for k, v in net.items() if v != 0}


def _dec(m):
    return Decimal(m) / ledger.MINOR


def _docs(s, case):
    out = []
    for r in s.db.execute("SELECT id,doc_type,doc_no,doc_date,data FROM documents WHERE company_id=? AND status='submitted' AND case_code=? ORDER BY id", (s.cid, case)):
        d = {"id": r["id"], "type": r["doc_type"], "no": r["doc_no"], "date": r["doc_date"], "data": json.loads(r["data"])}
        d["lines"] = [{"item": x["code"], "qty": Decimal(x["qty"]) / stock.QM, "rate": _dec(x["unit_minor"]), "wh": x["wc"], "id": x["id"]} for x in s.db.execute(
            """SELECT l.id,i.code,l.qty,l.unit_minor,w.code wc FROM doc_lines l JOIN items i ON i.company_id=l.company_id AND i.id=l.item_id LEFT JOIN warehouses w ON w.company_id=l.company_id AND w.id=l.warehouse_id
            WHERE l.company_id=? AND l.doc_id=? ORDER BY l.line_no""", (s.cid, r["id"]))]
        a = s.db.execute("SELECT x.gross,p.code FROM doc_amounts x JOIN parties p ON p.company_id=x.company_id AND p.id=x.party_id WHERE x.company_id=? AND x.doc_id=?", (s.cid, r["id"])).fetchone()
        d["gross"], d["party"] = (_dec(a["gross"]), a["code"]) if a else (None, None)
        d["alloc"] = [dict(x) for x in s.db.execute("SELECT invoice_doc_id,amount FROM payment_allocations WHERE company_id=? AND payment_doc_id=?", (s.cid, r["id"]))]
        out.append(d)
    return out


def _compare(t, d, day, paid_by):
    m = []
    if d["date"] != day["date"]:
        m.append(f"تاريخ المستند {d['date']} وتاريخ الحالة {day['date']}.")
    if t.get("party") and d["party"] != t["party"]:
        m.append(f"الطرف غير صحيح: اخترت «{d['party']}» والمطلوب «{t['party']}».")
    if t.get("wh") and any(l["wh"] != t["wh"] for l in d["lines"]):
        m.append(f"المستودع غير صحيح، المطلوب «{t['wh']}».")
    if t.get("items") is not None and d["type"] != "stock-transfer":
        a = sorted(t["items"], key=lambda x: x["item"]); b = sorted(d["lines"], key=lambda x: x["item"])
        if len(a) != len(b):
            m.append(f"عدد الأصناف {len(b)} والمطلوب {len(a)}.")
        else:
            for x, y in zip(a, b):
                if x["item"] != y["item"]:
                    m.append(f"الصنف غير صحيح: «{y['item']}» بدل «{x['item']}».")
                else:
                    if y["qty"] != Decimal(str(x["qty"])):
                        m.append(f"كمية «{x['item']}» {y['qty']} والمطلوب {x['qty']}.")
                    if "rate" in x and abs(y["rate"] - Decimal(str(x["rate"]))) > EPS:
                        m.append(f"سعر «{x['item']}» {y['rate']} والمطلوب {x['rate']}.")
    if d["type"] in ("sales-invoice", "purchase-invoice") and t.get("mode") in ("cash", "bank"):
        vs = [v for v in paid_by.get(d["id"], []) if v["method"] == t["mode"]]
        if not vs or sum(v["amount"] for v in vs) != d["gross"]:
            m.append("طريقة الدفع غير صحيحة: المطلوب " + {"cash": "نقدي", "bank": "بنك"}[t["mode"]] + " بسند مرتبط بقيمة الفاتورة.")
    if d["type"] in ("payment-in", "payment-out"):
        if t.get("mode") and d["data"].get("method") != t["mode"]:
            m.append("طريقة الدفع غير صحيحة: المطلوب " + {"cash": "نقدي", "bank": "بنك"}.get(t["mode"], t["mode"]) + ".")
        if t.get("amount") is not None and abs(d["gross"] - Decimal(str(t["amount"]))) > EPS:
            m.append(f"مبلغ السند {d['gross']} والمطلوب {t['amount']}.")
        if t.get("ref") and not d["alloc"]:
            m.append("لم تربط السند بفاتورة، فيبقى رصيد الفاتورة مفتوحًا.")
    if d["type"] == "stock-transfer":
        ls = d["data"].get("lines", [])
        if t.get("from") and any(l.get("from") != t["from"] for l in ls):
            m.append("مستودع المصدر غير صحيح.")
        if t.get("to") and any(l.get("to") != t["to"] for l in ls):
            m.append("مستودع الوجهة غير صحيح.")
        if t.get("items") is not None:
            a = sorted((x["item"], Decimal(str(x["qty"]))) for x in t["items"]); b = sorted((l.get("item"), Decimal(str(l.get("qty")))) for l in ls)
            if a != b:
                m.append("أصناف أو كميات التحويل لا تطابق المطلوب.")
    return m


TASK_DOC = {"sales-order": ("sales-order",), "sales-invoice": ("sales-invoice",), "purchase-order": ("purchase-order",), "purchase-invoice": ("purchase-invoice",), "stock-transfer": ("stock-transfer",)}


def check_day(s, day_id):
    days, cases = _days(), _cases(s.db)
    day = days.get(day_id)
    if not day:
        from . import days_admin
        day = days_admin.get(s.db, day_id)
        if day:                                    # يوم أنشأه المالك: حالاته المخصصة وقيوده الخاصة تُضاف لقاموس الحالات
            act = day.get("activity", "trade")
            if act == "trade":
                cases = dict(cases)
            else:                                  # نشاط آخر: حالاته الثابتة من web/data.json (قيود يومية فقط)
                from . import cases_admin
                cases = {code: {"entries": [[{"account": l["a"], "debit": l["d"], "credit": l["c"]} for l in e] for e in c["entries"]]} for code, c in cases_admin.static_cases()[act].items()}
            for r in s.db.execute("SELECT code,entries FROM custom_cases WHERE activity=?", (act,)):
                cases[r["code"]] = {"entries": [[{"account": l["a"], "debit": l["d"], "credit": l["c"]} for l in e] for e in json.loads(r["entries"])]}
            day = dict(day, codes=list(day["codes"]))
            for i, e in enumerate(day["own"]):
                cases[f"OWN-{i}"] = {"entries": [[{"account": l["a"], "debit": l["d"], "credit": l["c"]} for l in e]]}; day["codes"].append(f"OWN-{i}")
    if not day:
        raise Err(404, "اليوم غير موجود")
    docs = _docs(s, day_id)
    paid_by = {}
    for v in docs:
        if v["type"] in ("payment-in", "payment-out"):
            for a in v["alloc"]:
                paid_by.setdefault(a["invoice_doc_id"], []).append({"method": v["data"].get("method"), "amount": _dec(a["amount"])})
    jvs = s.db.execute("SELECT id,entry_date FROM journal_entries WHERE company_id=? AND case_code=? AND source_type='manual' AND status='posted'", (s.cid, day_id)).fetchall()
    tasks = []
    for t in day["tasks"]:
        typ = t["type"]
        if typ == "journal-entry":
            tasks.append({"type": typ, "optional": bool(t.get("opt")), "ok": any(j["entry_date"] == day["date"] for j in jvs) if jvs else False,
                          "msgs": [] if any(j["entry_date"] == day["date"] for j in jvs) else (["لم تُنشأ بعد."] if not jvs else [f"تاريخ القيد لا يطابق تاريخ الحالة {day['date']}."])})
            continue
        types = ("payment-in",) if typ == "payment-entry" and t.get("dir") == "receive" else ("payment-out",) if typ == "payment-entry" else TASK_DOC[typ]
        c = [d for d in docs if d["type"] in types]
        if not c:
            tasks.append({"type": typ, "optional": bool(t.get("opt")), "ok": False, "msgs": ["لم تُنشأ بعد."]}); continue
        best = min(((_compare(t, d, day, paid_by), d) for d in c), key=lambda x: len(x[0]))
        tasks.append({"type": typ, "optional": bool(t.get("opt")), "ok": not best[0], "msgs": best[0], "doc": best[1]["no"]})
    # الأثر في الأستاذ: قيود الحالة المرحّلة غير الملغاة
    net = {}
    for r in s.db.execute("""SELECT l.account_code a,SUM(l.debit-l.credit) v FROM journal_lines l JOIN journal_entries e ON e.id=l.entry_id
        WHERE l.company_id=? AND e.case_code=? AND e.status='posted' AND e.reverses_id IS NULL GROUP BY l.account_code""", (s.cid, day_id)):
        if r["v"]:
            net[r["a"]] = _dec(r["v"])
    exp = _expected_net(day, cases)
    val_accts = {r[0] for r in s.db.execute("SELECT account_code FROM account_roles WHERE company_id=? AND role='cogs'", (s.cid,))} | {r[0] for r in s.db.execute("SELECT stock_account FROM warehouses WHERE company_id=? AND stock_account IS NOT NULL", (s.cid,))}
    gl_msgs, val_diffs = [], []
    for k in sorted(set(exp) | set(net)):
        e, g = exp.get(k, Decimal(0)), net.get(k, Decimal(0))
        if abs(e - g) <= EPS:
            continue
        if k in val_accts:
            val_diffs.append({"account": k, "expected_case": str(e), "backend": str(g), "diff": str(g - e)})
        elif not e:
            gl_msgs.append(f"أثر غير متوقع على {k}.")
        elif not g:
            gl_msgs.append(f"ينقص أثر على {k}.")
        elif e * g < 0:
            gl_msgs.append(f"الحساب {k} في الجانب المعاكس.")
        else:
            gl_msgs.append(f"مبلغ الحساب {k} غير صحيح.")
    gl_ok = not gl_msgs
    assumed = [c for c in day["codes"] if cases[c].get("assumed") and not cases[c].get("approved")]
    ok = all(t["ok"] or t["optional"] for t in tasks) and gl_ok
    return {"day": day_id, "date": day["date"], "ok": ok, "tasks": tasks, "gl_ok": gl_ok, "gl_messages": gl_msgs,
            "valuation_differences": val_diffs,
            "valuation_note": "المتوسط المرجح في الخلفية قد يختلف عن التكلفة الثابتة في نص الحالة؛ هذه الأرصدة لا تُحتسب خطأً من المتدرب وتنتظر اعتماد أساس التقييم." if val_diffs else None,
            "unapproved_case_codes": assumed, "approved": not assumed}
