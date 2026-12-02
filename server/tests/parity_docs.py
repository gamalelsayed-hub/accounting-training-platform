# -*- coding: utf-8 -*-
"""مطابقة منطق المستندات: مستندات المحرك المحلي (erp.js في متصفح حقيقي) مقابل مستندات الخلفية لأيام T01–T07.

تُبنى مستندات الخلفية من مهام الأيام نفسها (erp_trade.json) عبر الدورات الحقيقية: تسليم/استلام ← فاتورة ← سند، وتحويل مخزني، وقيد يومية.
ثم يُقارَن أثر كل يوم في ميزان المراجعة بالأثر التراكمي الذي ولّده erp.js، بالقرش. لا يتغير أي رقم ولا أي قيد لتتطابق النتائج.
الفروق المعروفة وحدها تُستثنى: 3100 ← 3990 (الرصيد الموازن الافتتاحي). وأي فرق آخر يُعدّ فشلًا.
يُحسب كذلك المتوسط المرجح بشكل مستقل (بايثون) ويُقارن بتكلفة المبيعات في الخلفية، فيتحقق أن الخلفية لا تأخذ رقمها من erp.js.
التشغيل: python3 -m server.tests.parity_docs   (يحتاج playwright وChrome)"""
import json, os, subprocess, sys, tempfile, time, urllib.request
from decimal import Decimal, ROUND_HALF_UP
from playwright.sync_api import sync_playwright
from server.tests import dbh
from server.tests.parity_t01_t07 import Api, LOCAL_JS, free_port, KNOWN, ROOT

OUT = os.path.join(ROOT, "docs", "parity_docs" + ("_pg" if dbh.BACKEND == "pg" else "") + ".json")
Q = Decimal("0.01")


def build_backend_docs(api, u, day, state):
    """ينفّذ مهام اليوم (غير الاختيارية) عبر دورات الخلفية. يعيد وصف ما أُنشئ."""
    made = []
    for t in day["tasks"]:
        if t.get("opt"):
            continue
        ty, date, case = t["type"], day["date"], day["id"]
        if ty in ("sales-invoice", "purchase-invoice"):
            sale = ty == "sales-invoice"
            lines = [{"item": i["item"], "qty": str(i["qty"]), "rate": str(i["rate"]), "warehouse": t["wh"]} for i in t["items"]]
            s1, g = api("POST", u + ("/docs/deliveries" if sale else "/docs/receipts"), {"date": date, "case": case, "customer" if sale else "supplier": t["party"], "lines": lines})
            assert s1 == 200, g
            s2, inv = api("POST", u + ("/docs/sales-invoices" if sale else "/docs/purchase-invoices"), {"date": date, "case": case, "lines": [{("delivery_line_id" if sale else "receipt_line_id"): l["id"], "qty": str(l["qty"] / 1000)} for l in g["lines"]]})
            assert s2 == 200, inv
            state["last_sales" if sale else "last_purchase"] = (inv["id"], inv["amounts"]["gross"])
            made.append(("delivery" if sale else "receipt", g["doc_no"])); made.append((ty, inv["doc_no"]))
            if sale and t["mode"] in ("cash", "bank"):
                s3, v = api("POST", u + "/docs/receipt-vouchers", {"date": date, "case": case, "customer": t["party"], "method": t["mode"], "allocations": [{"invoice_id": inv["id"], "amount": inv["amounts"]["gross"]}]})
                assert s3 == 200, v; made.append(("payment-in", v["doc_no"]))
        elif ty == "payment-entry":
            recv = t["dir"] == "receive"; inv_id, gross = state["last_sales" if recv else "last_purchase"]
            s1, v = api("POST", u + ("/docs/receipt-vouchers" if recv else "/docs/payments"), {"date": date, "case": case, "customer" if recv else "supplier": t["party"], "method": t["mode"], "allocations": [{"invoice_id": inv_id, "amount": str(t["amount"])}]})
            assert s1 == 200, v; made.append(("payment-in" if recv else "payment-out", v["doc_no"]))
        elif ty == "stock-transfer":
            s1, r = api("POST", u + "/stock-entries", {"type": "transfer", "date": date, "case": case, "lines": [{"item": i["item"], "qty": str(i["qty"]), "from": t["from"], "to": t["to"]} for i in t["items"]]})
            assert s1 == 200, r; made.append(("stock-transfer", r["doc_no"]))
        elif ty == "journal-entry":
            cs = state["cases"][day["codes"][0]]
            s1, r = api("POST", u + "/journal-entries", {"date": date, "case": case, "lines": [{"account": l["account"], "debit": str(l["debit"]), "credit": str(l["credit"])} for l in cs["entries"][0]]})
            assert s1 == 200, r; made.append(("journal-entry", r["entry_no"]))
    return made


def independent_wac(master, days):
    """متوسط مرجح مستقل: يعيد تكلفة مبيعات كل يوم من الكميات والأسعار فقط (بلا أي مدخل من erp.js أو الخلفية)."""
    bal = {}
    for s in master["stock0"]:
        it = next(i for i in master["items"] if i["id"] == s["i"])
        bal[(s["w"], s["i"])] = [Decimal(str(s["q"])), Decimal(str(s["q"])) * Decimal(str(it["cost"]))]
    out = {}
    for d in days:
        cogs = Decimal(0)
        for t in d["tasks"]:
            if t.get("opt"):
                continue
            for i in t.get("items", []):
                if t["type"] == "purchase-invoice":
                    b = bal.setdefault((t["wh"], i["item"]), [Decimal(0), Decimal(0)]); b[0] += Decimal(str(i["qty"])); b[1] += Decimal(str(i["qty"])) * Decimal(str(i["rate"]))
                elif t["type"] == "sales-invoice":
                    b = bal[(t["wh"], i["item"])]; c = (b[1] / b[0] * Decimal(str(i["qty"]))).quantize(Q, ROUND_HALF_UP); cogs += c; b[0] -= Decimal(str(i["qty"])); b[1] -= c
                elif t["type"] == "stock-transfer":
                    b = bal[(t["from"], i["item"])]; c = (b[1] / b[0] * Decimal(str(i["qty"]))).quantize(Q, ROUND_HALF_UP); b[0] -= Decimal(str(i["qty"])); b[1] -= c
                    n = bal.setdefault((t["to"], i["item"]), [Decimal(0), Decimal(0)]); n[0] += Decimal(str(i["qty"])); n[1] += c
        out[d["id"]] = cogs
    return out


def main():
    port = free_port(); db = dbh.new_target(); base = f"http://127.0.0.1:{port}"
    subprocess.run([sys.executable, "web/src/build.py"], cwd=ROOT, check=True, capture_output=True)
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env={**os.environ, "ATP_SERVE": "1", "ATP_DB": db})
    rep = {"generated": time.strftime("%Y-%m-%d %H:%M"), "days": [], "known_mapping": KNOWN}
    erp = json.load(open(os.path.join(ROOT, "web", "src", "erp_trade.json"), encoding="utf-8"))
    cases = {c["code"]: c for c in json.load(open(os.path.join(ROOT, "engine", "data", "trade_cases.json"), encoding="utf-8"))["cases"]}
    try:
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            pg = br.new_page(); pg.goto(base + "/"); pg.evaluate("localStorage.clear()"); pg.goto(base + "/#/erp/home"); pg.wait_for_selector("#erpmain")
            local = pg.evaluate(LOCAL_JS)
            # القوائم كما يولّدها المحرك المحلي نفسه (fsGroups في المتصفح) على الأثر التراكمي لكل يوم
            local_fs = pg.evaluate("""(cums)=>cums.map(tb=>{const g=fsGroups(tb),m=a=>Object.fromEntries(a.map(x=>[x.k,x.v]));
                return{A:m(g.A),L:m(g.L),Eq:m(g.Eq),R:m(g.R),X:m(g.X),ta:g.ta,tl:g.tl,te:g.te,tr:g.tr,tx:g.tx,ni:g.ni}})""", [d["cum"] for d in local["days"]]); br.close()
        api = Api(base); api.login("parity-docs@x.com"); cid = api("POST", "/api/companies", {})[1]["id"]; u = f"/api/companies/{cid}"
        state = {"cases": cases}; wac = independent_wac(erp["master"], erp["days"])
        for day, ld, lfs in zip(erp["days"], local["days"], local_fs):
            made = build_backend_docs(api, u, day, state)
            tb = api("GET", u + f"/reports/trial-balance?to={day['date']}")[1]
            srv_net = {r["account"]: Decimal(r["closing"]) for r in tb["rows"]}
            loc_net = {k: Decimal(str(v)).quantize(Q) for k, v in ld["cum"].items()}
            diffs, known = [], []
            for a in sorted(set(loc_net) | set(srv_net)):
                lv, sv = loc_net.get(a, Decimal(0)), srv_net.get(a, Decimal(0))
                if a in KNOWN and srv_net.get(KNOWN[a], Decimal(0)) == lv and sv == 0:
                    known.append({"local_account": a, "server_account": KNOWN[a], "amount": str(lv)}); continue
                if a in KNOWN.values() and loc_net.get(next(k for k, v in KNOWN.items() if v == a), None) == sv and lv == 0: continue
                if lv != sv: diffs.append({"account": a, "local": str(lv), "server": str(sv), "diff": str(lv - sv)})
            # الخلفية لا تُنشئ أثرًا في حسابات الاستلام غير المفوتر ولا فروق الأسعار عندما تتساوى أسعار الاستلام والفاتورة
            side = {a: srv_net.get(a, Decimal(0)) for a in ("2120", "5365")}
            bs = api("GET", u + f"/reports/balance-sheet?as_of={day['date']}")[1]; inc = api("GET", u + f"/reports/income-statement?from=2026-01-01&to={day['date']}")[1]
            D_ = lambda v: Decimal(str(v)).quantize(Q, ROUND_HALF_UP)
            srv_lines = lambda xs: {x["account"]: Decimal(x["amount"]) for x in xs}
            fs_diffs = []
            for name, lv, sv in (("assets", lfs["A"], srv_lines(bs["assets"])), ("liabilities", lfs["L"], srv_lines(bs["liabilities"])), ("equity", lfs["Eq"], srv_lines(bs["equity"])),
                                 ("revenue", lfs["R"], srv_lines(inc["revenue"])), ("expenses", lfs["X"], srv_lines(inc["expenses"]))):
                lv = {k: D_(v) for k, v in lv.items()}
                for a in sorted(set(lv) | set(sv)):
                    if lv.get(a, Decimal(0)) != sv.get(a, Decimal(0)): fs_diffs.append({"section": name, "account": a, "local": str(lv.get(a, 0)), "server": str(sv.get(a, 0))})
            for name, lv, sv in (("total_assets", lfs["ta"], bs["total_assets"]), ("total_liabilities", lfs["tl"], bs["total_liabilities"]), ("total_equity_accounts", lfs["te"], bs["total_equity_accounts"]),
                                 ("total_revenue", lfs["tr"], inc["total_revenue"]), ("total_expenses", lfs["tx"], inc["total_expenses"]), ("net_income", lfs["ni"], inc["net_income"]),
                                 ("net_income_in_balance_sheet", lfs["ni"], bs["net_income"])):
                if D_(lv) != Decimal(sv): fs_diffs.append({"section": name, "local": str(D_(lv)), "server": sv})
            fs_info = {"balanced": bs["balanced"], "total_assets": bs["total_assets"], "net_income": inc["net_income"]}
            cogs_day = api("GET", u + f"/day-check/{day['id']}")[1]
            rec = {k: api("GET", u + f"/reports/{k}")[1].get("ok") for k in ("stock-reconciliation", "grni-reconciliation", "ap-reconciliation", "cogs-reconciliation", "ar-reconciliation")}
            loc_stock = {k: Decimal(str(v)) for k, v in local["stock"][day["id"]].items() if Decimal(str(v)) != 0}
            srv_stock = {f"{r['warehouse']}|{r['item']}": Decimal(r["qty"]) for r in api("GET", u + "/reports/stock-balance")[1]["rows"] if Decimal(r["qty"]) != 0}
            stock_diffs = [{"key": k, "local": str(loc_stock.get(k, 0)), "server": str(srv_stock.get(k, 0))} for k in sorted(set(loc_stock) | set(srv_stock)) if loc_stock.get(k, 0) != srv_stock.get(k, 0)]
            rep["days"].append({"day": day["id"], "statements_diffs_local_vs_server": fs_diffs, "statements": fs_info, "stock_qty_diffs": stock_diffs, "backend_docs": made, "tb_balanced": tb["balanced"], "diffs": diffs, "known_differences": known,
                                "side_accounts_zero": all(v == 0 for v in side.values()), "reconciliations": rec,
                                "day_check_ok": cogs_day["ok"], "day_check_valuation_differences": cogs_day["valuation_differences"],
                                "independent_wac_cogs_of_day": str(wac[day["id"]])})
        # فحص تباعد التقييم: بعد شراء بسعر مختلف، تكلفة المبيعات في الخلفية = المتوسط المرجح المستقل، وتخالف التكلفة الثابتة (600) المحلية عمدًا
        c2 = api("POST", "/api/companies", {})[1]["id"]; u2 = f"/api/companies/{c2}"
        i1 = next(i for i in erp["master"]["items"] if i["id"] == "i1"); q0 = Decimal(next(x["q"] for x in erp["master"]["stock0"] if x["w"] == "w0" and x["i"] == "i1"))
        api("POST", u2 + "/docs/receipts", {"date": "2026-01-01", "supplier": "s1", "lines": [{"item": "i1", "qty": "1000", "rate": "30", "warehouse": "w0"}]})
        g = api("POST", u2 + "/docs/deliveries", {"date": "2026-01-02", "customer": "c1", "lines": [{"item": "i1", "qty": "50", "rate": "20", "warehouse": "w0"}]})[1]
        je = api("GET", u2 + f"/journal-entries/{g['journal_entry_id']}")[1]; bk = next(Decimal(l["debit"]) for l in je["lines"] if l["account"] == "5100")
        ind = ((q0 * Decimal(str(i1["cost"])) + Decimal(1000) * 30) / (q0 + 1000) * 50).quantize(Q, ROUND_HALF_UP)
        rep["valuation_divergence_probe"] = {"static_cost_case_text": str(Decimal(50) * Decimal(str(i1["cost"]))), "backend_wac_cogs": str(bk), "independent_wac_cogs": str(ind), "backend_equals_independent": bk == ind, "differs_from_static": bk != Decimal(50) * Decimal(str(i1["cost"]))}
        total_cogs = Decimal(next((r["closing"] for r in api("GET", u + "/reports/trial-balance")[1]["rows"] if r["account"] == "5100"), "0"))
        rep["independent_wac_total_cogs"] = str(sum(wac.values(), Decimal(0))); rep["backend_total_cogs"] = str(total_cogs)
    finally:
        srv.terminate(); srv.wait(); dbh.drop_target(db)
    types = sorted({t for d in rep["days"] for t, _ in d["backend_docs"]})
    rep["summary"] = {
        "financial_statements": {"scope": "قائمة الدخل والمركز المالي من الخادم مقابل fsGroups في المحرك المحلي، كل يوم من T01 إلى T07 (بنود وإجماليات)",
                                 "days_compared": len(rep["days"]), "unexpected_diffs": sum(len(d["statements_diffs_local_vs_server"]) for d in rep["days"]),
                                 "balanced_every_day": all(d["statements"]["balanced"] for d in rep["days"])},
        "journal_entries": {"scope": "قيود ولّدتها مستندات الخلفية تلقائيًا (لا قيود يدوية) مقارنة بأثر erp.js التراكمي",
                            "unexpected_diffs": sum(len(d["diffs"]) for d in rep["days"]), "tb_balanced_every_day": all(d["tb_balanced"] for d in rep["days"])},
        "operational_documents": {"tested": True, "doc_types_exercised": types,
                                  "reconciliations_ok": all(all(v is True for v in d["reconciliations"].values()) for d in rep["days"]),
                                  "side_accounts_zero": all(d["side_accounts_zero"] for d in rep["days"]),
                                  "day_check_ok_all_days": all(d["day_check_ok"] for d in rep["days"]),
                                  "note": "كل نوع مستند له أيضًا اختبارات وحدة في test_phase4a/4b/4c/4d وtest_phase4_cancel"},
        "stock_moves": {"qty_diffs_local_vs_server": sum(len(d["stock_qty_diffs"]) for d in rep["days"]),
                        "wac_cogs_matches_independent_calc": rep["independent_wac_total_cogs"] == rep["backend_total_cogs"],
                        "divergence_probe_backend_equals_independent_wac": rep["valuation_divergence_probe"]["backend_equals_independent"] and rep["valuation_divergence_probe"]["differs_from_static"]},
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True); json.dump(rep, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(rep["summary"], ensure_ascii=False, indent=1))
    flat = [v for sec in rep["summary"].values() for k, v in sec.items() if k not in ("scope", "note", "doc_types_exercised", "days_compared")]
    return 0 if all(v in (True, 0) for v in flat) else 1


if __name__ == "__main__":
    sys.exit(main())
