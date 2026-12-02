# -*- coding: utf-8 -*-
"""دورة البيع: أمر بيع ← تسليم ← فاتورة بيع ← سند قبض.
تكلفة البضاعة المباعة تُقيَّد عند التسليم (بالمتوسط المرجح لمستودع التسليم)، والإيراد والضريبة والذمة عند الفاتورة.
لا نسبة ضريبة ثابتة: تُقرأ من قالب الشركة. تعيد استخدام أدوات دورة الشراء نفسها (السلسلة، الحدود، التخصيص، الإلغاء)."""
import json
from decimal import Decimal
from .core import Err, audit
from . import ledger, stock, purchase
from .stock import QM, _r, _wh, _item, role, new_doc, _journal, _acct
from .purchase import (_tax, _period_open, _not_before, _lines_in, _rate, _qty, _ins_line, _amounts, _src, _run, _date, entry_filter)

KINDS = {"sales-orders": ("sales-order", "SO"), "deliveries": ("delivery", "DLV"), "sales-invoices": ("sales-invoice", "SINV"), "receipt-vouchers": ("payment-in", "RCT"), "sales-returns": ("sales-return", "SRT")}


def _customer(s, ref):
    r = s.db.execute("SELECT * FROM parties WHERE company_id=? AND code=?", (s.cid, ref)).fetchone() if isinstance(ref, str) else None
    if not r:
        raise Err(422, "العميل غير موجود")
    if r["kind"] != "customer":
        raise Err(422, "الطرف ليس عميلًا")
    return dict(r)


def _receivable(s, party):
    r = s.db.execute("SELECT account_code FROM party_accounts WHERE company_id=? AND party_id=? AND role='receivable'", (s.cid, party["id"])).fetchone()
    return r[0] if r else role(s.db, s.cid, "receivable")


def _party(s, pid):
    return dict(s.db.execute("SELECT * FROM parties WHERE company_id=? AND id=?", (s.cid, pid)).fetchone())


def submit_order(s, body):
    date = _date(body); cus = _customer(s, body.get("customer")); tax = _tax(s, body.get("tax_code")); ls = _lines_in(body)

    def go():
        _period_open(s, date)
        did = new_doc(s, "sales-order", "SO", date, body.get("memo"), {"customer": cus["code"], "tax_code": tax["code"], "tax_rate": tax["rate"]})
        net = 0
        for i, l in enumerate(ls, 1):
            q, u = _qty(l.get("qty"), i), _rate(l.get("rate"), i); v = _r(Decimal(q) / QM * u); net += v
            _ins_line(s, did, i, _item(s, l.get("item")), None, q, u, 0, v)
        _amounts(s, did, cus["id"], net, _r(Decimal(net) * Decimal(tax["rate"]) / 100))
        audit(s.db, s.cid, s.user["id"], "so.submit", {"doc": did})
        return did
    return _run(s, go)


def submit_delivery(s, body):
    date = _date(body); ls = _lines_in(body); cus = _customer(s, body.get("customer")) if body.get("customer") else None

    def go():
        nonlocal cus
        _period_open(s, date)
        did = new_doc(s, "delivery", "DLV", date, body.get("memo"), {"customer": body.get("customer")})
        total, cogs, prior, groups = 0, 0, [], {}
        for i, l in enumerate(ls, 1):
            wh = _wh(s, l.get("warehouse")); q = _qty(l.get("qty"), i)
            if l.get("so_line_id") is not None:
                p = _src(s, l["so_line_id"], "sales-order", i)
                item, u, srcid = p["item_id"], p["unit_minor"], p["id"]; prior.append((p["doc_date"], p["doc_no"]))
                if cus and cus["id"] != p["party_id"]:
                    raise Err(422, f"السطر {i}: أمر البيع لعميل مختلف")
                cus = cus or _party(s, p["party_id"])
            else:
                if not cus:
                    raise Err(422, "العميل مطلوب للتسليم المباشر")
                item, u, srcid = _item(s, l.get("item")), _rate(l.get("rate"), i), None
            _not_before(date, prior, "أمر البيع")
            v, _ = stock.move_out(s, wh, item, date, q, "delivery", did)       # التكلفة بالمتوسط المرجح الحالي للمستودع
            sale = _r(Decimal(q) / QM * u)
            _ins_line(s, did, i, item, wh["id"], q, u, v, sale, srcid)
            k = (wh["id"], _acct(wh), wh["branch_id"]); groups[k] = groups.get(k, 0) + v
            total += sale; cogs += v
        lines = []
        for (w, acct, br), v in groups.items():
            if v:
                lines += [{"account": role(s.db, s.cid, "cogs"), "debit": ledger.fmt(v), "credit": "0", "warehouse_id": w, "branch_id": br, "party_id": cus["id"]},
                          {"account": acct, "credit": ledger.fmt(v), "debit": "0", "warehouse_id": w, "branch_id": br}]
        _journal(s, date, "تسليم بضاعة (تكلفة المبيعات)", lines, did)
        _amounts(s, did, cus["id"], total, 0)
        audit(s.db, s.cid, s.user["id"], "delivery.submit", {"doc": did, "cogs": cogs})
        return did
    return _run(s, go)


def submit_invoice(s, body):
    date = _date(body); ls = _lines_in(body); tax = _tax(s, body.get("tax_code"))

    def go():
        _period_open(s, date)
        cus, prior, per_line = None, [], []
        for i, l in enumerate(ls, 1):
            r = _src(s, l.get("delivery_line_id"), "delivery", i)
            if cus and cus["id"] != r["party_id"]:
                raise Err(422, f"السطر {i}: التسليم لعميل مختلف")
            cus = cus or _party(s, r["party_id"])
            prior.append((r["doc_date"], r["doc_no"])); per_line.append((i, l, r))
        _not_before(date, prior, "التسليم")
        ar = _receivable(s, cus)
        did = new_doc(s, "sales-invoice", "SINV", date, body.get("memo"), {"customer": cus["code"], "tax_code": tax["code"], "tax_rate": tax["rate"], "receivable_account": ar})
        net, groups = 0, {}
        for i, l, r in per_line:
            q = _qty(l.get("qty"), i); u = _rate(l.get("rate"), i) if l.get("rate") not in (None, "") else r["unit_minor"]
            n = _r(Decimal(q) / QM * u)
            _ins_line(s, did, i, r["item_id"], r["warehouse_id"], q, u, 0, n, r["id"])      # الحد على الكمية المسلّمة غير المفوترة يفرضه trigger
            net += n; groups[r["warehouse_id"]] = groups.get(r["warehouse_id"], 0) + n
        tx = _r(Decimal(net) * Decimal(tax["rate"]) / 100)
        if tx and not tax["output_account"]:
            raise Err(422, "قالب الضريبة بلا حساب مخرجات")
        lines = [{"account": ar, "debit": ledger.fmt(net + tx), "credit": "0", "party_id": cus["id"]}]
        for w, v in groups.items():
            br = s.db.execute("SELECT branch_id FROM warehouses WHERE company_id=? AND id=?", (s.cid, w)).fetchone()[0]
            if v:
                lines.append({"account": role(s.db, s.cid, "sales"), "credit": ledger.fmt(v), "debit": "0", "warehouse_id": w, "branch_id": br})
        if tx:
            lines.append({"account": tax["output_account"], "credit": ledger.fmt(tx), "debit": "0"})
        _journal(s, date, "فاتورة بيع", lines, did)
        _amounts(s, did, cus["id"], net, tx)
        audit(s.db, s.cid, s.user["id"], "sinv.submit", {"doc": did})
        return did
    return _run(s, go)


def submit_voucher(s, body):
    date = _date(body); cus = _customer(s, body.get("customer")); allocs = body.get("allocations"); method = body.get("method")
    if method not in ("cash", "bank"):
        raise Err(422, "طريقة القبض: cash أو bank")
    if not isinstance(allocs, list) or not allocs or not all(isinstance(a, dict) for a in allocs):
        raise Err(422, "تخصيص السند على فاتورة واحدة على الأقل مطلوب")

    def go():
        _period_open(s, date)
        rows, prior, total, opening = [], [], 0, 0
        for i, a in enumerate(allocs, 1):
            if a.get("opening") is True:                    # تحصيل من الرصيد الافتتاحي للعميل
                m = ledger.to_minor(a.get("amount"), f"مبلغ التخصيص {i}")
                if m <= 0 or opening:
                    raise Err(422, f"التخصيص {i}: مبلغ الرصيد الافتتاحي موجب ويُذكر مرة واحدة")
                opening = m; total += m
                continue
            inv = s.db.execute("SELECT d.*,x.party_id FROM documents d JOIN doc_amounts x ON x.company_id=d.company_id AND x.doc_id=d.id WHERE d.company_id=? AND d.id=? AND d.doc_type='sales-invoice'", (s.cid, a.get("invoice_id"))).fetchone()
            if not inv or inv["status"] != "submitted":
                raise Err(422, f"التخصيص {i}: الفاتورة غير موجودة أو ملغاة")
            if inv["party_id"] != cus["id"]:
                raise Err(422, f"التخصيص {i}: الفاتورة لعميل مختلف")
            m = ledger.to_minor(a.get("amount"), f"مبلغ التخصيص {i}")
            if m <= 0:
                raise Err(422, f"التخصيص {i}: المبلغ يجب أن يكون موجبًا")
            rows.append((inv, m)); prior.append((inv["doc_date"], inv["doc_no"])); total += m
        if body.get("amount") not in (None, "") and ledger.to_minor(body["amount"]) != total:
            raise Err(422, "مبلغ السند لا يساوي مجموع التخصيصات؛ الدفعات المقدمة من العملاء غير مدعومة بعد")
        _not_before(date, prior, "الفاتورة")
        did = new_doc(s, "payment-in", "RCT", date, body.get("memo"), {"customer": cus["code"], "method": method})
        _amounts(s, did, cus["id"], total, 0)
        by = {}
        for inv, m in rows:
            s.db.execute("INSERT INTO payment_allocations(company_id,payment_doc_id,invoice_doc_id,amount) VALUES(?,?,?,?)", (s.cid, did, inv["id"], m))
            acct = json.loads(inv["data"])["receivable_account"]; by[acct] = by.get(acct, 0) + m
        if opening:
            s.db.execute("INSERT INTO opening_allocations(company_id,payment_doc_id,party_id,amount) VALUES(?,?,?,?)", (s.cid, did, cus["id"], opening))
            acct = _receivable(s, cus); by[acct] = by.get(acct, 0) + opening
        lines = [{"account": role(s.db, s.cid, method), "debit": ledger.fmt(total), "credit": "0"}]
        lines += [{"account": a, "credit": ledger.fmt(v), "debit": "0", "party_id": cus["id"]} for a, v in by.items()]
        _journal(s, date, "سند قبض", lines, did)
        audit(s.db, s.cid, s.user["id"], "receipt-voucher.submit", {"doc": did})
        return did
    return _run(s, go)


def submit_return(s, body):
    """مرتجع مبيعات: من سطور فاتورة بيع. يعيد المخزون بتكلفة التسليم الأصلية (لا بالمتوسط الحالي) فيعكس تكلفة المبيعات بدقة،
    ويقيّد مردودات المبيعات والضريبة ويُخفض ذمة العميل. يُخصَّص على الفاتورة الأصلية ولا يتجاوز رصيدها المتبقي."""
    date = _date(body); ls = _lines_in(body)

    def go():
        _period_open(s, date)
        cus, prior, per = None, [], []
        for i, l in enumerate(ls, 1):
            r = _src(s, l.get("invoice_line_id"), "sales-invoice", i)
            if cus and cus["id"] != r["party_id"]:
                raise Err(422, f"السطر {i}: الفاتورة لعميل مختلف")
            cus = cus or _party(s, r["party_id"])
            prior.append((r["doc_date"], r["doc_no"])); per.append((i, l, r))
        _not_before(date, prior, "الفاتورة")
        did = new_doc(s, "sales-return", "SRT", date, body.get("memo"), {"customer": cus["code"]})
        cost_dr, cogs_cr, allocs, net_t, tax_t = {}, {}, {}, 0, 0
        for i, l, r in per:
            q = _qty(l.get("qty"), i)
            dl = s.db.execute("SELECT id,qty,value_minor FROM doc_lines WHERE company_id=? AND id=?", (s.cid, r["src_line_id"])).fetchone()
            before = s.db.execute("""SELECT COALESCE(SUM(n.qty),0),COALESCE(SUM(n.value_minor),0) FROM doc_lines n JOIN documents nd ON nd.company_id=n.company_id AND nd.id=n.doc_id
                JOIN doc_lines ii ON ii.company_id=n.company_id AND ii.id=n.src_line_id WHERE n.company_id=? AND ii.src_line_id=? AND nd.doc_type='sales-return' AND nd.status='submitted'""", (s.cid, dl["id"])).fetchone()
            if before[0] + q > dl["qty"]:
                raise Err(422, f"السطر {i}: المرتجع يتجاوز الكمية المسلّمة")
            cost = _r(Decimal(dl["value_minor"]) * (before[0] + q) / dl["qty"]) - before[1]        # تكلفة التسليم الأصلية بتراكم دقيق
            wh = _wh(s, l["warehouse"]) if l.get("warehouse") else dict(s.db.execute("SELECT * FROM warehouses WHERE company_id=? AND id=?", (s.cid, r["warehouse_id"])).fetchone())
            stock.move_in(s, wh, r["item_id"], date, q, cost, "sales-return", did)
            n = purchase._return_net(s, r, q)
            _ins_line(s, did, i, r["item_id"], wh["id"], q, r["unit_minor"], cost, n, r["id"])
            k = (wh["id"], _acct(wh), wh["branch_id"]); cost_dr[k] = cost_dr.get(k, 0) + cost
            rv = (r["warehouse_id"], s.db.execute("SELECT branch_id FROM warehouses WHERE company_id=? AND id=?", (s.cid, r["warehouse_id"])).fetchone()[0])
            g = allocs.setdefault(r["doc_id"], {"net": 0, "rev": {}}); g["net"] += n; g["rev"][rv] = g["rev"].get(rv, 0) + n
            cogs_cr[k] = cogs_cr.get(k, 0) + cost
        lines = []
        for inv_id, g in allocs.items():
            d, rate, tacct = purchase._invoice_group(s, {"doc_id": inv_id}, "output_account")
            tx = purchase._return_tax(s, inv_id, g["net"], rate)
            if tx and not tacct:
                raise Err(422, "حساب ضريبة المخرجات للفاتورة الأصلية غير معرّف")
            g.update(tax=tx, gross=g["net"] + tx)
            for (w, br), v in g["rev"].items():
                lines.append({"account": role(s.db, s.cid, "sales_returns"), "debit": ledger.fmt(v), "credit": "0", "warehouse_id": w, "branch_id": br})
            if tx:
                lines.append({"account": tacct, "debit": ledger.fmt(tx), "credit": "0"})
            lines.append({"account": d["receivable_account"], "credit": ledger.fmt(g["net"] + tx), "debit": "0", "party_id": cus["id"]})
            net_t += g["net"]; tax_t += tx
        for (w, acct, br), v in cost_dr.items():
            if v:
                lines += [{"account": acct, "debit": ledger.fmt(v), "credit": "0", "warehouse_id": w, "branch_id": br},
                          {"account": role(s.db, s.cid, "cogs"), "credit": ledger.fmt(v), "debit": "0", "warehouse_id": w, "branch_id": br, "party_id": cus["id"]}]
        _journal(s, date, "مرتجع مبيعات", lines, did)
        _amounts(s, did, cus["id"], net_t, tax_t)
        for inv_id, g in allocs.items():
            s.db.execute("INSERT INTO payment_allocations(company_id,payment_doc_id,invoice_doc_id,amount) VALUES(?,?,?,?)", (s.cid, did, inv_id, g["gross"]))
        audit(s.db, s.cid, s.user["id"], "sales-return.submit", {"doc": did})
        return did
    return _run(s, go)


def check_cogs(s, raise_on_fail=False):
    """مصدران مستقلان: رصيد تكلفة المبيعات الناتج عن مستندات التسليم في الأستاذ = مجموع تكلفة سطور التسليمات النشطة."""
    db, cid = s.db, s.cid; issues = []
    try:
        acct = role(db, cid, "cogs")
    except Err:
        return {"ok": True, "issues": [], "skipped": True}
    f, p = entry_filter(("delivery", "sales-return"))
    gl = db.execute("SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_lines l JOIN journal_entries e ON e.id=l.entry_id WHERE l.company_id=? AND l.account_code=? AND e.status IN('posted','reversed') AND " + f, [cid, acct, *p]).fetchone()[0]
    sums = {r[0]: r[1] for r in db.execute("SELECT d.doc_type,COALESCE(SUM(l.value_minor),0) FROM doc_lines l JOIN documents d ON d.company_id=l.company_id AND d.id=l.doc_id WHERE l.company_id=? AND d.doc_type IN('delivery','sales-return') AND d.status='submitted' GROUP BY d.doc_type", (cid,))}
    doc = sums.get("delivery", 0) - sums.get("sales-return", 0)
    gross_deliveries = sums.get("delivery", 0)
    mv = db.execute("SELECT COALESCE(-SUM(m.value),0) FROM stock_moves m JOIN documents d ON d.company_id=m.company_id AND d.id=m.voucher_id WHERE m.company_id=? AND m.voucher_type='delivery' AND d.doc_type='delivery'", (cid,)).fetchone()[0]
    if gl != doc:
        issues.append(f"تكلفة المبيعات في الأستاذ ({ledger.fmt(gl)}) لا تطابق تكلفة التسليمات ({ledger.fmt(doc)})")
    if mv != gross_deliveries:
        issues.append(f"صافي قيمة حركات المخزون للتسليمات ({ledger.fmt(mv)}) لا يطابق تكلفة التسليمات ({ledger.fmt(gross_deliveries)})")
    if issues and raise_on_fail:
        raise Err(422, "فشل تطابق تكلفة المبيعات: " + "؛ ".join(issues))
    return {"ok": not issues, "account": acct, "gl_cogs": ledger.fmt(gl), "deliveries_cost_net_of_returns": ledger.fmt(doc), "issues": issues}


def check_ar(s, raise_on_fail=False):
    """لكل عميل: رصيده المدين في الأستاذ (الافتتاحي ومستندات البيع والقبض والمرتجع) = افتتاحيه غير المحصّل + فواتيره النشطة ناقصًا تخصيصات السندات والمرتجعات النشطة."""
    db, cid = s.db, s.cid; issues, rows = [], []
    accts = sorted({r[0] for r in db.execute("SELECT account_code FROM account_roles WHERE company_id=? AND role='receivable'", (cid,))} | {r[0] for r in db.execute("SELECT account_code FROM party_accounts WHERE company_id=? AND role='receivable'", (cid,))})
    f, fp = entry_filter(("opening", "sales-invoice", "payment-in", "sales-return"))
    for p in db.execute("SELECT id,code FROM parties WHERE company_id=? AND kind='customer' ORDER BY id", (cid,)).fetchall():
        gl = 0
        if accts:
            gl = db.execute(f"SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_lines l JOIN journal_entries e ON e.id=l.entry_id WHERE l.company_id=? AND l.party_id=? AND l.account_code IN({','.join('?' * len(accts))}) AND e.status IN('posted','reversed') AND " + f, [cid, p["id"], *accts, *fp]).fetchone()[0]
        inv = db.execute("SELECT COALESCE(SUM(x.gross),0) FROM doc_amounts x JOIN documents d ON d.company_id=x.company_id AND d.id=x.doc_id WHERE x.company_id=? AND x.party_id=? AND d.doc_type='sales-invoice' AND d.status='submitted'", (cid, p["id"])).fetchone()[0]
        paid = db.execute("SELECT COALESCE(SUM(a.amount),0) FROM payment_allocations a JOIN documents d ON d.company_id=a.company_id AND d.id=a.payment_doc_id JOIN doc_amounts x ON x.company_id=d.company_id AND x.doc_id=d.id WHERE a.company_id=? AND x.party_id=? AND d.doc_type IN('payment-in','sales-return') AND d.status='submitted'", (cid, p["id"])).fetchone()[0]
        op = ledger.to_minor(db.execute("SELECT opening FROM parties WHERE company_id=? AND id=?", (cid, p["id"])).fetchone()[0])
        opc = db.execute("SELECT COALESCE(SUM(a.amount),0) FROM opening_allocations a JOIN documents d ON d.company_id=a.company_id AND d.id=a.payment_doc_id WHERE a.company_id=? AND a.party_id=? AND d.status='submitted'", (cid, p["id"])).fetchone()[0]
        rows.append({"customer": p["code"], "gl": ledger.fmt(gl), "opening_outstanding": ledger.fmt(op - opc), "invoices": ledger.fmt(inv), "collected_or_credited": ledger.fmt(paid), "outstanding": ledger.fmt(op - opc + inv - paid)})
        if gl != op - opc + inv - paid:
            issues.append(f"رصيد العميل {p['code']} في الأستاذ ({ledger.fmt(gl)}) لا يطابق افتتاحيه وفواتيره ناقص مقبوضاته ومرتجعاته ({ledger.fmt(op - opc + inv - paid)})")
    if issues and raise_on_fail:
        raise Err(422, "فشل تطابق العملاء مع الأستاذ: " + "؛ ".join(issues))
    return {"ok": not issues, "rows": rows, "issues": issues}


def status_report(s):
    q = """SELECT l.id,d.doc_no,i.code item,l.qty,COALESCE((SELECT SUM(n.qty) FROM doc_lines n JOIN documents nd ON nd.company_id=n.company_id AND nd.id=n.doc_id WHERE n.company_id=l.company_id AND n.src_line_id=l.id AND nd.status='submitted'),0) next_qty
        FROM doc_lines l JOIN documents d ON d.company_id=l.company_id AND d.id=l.doc_id JOIN items i ON i.company_id=l.company_id AND i.id=l.item_id
        WHERE l.company_id=? AND d.doc_type=? AND d.status='submitted' ORDER BY d.doc_date,d.id,l.line_no"""
    f = lambda t, a, b: [{"line_id": r["id"], "doc_no": r["doc_no"], "item": r["item"], a: stock.fq(r["qty"]), b: stock.fq(r["next_qty"]), "remaining": stock.fq(r["qty"] - r["next_qty"])} for r in s.db.execute(q, (s.cid, t))]
    inv = [{"doc_no": r["doc_no"], "party_id": r["party_id"], "gross": ledger.fmt(r["gross"]), "collected": ledger.fmt(r["paid"]), "outstanding": ledger.fmt(r["gross"] - r["paid"])} for r in s.db.execute(
        """SELECT d.doc_no,x.party_id,x.gross,COALESCE((SELECT SUM(a.amount) FROM payment_allocations a JOIN documents p ON p.company_id=a.company_id AND p.id=a.payment_doc_id WHERE a.company_id=d.company_id AND a.invoice_doc_id=d.id AND p.status='submitted'),0) paid
        FROM documents d JOIN doc_amounts x ON x.company_id=d.company_id AND x.doc_id=d.id WHERE d.company_id=? AND d.doc_type='sales-invoice' AND d.status='submitted' ORDER BY d.doc_date,d.id""", (s.cid,))]
    return {"orders": f("sales-order", "ordered", "delivered"), "deliveries": f("delivery", "delivered", "billed"), "invoices": inv}


def set_receivable_account(s, party_code, account):
    p = _customer(s, party_code)
    if not s.db.execute("SELECT 1 FROM accounts WHERE company_id=? AND code=?", (s.cid, account)).fetchone():
        raise Err(422, "الحساب غير موجود")
    s.db.execute("INSERT INTO party_accounts VALUES(?,?,?,?) ON CONFLICT(company_id,party_id,role) DO UPDATE SET account_code=excluded.account_code", (s.cid, p["id"], "receivable", account))
    audit(s.db, s.cid, s.user["id"], "party.receivable_account", {"party": party_code, "account": account}); s.db.commit()
    return {"customer": party_code, "receivable_account": account}


purchase.KINDS.update(KINDS)
purchase.TYPE_KIND.update({v[0]: k for k, v in KINDS.items()})
purchase.SUBMIT.update({"sales-orders": submit_order, "deliveries": submit_delivery, "sales-invoices": submit_invoice, "receipt-vouchers": submit_voucher, "sales-returns": submit_return})
purchase.CHECKS.extend([check_cogs, check_ar])
