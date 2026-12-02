# -*- coding: utf-8 -*-
"""محرك المخزون: متوسط مرجح متحرك بأعداد صحيحة (الكمية ×1000، القيمة بالوحدة الصغرى)."""
import json, sqlite3
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from .core import Err, audit
from . import ledger
from .core import _load_template as core_template

QM = 1000
STOCK_DOCS = ("receipt", "delivery", "sales-return", "purchase-return")   # مستندات تحرّك المخزون وتُلغى بعكس حركاتها


def to_qty(v, what="الكمية"):
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        raise Err(422, f"{what} غير صالحة")
    m = d * QM
    if not d.is_finite() or m != m.to_integral_value():
        raise Err(422, f"{what}: أكثر من 3 خانات عشرية")
    return int(m)


def fq(q): return str((Decimal(q) / QM).quantize(Decimal("0.001")))


def _r(x): return int(Decimal(x).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _bin(db, cid, wh, it):
    r = db.execute("SELECT qty,value,last_rate FROM stock_bin WHERE company_id=? AND warehouse_id=? AND item_id=?", (cid, wh, it)).fetchone()
    return (r["qty"], r["value"], r["last_rate"]) if r else (0, 0, None)


def role(db, cid, name):
    r = db.execute("SELECT account_code FROM account_roles WHERE company_id=? AND role=?", (cid, name)).fetchone()
    if not r:
        raise Err(422, f"لم يُعرَّف حساب الدور «{name}» لهذه الشركة")
    return r[0]


def _write(s, wh, item, date, qty, value, vtype, vid, reverses=None):
    db, cid = s.db, s.cid
    bq, bv, lr = _bin(db, cid, wh["id"], item)
    nq, nv = bq + qty, bv + value
    rate = (Decimal(nv) / (Decimal(nq) / QM)) if nq > 0 else None
    db.execute("INSERT INTO stock_moves(company_id,warehouse_id,branch_id,item_id,move_date,voucher_type,voucher_id,qty,value,bal_qty,bal_value,reverses_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
               (cid, wh["id"], wh["branch_id"], item, date, vtype, vid, qty, value, nq, nv, reverses))
    mid = db.execute("SELECT last_insert_rowid()").fetchone()[0]
    db.execute("INSERT INTO stock_bin VALUES(?,?,?,?,?,?) ON CONFLICT(company_id,warehouse_id,item_id) DO UPDATE SET qty=excluded.qty,value=excluded.value,last_rate=excluded.last_rate",
               (cid, wh["id"], item, nq, nv, str(rate.quantize(Decimal("0.000001"))) if rate is not None else lr))
    return mid


def move_in(s, wh, item, date, qty, value, vtype, vid):
    """دخول بكمية موجبة وقيمة معلومة (استلام، تحويل وارد، افتتاحي)."""
    if qty <= 0 or value < 0:
        raise Err(422, "كمية الدخول يجب أن تكون موجبة والقيمة غير سالبة")
    _backdate(s, wh["id"], item, date)
    return _write(s, wh, item, date, qty, value, vtype, vid)


def move_out(s, wh, item, date, qty, vtype, vid):
    """خروج بتكلفة المتوسط الحالي. يعيد (القيمة، معرف الحركة)."""
    if qty <= 0:
        raise Err(422, "كمية الخروج يجب أن تكون موجبة")
    _backdate(s, wh["id"], item, date)
    bq, bv, lr = _bin(s.db, s.cid, wh["id"], item)
    if bq - qty < 0:
        if s.settings()["effective_negative_stock"] == "block":
            raise Err(422, f"المخزون لا يكفي في «{wh['name']}»: المتاح {fq(max(bq, 0))} والمطلوب {fq(qty)}")
        s.warnings.append(f"تحذير: مخزون سالب في «{wh['name']}» للصنف {item}")
    if bq > 0 and qty < bq:
        v = _r(Decimal(qty) * Decimal(bv) / Decimal(bq))
    elif bq > 0:
        v = bv + (_r(Decimal(qty - bq) / QM * Decimal(lr)) if qty > bq else 0)
    else:
        if lr is None:
            raise Err(422, "لا توجد تكلفة معروفة للصنف لإصدار مخزون سالب")
        v = _r(Decimal(qty) / QM * Decimal(lr))
    return v, _write(s, wh, item, date, -qty, -v, vtype, vid)


def _backdate(s, wh_id, item, date):
    r = s.db.execute("SELECT max(move_date) m FROM stock_moves WHERE company_id=? AND warehouse_id=? AND item_id=?", (s.cid, wh_id, item)).fetchone()
    if r["m"] and date < r["m"]:
        raise Err(422, f"لا يجوز ترحيل حركة بتاريخ {date} قبل آخر حركة للصنف في المستودع ({r['m']})")


def _wh(s, code):
    r = s.db.execute("SELECT * FROM warehouses WHERE company_id=? AND code=?", (s.cid, code)).fetchone()
    if not r:
        raise Err(422, f"مستودع غير موجود: {code}")
    return dict(r)


def _item(s, code):
    r = s.db.execute("SELECT id FROM items WHERE company_id=? AND code=?", (s.cid, code)).fetchone()
    if not r:
        raise Err(422, f"صنف غير موجود: {code}")
    return r["id"]


def _acct(wh):
    if not wh["stock_account"]:
        raise Err(422, f"لا يوجد حساب مخزون للمستودع «{wh['name']}»")
    return wh["stock_account"]


def new_doc(s, doc_type, prefix, date, memo, data):
    no = ledger._next_no(s.db, s.cid, prefix, int(date[:4]))
    if getattr(s, "case", None):
        data = {**data, "case": s.case} if isinstance(data, dict) else data
    return s.db.execute("INSERT INTO documents(company_id,doc_type,doc_no,doc_date,memo,data,created_by) VALUES(?,?,?,?,?,?,?)",
                        (s.cid, doc_type, no, date, memo, json.dumps(data, ensure_ascii=False), s.user["id"])).lastrowid


def _journal(s, date, memo, lines, doc_id):
    if not lines:
        return None
    eid = ledger._insert_posted(s, date, memo, lines, "JV", ("document", doc_id))
    s.db.execute("UPDATE documents SET journal_entry_id=? WHERE id=?", (eid, doc_id))
    return eid


def submit_stock_entry(s, body):
    kind, date = body.get("type"), ledger._date_ok(body.get("date"))
    lines_in = body.get("lines")
    if kind not in ("transfer", "adjustment") or not isinstance(lines_in, list) or not lines_in:
        raise Err(422, "نوع القيد المخزني (transfer أو adjustment) وسطوره مطلوبة")
    s.warnings = []
    db = s.db
    try:
        db.execute("BEGIN IMMEDIATE")
        did = new_doc(s, "stock-" + kind, "STE", date, body.get("memo"), body)
        jl, agg = [], {}
        for i, l in enumerate(lines_in, 1):
            if not isinstance(l, dict):
                raise Err(422, f"السطر {i} غير صالح")
            item = _item(s, l.get("item"))
            if kind == "transfer":
                a, b = _wh(s, l.get("from")), _wh(s, l.get("to"))
                if a["id"] == b["id"]:
                    raise Err(422, f"السطر {i}: المصدر والوجهة متطابقان")
                q = to_qty(l.get("qty"))
                v, _ = move_out(s, a, item, date, q, "stock-transfer", did)
                move_in(s, b, item, date, q, v, "stock-transfer", did)
                if _acct(a) != _acct(b):
                    k = (a["id"], b["id"], _acct(a), _acct(b), a["branch_id"], b["branch_id"]); agg[k] = agg.get(k, 0) + v
            else:
                w = _wh(s, l.get("warehouse")); counted = to_qty(l.get("counted"), "الكمية المعدودة")
                bq, bv, lr = _bin(db, s.cid, w["id"], item); diff = counted - bq
                if diff == 0:
                    continue
                if diff < 0:
                    v, _ = move_out(s, w, item, date, -diff, "stock-adjustment", did)
                    jl += [{"account": _acct(w), "credit": ledger.fmt(v), "debit": "0", "warehouse_id": w["id"], "branch_id": w["branch_id"]},
                           {"account": role(db, s.cid, "stock_loss"), "debit": ledger.fmt(v), "credit": "0", "branch_id": w["branch_id"]}]
                else:
                    if bq > 0:
                        v = _r(Decimal(diff) * Decimal(bv) / Decimal(bq))
                    else:
                        rate = ledger.to_minor(l.get("rate"), "سعر الوحدة")
                        if rate <= 0:
                            raise Err(422, f"السطر {i}: أدخل سعر الوحدة (لا رصيد سابق لتحديد التكلفة)")
                        v = _r(Decimal(diff) / QM * rate)
                    move_in(s, w, item, date, diff, v, "stock-adjustment", did)
                    jl += [{"account": _acct(w), "debit": ledger.fmt(v), "credit": "0", "warehouse_id": w["id"], "branch_id": w["branch_id"]},
                           {"account": role(db, s.cid, "stock_gain"), "credit": ledger.fmt(v), "debit": "0", "branch_id": w["branch_id"]}]
        for (a, b, aa, ba, abr, bbr), v in agg.items():
            jl += [{"account": ba, "debit": ledger.fmt(v), "credit": "0", "warehouse_id": b, "branch_id": bbr},
                   {"account": aa, "credit": ledger.fmt(v), "debit": "0", "warehouse_id": a, "branch_id": abr}]
        _journal(s, date, f"{kind} مخزني", jl, did)
        check_reconciliation(s, raise_on_fail=True)
        audit(db, s.cid, s.user["id"], "stock.submit", {"doc": did, "type": kind})
        db.commit()
    except sqlite3.DatabaseError as e:
        db.rollback(); raise Err(422, str(e))
    except Exception:
        db.rollback(); raise
    out = get_doc(s, did); out["warnings"] = s.warnings
    return out


def get_doc(s, did):
    d = s.db.execute("SELECT * FROM documents WHERE company_id=? AND id=?", (s.cid, did)).fetchone()
    if not d:
        raise Err(404, "المستند غير موجود")
    out = {k: d[k] for k in ("id", "doc_type", "doc_no", "doc_date", "status", "memo", "journal_entry_id")}
    out["data"] = json.loads(d["data"]) if d["data"] else None
    return out


def list_docs(s):
    return [dict(r) for r in s.db.execute("SELECT id,doc_type,doc_no,doc_date,status FROM documents WHERE company_id=? ORDER BY doc_date,id", (s.cid,))]


def cancel_stock_entry(s, did, date=None, extra=None):
    db = s.db; s.warnings = []
    try:
        db.execute("BEGIN IMMEDIATE")
        d = db.execute("SELECT * FROM documents WHERE company_id=? AND id=?", (s.cid, did)).fetchone()
        if not d:
            raise Err(404, "المستند غير موجود")
        if d["status"] == "cancelled":
            raise Err(409, "المستند ملغى مسبقًا")
        if not (d["doc_type"].startswith("stock-") or d["doc_type"] in STOCK_DOCS):
            raise Err(409, "هذا النوع لا يُلغى من هنا")
        moves = db.execute("SELECT * FROM stock_moves WHERE company_id=? AND voucher_type=? AND voucher_id=? AND reverses_id IS NULL ORDER BY id", (s.cid, d["doc_type"], did)).fetchall()
        for k in {(m["warehouse_id"], m["item_id"]) for m in moves}:
            mx = max(m["id"] for m in moves if (m["warehouse_id"], m["item_id"]) == k)
            later = db.execute("""SELECT count(*) FROM stock_moves m WHERE m.company_id=? AND m.warehouse_id=? AND m.item_id=? AND m.id>? AND m.reverses_id IS NULL
                AND NOT EXISTS(SELECT 1 FROM stock_moves r WHERE r.reverses_id=m.id)""", (s.cid, k[0], k[1], mx)).fetchone()[0]
            if later:
                raise Err(409, "توجد حركات لاحقة على نفس الصنف والمستودع؛ ألغِ المستندات اللاحقة أولًا")
        for m in reversed(moves):
            wh = dict(db.execute("SELECT * FROM warehouses WHERE company_id=? AND id=?", (s.cid, m["warehouse_id"])).fetchone())
            _write(s, wh, m["item_id"], m["move_date"], -m["qty"], -m["value"], d["doc_type"], did, reverses=m["id"])
        if d["journal_entry_id"]:
            ledger._cancel_inner(s, d["journal_entry_id"], date, allow_doc=True)
        db.execute("UPDATE documents SET status='cancelled' WHERE id=?", (did,))
        check_reconciliation(s, raise_on_fail=True)
        if extra:
            extra(s)
        audit(db, s.cid, s.user["id"], "stock.cancel", {"doc": did})
        db.commit()
    except sqlite3.DatabaseError as e:
        db.rollback(); raise Err(422, str(e))
    except Exception:
        db.rollback(); raise
    return get_doc(s, did)


def check_reconciliation(s, raise_on_fail=False):
    """مصدران مستقلان يجب أن يتطابقا: (1) رصيد stock_bin = مجموع stock_moves لكل صنف/مستودع،
    (2) قيمة المخزون لكل حساب مخزون = رصيد ذلك الحساب في الأستاذ."""
    db, cid = s.db, s.cid; issues = []
    for r in db.execute("""SELECT b.warehouse_id,b.item_id,b.qty,b.value,COALESCE(SUM(m.qty),0) mq,COALESCE(SUM(m.value),0) mv
        FROM stock_bin b LEFT JOIN stock_moves m ON m.company_id=b.company_id AND m.warehouse_id=b.warehouse_id AND m.item_id=b.item_id
        WHERE b.company_id=? GROUP BY b.warehouse_id,b.item_id HAVING b.qty<>mq OR b.value<>mv""", (cid,)):
        issues.append(f"رصيد الصنف {r['item_id']} في المستودع {r['warehouse_id']} لا يطابق حركاته")
    accts = []
    for r in db.execute("""SELECT w.stock_account acct,COALESCE(SUM(b.value),0) sv FROM warehouses w LEFT JOIN stock_bin b ON b.company_id=w.company_id AND b.warehouse_id=w.id
        WHERE w.company_id=? AND w.stock_account IS NOT NULL GROUP BY w.stock_account ORDER BY w.stock_account""", (cid,)):
        gl = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_lines l JOIN journal_entries e ON e.id=l.entry_id WHERE l.company_id=? AND l.account_code=? AND e.status IN('posted','reversed')", (cid, r["acct"])).fetchone()[0]
        ok = gl == r["sv"]
        accts.append({"account": r["acct"], "stock_value": ledger.fmt(r["sv"]), "gl_balance": ledger.fmt(gl), "diff": ledger.fmt(r["sv"] - gl), "ok": ok})
        if not ok:
            issues.append(f"قيمة مخزون الحساب {r['acct']} ({ledger.fmt(r['sv'])}) لا تطابق الأستاذ ({ledger.fmt(gl)})")
    if issues and raise_on_fail:
        raise Err(422, "فشل التطابق بين المخزون والأستاذ: " + "؛ ".join(issues))
    return {"ok": not issues, "accounts": accts, "issues": issues}


def stock_balance(s, warehouse=None):
    q = """SELECT w.code wc,w.name wn,i.code ic,i.name inm,b.qty,b.value FROM stock_bin b JOIN warehouses w ON w.company_id=b.company_id AND w.id=b.warehouse_id
        JOIN items i ON i.company_id=b.company_id AND i.id=b.item_id WHERE b.company_id=? AND (b.qty<>0 OR b.value<>0)"""
    p = [s.cid]
    if warehouse:
        q += " AND w.code=?"; p.append(warehouse)
    rows = []
    for r in s.db.execute(q + " ORDER BY w.code,i.code", p):
        rows.append({"warehouse": r["wc"], "warehouse_name": r["wn"], "item": r["ic"], "item_name": r["inm"], "qty": fq(r["qty"]), "value": ledger.fmt(r["value"]),
                     "avg_cost": ledger.fmt(_r(Decimal(r["value"]) * QM / Decimal(r["qty"]))) if r["qty"] > 0 else None})
    return {"rows": rows}


def stock_ledger(s, item, warehouse):
    iid, w = _item(s, item), _wh(s, warehouse)
    rows = [{"date": r["move_date"], "voucher": r["voucher_type"], "voucher_id": r["voucher_id"], "qty": fq(r["qty"]), "value": ledger.fmt(r["value"]), "bal_qty": fq(r["bal_qty"]), "bal_value": ledger.fmt(r["bal_value"]), "branch_id": r["branch_id"]}
            for r in s.db.execute("SELECT * FROM stock_moves WHERE company_id=? AND warehouse_id=? AND item_id=? ORDER BY id", (s.cid, w["id"], iid))]
    return {"rows": rows}


def load_opening(s, t):
    """قيد افتتاحي واحد وحركات المخزون الافتتاحية معًا؛ ويفشل إن لم يتطابق المخزون مع الأستاذ."""
    db = s.db; date = t["opening_date"]; s.warnings = []
    try:
        db.execute("BEGIN IMMEDIATE")
        oid = new_doc(s, "opening", "OPN", date, "الأرصدة الافتتاحية", {"source": "template"})
        stock_val = {}
        for r in db.execute("SELECT * FROM opening_stock WHERE company_id=? ORDER BY warehouse_id,item_id", (s.cid,)).fetchall():
            wh = dict(db.execute("SELECT * FROM warehouses WHERE company_id=? AND id=?", (s.cid, r["warehouse_id"])).fetchone())
            q = to_qty(r["qty"]); v = _r(Decimal(q) / QM * Decimal(ledger.to_minor(r["unit_cost"], "تكلفة")))
            move_in(s, wh, r["item_id"], date, q, v, "opening", oid)
            stock_val[wh["stock_account"]] = stock_val.get(wh["stock_account"], 0) + v
        lines = []
        for l in t["opening_balances"]:
            a, d, c = l["account"], ledger.to_minor(l["debit"]), ledger.to_minor(l["credit"])
            if a in stock_val:
                if d != stock_val[a]:
                    raise Err(422, f"الافتتاحي للحساب {a} ({ledger.fmt(d)}) لا يطابق قيمة المخزون ({ledger.fmt(stock_val[a])})")
                continue
            if a == "1200":
                cust = db.execute("SELECT id,opening FROM parties WHERE company_id=? AND kind='customer' AND opening<>'0' ORDER BY id", (s.cid,)).fetchall()
                if sum(ledger.to_minor(x["opening"]) for x in cust) != d:
                    raise Err(422, "مجموع أرصدة العملاء الافتتاحية لا يطابق حساب العملاء")
                lines += [{"account": a, "debit": x["opening"], "credit": "0", "party_id": x["id"]} for x in cust]
                continue
            lines.append({"account": a, "debit": l["debit"], "credit": l["credit"]})
        for a, v in stock_val.items():
            wh = db.execute("SELECT id,branch_id FROM warehouses WHERE company_id=? AND stock_account=? ORDER BY id LIMIT 1", (s.cid, a)).fetchone()
            lines.append({"account": a, "debit": ledger.fmt(v), "credit": "0", "warehouse_id": wh["id"], "branch_id": wh["branch_id"]})
        _journal(s, date, "الأرصدة الافتتاحية", lines, oid)
        check_reconciliation(s, raise_on_fail=True)
        db.commit()
    except sqlite3.DatabaseError as e:
        db.rollback(); raise Err(422, str(e))
    except Exception:
        db.rollback(); raise


def opening_reconciliation(s):
    """يقارن القيد الافتتاحي المرحَّل بأرقام القالب الأصلية حرفيًا، حسابًا بحساب، دون أي رقم من عندنا."""
    t = core_template(s.company["template"])
    db, cid = s.db, s.cid
    doc = db.execute("SELECT id,journal_entry_id FROM documents WHERE company_id=? AND doc_type='opening' ORDER BY id LIMIT 1", (cid,)).fetchone()
    if not doc:
        return {"ok": False, "issues": ["لا يوجد قيد افتتاحي"], "rows": []}
    exp, prov = {}, {}
    for l in t["opening_balances"]:
        prov[l["account"]] = {k: l[k] for k in ("provenance", "spec_value", "traced_from", "note") if k in l}
        exp[l["account"]] = exp.get(l["account"], 0) + ledger.to_minor(l["debit"]) - ledger.to_minor(l["credit"])
    got = {r["account_code"]: r["n"] for r in db.execute("SELECT account_code,SUM(debit-credit) n FROM journal_lines WHERE entry_id=? GROUP BY account_code", (doc["journal_entry_id"],))}
    rows, issues = [], []
    for a in sorted(set(exp) | set(got)):
        e, g = exp.get(a, 0), got.get(a, 0)
        rows.append({"account": a, "template": ledger.fmt(e) if e >= 0 else "-" + ledger.fmt(-e), "posted": ledger.fmt(g) if g >= 0 else "-" + ledger.fmt(-g), "ok": e == g, **prov.get(a, {"provenance": "unknown"})})
        if e != g:
            issues.append(f"الحساب {a}: القالب {e} والمرحَّل {g}")
    parties = {r["code"]: r for r in db.execute("SELECT id,code,opening FROM parties WHERE company_id=? AND opening<>'0'", (cid,))}
    for r in db.execute("SELECT party_id,SUM(debit-credit) n FROM journal_lines WHERE entry_id=? AND party_id IS NOT NULL GROUP BY party_id", (doc["journal_entry_id"],)):
        p = [x for x in parties.values() if x["id"] == r["party_id"]]
        if not p or ledger.to_minor(p[0]["opening"]) != r["n"]:
            issues.append(f"رصيد الطرف {r['party_id']} الافتتاحي لا يطابق القالب")
    for p in parties.values():
        if db.execute("SELECT 1 FROM journal_lines WHERE entry_id=? AND party_id=?", (doc["journal_entry_id"], p["id"])).fetchone() is None:
            issues.append(f"الطرف {p['code']} بلا سطر افتتاحي")
    tot = db.execute("SELECT SUM(debit),SUM(credit) FROM journal_lines WHERE entry_id=?", (doc["journal_entry_id"],)).fetchone()
    if tot[0] != tot[1]:
        issues.append("القيد الافتتاحي غير متوازن")
    groups = {k: [r["account"] for r in rows if r.get("provenance") == k] for k in ("spec", "derived", "balancing")}
    return {"ok": not issues, "rows": rows, "issues": issues, "provenance_groups": groups,
            "legend": {"spec": "مطابق لمواصفات الحالات الأصلية", "derived": "محسوب بالمحرك القديم (غير معتمد)", "balancing": "موازن مؤقت غير معتمد"}, "total_debit": ledger.fmt(tot[0]), "total_credit": ledger.fmt(tot[1])}
