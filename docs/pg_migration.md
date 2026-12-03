# المرحلة 6: نقل الخلفية إلى PostgreSQL مع RLS كامل

## 1. مراجعة المخطط قبل النقل
- 26 جدولًا (أُضيف `cashflow_rules` في المرحلة 8) و30 قاعدة حماية (trigger) في `server/schema.sql`، وهو المصدر الوحيد للبنية. مخطط PostgreSQL يُولَّد منه آليًا (`server/pg_schema.py`) فلا يختلف المخططان.
- 23 جدولًا تحمل `company_id`، وكل مرجع بين جداول الشركة مفتاح مركّب يتضمن `company_id` (يمنع ربط صف بشركة أخرى حتى بصلاحية مدير القاعدة). اختبار `TenantFKAudit` يقرأ المراجع من فهرس المحرك نفسه على SQLite وPostgreSQL.
- الجداول الثلاثة الأخرى: `users` و`sessions` و`companies` (هوية وملكية).

| الجدول | فيه company_id | يشير إلى |
|---|---|---|
| users | لا | — |
| sessions | لا | users |
| companies | (هو الشركة) | users |
| tax_templates, accounts, branches, parties, items, fiscal_periods, doc_series | نعم | companies |
| warehouses | نعم | companies, branches |
| opening_stock | نعم | companies, warehouses, items |
| audit_log, reset_guard | نعم | — |
| journal_entries | نعم | companies, journal_entries, users |
| journal_lines | نعم | journal_entries, accounts, parties, branches, warehouses |
| account_roles | نعم | accounts |
| documents | نعم | companies, journal_entries, users |
| stock_moves | نعم | warehouses, items, stock_moves |
| stock_bin | نعم | warehouses, items |
| doc_lines | نعم | documents, items, warehouses, doc_lines |
| doc_amounts, opening_allocations | نعم | documents, parties |
| payment_allocations | نعم | documents |
| party_accounts | نعم | parties, accounts |
| cashflow_rules | نعم | companies |

## 2. خطة الترحيل وأداته
`python3 -m server.migrate SQLITE_PATH "host=… dbname=… user=postgres" REPORT.json`
1. القاعدة الهدف تُنشأ بالمخطط بصلاحية مالك الجداول `atp_owner`، وتكون فارغة (الأداة ترفض هدفًا غير فارغ).
2. نسخ الجداول بترتيب المخطط مع المعرفات كما هي، ثم ضبط عدادات المعرفات على أكبر معرف.
3. التحقق: عدد الصفوف وبصمة كل جدول بكل أعمدته، وعدم وجود أي مرجع يتيم، ثم مطابقة كل التقارير المحاسبية لكل شركة على المحركين عبر منطق التطبيق نفسه.
4. قواعد البيانات القديمة التي تنقصها أعمدة أُضيفت لاحقًا تُذكر أعمدتها الناقصة في التقرير ولا يُخترع لها محتوى.

## 3. RLS
- مفعّل ومفروض (`FORCE`) على الجداول الـ26 كلها، ولكل جدول سياسة. لا جدول مستثنى.
- التطبيق يتصل بدور `atp_app`: ليس مالكًا، ولا `SUPERUSER` ولا `BYPASSRLS`، ولا يملك إنشاء كائنات في المخطط.
- جداول الشركة: الصف مرئي وقابل للكتابة فقط إن كانت شركته مملوكة لمستخدم الجلسة، وإن حُدّدت شركة الطلب فهي وحدها.
- `companies`: المالك هو مستخدم الجلسة. `users`/`sessions`: المستخدم نفسه، أو الصف المطابق لبريد الدخول أو رمز الجلسة أثناء التحقق فقط.
- غياب سياق الجلسة = لا صفوف (فشل مغلق).

## 4. من أين يأتي company_id
- هوية المستخدم من رمز الجلسة بعد تجزئته والبحث عنه في الخادم؛ المتصفح لا يرسل هوية.
- رقم الشركة في المسار طلب فقط: يتحقق الخادم أنها مملوكة للمستخدم ثم يضبط سياق RLS. أي `company_id` في جسم الطلب يُتجاهل.
- كل طلب له اتصاله الخاص بالقاعدة، ويُمسح سياقه ويُتراجع عن أي معاملة معلّقة قبل إعادته.

## 5. التزامن
المعاملات الكتابية في PostgreSQL بمستوى `SERIALIZABLE`، وتعارض التسلسل يعيد العملية كاملة تلقائيًا (حتى 12 مرة بتراجع أُسّي).

## 6. التشغيل والاختبار
- الاختبارات نفسها على المحركين: `python3 -m unittest discover -s server/tests -t .` و`ATP_TEST_BACKEND=pg …` (يحتاج PostgreSQL على `PGHOST`/`PGPORT`).
- المقارنات واختبارات الواجهة بالمتغير نفسه، وتكتب نتائجها في `docs/*_pg.json`.
- تقرير الترحيل الفعلي: `docs/migration_report.json`.

## 7. موصل PostgreSQL
بيئة التطوير بلا إنترنت لتثبيت `psycopg`، فالاتصال عبر مكتبة PostgreSQL الرسمية `libpq` مباشرة (`server/db.py`). كل الوصول يمر من هذه الطبقة، فاستبدال الموصل بـ `psycopg` في الإنتاج لا يمس بقية الكود، ويجب إعادة تشغيل الاختبارات نفسها بعده.
