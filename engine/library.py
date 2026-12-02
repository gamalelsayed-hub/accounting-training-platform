# -*- coding: utf-8 -*-
"""تحميل مكتبة الحالات من JSON والتحقق منها على المحرك."""
import json, re, os
from engine import L, D, is_balanced, compare

HERE = os.path.dirname(__file__)


def load(template="trade"):
    chart = json.load(open(os.path.join(HERE, "data", f"{template}_accounts.json"), encoding="utf-8"))
    data = json.load(open(os.path.join(HERE, "data", f"{template}_cases.json"), encoding="utf-8"))
    return chart, data["cases"]


def lines(entry):
    return [L(x["account"], x["debit"], x["credit"]) for x in entry]


def all_amounts(case):
    nums = set()
    groups = list(case["entries"]) + [e for v in case.get("variants", []) for e in v]
    for e in groups:
        for x in e:
            nums.add(D(x["debit"])); nums.add(D(x["credit"]))
    return nums - {D(0)}


def doc_numbers(text):
    """أرقام المستند بعد استبعاد النسب والأشهر."""
    out = set()
    for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)(\s*%|\s*شهر)?", text):
        if m.group(2):
            continue
        out.add(D(m.group(1).replace(",", "")))
    return out


def validate(template="trade"):
    chart, cases = load(template)
    problems = []
    for c in cases:
        groups = [("main", e) for e in c["entries"]] + [("alt", e) for v in c.get("variants", []) for e in v]
        for kind, e in groups:
            if not is_balanced(lines(e)):
                problems.append((c["code"], "غير متوازن", kind))
            for x in e:
                if x["account"] not in chart:
                    problems.append((c["code"], "حساب غير موجود في الدليل", x["account"]))
            r = compare(lines(e), [lines(g) for k, g in groups if k == "main" and g is e] or [lines(e)])
            if r.status != "correct":
                problems.append((c["code"], "المقارنة الذاتية فشلت", r.status))
        if not c.get("no_entry") and not c["entries"]:
            problems.append((c["code"], "لا قيد", ""))
        # أرقام المستند غير الظاهرة في القيد
        missing = sorted(n for n in doc_numbers(c.get("text", "")) - all_amounts(c) if n >= 30)
        if missing:
            problems.append((c["code"], "رقم في المستند غير ظاهر في القيد", ", ".join(str(m) for m in missing)))
    return chart, cases, problems


TEMPLATES = ["trade", "contracting", "medical", "hotel", "bank", "education", "manufacturing", "period_end"]
