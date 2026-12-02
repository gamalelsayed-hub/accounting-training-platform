# -*- coding: utf-8 -*-
"""تقارير من مصدر واحد: كل رقم مالي يُقرأ من journal_lines (الأستاذ)، وكل كمية من stock_moves/stock_bin.
تقرير التناسق يقارن التقارير ببعضها وبالمستندات الفعلية (بما فيها الملغاة والمرتجعات) ويعرض كل فحص بقيمه."""
from decimal import Decimal
from .core import Err
from . import ledger, stock, purchase, sales, statements

POSTED = "e.status IN('posted','reversed')"


def _f(m):
    return ledger.fmt(m) if m >= 0 else "-" + ledger.fmt(-m)


def _control(s, role_name, pa_role):
    db, cid = s.db, s.cid
    return sorted({r[0] for r in db.execute("SELECT account_code FROM account_roles WHERE company_id=? AND role=?", (cid, role_name))}
                  | {r[0] for r in db.execute("SELECT account_code FROM party_accounts WHERE company_id=? AND role=?", (cid, pa_role))})


def party_balances(s):
    """رصيد كل عميل ومورد من سطور الأستاذ الموسومة بالطرف على حسابات الذمم (الافتتاحي والمستندات كلها، والإلغاء بقيوده العكسية)."""
    db, cid = s.db, s.cid; out = {}
    for kind, rn, pr, sign in (("customer", "receivable", "receivable", 1), ("supplier", "payable", "payable", -1)):
        accts = _control(s, rn, pr); rows = []; tot = {a: 0 for a in accts}
        for p in db.execute("SELECT id,code,name FROM parties WHERE company_id=? AND kind=? ORDER BY id", (cid, kind)).fetchall():
            by = {}
            if accts:
                for r in db.execute(f"""SELECT l.account_code a,COALESCE(SUM(l.debit-l.credit),0) n FROM journal_lines l JOIN journal_entries e ON e.id=l.entry_id
                    WHERE l.company_id=? AND l.party_id=? AND l.account_code IN({','.join('?' * len(accts))}) AND {POSTED} GROUP BY l.account_code""", [cid, p["id"], *accts]):
                    by[r["a"]] = r["n"]; tot[r["a"]] += r["n"]
            bal = sum(by.values()) * sign
            rows.append({"code": p["code"], "name": p["name"], "balance": _f(bal), "by_account": {a: _f(v * sign) for a, v in by.items() if v}})
        out[kind + "s"] = rows
        out[kind + "_totals_by_account"] = {a: _f(v * sign) for a, v in tot.items()}
    return out


def stock_movements(s, item=None, warehouse=None):
    """حركة المخزون وقيمته من stock_moves (المصدر الوحيد للكميات)، مع نوع المستند ورقمه."""
    q = """SELECT m.move_date,m.voucher_type,m.qty,m.value,m.bal_qty,m.bal_value,m.reverses_id,w.code wc,i.code ic,d.doc_no
        FROM stock_moves m JOIN warehouses w ON w.company_id=m.company_id AND w.id=m.warehouse_id JOIN items i ON i.company_id=m.company_id AND i.id=m.item_id
        LEFT JOIN documents d ON d.company_id=m.company_id AND d.id=m.voucher_id WHERE m.company_id=?"""
    p = [s.cid]
    if item:
        q += " AND i.code=?"; p.append(item)
    if warehouse:
        q += " AND w.code=?"; p.append(warehouse)
    rows = [{"date": r["move_date"], "warehouse": r["wc"], "item": r["ic"], "doc_no": r["doc_no"], "type": r["voucher_type"], "reversal": r["reverses_id"] is not None,
             "qty": stock.fq(r["qty"]), "value": _f(r["value"]), "bal_qty": stock.fq(r["bal_qty"]), "bal_value": _f(r["bal_value"])}
            for r in s.db.execute(q + " ORDER BY m.id", p)]
    return {"rows": rows}


def _tb(s):
    return {r["account"]: int(Decimal(r["closing"]) * ledger.MINOR) for r in ledger.trial_balance(s)["rows"]}


def consistency(s):
    """يقارن كل تقرير بالآخر وبالمستندات. كل فحص: اسم، القيمتان، ok."""
    db, cid = s.db, s.cid; tb = _tb(s); checks = []

    def add(name, a, b, la, lb):
        checks.append({"check": name, la: _f(a), lb: _f(b), "ok": a == b})

    t = ledger.trial_balance(s); checks.append({"check": "ميزان المراجعة متوازن", "ok": t["balanced"]})
    for a in sorted(tb):
        add(f"الأستاذ = الميزان للحساب {a}", int(Decimal(ledger.account_ledger(s, a)["balance"]) * ledger.MINOR), tb[a], "ledger", "trial_balance")
    pb = party_balances(s)
    for kind, sign in (("customer", 1), ("supplier", -1)):
        for a, v in pb[kind + "_totals_by_account"].items():
            add(f"مجموع أرصدة {'العملاء' if sign == 1 else 'الموردين'} = الميزان للحساب {a}", int(Decimal(v) * ledger.MINOR) * sign, tb.get(a, 0), "parties_total", "trial_balance")
    r = stock.check_reconciliation(s)
    for x in r["accounts"]:
        checks.append({"check": f"قيمة المخزون = الميزان للحساب {x['account']}", "stock": x["stock_value"], "trial_balance": x["gl_balance"], "ok": x["ok"]})
    checks.append({"check": "حركات المخزون = أرصدته (لكل صنف ومستودع)", "ok": not [i for i in r["issues"] if "حركات" in i or "حركاته" in i or "قيمة متبقية" in i], "issues": r["issues"]})
    g = purchase.check_grni(s)
    if not g.get("skipped"):
        add(f"الاستلامات غير المفوترة = الميزان للحساب {g['account']}", int(Decimal(g["unbilled_receipts"]) * ledger.MINOR), -tb.get(g["account"], 0), "documents", "trial_balance")
    c = sales.check_cogs(s)
    if not c.get("skipped"):
        add("تكلفة المبيعات من المستندات = أثر المستندات في الأستاذ", int(Decimal(c["deliveries_cost_net_of_returns"]) * ledger.MINOR), int(Decimal(c["gl_cogs"]) * ledger.MINOR), "documents", "ledger")
        manual = db.execute(f"""SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_lines l JOIN journal_entries e ON e.id=l.entry_id WHERE l.company_id=? AND l.account_code=? AND {POSTED}
            AND NOT {purchase.entry_filter(('delivery', 'sales-return'))[0]}""", [cid, c["account"], *purchase.entry_filter(('delivery', 'sales-return'))[1]]).fetchone()[0]
        add(f"تكلفة المبيعات في الميزان = المستندات + القيود الأخرى للحساب {c['account']}", int(Decimal(c["gl_cogs"]) * ledger.MINOR) + manual, tb.get(c["account"], 0), "documents_plus_other", "trial_balance")
    for name, f in (("الموردون لكل مورد = فواتيره ناقص دفعاته ومرتجعاته", purchase.check_ap), ("العملاء لكل عميل = افتتاحيه وفواتيره ناقص مقبوضاته ومرتجعاته", sales.check_ar)):
        x = f(s); checks.append({"check": name, "ok": x["ok"], "issues": x["issues"]})
    cancelled = db.execute("SELECT count(*) FROM documents WHERE company_id=? AND status='cancelled'", (cid,)).fetchone()[0]
    orphan = db.execute("""SELECT count(*) FROM documents d JOIN journal_entries e ON e.company_id=d.company_id AND e.id=d.journal_entry_id
        WHERE d.company_id=? AND d.status='cancelled' AND e.status<>'reversed'""", (cid,)).fetchone()[0]
    checks.append({"check": "كل مستند ملغى قيده معكوس", "cancelled_documents": cancelled, "not_reversed": orphan, "ok": orphan == 0})
    live_moves = db.execute("""SELECT count(*) FROM stock_moves m JOIN documents d ON d.company_id=m.company_id AND d.id=m.voucher_id
        WHERE m.company_id=? AND d.status='cancelled' AND m.reverses_id IS NULL AND NOT EXISTS(SELECT 1 FROM stock_moves r WHERE r.reverses_id=m.id)""", (cid,)).fetchone()[0]
    checks.append({"check": "كل حركة مخزون لمستند ملغى معكوسة", "not_reversed": live_moves, "ok": live_moves == 0})
    dup = db.execute("""SELECT count(*) FROM (SELECT source_id FROM journal_entries WHERE company_id=? AND source_type='document' GROUP BY source_id HAVING count(*)>1) x""", (cid,)).fetchone()[0]
    checks.append({"check": "لكل مستند قيد واحد فقط (لا تكرار للأثر عبر مراحل السلسلة)", "documents_with_more_than_one_entry": dup, "ok": dup == 0})
    checks += statements.checks(s)
    return {"ok": all(c["ok"] for c in checks), "checks": checks}
