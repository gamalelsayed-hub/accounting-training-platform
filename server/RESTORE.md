# استعادة النسخة الاحتياطية

النسخة اليومية (GitHub Actions ▸ backup-neon) ملفان في Artifact باسم `atp-backup-encrypted` (يُحفظ 30 يومًا):
`atp-backup.dump.enc` (pg_dump مشفَّر AES-256-CBC، PBKDF2 بـ 600000 دورة) و`atp-backup.dump.enc.hmac` (توقيع HMAC-SHA256 للملف المشفَّر).
كلمة السر هي السر `ATP_BACKUP_PASSPHRASE` ويجب حفظها خارج GitHub.

## الخطوات
```bash
P='كلمة السر'
# 1) التحقق من سلامة الملف (يكشف التلاعب أو التلف قبل الفك)
test "$(openssl dgst -sha256 -mac HMAC -macopt "key:${P}|mac" -r atp-backup.dump.enc | cut -d' ' -f1)" = "$(cat atp-backup.dump.enc.hmac)" && echo سليم
# 2) الفك  (النسخ القديمة قبل هذا التحديث بلا -iter 600000 ولا ملف hmac: استعمل -iter غير مذكور)
openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass env:P -in atp-backup.dump.enc -out atp.dump
# 3) قاعدة فارغة جديدة ثم الاستعادة (دور مالك أو superuser)
createdb atp_restore
pg_restore --clean --if-exists --no-owner --exit-on-error -d atp_restore atp.dump
# 4) دور التطبيق وكلمة سره (يُنشأ إن لم يوجد، ويُعاد منح الصلاحيات؛ RLS والسياسات مضمّنة في النسخة)
python -m server.bootstrap_pg      # بمتغيرات ATP_ADMIN_DB وATP_APP_PASSWORD للقاعدة الجديدة
# 5) تحقق: /healthz ثم الدخول ثم تقرير التناسق لشركة
```

## ما اختُبر فعليًا (server/tests/test_backup_restore.py، PostgreSQL)
نسخة pg_dump ثم استعادة في قاعدة منفصلة: تطابق عدد صفوف كل الجداول (41) والمفاتيح الأجنبية (52) وRLS المفعّل والمفروض على كل جدول والسياسات (50)،
وتشغيل التطبيق على المستعاد بدور بلا تجاوز RLS: دخول حسابين وعزلهما وتقرير التناسق. زمن النسخ والاستعادة لقاعدة اختبار صغيرة أقل من ثانية؛
قياس القاعدة الحقيقية يحتاج استعادة تجريبية دورية من Artifact حقيقي.

## ما لم يُختبر
- استعادة Artifact حقيقي من Neon (يحتاج كلمة السر والسر ATP_ADMIN_DB؛ لا أطلبهما ولا أحتفظ بهما).
- تشغيل الخطوات الجديدة في Actions قبل أول تشغيل بعد الدمج (تحققت منها محليًا بـ openssl فقط).
