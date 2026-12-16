# الخلفية (المرحلة 1)
Starlette + SQLite عبر طبقة مستودع (`core.py`). تشغيل: `ATP_SERVE=1 uvicorn server.app:app`. اختبارات: `python3 -m unittest server.tests.test_phase1`.
كل وصول لبيانات شركة يمر عبر `Scope` الذي يتحقق من المالك؛ الشركة غير المملوكة تعيد 404. لا نسبة ضريبة ولا تكلفة صنف ثابتة في الكود.

## المرحلة 4 (دورة المستندات التجارية)
- الشراء: `docs/purchase-orders` ← `docs/receipts` ← `docs/purchase-invoices` (أو فاتورة مصروفات بسطور `account`) ← `docs/payments`، والمرتجع `docs/purchase-returns`.
- البيع: `docs/sales-orders` ← `docs/deliveries` (تكلفة المبيعات عند التسليم) ← `docs/sales-invoices` ← `docs/receipt-vouchers` (يشمل تحصيل الرصيد الافتتاحي `{"opening": true}`)، والمرتجع `docs/sales-returns`.
- كل مستند يقبل `case` اختياريًا (مثل `T01`) لوسمه بيوم تدريبي؛ `GET /api/companies/{cid}/day-check/{day}` يقارن مستندات اليوم بمهامه وأثرها بقيود الحالات (التقييم يُعرض منفصلًا). الأيام: `GET /api/training-days`.
- مطابقات: `reports/{stock,grni,ap,cogs,ar}-reconciliation` تُشغَّل تلقائيًا عند كل ترحيل وإلغاء وتُرفض العملية إن فشلت.
- المقارنة: `python3 -m server.tests.parity_t01_t07` (محرك الترحيل) و`python3 -m server.tests.parity_docs` (منطق المستندات؛ يحتاج playwright وChrome).
- التقارير من مصدر واحد: `reports/party-balances` و`reports/stock-movements` و`reports/consistency` (يقارن الأستاذ والميزان وأرصدة الأطراف والمخزون وتكلفة المبيعات والاستلام غير المفوتر، ويتحقق أن كل مستند ملغى معكوس ولكل مستند قيد واحد).
- اختبارات الواجهة (playwright وChrome): `python3 -m server.tests.ui_docs` (أسبوع T01–T07 بالنقر) و`python3 -m server.tests.ui_cycles` (الجزئي والمتبقي والإلغاء والمرتجعات والمصروفات ومنع التكرار).
- PostgreSQL: `PGHOST=/tmp PGPORT=55432 python3 -m server.tests.pg_rls_prototype` يختبر مخطط `db/schema.sql` (النموذج الأولي) وسياسات RLS فيه؛ الخلفية نفسها ما زالت على SQLite.
- PostgreSQL (المرحلة 6): التفاصيل في `docs/pg_migration.md`. تشغيل الخادم على PostgreSQL: `ATP_SERVE=1 ATP_DB="pg:host=… dbname=… user=atp_app" uvicorn server.app:app` بعد إنشاء المخطط بصلاحية `atp_owner` من `python3 -m server.pg_schema`. الترحيل: `python3 -m server.migrate`.

## المرحلة 7 (القوائم المالية)
`reports/income-statement` و`reports/balance-sheet` و`reports/cash-movement` من الأستاذ وحده؛ التفاصيل والقواعد في `docs/financial_statements.md`، وفحوصها ضمن `reports/consistency`.

## المرحلة 8 (تصنيف التدفق النقدي والواجهة)
`cashflow_rules` (بادئة حساب ← تشغيلي/استثماري/تمويلي) لكل شركة؛ الافتراضي في `statements.CF_DEFAULT` والتعديل عبر `PUT /api/companies/{id}/cashflow-rules` (`{"rules":[…]}` أو `{"reset":true}`). `reports/cash-movement` يعيد `classified` و`classification_rules`. اختبارات: `test_cashflow.py` و`python3 -m server.tests.ui_custom` (نقل السندات والقيود إلى «الحسابات»، تخصيص اختصارات الرئيسية، محرر القواعد، تحسينات النماذج).
التجهيز للإنتاج: `server/prod.py` (اشتقاق عنوان التطبيق)، `server/bootstrap_pg.py` (تهيئة آمنة للتكرار)، `server/backup.py` (نسخ مع تحقق)، `Dockerfile` و`render.yaml`؛ التفاصيل في `docs/deploy_render.md`. اختبارات: `test_prod.py`.

## ربط استوديو المحاضرات (`/api/studio/v1`)
- المدير يُنشئ «مفتاح استوديو» من لوحة الدورات (`POST /api/admin/studio-keys`)؛ يظهر مرة واحدة ويُحفظ مُجزّأً (`studio_keys`)، ويُلغى بـ`DELETE /api/admin/studio-keys/{id}`. المفتاح لا يفتح غير مسارات الاستوديو، وجلسة المتصفح لا تفتحها. يتوقف المفتاح تلقائيًا إن لم يعد صاحبه مديرًا.
- `GET /me` و`GET /courses` (مع مواضيع كل دورة) و`GET /courses/{id}/lessons` و`POST /courses/{id}/lessons` (يقبل `Idempotency-Key` و`topicId`) و`PUT /lessons/{id}`.
- كل درس يضيفه أو يحدّثه الاستوديو يُحفظ **مسودة**؛ النشر من لوحة الدورات. التحديث يحفظ حقول المدير (الحالات، الاختبار، المجانية، نسبة المشاهدة، المفتاح).
- لا رفع ملفات: الاستضافة المجانية لا تحفظ الفيديو. الاستوديو يرفعه على يوتيوب غير مُدرج ويرسل `youtubeUrl`/`videoUrl`؛ `POST /uploads` يعيد 501. الوصف والملخص يصبحان فقرات الدرس، والفصول فقرة «فصول الفيديو»، والمدة بالدقائق.
- اختبارات: `test_studio.py`، والواجهة `python3 -m server.tests.ui_studio`.
- **مشغّل الدروس (يوتيوب):** نطاق `youtube-nocookie.com` بمعاملات موثّقة فقط (`controls=0` و`fs=0` و`disablekb=1` و`rel=0`)، وأزرار المنصة (تشغيل، تقديم، صوت، سرعة، ملء الشاشة) **تحت** الصورة لا فوقها، لأن شروط يوتيوب تمنع أي طبقة فوق المشغّل. الزائر غير المسجّل لا يصله رابط الفيديو من `/api/lms` أصلًا (`_vlogin`). حدود صريحة: من يفتح أدوات المطوّر أو يسجّل الشاشة يستطيع الوصول للفيديو، والضغط على اسم الفيديو داخل الصورة قد يفتحه على يوتيوب؛ المنع الكامل يحتاج DRM مدفوعًا.
