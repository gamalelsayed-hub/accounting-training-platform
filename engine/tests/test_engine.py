import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from engine import *

ROLES = {"cash": "1100", "receivable": "1200", "inventory": "1300", "revenue": "4100",
         "output_tax": "2200", "input_tax": "1400", "payable": "2100", "cogs": "5100",
         "discount_allowed": "4200"}

MISTAKES = [
    {"pattern": {"missing_account": "5100"}, "hint": "نسيت قيد إخراج التكلفة من المخزون."},
    {"pattern": {"missing_account": "2200"}, "hint": "الضريبة تُسجَّل في حساب مستقل، لا تُحسب من الإيراد."},
    {"pattern": {"all_sides_swapped": True}, "hint": "عكست الأطراف: المدين صار دائنًا."},
]


def correct():
    return post_sales_invoice(1000, "0.15", 600, on_credit=False, roles=ROLES)


def test_sales_invoice_entry_and_balance():
    lines = correct()
    assert is_balanced(lines)
    assert net_by_account(lines) == {"1100": D(1150), "4100": D(-1000), "2200": D(-150),
                                     "5100": D(600), "1300": D(-600)}


def test_exact_match_is_correct():
    assert compare(correct(), [correct()], MISTAKES).status == "correct"


def test_order_and_split_do_not_matter():
    shuffled = [L("4100", credit=1000), L("1100", debit=1150), L("5100", debit=300),
                L("5100", debit=300), L("1300", credit=600), L("2200", credit=150)]
    assert compare(shuffled, [correct()]).status == "correct"


def test_variant_without_tax_is_accepted():
    no_tax = post_sales_invoice(1150, 0, 600, False, ROLES)       # الضريبة مدمجة في الإيراد
    r = compare(no_tax, [correct(), no_tax])
    assert r.status == "accepted_variant"


def test_unbalanced_is_rejected_first():
    r = compare([L("1100", debit=1150), L("4100", credit=1000)], [correct()])
    assert r.status == "unbalanced"


def test_missing_cogs_hint():
    sub = [l for l in correct() if l.account not in ("5100", "1300")]
    r = compare(sub, [correct()], MISTAKES)
    assert r.status == "wrong"
    assert {d["account"] for d in r.diffs} == {"5100", "1300"}
    assert "إخراج التكلفة" in r.hints[0]


def test_missing_tax_hint():
    sub = [L("1100", debit=1150), L("4100", credit=1150), L("5100", debit=600), L("1300", credit=600)]
    r = compare(sub, [correct()], MISTAKES)
    assert any("الضريبة" in h for h in r.hints)


def test_swapped_sides_hint():
    sub = [L(l.account, debit=l.credit, credit=l.debit) for l in correct()]
    r = compare(sub, [correct()], MISTAKES)
    assert any("عكست" in h for h in r.hints)


def test_wrong_amount_detected():
    sub = post_sales_invoice(1000, "0.15", 650, False, ROLES)
    r = compare(sub, [correct()])
    kinds = {(d["account"], d["kind"]) for d in r.diffs}
    assert ("5100", "wrong_amount") in kinds and ("1300", "wrong_amount") in kinds


def test_purchase_and_receipt():
    p = post_purchase_invoice(50000, "0.15", ROLES)
    assert is_balanced(p) and net_by_account(p)["2100"] == D(-57500)
    r = post_receipt(97000, ROLES, discount=3000)
    assert is_balanced(r) and net_by_account(r)["1200"] == D(-100000)


def test_trial_balance_balances_after_a_cycle():
    entries = [post_purchase_invoice(50000, "0.15", ROLES),
               post_sales_invoice(1000, "0.15", 600, True, ROLES),
               post_receipt(1150, ROLES)]
    tb, td, tc = trial_balance(entries)
    assert td == tc
    assert tb["1300"] == (D(49400), D(0))     # 50,000 - 600
