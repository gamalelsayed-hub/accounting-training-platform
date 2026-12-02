# -*- coding: utf-8 -*-
"""محرك المحاسبة: قيود متوازنة، ترقيم، فترات، إلغاء بقيد عكسي، وتقارير من journal_lines فقط."""
import sqlite3
from datetime import date as _date
from decimal import Decimal, InvalidOperation
from .core import Err, audit

MINOR = 100


def to_minor(v, what="المبلغ"):
    try:
        d = Decimal(str(v if v not in (None, "") else 0))
    except InvalidOperation:
        raise Err(422, f"{what} غير صالح")
    if not d.is_finite() or d < 0:
        raise Err(422, f"{what} يجب أن يكون رقمًا غير سالب")
    m = d * MINOR
    if m != m.to_integral_value():
        raise Err(422, f"{what}: أكثر من خانتين عشريتين")
    return int(m)


def fmt(minor):
    return str((Decimal(minor) / MINOR).quantize(Decimal("0.01")))


def _date_ok(s):
    try:
        return _date.fromisoformat(s).isoformat()
    except Exception:
        raise Err(422, "تاريخ غير صالح (YYYY-MM-DD)")


def ensure_periods(db, cid, year):
    for m in range(1, 13):
        last = (_date(year + (m == 12), m % 12 + 1, 1) - _date.resolution).isoformat()
        db.execute("INSERT OR IGNORE INTO fiscal_periods(company_id,code,start_date,end_date) VALUES(?,?,?,?)",
                   (cid, f"{year}-{m:02d}", f"{year}-{m:02d}-01", last))


def _next_no(db, cid, prefix, year):
    db.execute("INSERT OR IGNORE INTO doc_series(company_id,prefix,year,last_no) VALUES(?,?,?,0)", (cid, prefix, year))
    db.execute("UPDATE doc_series SET last_no=last_no+1 WHERE company_id=? AND prefix=? AND year=?", (cid, prefix, year))
    n = db.execute("SELECT last_no FROM doc_series WHERE company_id=? AND prefix=? AND year=?", (cid, prefix, year)).fetchone()[0]
    return f"{prefix}-{year}-{n:05d}"


def _own(db, cid, table, id_, what):
    if id_ in (None, ""):
        return None
    if not db.execute(f"SELECT 1 FROM {table} WHERE company_id=? AND id=?", (cid, id_)).fetchone():
        raise Err(422, f"{what} غير موجود في هذه الشركة")
    return id_


def _insert_posted(s, entry_date, memo, lines, prefix, source=None, reverses=None):
    db, cid = s.db, s.cid
    entry_date = _date_ok(entry_date)
    if not isinstance(lines, list) or len(lines) < 2:
        raise Err(422, "القيد يحتاج سطرين على الأقل")
    norm, td, tc = [], 0, 0
    for i, l in enumerate(lines, 1):
        if not isinstance(l, dict):
            raise Err(422, f"السطر {i} غير صالح")
        d, c = to_minor(l.get("debit"), f"مدين السطر {i}"), to_minor(l.get("credit"), f"دائن السطر {i}")
        if (d > 0) == (c > 0):
            raise Err(422, f"السطر {i}: إما مدين وإما دائن (وليس كلاهما ولا صفرًا)")
        code = str(l.get("account") or "")
        if not db.execute("SELECT 1 FROM accounts WHERE company_id=? AND code=?", (cid, code)).fetchone():
            raise Err(422, f"السطر {i}: حساب غير موجود ({code})")
        norm.append((i, code, d, c, _own(db, cid, "parties", l.get("party_id"), "الطرف"), _own(db, cid, "branches", l.get("branch_id"), "الفرع"),
                     _own(db, cid, "warehouses", l.get("warehouse_id"), "المستودع"), l.get("memo")))
        td += d; tc += c
    if td != tc:
        raise Err(422, f"القيد غير متوازن: مدين {fmt(td)} ودائن {fmt(tc)}")
    per = db.execute("SELECT closed FROM fiscal_periods WHERE company_id=? AND ?  BETWEEN start_date AND end_date", (cid, entry_date)).fetchone()
    if not per:
        raise Err(422, "لا توجد فترة محاسبية لهذا التاريخ")
    if per["closed"]:
        raise Err(422, "الفترة المحاسبية مقفلة")
    year = int(entry_date[:4])
    no = _next_no(db, cid, prefix, year)
    try:
        eid = db.execute("INSERT INTO journal_entries(company_id,entry_no,entry_date,memo,source_type,source_id,reverses_id,created_by,case_code) VALUES(?,?,?,?,?,?,?,?,?)",
                         (cid, no, entry_date, memo, (source or (None, None))[0], (source or (None, None))[1], reverses, s.user["id"], None if reverses else getattr(s, "case", None))).lastrowid
        for (i, code, d, c, p, b, w, m) in norm:
            db.execute("INSERT INTO journal_lines(company_id,entry_id,line_no,account_code,debit,credit,party_id,branch_id,warehouse_id,memo) VALUES(?,?,?,?,?,?,?,?,?,?)", (cid, eid, i, code, d, c, p, b, w, m))
        db.execute("UPDATE journal_entries SET status='posted' WHERE id=?", (eid,))
    except sqlite3.DatabaseError as e:
        raise Err(422, str(e))
    return eid


def post_entry(s, entry_date, memo, lines, source=None, manual=False):
    db = s.db
    if manual and not s.company["allow_manual_control"] and isinstance(lines, list):
        ctl = {r[0] for r in db.execute("SELECT code FROM accounts WHERE company_id=? AND is_control=1", (s.cid,))}
        bad = sorted({str(l.get("account")) for l in lines if isinstance(l, dict) and str(l.get("account")) in ctl})
        if bad:
            raise Err(422, "حسابات التحكم تُحرَّك بالمستندات فقط (العملاء والموردون والمخزون): " + "، ".join(bad))
    try:
        db.execute("BEGIN IMMEDIATE")
        eid = _insert_posted(s, entry_date, memo, lines, "JV", source)
        audit(db, s.cid, s.user["id"], "journal.post", {"id": eid})
        db.commit()
    except Exception:
        db.rollback(); raise
    return get_entry(s, eid)


def _cancel_inner(s, entry_id, entry_date=None, allow_doc=False):
    db = s.db
    e = db.execute("SELECT * FROM journal_entries WHERE company_id=? AND id=?", (s.cid, entry_id)).fetchone()
    if not e:
        raise Err(404, "القيد غير موجود")
    if e["status"] == "reversed":
        raise Err(409, "القيد ملغى مسبقًا")
    if e["reverses_id"] is not None:
        raise Err(409, "لا يُلغى قيد عكسي")
    if e["source_type"] not in (None, "manual") and not allow_doc:
        raise Err(409, "هذا القيد مولَّد من مستند؛ يُلغى المستند نفسه")
    rows = db.execute("SELECT * FROM journal_lines WHERE entry_id=? ORDER BY line_no", (entry_id,)).fetchall()
    rev = [{"account": r["account_code"], "debit": fmt(r["credit"]), "credit": fmt(r["debit"]), "party_id": r["party_id"], "branch_id": r["branch_id"], "warehouse_id": r["warehouse_id"], "memo": r["memo"]} for r in rows]
    rid = _insert_posted(s, entry_date or e["entry_date"], f"عكس القيد {e['entry_no']}", rev, "JV", ("reversal", entry_id), reverses=entry_id)
    db.execute("UPDATE journal_entries SET status='reversed',reversed_by_id=? WHERE id=?", (rid, entry_id))
    return rid


def cancel_entry(s, entry_id, entry_date=None):
    db = s.db
    try:
        db.execute("BEGIN IMMEDIATE")
        rid = _cancel_inner(s, entry_id, entry_date)
        audit(db, s.cid, s.user["id"], "journal.cancel", {"id": entry_id, "reversal": rid})
        db.commit()
    except sqlite3.DatabaseError as ex:
        db.rollback(); raise Err(422, str(ex))
    except Exception:
        db.rollback(); raise
    return {"cancelled": get_entry(s, entry_id), "reversal": get_entry(s, rid)}


def get_entry(s, entry_id):
    e = s.db.execute("SELECT * FROM journal_entries WHERE company_id=? AND id=?", (s.cid, entry_id)).fetchone()
    if not e:
        raise Err(404, "القيد غير موجود")
    ls = s.db.execute("SELECT * FROM journal_lines WHERE entry_id=? ORDER BY line_no", (entry_id,)).fetchall()
    out = {k: e[k] for k in ("id", "entry_no", "entry_date", "memo", "status", "source_type", "source_id", "reverses_id", "reversed_by_id")}
    out["lines"] = [{"line_no": l["line_no"], "account": l["account_code"], "debit": fmt(l["debit"]), "credit": fmt(l["credit"]), "party_id": l["party_id"], "branch_id": l["branch_id"], "warehouse_id": l["warehouse_id"], "memo": l["memo"]} for l in ls]
    return out


def list_entries(s):
    return [dict(r) for r in s.db.execute("SELECT id,entry_no,entry_date,memo,status,source_type FROM journal_entries WHERE company_id=? ORDER BY entry_date,id", (s.cid,))]


def _sum_before(db, cid, where, params):
    return db.execute(f"SELECT COALESCE(SUM(l.debit),0),COALESCE(SUM(l.credit),0) FROM journal_lines l JOIN journal_entries e ON e.id=l.entry_id WHERE l.company_id=? AND e.status IN('posted','reversed') {where}", [cid] + params).fetchone()


def trial_balance(s, date_from=None, date_to=None):
    """لكل حساب: رصيد أول المدة (كل ما قبل date_from)، حركة الفترة، ورصيد الإقفال. الأرصدة صافٍ بالإشارة (مدين موجب)."""
    f = _date_ok(date_from) if date_from else None
    t = _date_ok(date_to) if date_to else None
    rows, tot, una = [], {"od": 0, "oc": 0, "d": 0, "c": 0}, 0
    for a in s.db.execute("SELECT code,name,unapproved FROM accounts WHERE company_id=? ORDER BY code", (s.cid,)).fetchall():
        od = oc = 0
        if f:
            od, oc = _sum_before(s.db, s.cid, "AND l.account_code=? AND e.entry_date<?", [a["code"], f])
        w, p = "AND l.account_code=?", [a["code"]]
        if f: w += " AND e.entry_date>=?"; p.append(f)
        if t: w += " AND e.entry_date<=?"; p.append(t)
        d, c = _sum_before(s.db, s.cid, w, p)
        if od == oc == d == c == 0:
            continue
        op, cl = od - oc, od - oc + d - c
        rows.append({"account": a["code"], "name": a["name"], "opening": fmt(op), "debit": fmt(d), "credit": fmt(c), "closing": fmt(cl),
                     "balance_debit": fmt(max(cl, 0)), "balance_credit": fmt(max(-cl, 0)), "unapproved": bool(a["unapproved"])})
        if a["unapproved"]:
            una += cl
        tot["od"] += od; tot["oc"] += oc; tot["d"] += d; tot["c"] += c
    cl_d = sum(max(int(Decimal(r["closing"]) * MINOR), 0) for r in rows); cl_c = sum(max(-int(Decimal(r["closing"]) * MINOR), 0) for r in rows)
    from .stock import opening_status
    ost = opening_status(s)
    flagged = []
    for r in rows:
        o = ost.get(r["account"])
        if o and not o["approved"]:
            r["opening_provenance"] = o["provenance"]; r["opening_status"] = o["status"]; r["opening_posted"] = o["posted"]
            if "spec_value" in o:
                r["opening_spec_value"] = o["spec_value"]; r["opening_spec_diff"] = o["spec_diff"]
            flagged.append({k: v for k, v in o.items() if k in ("account", "provenance", "status", "posted", "spec_value", "spec_diff")})
    rows_out = {"unapproved_opening": flagged, "opening_approved": not flagged,
                "opening_note": "أرصدة افتتاحية مشتقة أو موازنة غير معتمدة مضمّنة في الأرصدة أعلاه؛ والفروق عن المواصفات الأصلية معروضة دون افتراض سببها" if flagged else None}
    return {**rows_out, "rows": rows, "opening_net": fmt(tot["od"] - tot["oc"]), "total_debit": fmt(tot["d"]), "total_credit": fmt(tot["c"]),
            "closing_total_debit": fmt(cl_d), "closing_total_credit": fmt(cl_c),
            "unapproved_balance": fmt(una) if una >= 0 else "-" + fmt(-una),
            "unapproved_note": "أرصدة حسابات غير معتمدة (فروق افتتاحية موازنة) ظاهرة منفصلة ولا تُعد رصيدًا نهائيًا" if una else None, "balanced": tot["d"] == tot["c"] and cl_d == cl_c and tot["od"] == tot["oc"]}


def account_ledger(s, code, date_from=None, date_to=None):
    if not s.db.execute("SELECT 1 FROM accounts WHERE company_id=? AND code=?", (s.cid, code)).fetchone():
        raise Err(404, "الحساب غير موجود")
    f = _date_ok(date_from) if date_from else None
    run = 0
    if f:
        od, oc = _sum_before(s.db, s.cid, "AND l.account_code=? AND e.entry_date<?", [code, f]); run = od - oc
    opening = run
    q = "SELECT e.entry_no,e.entry_date,e.memo,l.debit,l.credit,l.party_id FROM journal_lines l JOIN journal_entries e ON e.id=l.entry_id WHERE l.company_id=? AND l.account_code=? AND e.status IN('posted','reversed')"
    p = [s.cid, code]
    if f:
        q += " AND e.entry_date>=?"; p.append(f)
    if date_to:
        q += " AND e.entry_date<=?"; p.append(_date_ok(date_to))
    out = []
    for r in s.db.execute(q + " ORDER BY e.entry_date,e.id,l.line_no", p):
        run += r["debit"] - r["credit"]
        out.append({"entry_no": r["entry_no"], "date": r["entry_date"], "memo": r["memo"], "debit": fmt(r["debit"]), "credit": fmt(r["credit"]), "party_id": r["party_id"], "running": fmt(run)})
    return {"account": code, "opening_balance": fmt(opening), "rows": out, "balance": fmt(run)}


def strict_bool(body, key, default=None):
    if key not in body:
        if default is None:
            raise Err(422, f"الحقل {key} مطلوب")
        return default
    if not isinstance(body[key], bool):
        raise Err(422, f"الحقل {key} يجب أن يكون true أو false فقط")
    return body[key]


def set_period(s, code, closed):
    r = s.db.execute("UPDATE fiscal_periods SET closed=? WHERE company_id=? AND code=?", (1 if closed else 0, s.cid, code))
    if r.rowcount == 0:
        raise Err(404, "الفترة غير موجودة")
    audit(s.db, s.cid, s.user["id"], "period.close" if closed else "period.open", {"code": code}); s.db.commit()
    return periods(s)


def periods(s):
    return [dict(r) for r in s.db.execute("SELECT code,start_date,end_date,closed FROM fiscal_periods WHERE company_id=? ORDER BY code", (s.cid,))]
