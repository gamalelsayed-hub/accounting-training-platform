# -*- coding: utf-8 -*-
"""سيناريو متصل لكل نشاط: تسلسل حالات + أرصدة افتتاحية تُشتق آليًا + إقفال + قوائم."""
from decimal import Decimal as D
from library import load, lines
from engine import Line, L, net_by_account, is_balanced

CONTRA_DEBIT_BY_TPL = {"trade": {"4110", "4120"}, "education": {"4120"}, "medical": {"4200", "5500"}, "hotel": set(),
                       "bank": set(), "contracting": set(), "manufacturing": set(), "period_end": set()}
CONTRA_DEBIT = set()   # حسابات إيراد بطبيعة مدينة، تُضبط لكل سيناريو
CONTRA_BY_TPL = {"trade": {"1260", "1330", "1821", "1831", "1841", "1810"}, "contracting": {"1660", "1810"}, "medical": {"1260", "1510", "1810"}, "hotel": {"1550", "1560", "1810"},
                 "bank": {"1220", "1810"}, "education": {"1550", "1650", "1810"}, "manufacturing": {"1390", "1550", "1810"},
                 "period_end": {"1260", "1550"}}
CONTRA_CREDIT = set()   # يُضبط لكل سيناريو: أصول بطبيعة دائنة
SKIP = {"3900", "5000"}                               # حسابات إقفال تجميعية

def nature(code, chart_type=None):
    """+1 مدينة، -1 دائنة، 0 لا يُفحص"""
    if code in SKIP or code[0] == "3": return 0
    if code in CONTRA_DEBIT: return 1
    if code in CONTRA_CREDIT: return -1
    return {"1": 1, "5": 1, "2": -1, "4": -1}[code[0]]

def _scale(ls, k):
    return [Line(l.account, l.debit * k, l.credit * k) for l in ls]

def sequence(template, exclude_prefix=("CL-E",)):
    from scen_spec import SPEC
    chart, cases = load(template)[:2]
    counts = SPEC.get(template, {}).get("counts", {})
    ents = []
    for c in cases:
        if c["code"].startswith(exclude_prefix): continue
        k = counts.get(c["code"], 1)
        if k == 0: continue
        ents += [(c["code"], _scale(lines(e), k)) for e in c["entries"]]
    return chart, ents

COST_OF = {"1810": "1800", "1821": "1820", "1831": "1830", "1841": "1840", "1510": "1500", "1550": "1500", "1560": "1510", "1650": "1600", "1660": "1650"}
COST_OF_TPL = {"period_end": {"1550": "1540"}, "hotel": {"1550": "1500", "1560": "1510"}, "medical": {"1510": "1500"}}
DEP_YEARS = 10   # افتراض: التكلفة = 10 أضعاف إهلاك السيناريو

def derive_opening(ents, template=None):
    run, need = {}, {}
    for _, e in ents:
        for l in e:
            run[l.account] = run.get(l.account, D(0)) + l.net()
            n = nature(l.account)
            if n:
                bal = run[l.account] * n
                if bal < 0: need[l.account] = max(need.get(l.account, D(0)), -bal)
    opening = [L(a, v, 0) if nature(a) == 1 else L(a, 0, v) for a, v in need.items()]
    cmap = {**COST_OF, **COST_OF_TPL.get(template, {})}
    for a, v in run.items():
        if a in CONTRA_CREDIT and a in cmap and v < 0:
            opening.append(L(cmap[a], -v * DEP_YEARS, 0))
    diff = sum(l.net() for l in opening)          # مدين - دائن
    if diff > 0: opening.append(L("3100", 0, diff))
    elif diff < 0: opening.append(L("3100", -diff, 0))
    return opening

def statements(template):
    CONTRA_CREDIT.clear(); CONTRA_CREDIT.update(CONTRA_BY_TPL[template])
    CONTRA_DEBIT.clear(); CONTRA_DEBIT.update(CONTRA_DEBIT_BY_TPL[template])
    chart, ents = sequence(template)
    opening = derive_opening(ents, template)
    from scen_spec import SPEC
    base = {a: D(str(v)) for a, v in SPEC.get(template, {}).get("opening", {}).items() if v}
    if base:
        # افتتاحي المواصفات أولًا ثم ما يلزم إضافته فقط لئلا ينزل رصيد عن طبيعته
        pre = [L(a, v, 0) if nature(a) == 1 else L(a, 0, v) for a, v in base.items()]
        ents2 = [("OPEN", pre)] + ents
        opening = derive_opening(ents2, template)
        opening = pre + [l for l in opening if l.account != "3100" or True]
        # أعد الحساب: ضم الافتتاحيتين وإعادة موازنة رأس المال
        merged = {}
        for l in opening:
            if l.account == "3100": continue
            merged[l.account] = merged.get(l.account, D(0)) + l.net()
        opening = [L(a, v, 0) if v > 0 else L(a, 0, -v) for a, v in merged.items() if v]
        diff = sum(l.net() for l in opening)
        opening.append(L("3100", 0, diff) if diff > 0 else L("3100", -diff, 0))
    allines = list(opening) + [l for _, e in ents for l in e]
    tb = net_by_account(allines)
    # إقفال: الإيرادات والمصروفات إلى الأرباح المحتجزة (3200 أو 3100)
    rev_exp = {a: v for a, v in tb.items() if a[0] in "45"}
    ni = -sum(rev_exp.values())
    closing = [L(a, -v if v < 0 else 0, v if v > 0 else 0) for a, v in rev_exp.items() if v]
    closing.append(L("3900", ni if ni < 0 else 0, ni if ni > 0 else 0)) if False else None
    after = dict(tb)
    for a in rev_exp: after[a] = D(0)
    after["3200"] = after.get("3200", D(0)) - ni
    bs = {a: v for a, v in after.items() if v}
    assets = sum(v for a, v in bs.items() if a[0] == "1")
    liab_eq = -sum(v for a, v in bs.items() if a[0] in "23")
    issues = []
    for a, v in tb.items():
        n = nature(a)
        if n and v * n < 0: issues.append((a, "رصيد عكس طبيعته", v))
    if assets != liab_eq: issues.append(("BS", "الميزانية غير متوازنة", assets - liab_eq))
    revenue = -sum(v for a, v in rev_exp.items() if a[0] == "4")
    expense = sum(v for a, v in rev_exp.items() if a[0] == "5")
    return dict(chart=chart, opening=opening, tb=tb, balance_sheet=bs, assets=assets, liab_eq=liab_eq,
                revenue=revenue, expense=expense, net_income=ni, issues=issues, closing_ni=ni)

if __name__ == "__main__":
    from library import TEMPLATES
    for t in TEMPLATES:
        r = statements(t)
        print(f"{t:14} أصول={r['assets']:>14,.2f} = خصوم+حقوق={r['liab_eq']:>14,.2f} | إيراد={r['revenue']:>13,.2f} مصروف={r['expense']:>13,.2f} صافي={r['net_income']:>13,.2f} | مشاكل={len(r['issues'])}")
        for i in r["issues"]: print("   ", i)
