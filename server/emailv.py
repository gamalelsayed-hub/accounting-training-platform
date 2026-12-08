"""تأكيد البريد واستعادة كلمة المرور. الإرسال عبر Resend (HTTP) أو SMTP؛ بلا إعداد لا يُفرض التأكيد كي لا يُقفل أحد.
ATP_RESEND_KEY + ATP_MAIL_FROM  أو  ATP_SMTP_HOST/PORT/USER/PASS + ATP_MAIL_FROM  ·  ATP_PUBLIC_URL لرابط الموقع  ·  ATP_MAIL_FAKE=1 للاختبار."""
import hashlib, json, os, secrets, smtplib, ssl, sys, time, urllib.error, urllib.request
from email.message import EmailMessage
from .core import Err, is_admin, _hash_pw

OUTBOX = []                              # للاختبار فقط (ATP_MAIL_FAKE)
VERIFY_TTL, RESET_TTL, COOLDOWN = 3 * 86400, 3600, 60


def configured():
    e = os.environ
    return bool(e.get("ATP_MAIL_FAKE") or ((e.get("ATP_RESEND_KEY") or e.get("ATP_SMTP_HOST")) and e.get("ATP_MAIL_FROM")))


def _brand():
    return os.environ.get("ATP_BRAND") or "أكاديمية جمال إتقان"


def send(to, subject, html):
    e = os.environ
    fk = e.get("ATP_MAIL_FAKE")
    if fk:
        OUTBOX.append({"to": to, "subject": subject, "html": html})
        if fk != "1":                                 # مسار ملف: لاختبارات الواجهة التي يعمل خادمها في عملية أخرى
            with open(fk, "a", encoding="utf-8") as f:
                f.write(json.dumps({"to": to, "subject": subject, "html": html}, ensure_ascii=False) + "\n")
        return True
    frm = e.get("ATP_MAIL_FROM")
    try:
        if e.get("ATP_RESEND_KEY"):
            rq = urllib.request.Request("https://api.resend.com/emails", method="POST", data=json.dumps({"from": frm, "to": [to], "subject": subject, "html": html}).encode(),
                                        headers={"authorization": "Bearer " + e["ATP_RESEND_KEY"], "content-type": "application/json", "user-agent": "atp-platform/1.0"})
            urllib.request.urlopen(rq, timeout=10).read(); return True
        if e.get("ATP_SMTP_HOST"):
            m = EmailMessage(); m["From"], m["To"], m["Subject"] = frm, to, subject
            m.set_content("افتح الرسالة بعرض HTML"); m.add_alternative(html, subtype="html")
            port = int(e.get("ATP_SMTP_PORT") or 587)
            with (smtplib.SMTP_SSL(e["ATP_SMTP_HOST"], port, timeout=10) if port == 465 else smtplib.SMTP(e["ATP_SMTP_HOST"], port, timeout=10)) as s:
                if port != 465:
                    s.starttls(context=ssl.create_default_context())
                if e.get("ATP_SMTP_USER"):
                    s.login(e["ATP_SMTP_USER"], e.get("ATP_SMTP_PASS", ""))
                s.send_message(m)
            return True
    except urllib.error.HTTPError as ex:
        try:
            body = ex.read().decode("utf-8", "replace")[:300]
        except Exception:
            body = ""
        print(f"[mail] فشل الإرسال: HTTP {ex.code} {body}", file=sys.stderr, flush=True)   # لا يُطبع المفتاح ولا نص الرسالة
        return False
    except Exception as ex:
        print(f"[mail] فشل الإرسال: {type(ex).__name__}: {ex}", file=sys.stderr, flush=True)
        return False
    return False


def _h(t):
    return hashlib.sha256(t.encode()).hexdigest()


def _admin(db):
    db.set_context(admin=True)


def is_verified(db, u):
    if not u or is_admin(u) or not configured():
        return True
    db.set_context(user_id=u["id"], admin=True)
    try:
        return bool(db.execute("SELECT 1 FROM email_verified WHERE user_id=?", (u["id"],)).fetchone())
    finally:
        db.set_context(user_id=u["id"])


def _mark(db, uid):
    if not db.execute("SELECT 1 FROM email_verified WHERE user_id=?", (uid,)).fetchone():
        db.execute("INSERT INTO email_verified(user_id) VALUES(?)", (uid,))


def _issue(db, uid, kind):
    t = secrets.token_urlsafe(32)
    db.execute("INSERT INTO email_tokens(token_hash,user_id,kind,expires,created) VALUES(?,?,?,?,?)", (_h(t), uid, kind, time.time() + (VERIFY_TTL if kind == "verify" else RESET_TTL), time.time()))
    return t


def _cool(db, uid, kind):
    r = db.execute("SELECT MAX(created) FROM email_tokens WHERE user_id=? AND kind=?", (uid, kind)).fetchone()
    return bool(r and r[0] and time.time() - r[0] < COOLDOWN)


def _wrap(title, body, link, btn, note=""):
    from html import escape
    lk = escape(link, quote=True)
    return ('<div dir="rtl" style="font-family:Tahoma,Arial,sans-serif;max-width:520px;margin:auto;padding:24px;border:1px solid #ddd;border-radius:12px;color:#222">'
            f'<div style="color:#1b6b4a;font-weight:bold;margin-bottom:10px">{escape(_brand())}</div>'
            f'<h2 style="margin:0 0 12px">{title}</h2><p style="line-height:1.9;margin:0">{body}</p>'
            f'<p style="margin:22px 0"><a href="{lk}" style="background:#1b6b4a;color:#fff;padding:12px 22px;border-radius:8px;text-decoration:none;display:inline-block">{btn}</a></p>'
            f'<p style="color:#777;font-size:12px;line-height:1.8;word-break:break-all">إن لم يعمل الزر فانسخ الرابط التالي وافتحه في المتصفح:<br>{lk}</p>'
            + (f'<p style="color:#777;font-size:12px;line-height:1.8;border-top:1px solid #eee;padding-top:10px;margin-top:14px">{note}</p>' if note else "") + '</div>')


def send_verify(db, u, base):
    if not configured():
        return False
    _admin(db)
    try:
        if _cool(db, u["id"], "verify"):
            return "cool"
        t = _issue(db, u["id"], "verify"); db.commit()
    finally:
        db.set_context(user_id=u["id"])
    link = f"{base}/#/confirm/{t}"
    from html import escape
    return send(u["email"], f"تأكيد بريدك الإلكتروني - {_brand()}", _wrap("أكّد بريدك الإلكتروني", f"أهلًا {escape(str(u['name']))}، شكرًا لتسجيلك. اضغط الزر أدناه لتأكيد بريدك، فيتفعّل اشتراك جهتك إن وُجد وتتمكن من إصدار شهاداتك. الرابط صالح لمدة 3 أيام.", link, "تأكيد البريد", "إن لم تنشئ حسابًا عندنا فلا حاجة لأي إجراء، يمكنك تجاهل هذه الرسالة."))


def confirm(db, token):
    _admin(db)
    try:
        r = db.execute("SELECT * FROM email_tokens WHERE token_hash=? AND kind='verify'", (_h(str(token or "")),)).fetchone()
        if not r or r["used"] or r["expires"] < time.time():
            raise Err(400, "الرابط غير صالح أو منتهٍ. اطلب رسالة جديدة من داخل حسابك.")
        db.execute("UPDATE email_tokens SET used=1 WHERE token_hash=?", (r["token_hash"],)); _mark(db, r["user_id"]); db.commit()
    finally:
        db.set_context()
    return {"ok": True}


def resend(db, u, base):
    if not configured():
        raise Err(503, "إرسال البريد غير مفعّل على هذا الخادم")
    if is_verified(db, u):
        return {"ok": True, "already": True}
    r = send_verify(db, u, base)
    if r == "cool":
        raise Err(429, "انتظر دقيقة قبل طلب رسالة جديدة")
    if not r:
        raise Err(502, "تعذّر إرسال الرسالة الآن. حاول بعد دقيقة، وإن تكرر الخطأ فتواصل مع الإدارة.")
    return {"ok": True}


def forgot(db, email, base):
    """يرد دائمًا بنجاح كي لا يكشف أيّ البريد مسجّل."""
    em = str(email or "").strip().lower()
    if not configured() or "@" not in em:
        return {"ok": True}
    _admin(db)
    try:
        u = db.execute("SELECT id,email,name FROM users WHERE lower(email)=?", (em,)).fetchone()
        if not u or _cool(db, u["id"], "reset"):
            return {"ok": True}
        t = _issue(db, u["id"], "reset"); db.commit()
    finally:
        db.set_context()
    link = f"{base}/#/reset/{t}"
    send(u["email"], f"استعادة كلمة المرور - {_brand()}", _wrap("استعادة كلمة المرور", "وصلنا طلب لتعيين كلمة مرور جديدة لحسابك. اضغط الزر أدناه واختر كلمة مرور جديدة (8 أحرف على الأقل). الرابط صالح لمدة ساعة ويُستخدم مرة واحدة.", link, "تعيين كلمة مرور جديدة", "إن لم تطلب ذلك أنت فتجاهل الرسالة، فلن يتغير شيء في حسابك ما لم يُفتح الرابط."))
    return {"ok": True}


def reset(db, token, pw):
    if len(pw or "") < 8:
        raise Err(422, "كلمة المرور 8 أحرف على الأقل")
    _admin(db)
    try:
        r = db.execute("SELECT * FROM email_tokens WHERE token_hash=? AND kind='reset'", (_h(str(token or "")),)).fetchone()
        if not r or r["used"] or r["expires"] < time.time():
            raise Err(400, "الرابط غير صالح أو منتهٍ. اطلب رابطًا جديدًا.")
        db.execute("UPDATE email_tokens SET used=1 WHERE token_hash=?", (r["token_hash"],))
        db.execute("UPDATE users SET pw_hash=? WHERE id=?", (_hash_pw(pw), r["user_id"]))
        db.execute("DELETE FROM sessions WHERE user_id=?", (r["user_id"],))
        _mark(db, r["user_id"]); db.commit()
    finally:
        db.set_context()
    return {"ok": True}


def admin_verify(db, uid):
    _admin(db)
    try:
        if not db.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
            raise Err(404, "المستخدم غير موجود")
        _mark(db, uid); db.commit()
    finally:
        db.set_context()
    return {"ok": True}
