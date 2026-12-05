# -*- coding: utf-8 -*-
"""رصيد افتتاحي لطرف أو صنف أُضيف بعد إنشاء الشركة، بقيد ترحيل حقيقي لا برقم يُكتب في الواجهة:
 - الطرف: قيد من نوع «opening» (مدين العملاء/دائن الموردين بحساب الطرف مع party_id) مقابل حساب حقوق ملكية تختاره، ويُحدَّث parties.opening ليظهر في كشوف التحصيل والسداد.
 - الصنف: opening_stock + حركة مخزون دخول + قيد (مدين حساب مخزون المستودع) مقابل حساب حقوق ملكية، ثم تُفحص مطابقة المخزون مع الأستاذ.
يُرفض إن كان للطرف/الصنف حركة سابقة، أو رصيد افتتاحي سابق، أو كان الحساب المقابل ليس من حقوق الملكية (3xxx). لا يُغيَّر أي رصيد قائم."""
from decimal import Decimal
from .core import Err, audit
from . import ledger, stock


def _open_date(s):
    r = s.db.execute("SELECT doc_date FROM documents WHERE company_id=? AND doc_type='opening' ORDER BY id LIMIT 1", (s.cid,)).fetchone()
    if r: return r[0]
    r = s.db.execute("SELECT MIN(start_date) FROM fiscal_periods WHERE company_id=?", (s.cid,)).fetchone()
    if not r or not r[0]: raise Err(422, "لا توجد فترة محاسبية")
    return r[0]


def _offset(s, code):
    code = str(code or "3100")
    if not code.startswith("3") or not s.db.execute("SELECT 1 FROM accounts WHERE company_id=? AND code=?", (s.cid, code)).fetchone():
        raise Err(422, "الحساب المقابل يجب أن يكون حساب حقوق ملكية موجودًا (يبدأ بـ 3)")
    return code


def _amount(v, what):
    try: d = Decimal(str(v))
    except Exception: raise Err(422, f"{what} غير صالح")
    if not d.is_finite() or d <= 0 or d > Decimal("1000000000"): raise Err(422, f"{what}: رقم موجب حتى مليار")
    return d


def party_opening(s, code, body):
    db = s.db
    p = db.execute("SELECT * FROM parties WHERE company_id=? AND code=?", (s.cid, code)).fetchone()
    if not p: raise Err(404, "الطرف غير موجود")
    if p["opening"] not in ("0", "0.00", None, ""): raise Err(409, "للطرف رصيد افتتاحي مسجل")
    if db.execute("SELECT 1 FROM journal_lines WHERE company_id=? AND party_id=? LIMIT 1", (s.cid, p["id"])).fetchone():
        raise Err(409, "للطرف حركات مسجلة، فلا يُضاف له رصيد افتتاحي")
    amt = _amount(body.get("amount"), "المبلغ"); off = _offset(s, body.get("offset"))
    from .sales import _receivable
    from .purchase import _payable
    cust = p["kind"] == "customer"; acct = _receivable(s, dict(p)) if cust else _payable(s, dict(p))
    date = _open_date(s); a = ledger.fmt(ledger.to_minor(str(amt), "المبلغ"))
    lines = [{"account": acct, "debit": a if cust else "0", "credit": "0" if cust else a, "party_id": p["id"]},
             {"account": off, "debit": "0" if cust else a, "credit": a if cust else "0"}]
    try:
        db.begin()
        oid = stock.new_doc(s, "opening", "OPN", date, "رصيد افتتاحي لطرف", {"source": "party", "party": code})
        stock._journal(s, date, f"رصيد افتتاحي: {p['name']}", lines, oid)
        db.execute("UPDATE parties SET opening=? WHERE company_id=? AND id=?", (a, s.cid, p["id"]))
        audit(db, s.cid, s.user["id"], "party.opening", {"code": code, "amount": a, "offset": off}); db.commit()
    except Exception:
        db.rollback(); raise
    return {"ok": True, "party": code, "opening": a, "account": acct, "offset": off, "date": date}


def item_opening(s, code, body):
    db = s.db
    it = db.execute("SELECT * FROM items WHERE company_id=? AND code=?", (s.cid, code)).fetchone()
    if not it: raise Err(404, "الصنف غير موجود")
    wh = db.execute("SELECT * FROM warehouses WHERE company_id=? AND code=?", (s.cid, body.get("warehouse"))).fetchone()
    if not wh: raise Err(422, "المستودع غير موجود")
    if db.execute("SELECT 1 FROM stock_moves WHERE company_id=? AND item_id=? LIMIT 1", (s.cid, it["id"])).fetchone():
        raise Err(409, "للصنف حركات مخزون، فلا يُضاف له رصيد افتتاحي")
    qty = _amount(body.get("qty"), "الكمية"); cost = _amount(body.get("cost"), "تكلفة الوحدة"); off = _offset(s, body.get("offset"))
    q = stock.to_qty(str(qty)); date = _open_date(s)
    v = stock._r(Decimal(q) / stock.QM * Decimal(ledger.to_minor(str(cost), "تكلفة")))
    wh = dict(wh)
    try:
        db.begin()
        db.execute("INSERT INTO opening_stock VALUES(?,?,?,?,?)", (s.cid, wh["id"], it["id"], str(qty), str(cost)))
        oid = stock.new_doc(s, "opening", "OPN", date, "رصيد افتتاحي لصنف", {"source": "item", "item": code})
        stock.move_in(s, wh, it["id"], date, q, v, "opening", oid)
        lines = [{"account": wh["stock_account"], "debit": ledger.fmt(v), "credit": "0", "warehouse_id": wh["id"], "branch_id": wh["branch_id"]},
                 {"account": off, "debit": "0", "credit": ledger.fmt(v)}]
        stock._journal(s, date, f"رصيد افتتاحي: {it['name']}", lines, oid)
        stock.check_reconciliation(s, raise_on_fail=True)
        audit(db, s.cid, s.user["id"], "item.opening", {"code": code, "qty": str(qty), "cost": str(cost), "warehouse": body.get("warehouse")}); db.commit()
    except Exception:
        db.rollback(); raise
    return {"ok": True, "item": code, "warehouse": body.get("warehouse"), "qty": str(qty), "value": ledger.fmt(v), "date": date}
