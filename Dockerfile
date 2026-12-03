# صورة الإنتاج على Render: libpq5 مطلوبة لموصّل PostgreSQL (server/db.py)، وبقية الاعتماديات من requirements.txt.
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends libpq5 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV ATP_SERVE=1 PYTHONUNBUFFERED=1
# bootstrap آمن للتكرار: يحدّث المخطط وRLS ويضبط كلمة مرور atp_app، ثم يبدأ الخادم.
CMD ["sh", "-c", "python -m server.bootstrap_pg && exec uvicorn server.app:app --host 0.0.0.0 --port ${PORT:-10000}"]
