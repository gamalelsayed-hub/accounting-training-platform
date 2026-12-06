# -*- coding: utf-8 -*-
"""يولّد قوالب شركات الأنشطة غير التجارة (قيود يومية فقط: دليل الحسابات + الأرصدة الافتتاحية) من web/data.json.
التشغيل: python3 -m server.build_templates   (قالب trade يدوي ولا يُمسّ)."""
import json, os
HERE = os.path.dirname(__file__)
ROLES = {"cash": "1100", "bank": "1110", "receivable": "1200", "payable": "2100", "sales": "4100"}


def build():
    data = json.load(open(os.path.join(HERE, "..", "web", "data.json"), encoding="utf-8"))
    out = {}
    for act, v in data.items():
        if act == "trade":
            continue
        ch = v["chart"]
        outp = "2200" if "2200" in ch else next(a for a in ch if a.startswith("2"))
        inp = "1400" if "1400" in ch else outp
        out[act] = {
            "id": act, "name": "شركة " + v["name"], "country": "SA", "currency": "SAR",
            "accounts": ch, "master": {"customers": [], "suppliers": [], "warehouses": [], "items": [], "stock0": []},
            "branches": [{"code": "B0", "name": "المركز الرئيسي", "warehouses": []}],
            "tax_templates": [{"code": "VAT-STD", "name": "قيمة مضافة", "rate": "15", "output_account": outp, "input_account": inp}],
            "defaults": {"valuation_method": "wac", "negative_stock": "block", "tax_template": "VAT-STD"},
            "fiscal_year": 2026, "opening_date": "2026-01-01",
            "opening_balances": [{"account": o["a"], "debit": str(o["d"]), "credit": str(o["c"]), "provenance": "spec"} for o in v["opening"]],
            "control_accounts": [], "account_roles": {r: a for r, a in ROLES.items() if a in ch}, "unapproved_accounts": [],
        }
    return out


if __name__ == "__main__":
    for act, t in build().items():
        with open(os.path.join(HERE, "templates", act + ".json"), "w", encoding="utf-8") as f:
            json.dump(t, f, ensure_ascii=False, indent=1)
        print("ok", act, len(t["accounts"]))
