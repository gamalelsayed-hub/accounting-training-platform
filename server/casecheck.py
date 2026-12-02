# -*- coding: utf-8 -*-
"""الحالات التدريبية المفتوحة: ملف cases/trade_cases.json يكتب فيه المدرّب حالاته بنفسه.

الحالة سيناريو كامل بمستندات النظام الحقيقية، لها قيودها المتوقعة، وتبنى بعضها على بعض (مخزون، ذمم...).
هذا الملف لا يعدّل أي حالة ولا أي رقم: يقرأ، ويتحقق، ويقارن، ويعرض الفروق.

- validate(doc, template): فحص ساكن بالعربية (أصناف/أطراف/مستودعات موجودة، القيود المتوقعة متوازنة، الإحالات صحيحة).
- run_case(api, base, case, state): ينفّذ مستندات الحالة عبر واجهة الخادم نفسها (للفاحص والاختبارات)، ويسجل ما رفضه النظام.
- check_case(s, case): يقارن ما رُحِّل فعلًا لهذه الحالة في الشركة بالمتوقع (حساب حساب) وبالمستندات المطلوبة."""
import json, os
from decimal import Decimal
from .core import Err
from . import ledger

ROOT = os.path.join(os.path.dirname(__file__), "..")
PATH = os.path.join(ROOT, "cases", "trade_cases.json")

# نوع الخطوة ← (مسار الخادم، مفتاح الطرف، نوع المستند المخزَّن، مفتاح إحالة السطر، نوع المستند المصدر)
DOCS = {
    "purchase-order":   ("/docs/purchase-orders",  "supplier", "purchase-order",  None, None),
    "receipt":          ("/docs/receipts",         "supplier", "receipt",         "po_line_id", "purchase-order"),
    "purchase-invoice": ("/docs/purchase-invoices", "supplier", "purchase-invoice", "receipt_line_id", "receipt"),
    "payment-out":      ("/docs/payments",         "supplier", "payment-out",     None, None),
    "purchase-return":  ("/docs/purchase-returns", "supplier", "purchase-return", "invoice_line_id", "purchase-invoice"),
    "sales-order":      ("/docs/sales-orders",     "customer", "sales-order",     None, None),
    "delivery":         ("/docs/deliveries",       "customer", "delivery",        "so_line_id", "sales-order"),
    "sales-invoice":    ("/docs/sales-invoices",   "customer", "sales-invoice",   "delivery_line_id", "delivery"),
    "receipt-voucher":  ("/docs/receipt-vouchers", "customer", "payment-in",      None, None),
    "sales-return":     ("/docs/sales-returns",    "customer", "sales-return",    "invoice_line_id", "sales-invoice"),
    "stock-transfer":   ("/stock-entries",         None, "stock-transfer",        None, None),
    "stock-adjustment": ("/stock-entries",         None, "stock-adjustment",      None, None),
    "journal-entry":    ("/journal-entries",       None, None,                    None, None),
}
PAY = ("payment-out", "receipt-voucher")


def load(path=None):
    with open(path or os.environ.get("ATP_CASES") or PATH, encoding="utf-8") as f:
        return json.load(f)


def _num(v):
    return None if v is None else str(v)


def _expected(case):
    """صافي كل حساب (مدين − دائن) بالوحدة الصغرى من القيود المتوقعة التي كتبها المدرّب."""
    net = {}
    for l in case.get("expected", []):
        net[str(l["account"])] = net.get(str(l["account"]), 0) + ledger.to_minor(str(l.get("debit", 0)), "مدين") - ledger.to_minor(str(l.get("credit", 0)), "دائن")
    return {k: v for k, v in net.items() if v != 0}


def required_docs(case):
    """عدد المستندات المطلوبة من كل نوع (يطابق نوع المستند المخزَّن)."""
    out, je = {}, 0
    for st in case.get("steps", []):
        t = DOCS.get(st.get("doc"))
        if not t:
            continue
        if t[2] is None:
            je += 1
        else:
            out[t[2]] = out.get(t[2], 0) + 1
    return out, je


def validate(doc, template):
    """فحص ساكن للملف: يعيد قائمة رسائل عربية (فارغة = سليم). لا يغيّر شيئًا."""
    msgs, seen, refs = [], set(), {}
    m = template["master"]
    items = {i["id"] for i in m["items"]}; whs = {w["id"] for w in m["warehouses"]}
    cus = {c["id"] for c in m["customers"]}; sup = {x["id"] for x in m["suppliers"]}
    accts = set(template["accounts"])
    for c in doc.get("cases", []):
        code = c.get("code")
        if not code or code in seen:
            msgs.append(f"رمز الحالة مفقود أو مكرر: {code}"); continue
        seen.add(code); p = f"الحالة {code}: "
        for k in ("title", "text", "date", "steps"):
            if not c.get(k):
                msgs.append(p + f"الحقل «{k}» مطلوب")
        for i, st in enumerate(c.get("steps", []), 1):
            d = st.get("doc"); q = p + f"الخطوة {i} ({d}): "
            if d not in DOCS:
                msgs.append(q + "نوع المستند غير معروف"); continue
            _, pk, _, lk, src = DOCS[d]
            if st.get("ref"):
                refs[st["ref"]] = d
            party = st.get("party")
            if pk == "supplier" and party and party not in sup: msgs.append(q + f"المورد «{party}» غير موجود")
            if pk == "customer" and party and party not in cus: msgs.append(q + f"العميل «{party}» غير موجود")
            for j, l in enumerate(st.get("lines", []), 1):
                r = q + f"السطر {j}: "
                if l.get("item") and l["item"] not in items: msgs.append(r + f"الصنف «{l['item']}» غير موجود")
                for k in ("warehouse", "from_wh", "to_wh"):
                    if l.get(k) and l[k] not in whs: msgs.append(r + f"المستودع «{l[k]}» غير موجود")
                if l.get("from"):
                    ref = l["from"].split(".")[0]
                    if ref not in refs: msgs.append(r + f"الإحالة «{l['from']}» إلى خطوة غير معرَّفة قبله")
                    elif lk is None or refs[ref] != src: msgs.append(r + f"الإحالة «{l['from']}» لا تناسب هذا النوع (المصدر المتوقع: {src})")
                elif not l.get("item") and d != "journal-entry":
                    msgs.append(r + "حدّد الصنف أو أحِل إلى سطر مستند سابق")
                if d == "journal-entry" and l.get("account") and str(l["account"]) not in accts: msgs.append(r + f"الحساب «{l['account']}» غير موجود")
            for a in st.get("pay", []):
                if a.get("invoice") and a["invoice"] not in refs: msgs.append(q + f"الفاتورة «{a['invoice']}» غير معرَّفة قبل السند")
            if d in PAY and not st.get("pay"): msgs.append(q + "حدّد pay (الفواتير والمبالغ)")
        dr = cr = 0
        for l in c.get("expected", []):
            if str(l.get("account")) not in accts: msgs.append(p + f"حساب القيد المتوقع «{l.get('account')}» غير موجود")
            dr += ledger.to_minor(str(l.get("debit", 0)), "مدين"); cr += ledger.to_minor(str(l.get("credit", 0)), "دائن")
        if dr != cr:
            msgs.append(p + f"القيود المتوقعة غير متوازنة: مدين {ledger.fmt(dr)} ودائن {ledger.fmt(cr)}")
        if not c.get("expected"):
            msgs.append(p + "لا قيود متوقعة")
    return msgs


# ---------- التنفيذ عبر واجهة الخادم ----------
def _body(st, case, ids):
    d = st["doc"]; path, pk, _, lk, src = DOCS[d]
    b = {"date": st.get("date") or case["date"], "case": case["code"]}
    if st.get("memo"): b["memo"] = st["memo"]
    if st.get("tax_code"): b["tax_code"] = st["tax_code"]
    if st.get("party") and pk: b[pk] = st["party"]
    if d == "stock-transfer":
        b["type"] = "transfer"; b["lines"] = [{"item": l["item"], "qty": _num(l["qty"]), "from": l["from_wh"], "to": l["to_wh"]} for l in st["lines"]]
    elif d == "stock-adjustment":
        b["type"] = "adjustment"; b["lines"] = [{k: _num(v) for k, v in {"warehouse": l["warehouse"], "item": l["item"], "counted": l["counted"], "rate": l.get("rate")}.items() if v is not None} for l in st["lines"]]
    elif d == "journal-entry":
        b["lines"] = [{"account": str(l["account"]), "debit": _num(l.get("debit", 0)), "credit": _num(l.get("credit", 0))} for l in st["lines"]]
    elif d in PAY:
        b["method"] = st["method"]
        b["allocations"] = [({"opening": True, "amount": _num(a["amount"])} if a.get("opening") else {"invoice_id": ids[a["invoice"]]["id"], "amount": _num(a["amount"])}) for a in st["pay"]]
    else:
        out = []
        for l in st["lines"]:
            x = {k: _num(v) for k, v in l.items() if k in ("item", "qty", "rate", "warehouse")}
            if l.get("from"):
                ref, no = l["from"].split("."); x[lk] = ids[ref]["lines"][int(no) - 1]
            out.append(x)
        b["lines"] = out
    return b


def run_case(api, base, case, ids):
    """ينفّذ خطوات الحالة بالترتيب. يعيد (ok, رسائل). عند رفض النظام لخطوة يتوقف عندها ويذكر ما قاله النظام كما هو."""
    for i, st in enumerate(case["steps"], 1):
        path = DOCS[st["doc"]][0]
        try:
            b = _body(st, case, ids)
        except (KeyError, IndexError) as e:
            return False, [f"الحالة {case['code']} الخطوة {i}: خطوة غير مكتملة ({e})"]
        s, r = api("POST", base + path, b)
        if s != 200:
            return False, [f"الحالة {case['code']} الخطوة {i} ({st['doc']}): رفض النظام: {r.get('error', r)}"]
        if st.get("ref"):
            ids[st["ref"]] = {"id": r.get("id"), "lines": [l["id"] for l in r.get("lines", [])]}
    return True, []


# ---------- المقارنة على الشركة ----------
def check_case(s, case):
    """يقارن ما رُحِّل فعلًا بوسم هذه الحالة بما كتبه المدرّب. لا يغيّر شيئًا."""
    code = case["code"]
    got = {}
    for r in s.db.execute("""SELECT l.account_code a, SUM(l.debit)-SUM(l.credit) n FROM journal_lines l JOIN journal_entries e ON e.company_id=l.company_id AND e.id=l.entry_id
        WHERE l.company_id=? AND e.case_code=? AND e.status='posted' AND e.reverses_id IS NULL GROUP BY l.account_code""", (s.cid, code)):
        if r["n"]: got[r["a"]] = int(r["n"])
    exp = _expected(case)
    diffs = [{"account": a, "expected": ledger.fmt(exp.get(a, 0)), "actual": ledger.fmt(got.get(a, 0)), "diff": ledger.fmt(got.get(a, 0) - exp.get(a, 0))}
             for a in sorted(set(exp) | set(got)) if exp.get(a, 0) != got.get(a, 0)]
    need, need_je = required_docs(case)
    have = {r[0]: r[1] for r in s.db.execute("SELECT doc_type,COUNT(*) FROM documents WHERE company_id=? AND case_code=? AND status='submitted' GROUP BY doc_type", (s.cid, code))}
    je = s.db.execute("SELECT COUNT(*) FROM journal_entries WHERE company_id=? AND case_code=? AND source_type='manual' AND status='posted' AND reverses_id IS NULL", (s.cid, code)).fetchone()[0]
    missing = [{"doc_type": t, "required": n, "done": have.get(t, 0)} for t, n in need.items() if have.get(t, 0) < n]
    if need_je and je < need_je: missing.append({"doc_type": "journal-entry", "required": need_je, "done": je})
    started = bool(have) or je > 0 or bool(got)
    return {"code": code, "title": case["title"], "started": started, "docs_complete": not missing, "missing_docs": missing, "entries_match": not diffs and bool(exp) and started, "diffs": diffs,
            "ok": started and not missing and not diffs}


def list_cases():
    return [{"code": c["code"], "title": c["title"], "text": c["text"], "date": c["date"], "level": c.get("level"), "assumed": bool(c.get("assumed")),
             "needs": c.get("needs", []), "steps": c["steps"]} for c in load()["cases"]]


def find(code):
    for c in load()["cases"]:
        if c["code"] == code:
            return c
    raise Err(404, "الحالة غير موجودة")
