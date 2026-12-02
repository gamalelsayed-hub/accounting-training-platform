# الخلفية (المرحلة 1)
Starlette + SQLite عبر طبقة مستودع (`core.py`). تشغيل: `ATP_SERVE=1 uvicorn server.app:app`. اختبارات: `python3 -m unittest server.tests.test_phase1`.
كل وصول لبيانات شركة يمر عبر `Scope` الذي يتحقق من المالك؛ الشركة غير المملوكة تعيد 404. لا نسبة ضريبة ولا تكلفة صنف ثابتة في الكود.

## المرحلة 4 (دورة المستندات التجارية)
- الشراء: `docs/purchase-orders` ← `docs/receipts` ← `docs/purchase-invoices` (أو فاتورة مصروفات بسطور `account`) ← `docs/payments`، والمرتجع `docs/purchase-returns`.
- البيع: `docs/sales-orders` ← `docs/deliveries` (تكلفة المبيعات عند التسليم) ← `docs/sales-invoices` ← `docs/receipt-vouchers` (يشمل تحصيل الرصيد الافتتاحي `{"opening": true}`)، والمرتجع `docs/sales-returns`.
- كل مستند يقبل `case` اختياريًا (مثل `T01`) لوسمه بيوم تدريبي؛ `GET /api/companies/{cid}/day-check/{day}` يقارن مستندات اليوم بمهامه وأثرها بقيود الحالات (التقييم يُعرض منفصلًا). الأيام: `GET /api/training-days`.
- مطابقات: `reports/{stock,grni,ap,cogs,ar}-reconciliation` تُشغَّل تلقائيًا عند كل ترحيل وإلغاء وتُرفض العملية إن فشلت.
- المقارنة: `python3 -m server.tests.parity_t01_t07` (محرك الترحيل) و`python3 -m server.tests.parity_docs` (منطق المستندات؛ يحتاج playwright وChrome).
