# -*- coding: utf-8 -*-
"""محرك التدريب: ترحيل المستندات إلى قيود، ومقارنة قيد المتدرب بالقيد الصحيح.
لا يعرف شيئًا عن الشاشات أو قاعدة البيانات؛ يعمل على بيانات بسيطة."""
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP

D = lambda x: Decimal(str(x)).quantize(Decimal("0.01"), ROUND_HALF_UP)


@dataclass(frozen=True)
class Line:
    account: str
    debit: Decimal = D(0)
    credit: Decimal = D(0)

    def net(self):  # مدين موجب، دائن سالب
        return self.debit - self.credit


def L(account, debit=0, credit=0):
    return Line(account, D(debit), D(credit))


def is_balanced(lines):
    return sum(l.debit for l in lines) == sum(l.credit for l in lines)


def net_by_account(lines):
    out = {}
    for l in lines:
        out[l.account] = out.get(l.account, D(0)) + l.net()
    return {a: v for a, v in out.items() if v != 0}


# ---------- ترحيل المستندات ----------
def post_sales_invoice(net, tax_rate, cost, on_credit, roles):
    """فاتورة مبيعات + قيد إخراج التكلفة. roles: خريطة الأدوار إلى أرقام الحسابات."""
    tax = D(D(net) * D(tax_rate))
    total = D(net) + tax
    debit_acc = roles["receivable"] if on_credit else roles["cash"]
    lines = [L(debit_acc, debit=total), L(roles["revenue"], credit=net)]
    if tax:
        lines.append(L(roles["output_tax"], credit=tax))
    if cost:
        lines += [L(roles["cogs"], debit=cost), L(roles["inventory"], credit=cost)]
    return lines


def post_purchase_invoice(net, tax_rate, roles, on_credit=True):
    tax = D(D(net) * D(tax_rate))
    lines = [L(roles["inventory"], debit=net)]
    if tax:
        lines.append(L(roles["input_tax"], debit=tax))
    lines.append(L(roles["payable"] if on_credit else roles["cash"], credit=D(net) + tax))
    return lines


def post_receipt(amount, roles, discount=0):
    lines = [L(roles["cash"], debit=amount)]
    if discount:
        lines.append(L(roles["discount_allowed"], debit=discount))
    lines.append(L(roles["receivable"], credit=D(amount) + D(discount)))
    return lines


# ---------- المقارنة ----------
@dataclass
class Result:
    status: str                  # correct / accepted_variant / unbalanced / wrong
    diffs: list = field(default_factory=list)
    hints: list = field(default_factory=list)


def _diff(expected, actual):
    e, a = net_by_account(expected), net_by_account(actual)
    out = []
    for acc in sorted(set(e) | set(a)):
        ev, av = e.get(acc, D(0)), a.get(acc, D(0))
        if ev == av:
            continue
        if acc not in a:
            kind = "missing"
        elif acc not in e:
            kind = "extra"
        elif (ev > 0) != (av > 0):
            kind = "wrong_side"
        else:
            kind = "wrong_amount"
        out.append({"account": acc, "kind": kind, "expected": ev, "actual": av})
    return out


def _match(pattern, diffs, expected, actual):
    """نمط الخطأ الشائع: missing_account / extra_account / wrong_side_account / all_sides_swapped."""
    kinds = {(d["kind"], d["account"]) for d in diffs}
    if "missing_account" in pattern:
        return ("missing", pattern["missing_account"]) in kinds
    if "extra_account" in pattern:
        return ("extra", pattern["extra_account"]) in kinds
    if "wrong_side_account" in pattern:
        return ("wrong_side", pattern["wrong_side_account"]) in kinds
    if pattern.get("all_sides_swapped"):
        e = net_by_account(expected)
        return bool(e) and net_by_account(actual) == {k: -v for k, v in e.items()}
    return False


def compare(submitted, variants, mistakes=()):
    """variants: قيود صحيحة مقبولة (الأول هو الأساسي). mistakes: [{pattern, hint}]"""
    if not is_balanced(submitted):
        return Result("unbalanced", hints=["القيد غير متوازن: مجموع المدين لا يساوي مجموع الدائن."])
    target = net_by_account(submitted)
    for i, v in enumerate(variants):
        if net_by_account(v) == target:
            return Result("correct" if i == 0 else "accepted_variant")
    main = variants[0]
    diffs = _diff(main, submitted)
    hints = [m["hint"] for m in mistakes if _match(m["pattern"], diffs, main, submitted)]
    return Result("wrong", diffs, hints)


# ---------- ميزان المراجعة ----------
def trial_balance(entries):
    """entries: قائمة قيود (كل قيد قائمة Line). يرجع {حساب: (مدين, دائن)} بالرصيد الصافي."""
    tot = {}
    for e in entries:
        for acc, v in net_by_account(e).items():
            tot[acc] = tot.get(acc, D(0)) + v
    tb = {a: ((v, D(0)) if v > 0 else (D(0), -v)) for a, v in tot.items() if v != 0}
    td = sum(d for d, _ in tb.values()); tc = sum(c for _, c in tb.values())
    return tb, td, tc


def weighted_avg_cost(batches, sold_qty):
    """batches: [(كمية, سعر الوحدة)] -> تكلفة الكمية المباعة بالمتوسط المرجح."""
    qty = sum(D(q) for q, _ in batches)
    value = sum(D(q) * D(p) for q, p in batches)
    return D(value / qty * D(sold_qty))
