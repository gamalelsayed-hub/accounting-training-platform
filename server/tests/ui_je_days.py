"""أيام القيود T08+ في الوضع المحلي: تظهر في قائمة الحالات، وقيودها الصحيحة تجتاز التحقق، وناقصها لا يجتاز."""
import json, os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from server.tests.parity_t01_t07 import free_port, ROOT
JS = r"""() => {
  P.erp = {}; const p = eP(), m = eM(), out = {};
  const mk = (day, c, k) => { const cs = DATA.trade.cases.find(x => x.code === c);
    cs.entries.forEach(e => { const d = {type:"journal-entry", date:day.date, tax:m.tax, status:"submitted", case:day.id, rows:e.map(l => ({a:l.a, d:(l.d||0)*k, c:(l.c||0)*k}))};
      p.n[d.type] = (p.n[d.type]||0)+1; d.name = DT[d.type].px+"-"+String(p.n[d.type]).padStart(4,"0"); d.gl = genGL(d); p.docs.push(d); }); };
  const days = ERP.days.filter(x => x.je_day); out.n = days.length;
  const first = days[2]; out.empty = checkDay(first).ok;
  first.codes.slice(0,-1).forEach(c => mk(first, c, 1)); out.partial = checkDay(first).glOk;
  mk(first, first.codes[first.codes.length-1], 2); out.wrong = checkDay(first).glOk;
  p.docs = []; p.n = {};
  out.passed = days.map(day => { p.docs = p.docs.filter(x => x.case !== day.id); day.codes.forEach(c => mk(day, c, 1)); const ck = checkDay(day); return [day.id, ck.ok]; });
  return out; }"""
def main():
    port = free_port(); db = "/tmp/jeui.db"
    if os.path.exists(db): os.remove(db)
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--log-level", "warning"], cwd=ROOT, env={**os.environ, "ATP_SERVE": "1", "ATP_DB": db})
    R = {}
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(50):
            try: urllib.request.urlopen(base + "/"); break
            except Exception: time.sleep(0.2)
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); pg = br.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(base + "/"); pg.evaluate("localStorage.clear()"); pg.goto(base + "/#/erp/cases"); pg.wait_for_selector("#erpmain")
            o = pg.evaluate(JS)
            R["ten_je_days"] = o["n"] == 10; R["empty_fails"] = o["empty"] is False; R["missing_entry_fails"] = o["partial"] is False; R["double_amount_fails"] = o["wrong"] is False
            R["all_days_pass"] = all(ok for _, ok in o["passed"])
            pg.goto(base + "/#/erp/cases"); pg.wait_for_selector("#erpmain")
            txt = pg.inner_text("#erpmain"); R["listed_in_ui"] = "الاستيراد والتجارة" in txt and "قيود التسوية" in txt and "بيع آجل لعميل مقاولات" in txt
            R["no_js_errors"] = not errs
    finally: srv.terminate()
    print(json.dumps({"passed": sum(R.values()), "total": len(R), "failed": [k for k, v in R.items() if not v]}))
main()
