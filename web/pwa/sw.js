/* عامل الخدمة: يجعل المنصة قابلة للتثبيت وتعمل دون اتصال (الصفحة وحدها؛ بيانات الخادم لا تُخزَّن أبدًا).
   - /api/*: لا يمسّها (تمر مباشرة للشبكة)؛ فلا تُحفظ بيانات مستخدم ولا جلسات في الذاكرة المؤقتة.
   - الصفحات: الشبكة أولًا، وعند انقطاعها آخر نسخة محفوظة.
   - بقية ملفات نفس الموقع (أيقونات…): نسخة محفوظة أولًا ثم تحديثها في الخلفية. */
const V = "atp-v2";
const SHELL = ["./", "manifest.webmanifest", "icon-192.png", "icon-512.png"];
self.addEventListener("install", e => { e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener("activate", e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener("fetch", e => {
  const r = e.request, u = new URL(r.url);
  if (r.method !== "GET" || u.origin !== location.origin || u.pathname.includes("/api/")) return;
  if (r.mode === "navigate") {
    e.respondWith(fetch(r).then(x => { if (x.ok && /^\/(index\.html)?$/.test(u.pathname)) { const cp = x.clone(); caches.open(V).then(c => c.put("./", cp)); } return x; }).catch(() => caches.match("./")));
    return;
  }
  e.respondWith(caches.match(r).then(hit => {
    const net = fetch(r).then(x => { if (x.ok) { const cp = x.clone(); caches.open(V).then(c => c.put(r, cp)); } return x; });
    return hit || net;
  }));
});
