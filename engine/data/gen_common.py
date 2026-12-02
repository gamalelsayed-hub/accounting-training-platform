# -*- coding: utf-8 -*-
"""حالات عامة مشتركة (GN) تُضاف لكل نشاط: رواتب، إيجار، مرافق، أصل ثابت، إهلاك، مصروفات."""
import json, re
ACC = {"3100":"رأس المال","1800":"أصول ثابتة","1810":"مجمع إهلاك أصول ثابتة","2900":"رواتب مستحقة","2910":"مصروفات مستحقة",
       "5800":"رواتب وأجور","5810":"إيجار","5820":"كهرباء ومياه","5830":"إهلاك أصول ثابتة","5840":"مصروفات عمومية"}
TPL = ["trade","contracting","medical","hotel","bank","education","manufacturing"]
CASH = {}
ADD_T = {"bank": {"1110": "البنك"}}   # لتوحيد حساب البنك في كل الأنشطة
def E(s):
    out=[]
    for p in s.split(";"):
        a,sd,v=re.match(r"\s*(\d+)\s+([dc])([\d.]+)\s*$",p).groups()
        out.append({"account":a,"debit":v if sd=="d" else 0,"credit":v if sd=="c" else 0})
    return out
def cases(b):
    return [
     ("GN-01","beginner",["5800 d40000; 2900 c40000"]),
     ("GN-02","beginner",[f"2900 d40000; {b} c40000"]),
     ("GN-03","beginner",[f"5810 d10000; {b} c10000"]),
     ("GN-04","intermediate",["5820 d2500; 2910 c2500"]),
     ("GN-05","intermediate",[f"2910 d2500; {b} c2500"]),
     ("GN-06","intermediate",[f"1800 d60000; {b} c60000"]),
     ("GN-07","intermediate",["5830 d1000; 1810 c1000"]),
     ("GN-08","beginner",[f"5840 d1500; {b} c1500"]),
    ]
for t in TPL:
    ap=f"data/{t}_accounts.json"; cp=f"data/{t}_cases.json"
    ch=json.load(open(ap,encoding="utf-8")); cs=json.load(open(cp,encoding="utf-8"))
    for k,v in {**ACC, **ADD_T.get(t, {})}.items(): ch.setdefault(k,v)
    have={c["code"] for c in cs["cases"]}
    for code,lvl,ents in cases(CASH.get(t,"1110")):
        if code not in have: cs["cases"].append(dict(code=code,level=lvl,entries=[E(e) for e in ents]))
    json.dump(ch,open(ap,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    json.dump(cs,open(cp,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
print("ok")
