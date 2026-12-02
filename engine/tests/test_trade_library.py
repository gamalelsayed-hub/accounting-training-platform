import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from engine import *
from library import load, lines, validate

ROLES = {"cash": "1100", "receivable": "1200", "inventory": "1300", "revenue": "4100",
         "output_tax": "2200", "input_tax": "1400", "payable": "2100", "cogs": "5100",
         "discount_allowed": "4120"}


def case(code):
    return next(c for c in load()[1] if c["code"] == code)


def test_no_structural_problems():
    _, cases, problems = validate()
    structural = [p for p in problems if p[1] in ("غير متوازن", "حساب غير موجود في الدليل",
                                                    "المقارنة الذاتية فشلت", "لا قيد")]
    assert structural == [], structural
    assert len([c for c in cases if not c['code'].startswith(('GN-','C-P','C-W','C-H','C-R','C-A','C-B','C-E'))]) == 22


def test_engine_agrees_with_library_sales_cycle():
    # C-S-01 بيع آجل، C-S-02 بيع نقدي، C-S-03 تحصيل بنكي
    credit = post_sales_invoice(1000, "0.15", 0, True, ROLES)
    assert compare(credit, [lines(case("C-S-01")["entries"][0])]).status == "correct"
    cash = post_sales_invoice(1000, "0.15", 0, False, ROLES)
    assert compare(cash, [lines(case("C-S-02")["entries"][0])]).status == "correct"
    bank = post_receipt(1150, dict(ROLES, cash="1110"))
    assert compare(bank, [lines(case("C-S-03")["entries"][0])]).status == "correct"


def test_engine_agrees_on_discount_receipt():
    r = post_receipt(980, dict(ROLES, cash="1110"), discount=20)
    assert compare(r, [lines(case("C-S-06")["entries"][0])]).status == "correct"


def test_weighted_average_cost_matches_library():
    c = case("TR-10")
    cost = weighted_avg_cost(c["batches"], c["sold_qty"])
    assert cost == D(550) == D(c["entries"][0][0]["debit"])


def test_accepted_variants_work():
    c = case("C-S-08")
    alt = lines(c["variants"][0][0])
    r = compare(alt, [lines(c["entries"][0]), alt])
    assert r.status == "accepted_variant"


def test_full_library_keeps_trial_balance_balanced():
    entries = [lines(e) for c in load()[1] for e in c["entries"]]
    tb, td, tc = trial_balance(entries)
    assert td == tc


import pytest
from library import TEMPLATES


@pytest.mark.parametrize("tpl", TEMPLATES)
def test_every_template_is_structurally_sound(tpl):
    _, cases, problems = validate(tpl)
    structural = [p for p in problems if p[1] in ("غير متوازن", "حساب غير موجود في الدليل",
                                                    "المقارنة الذاتية فشلت", "لا قيد")]
    assert structural == [], structural
    assert cases


@pytest.mark.parametrize("tpl", TEMPLATES)
def test_every_template_trial_balance_balances(tpl):
    entries = [lines(e) for c in load(tpl)[1] for e in c["entries"]]
    tb, td, tc = trial_balance(entries)
    assert td == tc


def test_case_codes_are_unique_across_library():
    codes = [c["code"] for t in TEMPLATES for c in load(t)[1] if not c["code"].startswith("GN-")]
    dupes = {x for x in codes if codes.count(x) > 1}
    assert not dupes, dupes


from scenarios import statements


@pytest.mark.parametrize("tpl", TEMPLATES)
def test_scenario_statements_balance_and_signs(tpl):
    r = statements(tpl)
    assert r["assets"] == r["liab_eq"]
    assert r["issues"] == []
