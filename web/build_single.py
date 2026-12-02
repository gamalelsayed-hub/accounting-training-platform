# -*- coding: utf-8 -*-
"""يبني ملف HTML واحدًا يفتح بالنقر المزدوج: يضمّن data.json داخل index.html."""
import json, sys, pathlib
here = pathlib.Path(__file__).parent
html = (here / "index.html").read_text(encoding="utf-8")
data = (here / "data.json").read_text(encoding="utf-8").replace("</", "<\\/")
old = 'fetch("data.json").then(r=>r.json()).then(d=>{'
assert old in html
new = 'Promise.resolve(' + data + ').then(d=>{'
out = html.replace(old, new)
(here / "accounting-training.html").write_text(out, encoding="utf-8")
print("ok", len(out))
