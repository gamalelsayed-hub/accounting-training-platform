# -*- coding: utf-8 -*-
"""يولّد SQL لتحميل القوالب والحالات في قاعدة PostgreSQL (بلا اعتماد على مشغّل بايثون)."""
import re, json, sys
from library import load, TEMPLATES

NAMES = {"trade":"تجارة","contracting":"مقاولات","medical":"طبي","hotel":"فنادق","bank":"بنوك","education":"تعليم ونوادي","manufacturing":"تصنيع","period_end":"نهاية الفترة"}
TYPE = lambda c: {"1":"asset","2":"liability","3":"equity","4":"revenue","5":"expense"}[c[0]]
q = lambda s: "'" + str(s).replace("'", "''") + "'"

def doc_rows(path="/tmp/cases_doc.md"):
    rows = {}
    for l in open(path, encoding="utf-8"):
        m = re.match(r"\|\s*([A-Z]{1,2}-(?:[A-Z]-)?[A-Z]?\d+)\s+(\S+)\s*\|(.*?)\|(.*?)\|\s*$", l)
        if m: rows[m.group(1)] = (m.group(3).strip(), m.group(4).strip())
    return rows

def build():
    rows = doc_rows(); out = ["BEGIN;"]; seen = set()
    for t in TEMPLATES:
        chart, cases = load(t)[:2]
        out.append(f"INSERT INTO sector_templates(code,name,status) VALUES({q(t)},{q(NAMES[t])},'draft');")
        for code, name in chart.items():
            out.append(f"INSERT INTO template_accounts(template_id,code,name,type) SELECT id,{q(code)},{q(name)},{q(TYPE(code))} FROM sector_templates WHERE code={q(t)};")
        for c in cases:
            if c['code'] in seen: continue
            seen.add(c['code'])
            sit, expl = rows.get(c["code"], ("", ""))
            screen = (re.search(r"شاشة:\s*(.+)$", sit) or [None, "قيد يومية"])[1]
            sit = re.sub(r"\.?\s*شاشة:.*$", "", sit) or c["code"]
            note = f" -- افتراض: {c['assumed']}" if c.get("assumed") else ""
            out.append(f"INSERT INTO cases(code,sector,level,situation,screen,explanation,source,license,status) VALUES({q(c['code'])},{q(t)},{q(c['level'])},{q(sit)},{q(screen)},{q(expl)},'original','original','draft');{note}")
            variants = [("main", c["entries"])] + [(f"alt{i}", v) for i, v in enumerate(c.get("variants", []), 1)]
            for vname, ents in variants:
                n = 0
                for e in ents:
                    for ln in e:
                        n += 1
                        out.append(f"INSERT INTO case_entries SELECT id,{q(vname)},{n},{q(ln['account'])},{ln['debit']},{ln['credit']},NULL FROM cases WHERE code={q(c['code'])};")
    out.append("COMMIT;")
    return "\n".join(out)

if __name__ == "__main__":
    open("data/load_cases.sql", "w", encoding="utf-8").write(build())
