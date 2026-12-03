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

# تصنيف التدفق النقدي (معتمد من المالك، وقابل للتعديل لكل شركة): الأطول مطابقةً بالبادئة يفوز، وما لا يطابق شيئًا تشغيلي.
CF_CATS = ("operating", "investing", "financing")
CF_AR = {"operating": "الأنشطة التشغيلية", "investing": "الأنشطة الاستثمارية", "financing": "الأنشطة التمويلية"}
CF_DEFAULT = (("18", "investing"), ("2700", "financing"), ("3", "financing"))


def cf_rules(s):
    """القواعد السارية: الافتراضية ثم قواعد الشركة فوقها (نفس البادئة = قاعدة الشركة)."""
    eff = {p: {"prefix": p, "category": c, "source": "default"} for p, c in CF_DEFAULT}
    for r in s.db.execute("SELECT prefix,category FROM cashflow_rules WHERE company_id=? ORDER BY prefix", (s.cid,)):
        eff[r[0]] = {"prefix": r[0], "category": r[1], "source": "custom"}
    return [eff[k] for k in sorted(eff)]


def cf_classify(rules, account):
    best = None
    for r in rules:
        if account.startswith(r["prefix"]) and (best is None or len(r["prefix"]) > len(best["prefix"])):
            best = r
    return best["category"] if best else "operating"


def cf_get(s):
    return {"categories": [{"key": k, "ar": CF_AR[k]} for k in CF_CATS], "default": [{"prefix": p, "category": c} for p, c in CF_DEFAULT],
            "custom": [r for r in cf_rules(s) if r["source"] == "custom"], "effective": cf_rules(s)}


def cf_set(s, body):
    """يستبدل قواعد الشركة المخصصة بالقائمة المرسلة، أو يعيدها للافتراضي بـ {"reset": true}. لا يمس أي قيد أو رقم، التصنيف عرض فقط."""
    if body.get("reset") is True:
        rules = []
    else:
        raw = body.get("rules")
        if not isinstance(raw, list):
            raise Err(422, "rules يجب أن تكون قائمة")
        rules, seen = [], set()
        for r in raw:
            if not isinstance(r, dict):
                raise Err(422, "قاعدة غير صالحة")
            p, c = str(r.get("prefix", "")).strip(), r.get("category")
            if not (p.isascii() and p.isdigit() and 1 <= len(p) <= 8):
                raise Err(422, "بادئة الحساب أرقام فقط (1 إلى 8 خانات)")
            if c not in CF_CATS:
                raise Err(422, "التصنيف يجب أن يكون operating أو investing أو financing")
            if p in seen:
                raise Err(422, "بادئة مكررة: " + p)
            seen.add(p); rules.append((p, c))
    s.db.execute("DELETE FROM cashflow_rules WHERE company_id=?", (s.cid,))
    for p, c in rules:
        s.db.execute("INSERT INTO cashflow_rules(company_id,prefix,category) VALUES(?,?,?)", (s.cid, p, c))
    from .core import audit
    audit(s.db, s.cid, s.user["id"], "cashflow_rules.update", {"rules": [{"prefix": p, "category": c} for p, c in rules], "reset": body.get("reset") is True})
    s.db.commit()
    return cf_get(s)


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
    return sorted({r[0] for r in s.db.execute("SELECT account_code FROM account_roles WHERE company_id=? AND role IN('cash','bank')", (s.cid,))})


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
    rules = cf_rules(s)
    classified = {k: {"inflows": [], "outflows": [], "total_inflows": 0, "total_outflows": 0} for k in CF_CATS}
    for a, v in sorted(flows.items()):
        if v == 0:
            continue
        c = classified[cf_classify(rules, a)]
        if v > 0:
            c["inflows"].append({"account": a, "name": names.get(a, ""), "amount": _f(v)}); c["total_inflows"] += v
        else:
            c["outflows"].append({"account": a, "name": names.get(a, ""), "amount": _f(-v)}); c["total_outflows"] += -v
    for c in classified.values():
        c["net"] = _f(c["total_inflows"] - c["total_outflows"]); c["total_inflows"] = _f(c["total_inflows"]); c["total_outflows"] = _f(c["total_outflows"])
    return {"from": date_from, "to": date_to, "cash_accounts": cash, "opening_balance": _f(opening), "inflows": inflow, "total_inflows": _f(tin),
            "outflows": outflow, "total_outflows": _f(tout), "net_change": _f(tin - tout), "closing_balance": _f(closing),
            "classified": classified, "classification_rules": rules,
            "note": "طريقة مباشرة حسب الحساب المقابل، ومصنّفة إلى تشغيلي/استثماري/تمويلي بقواعد قابلة للتعديل لكل شركة (الافتراضي: 18xx استثماري، 3xxx و2700 تمويلي، والباقي تشغيلي). التصنيف عرض فقط ولا يغيّر أي رقم."}


def checks(s):
    """فحوصات الربط بين القوائم والأستاذ؛ تدخل في reports.consistency. كل فحص يعرض قيمتيه."""
    out = []
    bs, inc, cm = balance_sheet(s), income_statement(s), cash_movement(s)
    out.append({"check": "المركز المالي: الأصول = الخصوم + حقوق الملكية + صافي الدخل", "assets": bs["total_assets"], "liabilities_equity": bs["total_liabilities_and_equity"], "ok": bs["balanced"]})
    out.append({"check": "صافي الدخل في قائمة الدخل = صافي الدخل في المركز المالي (التراكمي)", "income_statement": inc["net_income"], "balance_sheet": bs["net_income"], "ok": inc["net_income"] == bs["net_income"]})
    cls_net = sum(_m(cm["classified"][k]["net"]) for k in CF_CATS)
    cls_n = sum(len(cm["classified"][k]["inflows"]) + len(cm["classified"][k]["outflows"]) for k in CF_CATS)
    out.append({"check": "تصنيف حركة النقد: مجموع صافي التشغيلي والاستثماري والتمويلي = صافي التغير في النقد", "classified": _f(cls_net), "net_change": cm["net_change"],
                "ok": cls_net == _m(cm["net_change"]) and cls_n == len(cm["inflows"]) + len(cm["outflows"])})
    tb = ledger.trial_balance(s); cash = set(cm["cash_accounts"])
    gl_cash = sum(_m(r["closing"]) for r in tb["rows"] if r["account"] in cash)
    out.append({"check": "حركة النقد: الرصيد الافتتاحي + الحركة = رصيد النقد والبنك في الميزان", "cash_movement": cm["closing_balance"], "trial_balance": _f(gl_cash), "ok": _m(cm["closing_balance"]) == gl_cash})
    by_acct = {r["account"]: _m(r["closing"]) for r in tb["rows"]}
    sa = sum(_m(x["amount"]) for x in bs["assets"])
    out.append({"check": "إجمالي الأصول في المركز المالي = مجموع أرصدة حسابات 1xxx في الميزان", "balance_sheet": _f(sa), "trial_balance": _f(sum(v for a, v in by_acct.items() if a[:1] == "1")), "ok": sa == sum(v for a, v in by_acct.items() if a[:1] == "1")})
    un = bs["unclassified"]
    out.append({"check": "لا حساب برصيد خارج فئات القوائم (1–5)", "unclassified": un, "ok": not un})
    return out
