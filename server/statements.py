# -*- coding: utf-8 -*-
"""القوائم المالية من الخادم، من مصدر واحد: ميزان المراجعة (أي journal_lines) وحده.
لا رقم يُدخل يدويًا ولا يُحسب خارج الأستاذ. التصنيف بالخانة الأولى من رمز الحساب كما في دليل الحسابات المعتمد وفي المحرك المحلي:
1 أصول، 2 خصوم، 3 حقوق ملكية، 4 إيرادات، 5 مصروفات. أي حساب برصيد خارج هذه الفئات لا يُسقط بصمت؛ يظهر في unclassified ويفشل الفحص.
لا قيود إقفال في النظام؛ لذلك صافي الدخل في المركز المالي هو حركة حسابات 4 و5 التراكمية حتى تاريخ القائمة (كما في المحرك المحلي)."""
from decimal import Decimal
from . import ledger
from .core import Err

M = ledger.MINOR
GROUP = {"1": "assets", "2": "liabilities", "3": "equity", "4": "revenue", "5": "expenses"}


def _m(x):
    return int(Decimal(x) * M)


def _f(m):
    return ledger.fmt(m)


def _line(r, v):
    out = {"account": r["account"], "name": r["name"], "amount": _f(v)}
    if r.get("unapproved"):
        out["unapproved"] = True
    return out


def _unclassified(rows, key):
    return [{"account": r["account"], "name": r["name"], "amount": _f(_m(r[key]))} for r in rows if r["account"][:1] not in GROUP and _m(r[key]) != 0]


def income_statement(s, date_from=None, date_to=None):
    """حركة الفترة فقط. الإيراد = دائن − مدين، والمصروف = مدين − دائن (الإشارة تبقى كما هي؛ المردودات والخصومات تظهر سالبة داخل الإيرادات)."""
    tb = ledger.trial_balance(s, date_from, date_to)
    rev, exp = [], []
    for r in tb["rows"]:
        net = _m(r["credit"]) - _m(r["debit"])
        g = GROUP.get(r["account"][:1])
        if g == "revenue" and net != 0:
            rev.append((r, net))
        elif g == "expenses" and net != 0:
            exp.append((r, -net))
    tr, tx = sum(v for _, v in rev), sum(v for _, v in exp)
    return {"from": date_from, "to": date_to, "revenue": [_line(r, v) for r, v in rev], "total_revenue": _f(tr),
            "expenses": [_line(r, v) for r, v in exp], "total_expenses": _f(tx), "net_income": _f(tr - tx),
            "unclassified": _unclassified(tb["rows"], "closing"),
            "opening_approved": tb["opening_approved"], "unapproved_opening": tb["unapproved_opening"]}


def balance_sheet(s, as_of=None):
    """أرصدة كل الحركات حتى as_of. الأصول = مدين − دائن، الخصوم وحقوق الملكية = دائن − مدين، وصافي الدخل = إيرادات − مصروفات تراكميًا.
    equation_diff يُعرض كما هو (لا يُفرض صفرًا)؛ يساوي صفرًا فقط لأن الأستاذ متوازن."""
    tb = ledger.trial_balance(s, None, as_of)
    buckets = {"assets": [], "liabilities": [], "equity": []}
    tr = tx = 0
    for r in tb["rows"]:
        cl = _m(r["closing"]); g = GROUP.get(r["account"][:1])
        if cl == 0:
            continue
        if g == "assets":
            buckets["assets"].append((r, cl))
        elif g in ("liabilities", "equity"):
            buckets[g].append((r, -cl))
        elif g == "revenue":
            tr += -cl
        elif g == "expenses":
            tx += cl
    ta, tl, te = (sum(v for _, v in buckets[k]) for k in ("assets", "liabilities", "equity"))
    ni = tr - tx
    return {"as_of": as_of, "assets": [_line(r, v) for r, v in buckets["assets"]], "total_assets": _f(ta),
            "liabilities": [_line(r, v) for r, v in buckets["liabilities"]], "total_liabilities": _f(tl),
            "equity": [_line(r, v) for r, v in buckets["equity"]], "total_equity_accounts": _f(te),
            "net_income": _f(ni), "total_equity": _f(te + ni), "total_liabilities_and_equity": _f(tl + te + ni),
            "equation_diff": _f(ta - (tl + te + ni)), "balanced": ta == tl + te + ni,
            "unclassified": _unclassified(tb["rows"], "closing"),
            "opening_approved": tb["opening_approved"], "unapproved_opening": tb["unapproved_opening"]}


def _cash_accounts(s):
    """حسابات النقدية = الحسابات بنشاط تدفق «نقدي» في دليل الحسابات (مصدر واحد؛ الأدوار cash/bank تُفحص أنها منها)."""
    return sorted(r[0] for r in s.db.execute("SELECT code FROM accounts WHERE company_id=? AND cf_category='cash'", (s.cid,)))


def cash_movement(s, date_from=None, date_to=None):
    """حركة النقد والبنك بالطريقة المباشرة وبلا أي تصنيف افتراضي: لكل قيد يمس حساب نقد أو بنك، أثر كل حساب مقابل على النقد = −(مدين − دائن).
    القيد الافتتاحي يُحسب ضمن الرصيد الافتتاحي دائمًا لا ضمن الحركة. لا تصنيف إلى تشغيلي واستثماري وتمويلي (يحتاج اعتماد قاعدة تصنيف)."""
    f = ledger._date_ok(date_from) if date_from else None
    t = ledger._date_ok(date_to) if date_to else None
    cash = _cash_accounts(s)
    if not cash:
        raise Err(422, "لا حساب نقد أو بنك معرّف في أدوار الحسابات")
    db, cid = s.db, s.cid
    ph = ",".join("?" * len(cash))
    opening_entries = {r[0] for r in db.execute("SELECT journal_entry_id FROM documents WHERE company_id=? AND doc_type='opening' AND journal_entry_id IS NOT NULL", (cid,))}
    ents = db.execute("""SELECT e.id,e.entry_date FROM journal_entries e WHERE e.company_id=? AND e.status IN('posted','reversed') AND EXISTS(
        SELECT 1 FROM journal_lines l WHERE l.company_id=e.company_id AND l.entry_id=e.id AND l.account_code IN(""" + ph + ")) ORDER BY e.entry_date,e.id", [cid, *cash]).fetchall()
    opening = 0; flows = {}; names = {r["code"]: r["name"] for r in db.execute("SELECT code,name FROM accounts WHERE company_id=?", (cid,))}
    for e in ents:
        lines = db.execute("SELECT account_code,debit,credit FROM journal_lines WHERE company_id=? AND entry_id=?", (cid, e["id"])).fetchall()
        cnet = sum(l["debit"] - l["credit"] for l in lines if l["account_code"] in cash)
        if e["id"] in opening_entries or (f and e["entry_date"] < f):
            opening += cnet; continue
        if t and e["entry_date"] > t:
            continue
        for l in lines:
            if l["account_code"] not in cash:
                flows[l["account_code"]] = flows.get(l["account_code"], 0) - (l["debit"] - l["credit"])
    inflow = [{"account": a, "name": names.get(a, ""), "amount": _f(v)} for a, v in sorted(flows.items()) if v > 0]
    outflow = [{"account": a, "name": names.get(a, ""), "amount": _f(-v)} for a, v in sorted(flows.items()) if v < 0]
    tin = sum(v for v in flows.values() if v > 0); tout = -sum(v for v in flows.values() if v < 0)
    closing = opening + tin - tout
    return {"from": date_from, "to": date_to, "cash_accounts": cash, "opening_balance": _f(opening), "inflows": inflow, "total_inflows": _f(tin),
            "outflows": outflow, "total_outflows": _f(tout), "net_change": _f(tin - tout), "closing_balance": _f(closing),
            "note": "طريقة مباشرة حسب الحساب المقابل؛ لم يُصنَّف إلى تشغيلي/استثماري/تمويلي لعدم اعتماد قاعدة التصنيف."}


CF_ACTIVITIES = ("operating", "investing", "financing", "noncash", "cash")


def cash_flow(s, date_from=None, date_to=None):
    """قائمة التدفقات النقدية بالطريقة غير المباشرة، تقرأ نشاط كل حساب من دليل الحسابات (cf_category) بلا أي افتراض:
    التشغيلي = صافي الدخل + استبعاد بنود الدخل غير التشغيلية + التسويات غير النقدية + تغيرات الحسابات التشغيلية.
    الاستثماري والتمويلي = أثر حركة حسابات كل نشاط (بما فيها حسابات الدخل المصنفة بهما). «نقدي» لا يدخل نشاطًا: يُؤخذ رصيدًا أول المدة فقط.
    أثر الحساب في النقد = −(مدين − دائن) في المدة، دون القيد الافتتاحي (يدخل رصيد أول المدة). حساب بحركة بلا نشاط صالح لا يُوزَّع بالتخمين:
    يظهر في unclassified/invalid وتصبح القائمة غير مكتملة."""
    f = ledger._date_ok(date_from) if date_from else None
    t = ledger._date_ok(date_to) if date_to else None
    db, cid = s.db, s.cid
    acc = {r["code"]: (r["name"], r["cf_category"]) for r in db.execute("SELECT code,name,cf_category FROM accounts WHERE company_id=?", (cid,))}
    cash = sorted(a for a, (_, c) in acc.items() if c == "cash")
    if not cash:
        raise Err(422, "لا حساب بنشاط تدفق «نقدي» في دليل الحسابات")
    OPN = "SELECT journal_entry_id FROM documents WHERE company_id=? AND doc_type='opening' AND journal_entry_id IS NOT NULL"
    q = f"""SELECT l.account_code a,SUM(l.debit-l.credit) n FROM journal_lines l JOIN journal_entries e ON e.id=l.entry_id
            WHERE l.company_id=? AND e.status IN('posted','reversed') AND e.id NOT IN({OPN})"""
    p = [cid, cid]
    if f:
        q += " AND e.entry_date>=?"; p.append(f)
    if t:
        q += " AND e.entry_date<=?"; p.append(t)
    mv = {r["a"]: int(r["n"]) for r in db.execute(q + " GROUP BY l.account_code", p) if int(r["n"]) != 0}
    ph = ",".join("?" * len(cash))
    oq = f"""SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_lines l JOIN journal_entries e ON e.id=l.entry_id
             WHERE l.company_id=? AND l.account_code IN({ph}) AND e.status IN('posted','reversed') AND (e.id IN({OPN})"""
    op = [cid, *cash, cid]
    if f:
        oq += " OR e.entry_date<?"; op.append(f)
    opening = int(db.execute(oq + ")", op).fetchone()[0])
    lq = f"SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_lines l JOIN journal_entries e ON e.id=l.entry_id WHERE l.company_id=? AND l.account_code IN({ph}) AND e.status IN('posted','reversed')"
    lp = [cid, *cash]
    if t:
        lq += " AND e.entry_date<=?"; lp.append(t)
    gl_closing = int(db.execute(lq, lp).fetchone()[0])

    def line(a, v): return {"account": a, "name": acc[a][0], "amount": _f(v)}
    unclassified, invalid = [], []
    adj, noncash, wc, inv, fin = [], [], [], [], []
    cash_change = sum(v for a, v in mv.items() if a in cash)
    for a, n in sorted(mv.items()):
        if a in cash:
            continue
        c = acc[a][1]; pl = a[:1] in ("4", "5")
        if c is None:
            unclassified.append({"account": a, "name": acc[a][0], "movement": _f(n)}); continue
        if c == "cash" or (pl and c == "noncash"):
            invalid.append({"account": a, "name": acc[a][0], "activity": c, "movement": _f(n)}); continue
        if c == "operating":
            if not pl:
                wc.append(line(a, -n))
        elif c == "noncash":
            noncash.append(line(a, -n))
        else:
            (inv if c == "investing" else fin).append(line(a, -n))
            if pl:
                adj.append(line(a, n))                                  # تُستبعد من صافي الدخل التشغيلي وتظهر في نشاطها
    ni = -sum(n for a, n in mv.items() if a[:1] in ("4", "5"))
    tot = lambda L: sum(_m(x["amount"]) for x in L)
    cfo = ni + tot(adj) + tot(noncash) + tot(wc); cfi, cff = tot(inv), tot(fin)
    net = cfo + cfi + cff
    return {"from": date_from, "to": date_to, "cash_accounts": cash, "opening_cash": _f(opening),
            "operating": {"net_income": _f(ni), "non_operating_income_adjustments": adj, "noncash_adjustments": noncash, "working_capital_changes": wc, "total": _f(cfo)},
            "investing": {"lines": inv, "total": _f(cfi)}, "financing": {"lines": fin, "total": _f(cff)},
            "net_change": _f(net), "cash_net_change": _f(cash_change), "closing_cash": _f(opening + net), "closing_per_ledger": _f(gl_closing),
            "reconciled": net == cash_change and opening + net == gl_closing,
            "unclassified": unclassified, "invalid": invalid, "complete": not unclassified and not invalid,
            "method": "غير مباشرة؛ النشاط من cf_category في دليل الحسابات (مقفل ولا يعدّله المتدرب)"}


def checks(s):
    """فحوصات الربط بين القوائم والأستاذ؛ تدخل في reports.consistency. كل فحص يعرض قيمتيه."""
    out = []
    bs, inc, cm = balance_sheet(s), income_statement(s), cash_movement(s)
    out.append({"check": "المركز المالي: الأصول = الخصوم + حقوق الملكية + صافي الدخل", "assets": bs["total_assets"], "liabilities_equity": bs["total_liabilities_and_equity"], "ok": bs["balanced"]})
    out.append({"check": "صافي الدخل في قائمة الدخل = صافي الدخل في المركز المالي (التراكمي)", "income_statement": inc["net_income"], "balance_sheet": bs["net_income"], "ok": inc["net_income"] == bs["net_income"]})
    tb = ledger.trial_balance(s); cash = set(cm["cash_accounts"])
    gl_cash = sum(_m(r["closing"]) for r in tb["rows"] if r["account"] in cash)
    out.append({"check": "حركة النقد: الرصيد الافتتاحي + الحركة = رصيد النقد والبنك في الميزان", "cash_movement": cm["closing_balance"], "trial_balance": _f(gl_cash), "ok": _m(cm["closing_balance"]) == gl_cash})
    by_acct = {r["account"]: _m(r["closing"]) for r in tb["rows"]}
    sa = sum(_m(x["amount"]) for x in bs["assets"])
    out.append({"check": "إجمالي الأصول في المركز المالي = مجموع أرصدة حسابات 1xxx في الميزان", "balance_sheet": _f(sa), "trial_balance": _f(sum(v for a, v in by_acct.items() if a[:1] == "1")), "ok": sa == sum(v for a, v in by_acct.items() if a[:1] == "1")})
    un = bs["unclassified"]
    out.append({"check": "لا حساب برصيد خارج فئات القوائم (1–5)", "unclassified": un, "ok": not un})
    cf = cash_flow(s)
    out.append({"check": "التدفقات: مجموع الأنشطة (تشغيلي + استثماري + تمويلي) = التغير في حسابات النقدية", "cash_flow": cf["net_change"], "cash_change": cf["cash_net_change"], "ok": _m(cf["net_change"]) == _m(cf["cash_net_change"])})
    out.append({"check": "التدفقات: رصيد النقدية أول المدة + صافي التدفق = رصيد النقدية في الأستاذ", "closing_cash": cf["closing_cash"], "ledger": cf["closing_per_ledger"], "ok": cf["reconciled"]})
    out.append({"check": "التدفقات: كل حساب عليه حركة له نشاط تدفق صالح", "unclassified": cf["unclassified"], "invalid": cf["invalid"], "ok": cf["complete"]})
    roles = [r[0] for r in s.db.execute("SELECT r.account_code FROM account_roles r JOIN accounts a ON a.company_id=r.company_id AND a.code=r.account_code WHERE r.company_id=? AND r.role IN('cash','bank') AND (a.cf_category IS NULL OR a.cf_category<>'cash')", (s.cid,))]
    out.append({"check": "حسابات دورَي النقدية والبنك كلها بنشاط تدفق «نقدي»", "not_cash_category": roles, "ok": not roles})
    return out
