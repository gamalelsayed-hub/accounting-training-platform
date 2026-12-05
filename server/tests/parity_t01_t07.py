# -*- coding: utf-8 -*-
"""مطابقة المحرك المحلي (erp.js في متصفح حقيقي) مع الخلفية لأيام T01–T07 بالقرش، واختبار الواجهة في وضع الخلفية.

التشغيل: python3 -m server.tests.parity_t01_t07   (يحتاج playwright وChrome)
لا يغيّر أي رقم: القيود المحلية تُولَّد بدوال erp.js نفسها من مهام الحالات كما هي، وتُرسل إلى الخادم كما هي.
"""
import json, os, socket, subprocess, sys, tempfile, time, urllib.request
from decimal import Decimal
from playwright.sync_api import sync_playwright
from server.tests import dbh

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "docs", "parity_t01_t07" + ("_pg" if dbh.BACKEND == "pg" else "") + ".json")
KNOWN = {}   # الافتتاحي المعتمد (2026-12-02) واحد في المحركين؛ لا فروق معروفة   # الفرق المعروف الوحيد: الرقم الموازن نُقل من 3100 إلى حساب الفروق غير المعتمدة


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class Api:
    def __init__(self, base): self.base, self.tok = base, None

    def __call__(self, m, path, body=None):
        r = urllib.request.Request(self.base + path, method=m, data=json.dumps(body).encode() if body is not None else None,
                                   headers={"content-type": "application/json", **({"authorization": "Bearer " + self.tok} if self.tok else {})})
        try:
            with urllib.request.urlopen(r) as x: return x.status, json.loads(x.read() or b"{}")
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")

    def login(self, email):
        self("POST", "/api/register", {"email": email, "name": "مطابقة", "password": "password123"})
        self.tok = self("POST", "/api/login", {"email": email, "password": "password123"})[1]["token"]


LOCAL_JS = r"""
() => {
  P.erp = {}; const p = eP(); const m = eM(); const out = {days: [], checks: {}};
  const invOf = {};
  for (const day of ERP.days.filter(x => !x.je_day)) {
    p.active = day.id;
    for (const t of day.tasks) {
      if (t.opt) continue;
      const d = JSON.parse(JSON.stringify(t)); delete d.opt; delete d.text;
      d.date = day.date; d.tax = m.tax; d.status = "submitted"; d.case = day.id;
      if (d.type === "payment-entry") d.ref = invOf[d.dir === "receive" ? "sales-invoice" : "purchase-invoice"];
      if (d.type === "journal-entry") { const cs = DATA.trade.cases.find(x => x.code === day.codes[0]); d.rows = cs.entries[0].map(l => ({a: l.a, d: l.d || 0, c: l.c || 0})); }
      p.n[d.type] = (p.n[d.type] || 0) + 1; d.name = DT[d.type].px + "-" + String(p.n[d.type]).padStart(4, "0");
      d.gl = DT[d.type].gl ? genGL(d) : [];
      if (DT[d.type].inv) invOf[d.type] = d.name;
      p.docs.push(d);
    }
    const ck = checkDay(day);
    out.checks[day.id] = {ok: ck.ok, glOk: ck.glOk, hints: ck.gh, tasks: ck.tasks.map(x => ({ok: x.ok, msgs: x.msgs}))};
    out.stock = out.stock || {}; out.stock[day.id] = stockBal();
    out.days.push({id: day.id, date: day.date, docs: p.docs.filter(x => x.case === day.id).map(x => ({name: x.name, type: x.type, gl: x.gl})), cum: glNet(live())});
  }
  saveP(); return out;
}
"""


def main():
    port = free_port(); db = dbh.new_target(); base = f"http://127.0.0.1:{port}"
    subprocess.run([sys.executable, "web/src/build.py"], cwd=ROOT, check=True, capture_output=True)
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env={**os.environ, "ATP_SERVE": "1", "ATP_DB": db})
    rep = {"generated": time.strftime("%Y-%m-%d %H:%M"), "days": [], "ui": {}, "transfer_t06": {}, "known_mapping": KNOWN}
    try:
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            pg = br.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base + "/"); pg.evaluate("localStorage.clear()"); pg.goto(base + "/#/erp/home"); pg.wait_for_selector("#erpmain")
            local = pg.evaluate(LOCAL_JS)

            # ---- الخادم: نفس القيود المولّدة محليًا تُرحَّل عبر API العام (يدوي مع السماح بحسابات التحكم) ----
            api = Api(base); api.login("parity@x.com"); cid = api("POST", "/api/companies", {})[1]["id"]; u = f"/api/companies/{cid}"
            assert api("PATCH", u + "/settings", {"allow_manual_control": True})[0] == 200
            for d in local["days"]:
                posted = []
                for doc in d["docs"]:
                    if not doc["gl"]: continue
                    lines = [{"account": l["a"], "debit": str(l["d"]), "credit": str(l["c"])} for l in doc["gl"]]
                    s, r = api("POST", u + "/journal-entries", {"date": d["date"], "memo": f"{d['id']} {doc['name']}", "lines": lines})
                    posted.append({"doc": doc["name"], "status": s, "entry_no": r.get("entry_no"), "error": r.get("error")})
                tb = api("GET", u + f"/reports/trial-balance?to={d['date']}")[1]
                srv_net = {r["account"]: Decimal(r["closing"]) for r in tb["rows"]}
                loc_net = {k: Decimal(str(v)).quantize(Decimal("0.01")) for k, v in d["cum"].items()}
                diffs, known = [], []
                for a in sorted(set(loc_net) | set(srv_net)):
                    lv, sv = loc_net.get(a, Decimal(0)), srv_net.get(a, Decimal(0))
                    if a in KNOWN and srv_net.get(KNOWN[a], Decimal(0)) == lv and sv == 0:
                        known.append({"local_account": a, "server_account": KNOWN[a], "amount": str(lv)}); continue
                    if a in KNOWN.values() and loc_net.get(next(k for k, v in KNOWN.items() if v == a), None) == sv and lv == 0: continue
                    if lv != sv: diffs.append({"account": a, "local": str(lv), "server": str(sv), "diff": str(lv - sv)})
                # دفتر الأستاذ: رصيد أول المدة عند تاريخ اليوم = إقفال اليوم السابق محليًا، وآخر المدة = تراكمي اليوم
                prev = rep["days"][-1]["local_cum"] if rep["days"] else None
                led = []
                for a in sorted({l["a"] for doc in d["docs"] for l in doc["gl"]}):
                    g = api("GET", u + f"/reports/ledger?account={a}&from={d['date']}&to={d['date']}")[1]
                    exp_open = Decimal(str((prev or {}).get(a, 0))).quantize(Decimal("0.01")) if prev is not None else None
                    exp_close = loc_net.get(a, Decimal(0))
                    ok = Decimal(g["balance"]) == exp_close and (exp_open is None or Decimal(g["opening_balance"]) == exp_open)
                    led.append({"account": a, "opening": g["opening_balance"], "closing": g["balance"], "expected_opening": str(exp_open) if exp_open is not None else "—", "expected_closing": str(exp_close), "ok": ok})
                rep["days"].append({"day": d["id"], "date": d["date"], "local_check": local["checks"][d["id"]], "posted": posted,
                                    "tb_balanced": tb["balanced"], "diffs": diffs, "known_differences": known, "ledger": led,
                                    "local_cum": {k: str(v) for k, v in loc_net.items()}})

            # ---- T06 بمحرك المخزون الحقيقي في الخادم (شركة مستقلة): التحويل يجب أن يساوي القيمة المحلية ----
            c2 = api("POST", "/api/companies", {})[1]["id"]; u2 = f"/api/companies/{c2}"
            t06 = next(d for d in local["days"] if d["id"] == "T06")
            s, r = api("POST", u2 + "/stock-entries", {"type": "transfer", "date": t06["date"], "lines": [{"item": "i6", "qty": "32", "from": "w1", "to": "w2"}]})
            je = api("GET", u2 + f"/journal-entries/{r.get('journal_entry_id')}")[1] if s == 200 else {}
            loc_gl = sorted((l["a"], str(Decimal(str(l["d"])).quantize(Decimal("0.01"))), str(Decimal(str(l["c"])).quantize(Decimal("0.01")))) for l in t06["docs"][0]["gl"])
            srv_gl = sorted((l["account"], l["debit"], l["credit"]) for l in je.get("lines", []))
            rec = api("GET", u2 + "/reports/stock-reconciliation")[1]
            bal2 = {(r["warehouse"], r["item"]): Decimal(r["qty"]) for r in api("GET", u2 + "/reports/stock-balance")[1]["rows"]}
            prev = local["stock"]["T05"]; cur = local["stock"]["T06"]
            loc_delta = {k: Decimal(str(cur.get(k, 0))) - Decimal(str(prev.get(k, 0))) for k in ("w1|i6", "w2|i6")}
            # رصيد الشركة المستقلة قبل التحويل = الافتتاحي؛ فالفرق = أثر التحويل وحده
            st0 = {(x["w"], x["i"]): Decimal(str(x["q"])) for x in json.load(open(os.path.join(ROOT, "web", "src", "erp_trade.json"), encoding="utf-8"))["master"]["stock0"]}
            srv_delta = {f"{w}|{i}": bal2.get((w, i), Decimal(0)) - st0.get((w, i), Decimal(0)) for w, i in (("w1", "i6"), ("w2", "i6"))}
            rep["transfer_t06"] = {"status": s, "local_gl": loc_gl, "server_gl": srv_gl, "match": loc_gl == srv_gl, "stock_reconciled": rec.get("ok"),
                                   "local_qty_delta": {k: str(v) for k, v in loc_delta.items()}, "server_qty_delta": {k: str(v) for k, v in srv_delta.items()}, "qty_match": loc_delta == srv_delta}

            # ---- الواجهة: تفعيل وضع الخلفية من الشاشة نفسها، وقيد وإلغاء وأستاذ وميزان ----
            ui = {}
            pg.goto(base + "/#/erp/backend"); pg.wait_for_selector("#b-login")
            pg.fill("#b-email", "ui@x.com"); pg.fill("#b-name", "متدرب"); pg.fill("#b-pw", "password123")
            pg.click("#b-reg"); pg.wait_for_selector("#b-msg .msg"); pg.click("#b-login"); pg.wait_for_selector("#b-new")
            pg.click("#b-new"); pg.wait_for_selector("#b-on"); pg.check("#b-on"); pg.wait_for_selector("a.chip.ok")
            ui["backend_mode_on"] = True
            pg.goto(base + "/#/erp/home"); pg.goto(base + "/#/erp/journal-entry/new"); pg.wait_for_function("E.f&&E.f.type==='journal-entry'&&!!document.querySelector('#fmsg')")
            pg.evaluate("""()=>{E.f.date='2026-01-15';E.f.rows=[{a:'5820',d:300},{a:'1110',c:300}];submitDoc()}""")
            pg.wait_for_function("location.hash.match(/journal-entry\\/\\d+$/)"); pg.wait_for_selector("#bc")
            ui["je_posted_via_ui"] = pg.inner_text("#erpmain").find("JV-2026-00002") >= 0
            pg.evaluate("""()=>{E.f=null}"""); pg.goto(base + "/#/erp/home"); pg.goto(base + "/#/erp/journal-entry/new"); pg.wait_for_function("E.f&&E.f.type==='journal-entry'&&!!document.querySelector('#fmsg')")
            pg.evaluate("""()=>{E.f.date='2026-01-15';E.f.rows=[{a:'5820',d:300},{a:'1110',c:299}];submitDoc()}""")
            pg.wait_for_selector("#fmsg .msg.bad"); ui["unbalanced_rejected_by_server"] = "غير متوازن" in pg.inner_text("#fmsg")
            pg.evaluate("""()=>{E.f=null}"""); pg.goto(base + "/#/erp/home"); pg.goto(base + "/#/erp/journal-entry/new"); pg.wait_for_function("E.f&&E.f.type==='journal-entry'&&!!document.querySelector('#fmsg')")
            pg.evaluate("""()=>{E.f.date='2026-01-15';E.f.rows=[{a:'1200',d:5},{a:'4100',c:5}];submitDoc()}""")
            pg.wait_for_selector("#fmsg .msg.bad"); ui["control_account_rejected_by_server"] = "حسابات التحكم" in pg.inner_text("#fmsg")
            E_GL = "()=>{E.glAcc='1110';B.from='2026-01-10';B.to='';}"
            pg.goto(base + "/#/erp/home"); pg.evaluate(E_GL); pg.goto(base + "/#/erp/gl"); pg.wait_for_selector("#gla")
            t = pg.inner_text("#erpmain"); ui["gl_opening_shown"] = "رصيد أول المدة" in t and "400,000" in t; ui["gl_closing"] = "399,700" in t
            pg.evaluate("()=>{B.from='';B.to='';}"); pg.goto(base + "/#/erp/tb"); pg.wait_for_selector("#tbgo")
            t = pg.inner_text("#erpmain"); ui["tb_approved_opening_no_flags"] = "غير معتمد" not in t and "3990" not in t; ui["tb_balanced"] = "متوازن" in t and "غير متوازن" not in t; ui["tb_approved_capital_shown"] = "3100 —" in t and "960,000" in t
            pg.goto(base + "/#/erp/journal-entry"); pg.wait_for_selector("table.tbl"); pg.click("text=JV-2026-00002"); pg.wait_for_selector("#bc")
            pg.click("#bc"); pg.click("#bc"); pg.wait_for_selector("text=أُلغي بالقيد العكسي"); ui["cancel_by_reversal_via_ui"] = True
            pg.goto(base + "/#/erp/sales-invoice/new"); pg.wait_for_selector("#bf-go"); ui["local_doc_route_opens_server_form"] = "الخادم" in pg.inner_text("#erpmain h2")
            pg.goto(base + "/#/erp/fs"); pg.wait_for_selector("#fs-tabs"); ui["fs_served_from_server_in_backend_mode"] = "الخادم" in pg.inner_text("#erpmain h2") and "لم تُنقل" not in pg.inner_text("#erpmain")
            pg.goto(base + "/#/erp/compare"); pg.wait_for_selector("#erpmain .chip"); ui["compare_screen_works"] = True
            # إيقاف وضع الخلفية يعيد المحرك المحلي كما كان
            pg.goto(base + "/#/erp/backend"); pg.wait_for_selector("#b-on"); pg.uncheck("#b-on"); pg.goto(base + "/#/erp/tb"); pg.wait_for_selector("#erpmain table")
            ui["local_engine_still_works_when_off"] = "الخادم" not in pg.inner_text("#erpmain h2")
            pg.goto(base + "/#/courses"); pg.wait_for_selector("#app"); pg.goto(base + "/#/tests"); pg.wait_for_selector("#app")
            ui["other_screens_load"] = True
            ui["page_errors"] = errs
            rep["ui"] = ui; br.close()
    finally:
        srv.terminate(); srv.wait(); dbh.drop_target(db)
    stock_days = {"T01": "بيع مع تحديث المخزون", "T03": "شراء مع تحديث المخزون", "T05": "بيع نقدي مع تحديث المخزون"}
    rep["summary"] = {
        "journal_entries": {
            "scope": "قيود ولّدها erp.js أُرسلت إلى واجهة القيود اليدوية في الخلفية؛ يثبت محرك الترحيل والأستاذ والميزان فقط، لا توليد القيود من المستندات",
            "local_engine_accepts_all_days": all(d["local_check"]["ok"] for d in rep["days"]),
            "all_entries_posted": all(p["status"] == 200 for d in rep["days"] for p in d["posted"]),
            "unexpected_diffs": sum(len(d["diffs"]) for d in rep["days"]),
            "ledger_checks_ok": all(x["ok"] for d in rep["days"] for x in d["ledger"]),
            "tb_balanced_every_day": all(d["tb_balanced"] for d in rep["days"])},
        "operational_documents": {
            "tested": False, "status": "غير مختبر",
            "reason": "هذا السكربت لا يختبر المستندات التشغيلية؛ نتيجتها في docs/parity_docs.json (python3 -m server.tests.parity_docs)",
            "by_type": {t: "غير مختبر" for t in ("sales-order", "sales-invoice", "purchase-order", "purchase-invoice", "payment-entry")}},
        "stock_moves": {
            "tested_days": ["T06"], "not_tested_days": {k: v + " — مختبر في parity_docs عبر المستندات" for k, v in stock_days.items()},
            "no_stock_effect_days": ["T02", "T04", "T07"],
            "t06_gl_match": rep["transfer_t06"].get("match"), "t06_qty_match": rep["transfer_t06"].get("qty_match"),
            "t06_stock_reconciled": rep["transfer_t06"].get("stock_reconciled")},
        "ui_all_ok": all(v is True for k, v in rep["ui"].items() if k != "page_errors") and not rep["ui"].get("page_errors"),
        "document_cycle_tested_here": False,
    }
    for d in rep["days"]: d.pop("local_cum", None)
    os.makedirs(os.path.dirname(OUT), exist_ok=True); json.dump(rep, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(rep["summary"], ensure_ascii=False, indent=1))
    j, st = rep["summary"]["journal_entries"], rep["summary"]["stock_moves"]
    tested_ok = all(v in (True, 0) for k, v in j.items() if k != "scope") and all(st[k] is True for k in ("t06_gl_match", "t06_qty_match", "t06_stock_reconciled")) and rep["summary"]["ui_all_ok"]
    return 0 if tested_ok else 1


if __name__ == "__main__":
    sys.exit(main())
