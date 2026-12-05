# -*- coding: utf-8 -*-
"""يولّد أيام القيود T08+ في web/src/erp_trade.json من الحالات الثابتة المعتمدة (يعيد بناءها كلها فلا تتكرر).
المستبعد: الحالات المغطاة بـ T01–T07، والحالات ذات البدائل أو بلا قيد، والمفترضة غير المعتمدة."""
import datetime, json, os
H = os.path.dirname(__file__); R = os.path.join(H, "..", "..")
P = os.path.join(R, "web", "src", "erp_trade.json")
raw = json.load(open(P, encoding="utf-8")); days = [d for d in raw["days"] if not d.get("je_day")]
eng = {c["code"]: c for c in json.load(open(os.path.join(H, "trade_cases.json"), encoding="utf-8"))["cases"]}
web = {c["code"]: c for c in json.load(open(os.path.join(R, "web", "data.json"), encoding="utf-8"))["trade"]["cases"]}
appr = set(json.load(open(os.path.join(H, "approved_assumed.json"), encoding="utf-8"))["codes"])
cov = {c for x in days for c in x["codes"]}
G = [("C-S", "مبيعات: مردودات وتحصيل"), ("C-P", "مشتريات ومصروفات"), ("C-E", "قيود التسوية: مستحقات ومدفوعات مقدمة"), ("GN", "قيود عامة: رواتب وإيجار"), ("C-R", "الرواتب والتأمينات"),
     ("C-H", "العُهد والصندوق النثري"), ("C-A", "الأصول الثابتة والإهلاك"), ("C-B", "البنوك والقروض"), ("C-W", "المستودعات والجرد"), ("TR", "الاستيراد والتجارة")]
n = len(days); d0 = datetime.date(2026, 1, 7)
for p, title in G:
    cs = [c for c in eng if c.startswith(p + "-") and c not in cov and not eng[c].get("variants") and not eng[c].get("no_entry") and (not eng[c].get("assumed") or c in appr)]
    if not cs: continue
    n += 1
    days.append({"id": f"T{n:02d}", "n": n, "date": (d0 + datetime.timedelta(days=n - 7)).isoformat(), "title": title,
                 "story": "يوم تدريبي بقيود يومية: لكل مهمة موقف محدد، أنشئ لها قيد يومية بالحسابات والمبالغ الصحيحة ثم اضغط «تحقق». يُقارن أثر قيودك مجتمعةً بالأثر المتوقع.",
                 "att": [{"t": "مواقف اليوم", "rows": [f"{c}: {web[c]['situation']}" for c in cs]}],
                 "tasks": [{"type": "journal-entry", "text": f"{c}: {web[c]['situation']}"} for c in cs], "codes": cs, "je_day": True})
raw["days"] = days
json.dump(raw, open(P, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(len(days), [(d["id"], len(d["codes"])) for d in days if d.get("je_day")])
