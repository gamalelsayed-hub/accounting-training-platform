# -*- coding: utf-8 -*-
"""دورة الشراء: أمر شراء ← استلام ← فاتورة شراء ← دفع.
الاستلام يدخل المخزون بمتوسط مرجح ويقيّد «بضاعة مستلمة غير مفوترة»، والفاتورة تُقفل ذلك الحساب،
وفرق السعر بين الاستلام والفاتورة يذهب إلى حساب فروق أسعار المشتريات. لا نسبة ضريبة ثابتة: تُقرأ من قالب الشركة."""
import json, sqlite3
from decimal import Decimal
from .core import Err, audit
from . import ledger, stock
from .stock import QM, to_qty, _r, _wh, _item, role, new_doc, _journal, _acct

KINDS = {"purchase-orders": ("purchase-order", "PO"), "receipts": ("receipt", "GRN"),
         "purchase-invoices": ("purchase-invoice", "PINV"), "payments": ("payment-out", "PAY"), "purchase-returns": ("purchase-return", "PRT")}
TYPE_KIND = {v[0]: k for k, v in KINDS.items()}


def _supplier(s, ref):
    r = s.db.execute("SELECT * FROM parties WHERE company_id=? AND code=?", (s.cid, ref)).fetchone() if isinstance(ref, str) else None
    if not r:
        raise Err(422, "المورد غير موجود")
    if r["kind"] != "supplier":
        raise Err(422, "الطرف ليس موردًا")
    return dict(r)


def _tax(s, code):
    code = code or s.company["default_tax_code"]
    r = s.db.execute("SELECT * FROM tax_templates WHERE company_id=? AND code=? AND active=1", (s.cid, code)).fetchone()
    if not r:
        raise Err(422, "قالب الضريبة غير موجود أو غير فعال")
    return dict(r)


def _payable(s, party):
    r = s.db.execute("SELECT account_code FROM party_accounts WHERE company_id=? AND party_id=? AND role='payable'", (s.cid, party["id"])).fetchone()
    return r[0] if r else role(s.db, s.cid, "payable")


def _period_open(s, date):
    p = s.db.execute("SELECT closed FROM fiscal_periods WHERE company_id=? AND ? BETWEEN start_date AND end_date", (s.cid, date)).fetchone()
    if not p:
        raise Err(422, "لا توجد فترة محاسبية لهذا التاريخ")
    if p["closed"]:
        raise Err(422, "الفترة المحاسبية مقفلة")


def _not_before(date, prior, what):
    """منع التاريخ السابق: المستند اللاحق لا يسبق تاريخ المستند الذي بُني عليه."""
    for d, no in prior:
        if date < d:
            raise Err(422, f"لا يجوز أن يسبق تاريخ المستند ({date}) تاريخ {what} {no} ({d})")


def _lines_in(body):
    ls = body.get("lines")
    if not isinstance(ls, list) or not ls or not all(isinstance(l, dict) for l in ls):
        raise Err(422, "سطور المستند مطلوبة")
    return ls


def _rate(v, i):
    m = ledger.to_minor(v, f"سعر السطر {i}")
    if m <= 0:
        raise Err(422, f"السطر {i}: السعر يجب أن يكون موجبًا")
    return m


def _qty(v, i):
    q = to_qty(v, f"كمية السطر {i}")
    if q <= 0:
        raise Err(422, f"السطر {i}: الكمية يجب أن تكون موجبة")
    return q


def _ins_line(s, did, no, item, wh, qty, unit, value, net=0, src=None):
    return s.db.execute("INSERT INTO doc_lines(company_id,doc_id,line_no,item_id,warehouse_id,qty,unit_minor,value_minor,net_minor,src_line_id) VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (s.cid, did, no, item, wh, qty, unit, value, net, src)).lastrowid


def _amounts(s, did, party, net, tax):
    s.db.execute("INSERT INTO doc_amounts VALUES(?,?,?,?,?,?)", (s.cid, did, party, net, tax, net + tax))


def _src(s, line_id, doc_type, i):
    r = s.db.execute("""SELECT l.*,d.doc_no,d.doc_date,d.doc_type,a.party_id FROM doc_lines l JOIN documents d ON d.company_id=l.company_id AND d.id=l.doc_id
        JOIN doc_amounts a ON a.company_id=l.company_id AND a.doc_id=l.doc_id WHERE l.company_id=? AND l.id=?""", (s.cid, line_id)).fetchone()
    if not r or r["doc_type"] != doc_type:
        raise Err(422, f"السطر {i}: سطر المصدر غير موجود أو من نوع غير صحيح")
    return dict(r)


CHECKS = []   # كل وحدة مستندات تسجّل مطابقاتها هنا؛ تُشغَّل عند كل ترحيل وإلغاء قبل الإتمام


def run_checks(s):
    for f in CHECKS:
        f(s, raise_on_fail=True)
    stock.check_reconciliation(s, raise_on_fail=True)


def entry_filter(types):
    """شرط على قيود اليومية (e): القيد مولّد من مستند من الأنواع المعطاة، أو هو عكس لقيد كهذا."""
    q = ",".join("?" * len(types))
    sql = (f"(e.source_type='document' AND e.source_id IN(SELECT id FROM documents WHERE company_id=e.company_id AND doc_type IN({q})) OR "
           f"e.source_type='reversal' AND e.source_id IN(SELECT x.id FROM journal_entries x JOIN documents dd ON dd.company_id=x.company_id AND dd.id=x.source_id AND x.source_type='document' WHERE x.company_id=e.company_id AND dd.doc_type IN({q})))")
    return sql, list(types) * 2


def _run(s, fn):
    s.warnings = []
    db = s.db
    try:
        db.execute("BEGIN IMMEDIATE")
        did = fn()
        run_checks(s)
        db.commit()
    except sqlite3.DatabaseError as e:
        db.rollback(); raise Err(422, str(e))
    except Exception:
        db.rollback(); raise
    out = doc_detail(s, did); out["warnings"] = s.warnings
    return out


def _date(body):
    return ledger._date_ok(body.get("date"))


def submit_order(s, body):
    date = _date(body); sup = _supplier(s, body.get("supplier")); tax = _tax(s, body.get("tax_code")); ls = _lines_in(body)

    def go():
        _period_open(s, date)
        did = new_doc(s, "purchase-order", "PO", date, body.get("memo"), {"supplier": sup["code"], "tax_code": tax["code"], "tax_rate": tax["rate"]})
        net = 0
        for i, l in enumerate(ls, 1):
            q, u = _qty(l.get("qty"), i), _rate(l.get("rate"), i); v = _r(Decimal(q) / QM * u); net += v
            _ins_line(s, did, i, _item(s, l.get("item")), None, q, u, v, v)
        _amounts(s, did, sup["id"], net, _r(Decimal(net) * Decimal(tax["rate"]) / 100))
        audit(s.db, s.cid, s.user["id"], "po.submit", {"doc": did})
        return did
    return _run(s, go)


def submit_receipt(s, body):
    date = _date(body); ls = _lines_in(body); sup = _supplier(s, body.get("supplier")) if body.get("supplier") else None

    def go():
        nonlocal sup
        _period_open(s, date)
        did = new_doc(s, "receipt", "GRN", date, body.get("memo"), {"supplier": body.get("supplier")})
        total, jl, prior = 0, {}, []
        for i, l in enumerate(ls, 1):
            wh = _wh(s, l.get("warehouse")); q = _qty(l.get("qty"), i)
            if l.get("po_line_id") is not None:
                p = _src(s, l["po_line_id"], "purchase-order", i)
                item, u, srcid = p["item_id"], p["unit_minor"], p["id"]; prior.append((p["doc_date"], p["doc_no"]))
                if sup and sup["id"] != p["party_id"]:
                    raise Err(422, f"السطر {i}: أمر الشراء لمورد مختلف")
                sup = sup or dict(s.db.execute("SELECT * FROM parties WHERE company_id=? AND id=?", (s.cid, p["party_id"])).fetchone())
            else:
                if not sup:
                    raise Err(422, "المورد مطلوب للاستلام المباشر")
                item, u, srcid = _item(s, l.get("item")), _rate(l.get("rate"), i), None
            v = _r(Decimal(q) / QM * u)
            _not_before(date, prior, "أمر الشراء")
            stock.move_in(s, wh, item, date, q, v, "receipt", did)
            _ins_line(s, did, i, item, wh["id"], q, u, v, v, srcid)
            k = (wh["id"], _acct(wh), wh["branch_id"]); jl[k] = jl.get(k, 0) + v; total += v
        if total <= 0:
            raise Err(422, "قيمة الاستلام صفر")
        lines = []
        for (w, acct, br), v in jl.items():
            lines += [{"account": acct, "debit": ledger.fmt(v), "credit": "0", "warehouse_id": w, "branch_id": br},
                      {"account": role(s.db, s.cid, "grni"), "credit": ledger.fmt(v), "debit": "0", "warehouse_id": w, "branch_id": br, "party_id": sup["id"]}]
        _journal(s, date, "استلام بضاعة", lines, did)
        _amounts(s, did, sup["id"], total, 0)
        audit(s.db, s.cid, s.user["id"], "receipt.submit", {"doc": did})
        return did
    return _run(s, go)


def _expense_invoice(s, body, date, ls, tax):
    """فاتورة مشتريات غير مخزنية (مصروف): مدين حساب المصروف، ومدين ضريبة المدخلات، ودائن المورد. لا استلام ولا حركة مخزون."""
    sup = _supplier(s, body.get("supplier"))
    pay_acct = _payable(s, sup)
    net, rows = 0, []
    for i, l in enumerate(ls, 1):
        code = str(l.get("account") or "")
        a = s.db.execute("SELECT is_control,unapproved FROM accounts WHERE company_id=? AND code=?", (s.cid, code)).fetchone()
        if not a:
            raise Err(422, f"السطر {i}: حساب غير موجود ({code})")
        if a["is_control"] or a["unapproved"]:
            raise Err(422, f"السطر {i}: الحساب {code} حساب تحكم أو غير معتمد؛ لا يصلح لمصروف")
        m = ledger.to_minor(l.get("amount"), f"مبلغ السطر {i}")
        if m <= 0:
            raise Err(422, f"السطر {i}: المبلغ يجب أن يكون موجبًا")
        br = None
        if l.get("branch"):
            b = s.db.execute("SELECT id FROM branches WHERE company_id=? AND code=?", (s.cid, l["branch"])).fetchone()
            if not b:
                raise Err(422, f"السطر {i}: الفرع غير موجود")
            br = b["id"]
        rows.append({"account": code, "debit": ledger.fmt(m), "credit": "0", "branch_id": br, "memo": l.get("memo")}); net += m
    tx = _r(Decimal(net) * Decimal(tax["rate"]) / 100)
    if tx and not tax["input_account"]:
        raise Err(422, "قالب الضريبة بلا حساب مدخلات")
    did = new_doc(s, "purchase-invoice", "PINV", date, body.get("memo"), {"supplier": sup["code"], "tax_code": tax["code"], "tax_rate": tax["rate"], "payable_account": pay_acct,
                                                                         "expense": [{"account": r["account"], "amount": r["debit"], "memo": r["memo"]} for r in rows]})
    if tx:
        rows.append({"account": tax["input_account"], "debit": ledger.fmt(tx), "credit": "0"})
    rows.append({"account": pay_acct, "credit": ledger.fmt(net + tx), "debit": "0", "party_id": sup["id"]})
    _journal(s, date, "فاتورة مصروفات", rows, did)
    _amounts(s, did, sup["id"], net, tx)
    audit(s.db, s.cid, s.user["id"], "pinv.expense.submit", {"doc": did})
    return did


def submit_invoice(s, body):
    date = _date(body); ls = _lines_in(body); tax = _tax(s, body.get("tax_code"))

    def go():
        _period_open(s, date)
        if any("account" in l for l in ls):
            if not all("account" in l and "receipt_line_id" not in l for l in ls):
                raise Err(422, "لا تُخلط سطور المصروفات بسطور الاستلام في فاتورة واحدة")
            return _expense_invoice(s, body, date, ls, tax)
        sup, prior, per_line = None, [], []
        for i, l in enumerate(ls, 1):
            r = _src(s, l.get("receipt_line_id"), "receipt", i)
            if sup and sup["id"] != r["party_id"]:
                raise Err(422, f"السطر {i}: الاستلام لمورد مختلف")
            sup = sup or dict(s.db.execute("SELECT * FROM parties WHERE company_id=? AND id=?", (s.cid, r["party_id"])).fetchone())
            prior.append((r["doc_date"], r["doc_no"])); per_line.append((i, l, r))
        _not_before(date, prior, "الاستلام")
        pay_acct = _payable(s, sup)
        did = new_doc(s, "purchase-invoice", "PINV", date, body.get("memo"), {"supplier": sup["code"], "tax_code": tax["code"], "tax_rate": tax["rate"], "payable_account": pay_acct})
        net, grni, var, groups = 0, 0, 0, {}
        for i, l, r in per_line:
            q = _qty(l.get("qty"), i); u = _rate(l.get("rate"), i) if l.get("rate") not in (None, "") else r["unit_minor"]
            done = s.db.execute("""SELECT COALESCE(SUM(l.qty),0),COALESCE(SUM(l.value_minor),0) FROM doc_lines l JOIN documents d ON d.company_id=l.company_id AND d.id=l.doc_id
                WHERE l.company_id=? AND l.src_line_id=? AND d.status='submitted'""", (s.cid, r["id"])).fetchone()
            if q + done[0] > r["qty"]:
                raise Err(422, f"السطر {i}: الكمية تتجاوز المتبقي غير المفوتر من الاستلام")
            cleared = _r(Decimal(r["value_minor"]) * (done[0] + q) / r["qty"]) - done[1]
            n = _r(Decimal(q) / QM * u)
            _ins_line(s, did, i, r["item_id"], r["warehouse_id"], q, u, cleared, n, r["id"])
            net += n; grni += cleared; var += n - cleared
            k = r["warehouse_id"]; groups[k] = groups.get(k, 0) + cleared
        tx = _r(Decimal(net) * Decimal(tax["rate"]) / 100)
        if tx and not tax["input_account"]:
            raise Err(422, "قالب الضريبة بلا حساب مدخلات")
        lines = []
        for w, v in groups.items():
            br = s.db.execute("SELECT branch_id FROM warehouses WHERE company_id=? AND id=?", (s.cid, w)).fetchone()[0]
            if v:
                lines.append({"account": role(s.db, s.cid, "grni"), "debit": ledger.fmt(v), "credit": "0", "warehouse_id": w, "branch_id": br, "party_id": sup["id"]})
        if var:
            lines.append({"account": role(s.db, s.cid, "purchase_variance"), "debit": ledger.fmt(var) if var > 0 else "0", "credit": ledger.fmt(-var) if var < 0 else "0"})
        if tx:
            lines.append({"account": tax["input_account"], "debit": ledger.fmt(tx), "credit": "0"})
        lines.append({"account": pay_acct, "credit": ledger.fmt(net + tx), "debit": "0", "party_id": sup["id"]})
        _journal(s, date, "فاتورة شراء", lines, did)
        _amounts(s, did, sup["id"], net, tx)
        audit(s.db, s.cid, s.user["id"], "pinv.submit", {"doc": did})
        return did
    return _run(s, go)


def submit_payment(s, body):
    date = _date(body); sup = _supplier(s, body.get("supplier")); allocs = body.get("allocations")
    method = body.get("method")
    if method not in ("cash", "bank"):
        raise Err(422, "طريقة الدفع: cash أو bank")
    if not isinstance(allocs, list) or not allocs or not all(isinstance(a, dict) for a in allocs):
        raise Err(422, "تخصيص الدفعة على فاتورة واحدة على الأقل مطلوب")

    def go():
        _period_open(s, date)
        rows, prior, total = [], [], 0
        for i, a in enumerate(allocs, 1):
            inv = s.db.execute("SELECT d.*,x.party_id FROM documents d JOIN doc_amounts x ON x.company_id=d.company_id AND x.doc_id=d.id WHERE d.company_id=? AND d.id=? AND d.doc_type='purchase-invoice'", (s.cid, a.get("invoice_id"))).fetchone()
            if not inv or inv["status"] != "submitted":
                raise Err(422, f"التخصيص {i}: الفاتورة غير موجودة أو ملغاة")
            if inv["party_id"] != sup["id"]:
                raise Err(422, f"التخصيص {i}: الفاتورة لمورد مختلف")
            m = ledger.to_minor(a.get("amount"), f"مبلغ التخصيص {i}")
            if m <= 0:
                raise Err(422, f"التخصيص {i}: المبلغ يجب أن يكون موجبًا")
            rows.append((inv, m)); prior.append((inv["doc_date"], inv["doc_no"])); total += m
        if body.get("amount") not in (None, "") and ledger.to_minor(body["amount"]) != total:
            raise Err(422, "مبلغ الدفعة لا يساوي مجموع التخصيصات؛ الدفعات المقدمة غير مدعومة بعد")
        _not_before(date, prior, "الفاتورة")
        did = new_doc(s, "payment-out", "PAY", date, body.get("memo"), {"supplier": sup["code"], "method": method})
        _amounts(s, did, sup["id"], total, 0)
        by = {}
        for inv, m in rows:
            s.db.execute("INSERT INTO payment_allocations(company_id,payment_doc_id,invoice_doc_id,amount) VALUES(?,?,?,?)", (s.cid, did, inv["id"], m))
            acct = json.loads(inv["data"])["payable_account"]; by[acct] = by.get(acct, 0) + m
        lines = [{"account": a, "debit": ledger.fmt(v), "credit": "0", "party_id": sup["id"]} for a, v in by.items()]
        lines.append({"account": role(s.db, s.cid, method), "credit": ledger.fmt(total), "debit": "0"})
        _journal(s, date, "دفعة مورد", lines, did)
        audit(s.db, s.cid, s.user["id"], "payment.submit", {"doc": did})
        return did
    return _run(s, go)


def _invoice_group(s, r, kind_tax_account):
    """بيانات الفاتورة الأصلية: نسبة ضريبتها المحفوظة وحساب الضريبة وحساب الذمم."""
    d = json.loads(s.db.execute("SELECT data FROM documents WHERE company_id=? AND id=?", (s.cid, r["doc_id"])).fetchone()[0])
    t = s.db.execute("SELECT * FROM tax_templates WHERE company_id=? AND code=?", (s.cid, d["tax_code"])).fetchone()
    acct = t[kind_tax_account] if t else None
    return d, Decimal(d["tax_rate"]), acct


RETURN_TYPES = ("sales-return", "purchase-return")


def _return_net(s, r, q):
    """صافي المرتجع لسطر فاتورة بتراكم دقيق: لا يتجاوز مجموع المرتجعات صافي السطر الأصلي بسبب التقريب."""
    qb, nb = s.db.execute("""SELECT COALESCE(SUM(n.qty),0),COALESCE(SUM(n.net_minor),0) FROM doc_lines n JOIN documents nd ON nd.company_id=n.company_id AND nd.id=n.doc_id
        WHERE n.company_id=? AND n.src_line_id=? AND nd.status='submitted' AND nd.doc_type IN('sales-return','purchase-return')""", (s.cid, r["id"])).fetchone()
    return _r(Decimal(qb + q) * r["unit_minor"] / QM) - nb


def _return_tax(s, inv_id, g_net, rate):
    """ضريبة المرتجع بتراكم دقيق على مستوى الفاتورة: المرتجع الكامل يعيد ضريبة الفاتورة بالقرش. g_net صافي هذا المرتجع على الفاتورة (سطوره أُدخلت ولم يُدخل تخصيصه بعد)."""
    allocs = s.db.execute("""SELECT COALESCE(SUM(a.amount),0) FROM payment_allocations a JOIN documents p ON p.company_id=a.company_id AND p.id=a.payment_doc_id
        WHERE a.company_id=? AND a.invoice_doc_id=? AND p.status='submitted' AND p.doc_type IN('sales-return','purchase-return')""", (s.cid, inv_id)).fetchone()[0]
    nets = s.db.execute("""SELECT COALESCE(SUM(n.net_minor),0) FROM doc_lines n JOIN documents nd ON nd.company_id=n.company_id AND nd.id=n.doc_id JOIN doc_lines i ON i.company_id=n.company_id AND i.id=n.src_line_id
        WHERE n.company_id=? AND i.doc_id=? AND nd.status='submitted' AND nd.doc_type IN('sales-return','purchase-return')""", (s.cid, inv_id)).fetchone()[0]
    prior_tax = allocs - (nets - g_net)
    return _r(Decimal(nets) * rate / 100) - prior_tax


def submit_return(s, body):
    """مرتجع مشتريات: من سطور فاتورة شراء. يخرج المخزون بالمتوسط الحالي ويُخفض ذمة المورد بقيمة الفاتورة، والفرق إلى فروق الأسعار.
    يُخصَّص تلقائيًا على الفاتورة الأصلية فيُخفض رصيدها المتبقي (لا يُسمح بتجاوزه)."""
    date = _date(body); ls = _lines_in(body)

    def go():
        _period_open(s, date)
        sup, prior, per, groups = None, [], [], {}
        for i, l in enumerate(ls, 1):
            r = _src(s, l.get("invoice_line_id"), "purchase-invoice", i)
            if sup and sup["id"] != r["party_id"]:
                raise Err(422, f"السطر {i}: الفاتورة لمورد مختلف")
            sup = sup or dict(s.db.execute("SELECT * FROM parties WHERE company_id=? AND id=?", (s.cid, r["party_id"])).fetchone())
            prior.append((r["doc_date"], r["doc_no"])); per.append((i, l, r))
        _not_before(date, prior, "الفاتورة")
        did = new_doc(s, "purchase-return", "PRT", date, body.get("memo"), {"supplier": sup["code"]})
        stock_cr, var, net_t, tax_t, allocs = {}, 0, 0, 0, {}
        for i, l, r in per:
            q = _qty(l.get("qty"), i)
            wh = dict(s.db.execute("SELECT * FROM warehouses WHERE company_id=? AND id=?", (s.cid, r["warehouse_id"])).fetchone())
            v, _ = stock.move_out(s, wh, r["item_id"], date, q, "purchase-return", did)
            n = _return_net(s, r, q)
            _ins_line(s, did, i, r["item_id"], wh["id"], q, r["unit_minor"], v, n, r["id"])
            k = (wh["id"], _acct(wh), wh["branch_id"]); stock_cr[k] = stock_cr.get(k, 0) + v
            var += n - v
            g = allocs.setdefault(r["doc_id"], {"net": 0, "data": None}); g["net"] += n
        lines = []
        for inv_id, g in allocs.items():
            d, rate, tacct = _invoice_group(s, {"doc_id": inv_id}, "input_account")
            tx = _return_tax(s, inv_id, g["net"], rate)
            if tx and not tacct:
                raise Err(422, "حساب ضريبة المدخلات للفاتورة الأصلية غير معرّف")
            g.update(tax=tx, gross=g["net"] + tx)
            lines.append({"account": d["payable_account"], "debit": ledger.fmt(g["net"] + tx), "credit": "0", "party_id": sup["id"]})
            if tx:
                lines.append({"account": tacct, "credit": ledger.fmt(tx), "debit": "0"})
            net_t += g["net"]; tax_t += tx
        for (w, acct, br), v in stock_cr.items():
            if v:
                lines.append({"account": acct, "credit": ledger.fmt(v), "debit": "0", "warehouse_id": w, "branch_id": br})
        if var:
            lines.append({"account": role(s.db, s.cid, "purchase_variance"), "credit": ledger.fmt(var) if var > 0 else "0", "debit": ledger.fmt(-var) if var < 0 else "0"})
        _journal(s, date, "مرتجع مشتريات", lines, did)
        _amounts(s, did, sup["id"], net_t, tax_t)
        for inv_id, g in allocs.items():
            s.db.execute("INSERT INTO payment_allocations(company_id,payment_doc_id,invoice_doc_id,amount) VALUES(?,?,?,?)", (s.cid, did, inv_id, g["gross"]))
        audit(s.db, s.cid, s.user["id"], "purchase-return.submit", {"doc": did})
        return did
    return _run(s, go)


def cancel(s, did, date=None):
    d = s.db.execute("SELECT * FROM documents WHERE company_id=? AND id=?", (s.cid, did)).fetchone()
    if not d or d["doc_type"] not in TYPE_KIND:
        raise Err(404, "المستند غير موجود")
    if d["status"] == "cancelled":
        raise Err(409, "المستند ملغى مسبقًا")
    if d["doc_type"] in stock.STOCK_DOCS:
        try:
            stock.cancel_stock_entry(s, did, date, extra=run_checks)
        except sqlite3.DatabaseError as e:
            raise Err(422, str(e))
        return doc_detail(s, did)
    # سياسة تاريخ الإلغاء الموحدة (كما في stock.cancel_stock_entry): تاريخ واحد للمستند وقيده العكسي
    cdate = ledger._date_ok(date) if date else d["doc_date"]
    if cdate < d["doc_date"]:
        raise Err(422, f"تاريخ الإلغاء ({cdate}) يسبق تاريخ المستند ({d['doc_date']})")
    _period_open(s, cdate)
    db = s.db
    try:
        db.execute("BEGIN IMMEDIATE")
        if d["journal_entry_id"]:
            ledger._cancel_inner(s, d["journal_entry_id"], cdate, allow_doc=True)
        db.execute("UPDATE documents SET status='cancelled',cancelled_on=? WHERE id=?", (cdate, did))
        run_checks(s)
        audit(db, s.cid, s.user["id"], "doc.cancel", {"doc": did})
        db.commit()
    except sqlite3.DatabaseError as e:
        db.rollback(); raise Err(422, str(e))
    except Exception:
        db.rollback(); raise
    return doc_detail(s, did)


def doc_detail(s, did):
    out = stock.get_doc(s, did)
    out["lines"] = [dict(r) for r in s.db.execute("SELECT id,line_no,item_id,warehouse_id,qty,unit_minor,value_minor,net_minor,src_line_id FROM doc_lines WHERE company_id=? AND doc_id=? ORDER BY line_no", (s.cid, did))]
    a = s.db.execute("SELECT party_id,net,tax,gross FROM doc_amounts WHERE company_id=? AND doc_id=?", (s.cid, did)).fetchone()
    out["amounts"] = {"party_id": a["party_id"], "net": ledger.fmt(a["net"]), "tax": ledger.fmt(a["tax"]), "gross": ledger.fmt(a["gross"])} if a else None
    out["allocations"] = [dict(r) for r in s.db.execute("SELECT invoice_doc_id,amount FROM payment_allocations WHERE company_id=? AND payment_doc_id=?", (s.cid, did))]
    return out


def list_kind(s, kind):
    t = KINDS[kind][0]
    return [dict(r) for r in s.db.execute("""SELECT d.id,d.doc_no,d.doc_date,d.status,x.party_id,x.net,x.tax,x.gross FROM documents d LEFT JOIN doc_amounts x ON x.company_id=d.company_id AND x.doc_id=d.id
        WHERE d.company_id=? AND d.doc_type=? ORDER BY d.doc_date,d.id""", (s.cid, t))]


def check_grni(s, raise_on_fail=False):
    """مصدران مستقلان: رصيد «بضاعة مستلمة غير مفوترة» في الأستاذ = قيمة الاستلامات النشطة ناقصًا ما أُقفل بفواتير نشطة."""
    db, cid = s.db, s.cid; issues = []
    try:
        acct = role(db, cid, "grni")
    except Err:
        return {"ok": True, "issues": [], "skipped": True}
    gl = db.execute("SELECT COALESCE(SUM(l.credit-l.debit),0) FROM journal_lines l JOIN journal_entries e ON e.id=l.entry_id WHERE l.company_id=? AND l.account_code=? AND e.status IN('posted','reversed')", (cid, acct)).fetchone()[0]
    rec = db.execute("SELECT COALESCE(SUM(l.value_minor),0) FROM doc_lines l JOIN documents d ON d.company_id=l.company_id AND d.id=l.doc_id WHERE l.company_id=? AND d.doc_type='receipt' AND d.status='submitted'", (cid,)).fetchone()[0]
    clr = db.execute("SELECT COALESCE(SUM(l.value_minor),0) FROM doc_lines l JOIN documents d ON d.company_id=l.company_id AND d.id=l.doc_id WHERE l.company_id=? AND d.doc_type='purchase-invoice' AND d.status='submitted'", (cid,)).fetchone()[0]
    if gl != rec - clr:
        issues.append(f"رصيد الحساب {acct} في الأستاذ ({ledger.fmt(gl)}) لا يطابق الاستلامات غير المفوترة ({ledger.fmt(rec - clr)})")
    if issues and raise_on_fail:
        raise Err(422, "فشل تطابق الاستلام غير المفوتر: " + "؛ ".join(issues))
    return {"ok": not issues, "account": acct, "gl_balance": ledger.fmt(gl), "unbilled_receipts": ledger.fmt(rec - clr), "issues": issues}


def check_ap(s, raise_on_fail=False):
    """لكل مورد: رصيده الدائن في حسابات الموردين بالأستاذ = فواتيره النشطة ناقصًا تخصيصات الدفع النشطة."""
    db, cid = s.db, s.cid; issues, rows = [], []
    accts = {r[0] for r in db.execute("SELECT account_code FROM account_roles WHERE company_id=? AND role='payable'", (cid,))} | {r[0] for r in db.execute("SELECT account_code FROM party_accounts WHERE company_id=?", (cid,))}
    for p in db.execute("SELECT id,code FROM parties WHERE company_id=? AND kind='supplier' ORDER BY id", (cid,)).fetchall():
        if accts:
            qs = ",".join("?" * len(accts))
            gl = db.execute(f"SELECT COALESCE(SUM(l.credit-l.debit),0) FROM journal_lines l JOIN journal_entries e ON e.id=l.entry_id WHERE l.company_id=? AND l.party_id=? AND l.account_code IN({qs}) AND e.status IN('posted','reversed') AND (e.source_type='document' AND e.source_id IN(SELECT id FROM documents WHERE company_id=e.company_id AND doc_type IN('purchase-invoice','payment-out','purchase-return')) OR e.source_type='reversal' AND e.source_id IN(SELECT x.id FROM journal_entries x JOIN documents dd ON dd.company_id=x.company_id AND dd.id=x.source_id AND x.source_type='document' WHERE x.company_id=e.company_id AND dd.doc_type IN('purchase-invoice','payment-out','purchase-return')))", [cid, p["id"], *sorted(accts)]).fetchone()[0]
        else:
            gl = 0
        inv = db.execute("SELECT COALESCE(SUM(x.gross),0) FROM doc_amounts x JOIN documents d ON d.company_id=x.company_id AND d.id=x.doc_id WHERE x.company_id=? AND x.party_id=? AND d.doc_type='purchase-invoice' AND d.status='submitted'", (cid, p["id"])).fetchone()[0]
        paid = db.execute("SELECT COALESCE(SUM(a.amount),0) FROM payment_allocations a JOIN documents d ON d.company_id=a.company_id AND d.id=a.payment_doc_id JOIN doc_amounts x ON x.company_id=d.company_id AND x.doc_id=d.id WHERE a.company_id=? AND x.party_id=? AND d.status='submitted'", (cid, p["id"])).fetchone()[0]
        rows.append({"supplier": p["code"], "gl": ledger.fmt(gl), "invoices": ledger.fmt(inv), "paid": ledger.fmt(paid), "outstanding": ledger.fmt(inv - paid)})
        if gl != inv - paid:
            issues.append(f"رصيد المورد {p['code']} في الأستاذ ({ledger.fmt(gl)}) لا يطابق فواتيره ناقص دفعاته ({ledger.fmt(inv - paid)})")
    if issues and raise_on_fail:
        raise Err(422, "فشل تطابق الموردين مع الأستاذ: " + "؛ ".join(issues))
    return {"ok": not issues, "rows": rows, "issues": issues}


def status_report(s):
    """حالة السلسلة: لكل سطر أمر شراء الكمية المطلوبة والمستلمة، ولكل سطر استلام المفوتر، ولكل فاتورة المدفوع والمتبقي."""
    q = """SELECT l.id,d.doc_no,i.code item,l.qty,COALESCE((SELECT SUM(n.qty) FROM doc_lines n JOIN documents nd ON nd.company_id=n.company_id AND nd.id=n.doc_id WHERE n.company_id=l.company_id AND n.src_line_id=l.id AND nd.status='submitted'),0) next_qty
        FROM doc_lines l JOIN documents d ON d.company_id=l.company_id AND d.id=l.doc_id JOIN items i ON i.company_id=l.company_id AND i.id=l.item_id
        WHERE l.company_id=? AND d.doc_type=? AND d.status='submitted' ORDER BY d.doc_date,d.id,l.line_no"""
    f = lambda t, a, b: [{"line_id": r["id"], "doc_no": r["doc_no"], "item": r["item"], a: stock.fq(r["qty"]), b: stock.fq(r["next_qty"]), "remaining": stock.fq(r["qty"] - r["next_qty"])} for r in s.db.execute(q, (s.cid, t))]
    inv = [{"doc_no": r["doc_no"], "party_id": r["party_id"], "gross": ledger.fmt(r["gross"]), "paid": ledger.fmt(r["paid"]), "outstanding": ledger.fmt(r["gross"] - r["paid"])} for r in s.db.execute(
        """SELECT d.doc_no,x.party_id,x.gross,COALESCE((SELECT SUM(a.amount) FROM payment_allocations a JOIN documents p ON p.company_id=a.company_id AND p.id=a.payment_doc_id WHERE a.company_id=d.company_id AND a.invoice_doc_id=d.id AND p.status='submitted'),0) paid
        FROM documents d JOIN doc_amounts x ON x.company_id=d.company_id AND x.doc_id=d.id WHERE d.company_id=? AND d.doc_type='purchase-invoice' AND d.status='submitted' ORDER BY d.doc_date,d.id""", (s.cid,))]
    return {"orders": f("purchase-order", "ordered", "received"), "receipts": f("receipt", "received", "billed"), "invoices": inv}


def set_payable_account(s, party_code, account):
    p = _supplier(s, party_code)
    if not s.db.execute("SELECT 1 FROM accounts WHERE company_id=? AND code=?", (s.cid, account)).fetchone():
        raise Err(422, "الحساب غير موجود")
    s.db.execute("INSERT INTO party_accounts VALUES(?,?,?,?) ON CONFLICT(company_id,party_id,role) DO UPDATE SET account_code=excluded.account_code", (s.cid, p["id"], "payable", account))
    audit(s.db, s.cid, s.user["id"], "party.payable_account", {"party": party_code, "account": account}); s.db.commit()
    return {"supplier": party_code, "payable_account": account}


CHECKS.extend([check_grni, check_ap])
SUBMIT = {"purchase-orders": submit_order, "receipts": submit_receipt, "purchase-invoices": submit_invoice, "payments": submit_payment, "purchase-returns": submit_return}
