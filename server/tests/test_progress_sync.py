# -*- coding: utf-8 -*-
"""مزامنة التقدّم: (1) الخادم يرفض الحفظ فوق نسخة أحدث (409) فلا يطمس جهاز عمل آخر، (2) دمج المتصفح يدعم إلغاء الإكمال والتصفير عبر شواهد حذف ووقت، ويُختبر بمحرك JS الحقيقي."""
import json, os, shutil, subprocess, threading, unittest
from server.tests import dbh
from server.tests.test_phase1 import Client
from server.app import make_app

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Server(unittest.TestCase):
    def setUp(self):
        self.f = dbh.new_target(); self.app = make_app(self.f)
        self.a = Client(self.app); self.a.user("a@x.com")

    def tearDown(self):
        dbh.drop_target(self.f, self.app)

    def test_stale_base_is_rejected_and_rev_advances(self):
        s, r = self.a.call("PUT", "/api/progress", {"data": {"lessons": {"x": 5}}, "base": 0}); self.assertEqual((s, r["rev"]), (200, 1))
        s, r = self.a.call("PUT", "/api/progress", {"data": {"lessons": {"x": 5, "y": 6}}, "base": 1}); self.assertEqual((s, r["rev"]), (200, 2))
        self.assertEqual(self.a.call("PUT", "/api/progress", {"data": {"lessons": {}}, "base": 1})[0], 409, "جهاز قديم لا يطمس")
        g = self.a.call("GET", "/api/progress")[1]
        self.assertEqual((g["rev"], g["data"]["lessons"]), (2, {"x": 5, "y": 6}))

    def test_tombstones_and_reset_keys_are_stored(self):
        self.a.call("PUT", "/api/progress", {"data": {"lessons": {}, "lrm": {"x": 9}, "rst": {"t": 7}}})
        d = self.a.call("GET", "/api/progress")[1]["data"]
        self.assertEqual((d["lrm"], d["rst"]), ({"x": 9}, {"t": 7}))

    def test_concurrent_pushes_exactly_one_wins_per_revision(self):
        self.a.call("PUT", "/api/progress", {"data": {"lessons": {"s": 1}}, "base": 0})
        out = []
        def go(i):
            out.append(self.a.call("PUT", "/api/progress", {"data": {"lessons": {"w%d" % i: 2}}, "base": 1})[0])
        ts = [threading.Thread(target=go, args=(i,)) for i in range(6)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(out.count(200), 1, out)
        self.assertEqual(self.a.call("GET", "/api/progress")[1]["rev"], 2)


JS = r"""
const fs=require('fs'),vm=require('vm');
const ctx={P:{},API:{cfg:()=>({})},K2:'k',localStorage:{setItem(){}},addEventListener(){},document:{visibilityState:'visible'},console};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(process.argv[1],'utf8')+';this.__x={syMergeAll,lsDone,lsUndo,syReset,syPick};',ctx);
const X=ctx.__x;const out={};
const m=(l,s)=>X.syMergeAll(l,s);
/* 1) إلغاء إكمال على جهاز لا يُلغى عند الدمج مع نسخة الخادم القديمة */
out.undo=m({lessons:{},lrm:{L1:2000}},{lessons:{L1:1000,L2:1500}});
/* 2) إكمال أحدث من الحذف يفوز */
out.redo=m({lessons:{L1:3000},lrm:{}},{lessons:{},lrm:{L1:2000}});
/* 3) قيمة قديمة 1 (قبل التحديث) مع شاهد حذف: الحذف يفوز؛ وبدونه تبقى */
out.legacy=m({lessons:{A:1,B:1},lrm:{A:5}},{lessons:{}});
/* 4) تصفير أحدث على الخادم يُسقط تقدّم الجهاز الأقدم */
out.srvReset=m({lessons:{Z:1},prog:{trade:{done:{C1:1}}},rst:{t:100}},{lessons:{N:200},prog:{},rst:{t:500}});
/* 5) تصفير محلي أحدث يُسقط ما يحمله الخادم */
out.locReset=m({lessons:{},prog:{},rst:{t:900}},{lessons:{Q:1},prog:{trade:{done:{C9:1}}},rst:{t:100}});
/* 6) إنجازات الجهازين تُجمع */
out.union=m({lessons:{a:10},prog:{trade:{done:{C1:1}}}},{lessons:{b:20},prog:{trade:{done:{C2:1}}}});
/* 7) فصل الحسابات: P المحلي يُترك فارغًا عند الخروج (يُختبر في الواجهة) */
console.log(JSON.stringify(out));
"""


class Merge(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node غير متوفر")
    def test_merge(self):
        r = subprocess.run(["node", "-e", JS, os.path.join(ROOT, "web", "src", "sync.js")], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        o = json.loads(r.stdout)
        self.assertEqual((o["undo"]["lessons"], o["undo"]["lrm"]), ({"L2": 1500}, {"L1": 2000}), "الإلغاء لا يعود")
        self.assertEqual(o["redo"]["lessons"], {"L1": 3000})
        self.assertEqual((o["legacy"]["lessons"], o["legacy"]["lrm"]), ({"B": 1}, {"A": 5}))
        self.assertEqual((o["srvReset"]["lessons"], o["srvReset"]["prog"]), ({"N": 200}, {}))
        self.assertEqual((o["locReset"]["lessons"], o["locReset"]["prog"]), ({}, {}))
        self.assertEqual(o["union"]["lessons"], {"a": 10, "b": 20}); self.assertEqual(o["union"]["prog"], {"trade": {"done": {"C1": 1, "C2": 1}}})


if __name__ == "__main__":
    unittest.main()
