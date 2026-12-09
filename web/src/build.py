# -*- coding: utf-8 -*-
"""يدمج template.html + styles.css + app.js + data.json + content.json في ملف واحد."""
import json, pathlib, sys
here = pathlib.Path(__file__).parent
j = lambda p: json.dumps(json.load(open(p, encoding="utf-8")), ensure_ascii=False, separators=(",",":")).replace("</","<\\/")
t = (here/"template.html").read_text(encoding="utf-8")
t = t.replace("/*CSS*/", (here/"styles.css").read_text(encoding="utf-8"))
t = t.replace("/*DATA*/null", j(here.parent/"data.json")).replace("/*CONTENT*/null", j(here/"content.json")).replace("/*ERP*/null", j(here/"erp_trade.json"))
t = t.replace("/*JS*/", (here/"app.js").read_text(encoding="utf-8").replace("/*ERPJS*/", (here/"api.js").read_text(encoding="utf-8") + "\n" + (here/"docs.js").read_text(encoding="utf-8") + "\n" + (here/"shell.js").read_text(encoding="utf-8") + "\n" + (here/"erp.js").read_text(encoding="utf-8") + "\n" + (here/"sync.js").read_text(encoding="utf-8") + "\n" + (here/"lms.js").read_text(encoding="utf-8") + "\n" + (here/"lms_admin.js").read_text(encoding="utf-8")))
t = t.replace("/*LEGAL*/null", j(here/"legal.json"))
out = here.parent/"accounting-training.html"
out.write_text(t, encoding="utf-8")
(here.parent.parent/"index.html").write_text(t, encoding="utf-8")   # GitHub Pages يخدم index.html في الجذر: نفس البناء الحديث
import shutil
for f in (here.parent/"pwa").iterdir():          # PWA: يخدمها الخادم من web/pwa وGitHub Pages من الجذر
    if f.suffix != ".py": shutil.copyfile(f, here.parent.parent/f.name)
print("ok", len(t))
