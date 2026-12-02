# -*- coding: utf-8 -*-
import asyncio, json, os, tempfile, unittest, sqlite3
from decimal import Decimal
from server.app import make_app


class Client:
    def __init__(self, app): self.app, self.tok = app, None

    def call(self, method, path, body=None, token="default"):
        t = self.tok if token == "default" else token
        data = json.dumps(body).encode() if body is not None else b""
        hdr = [(b"content-type", b"application/json")] + ([(b"authorization", ("Bearer " + t).encode())] if t else [])
        path, _, qs = path.partition("?")
        scope = {"type": "http", "method": method, "path": path, "raw_path": path.encode(), "query_string": qs.encode(), "headers": hdr, "server": ("t", 80), "scheme": "http", "http_version": "1.1", "client": ("c", 1), "root_path": ""}
        out = {"b": b"", "s": 0}; sent = [False]

        async def receive():
            if not sent[0]:
                sent[0] = True; return {"type": "http.request", "body": data, "more_body": False}
            return {"type": "http.disconnect"}

        async def send(m):
            if m["type"] == "http.response.start": out["s"] = m["status"]
            elif m["type"] == "http.response.body": out["b"] += m.get("body", b"")
        asyncio.run(self.app(scope, receive, send))
        return out["s"], json.loads(out["b"] or b"{}")

    def user(self, email, name="م"):
        self.call("POST", "/api/register", {"email": email, "name": name, "password": "password123"}, token=None)
        s, r = self.call("POST", "/api/login", {"email": email, "password": "password123"}, token=None)
        self.tok = r["token"]; return self.tok


class T(unittest.TestCase):
    def setUp(self):
        self.f = tempfile.mktemp(suffix=".db"); self.app = make_app(self.f)
        self.a = Client(self.app); self.b = Client(self.app)
        self.a.user("a@x.com"); self.b.user("b@x.com")
        _, r = self.a.call("POST", "/api/companies", {"template": "trade"}); self.ca = r["id"]
        _, r = self.b.call("POST", "/api/companies", {"template": "trade"}); self.cb = r["id"]

    def tearDown(self): os.path.exists(self.f) and os.remove(self.f)

    def test_auth_required(self):
        for p in ("/api/me", "/api/companies", f"/api/companies/{self.ca}/items"):
            self.assertEqual(Client(self.app).call("GET", p, token=None)[0], 401)
        self.assertEqual(Client(self.app).call("GET", "/api/me", token="bad")[0], 401)

    def test_wrong_password_and_dup_email(self):
        c = Client(self.app)
        self.assertEqual(c.call("POST", "/api/login", {"email": "a@x.com", "password": "nope12345"}, token=None)[0], 401)
        self.assertEqual(c.call("POST", "/api/register", {"email": "a@x.com", "name": "x", "password": "password123"}, token=None)[0], 409)
        self.assertEqual(c.call("POST", "/api/register", {"email": "z@x.com", "name": "x", "password": "123"}, token=None)[0], 422)

    def test_password_not_stored_plain(self):
        db = sqlite3.connect(self.f); h = db.execute("SELECT pw_hash FROM users").fetchone()[0]
        self.assertNotIn("password123", h)

    def test_isolation_every_endpoint(self):
        for t in ("accounts", "tax", "branches", "warehouses", "parties", "items", "opening-stock"):
            self.assertEqual(self.b.call("GET", f"/api/companies/{self.ca}/{t}")[0], 404, t)
            self.assertEqual(self.a.call("GET", f"/api/companies/{self.ca}/{t}")[0], 200, t)
        for m, p, body in (("GET", "", None), ("GET", "/settings", None), ("PATCH", "/settings", {"negative_stock": "warn"}), ("POST", "/reset", {}),
                           ("POST", "/branches", {"code": "X", "name": "x"}), ("POST", "/tax", {"code": "X", "name": "x", "rate": "5"})):
            self.assertEqual(self.b.call(m, f"/api/companies/{self.ca}{p}", body)[0], 404, p)
        self.assertEqual(self.a.call("GET", "/api/companies")[1]["companies"][0]["id"], self.ca)
        self.assertEqual(len(self.a.call("GET", "/api/companies")[1]["companies"]), 1)

    def test_writes_do_not_leak(self):
        self.a.call("POST", f"/api/companies/{self.ca}/branches", {"code": "B9", "name": "فرع 9"})
        codes = [r["code"] for r in self.b.call("GET", f"/api/companies/{self.cb}/branches")[1]["rows"]]
        self.assertNotIn("B9", codes)
        self.a.call("POST", f"/api/companies/{self.ca}/tax", {"code": "VAT-STD", "name": "x", "rate": "5"})
        rb = {r["code"]: r["rate"] for r in self.b.call("GET", f"/api/companies/{self.cb}/tax")[1]["rows"]}
        self.assertEqual(rb["VAT-STD"], "15")

    def test_template_copy_matches_source(self):
        src = json.load(open("server/templates/trade.json", encoding="utf-8"))
        g = lambda t: self.a.call("GET", f"/api/companies/{self.ca}/{t}")[1]["rows"]
        self.assertEqual(len(g("accounts")), len(src["accounts"]))
        self.assertEqual(len(g("items")), len(src["master"]["items"]))
        self.assertEqual(len(g("parties")), len(src["master"]["customers"]) + len(src["master"]["suppliers"]))
        self.assertEqual(len(g("warehouses")), 3); self.assertEqual(len(g("branches")), 3)
        os_ = g("opening-stock"); tot = {}
        for r in os_: tot[r["warehouse_id"]] = tot.get(r["warehouse_id"], 0) + Decimal(r["qty"]) * Decimal(r["unit_cost"])
        self.assertEqual(sorted(tot.values()), [Decimal(3200), Decimal(432000)])

    def test_tax_is_data_not_code(self):
        s, rows = self.a.call("POST", f"/api/companies/{self.ca}/tax", {"code": "VAT-EG", "name": "مصر", "rate": "14", "output_account": "2200", "input_account": "1400"})
        self.assertEqual(s, 200); self.assertIn("VAT-EG", [r["code"] for r in rows["rows"]])
        for bad in ({"rate": "abc"}, {"rate": "-1"}, {"rate": "101"}, {"rate": "5", "output_account": "9999"}):
            self.assertEqual(self.a.call("POST", f"/api/companies/{self.ca}/tax", {"code": "Q", "name": "q", **bad})[0], 422, bad)
        self.assertEqual(self.a.call("PATCH", f"/api/companies/{self.ca}/settings", {"default_tax_code": "VAT-EG"})[1]["default_tax_code"], "VAT-EG")
        self.assertEqual(self.a.call("PATCH", f"/api/companies/{self.ca}/settings", {"default_tax_code": "NOPE"})[0], 422)

    def test_valuation_wac_only_fifo_designed(self):
        s = self.a.call("GET", f"/api/companies/{self.ca}/settings")[1]
        self.assertEqual((s["valuation_method"], s["fifo_available"]), ("wac", False))
        self.assertEqual(self.a.call("PATCH", f"/api/companies/{self.ca}/settings", {"valuation_method": "fifo"})[0], 422)
        self.assertEqual(self.a.call("PATCH", f"/api/companies/{self.ca}/settings", {"valuation_method": "x"})[0], 422)

    def test_negative_stock_policy(self):
        u = f"/api/companies/{self.ca}/settings"
        self.assertEqual(self.a.call("GET", u)[1]["effective_negative_stock"], "block")
        self.assertEqual(self.a.call("PATCH", u, {"negative_stock": "warn"})[0], 422)          # المنع فقط (قرار معتمد)
        self.assertEqual(self.a.call("PATCH", u, {"exam_mode": True})[1]["effective_negative_stock"], "block")
        self.assertEqual(self.a.call("PATCH", u, {"exam_mode": False})[1]["effective_negative_stock"], "block")
        self.assertEqual(self.a.call("PATCH", u, {"negative_stock": "allow"})[0], 422)

    def test_branch_warehouse_hierarchy(self):
        u = f"/api/companies/{self.ca}"
        self.assertEqual(self.a.call("POST", u + "/warehouses", {"code": "W9", "name": "م", "branch": "NOPE"})[0], 422)
        self.assertEqual(self.a.call("POST", u + "/warehouses", {"code": "W9", "name": "م", "branch": "B1", "stock_account": "1320"})[0], 200)
        self.assertEqual(self.a.call("POST", u + "/warehouses", {"code": "W9", "name": "م", "branch": "B1"})[0], 409)
        self.assertEqual(self.a.call("POST", u + "/branches", {"code": "B1", "name": "x"})[0], 409)
        self.assertEqual(self.a.call("POST", u + "/warehouses", {"code": "W8", "name": "م", "branch": "B1", "stock_account": "9999"})[0], 422)
        # مستودع شركة أخرى لا يُربط بفرع شركتي
        self.assertEqual(self.a.call("POST", u + "/warehouses", {"code": "W7", "name": "م", "branch": "B1"})[0], 200)

    def test_reset_restores_template(self):
        u = f"/api/companies/{self.ca}"
        self.a.call("POST", u + "/branches", {"code": "B9", "name": "x"}); self.a.call("PATCH", u + "/settings", {"exam_mode": True})
        self.assertEqual(self.a.call("POST", u + "/reset", {})[0], 200)
        self.assertEqual(len(self.a.call("GET", u + "/branches")[1]["rows"]), 3)
        s = self.a.call("GET", u + "/settings")[1]; self.assertEqual((s["negative_stock"], s["exam_mode"]), ("block", False))
        self.assertEqual(len(self.b.call("GET", f"/api/companies/{self.cb}/branches")[1]["rows"]), 3)

    def test_logout_invalidates_token(self):
        t = self.a.tok; self.assertEqual(self.a.call("POST", "/api/logout")[0], 200)
        self.assertEqual(self.a.call("GET", "/api/me", token=t)[0], 401)

    def test_malformed_requests(self):
        c = self.a
        self.assertEqual(c.call("GET", "/api/companies/abc/items")[0], 404)
        self.assertEqual(c.call("GET", f"/api/companies/{self.ca}/nothing")[0], 404)
        self.assertEqual(c.call("POST", "/api/companies", {"template": "nope"})[0], 404)

    def test_audit_log_written(self):
        db = sqlite3.connect(self.f)
        self.assertGreaterEqual(db.execute("SELECT count(*) FROM audit_log WHERE action='company.create'").fetchone()[0], 2)


if __name__ == "__main__":
    unittest.main()
