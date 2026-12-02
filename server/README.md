# الخلفية (المرحلة 1)
Starlette + SQLite عبر طبقة مستودع (`core.py`). تشغيل: `ATP_SERVE=1 uvicorn server.app:app`. اختبارات: `python3 -m unittest server.tests.test_phase1`.
كل وصول لبيانات شركة يمر عبر `Scope` الذي يتحقق من المالك؛ الشركة غير المملوكة تعيد 404. لا نسبة ضريبة ولا تكلفة صنف ثابتة في الكود.
