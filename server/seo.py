"""تحسين الظهور في البحث: وسوم الصفحة الرئيسية، وصفحات عامة بمسارات حقيقية (الخصوصية والشروط والاشتراك)، وrobots وsitemap."""
import json, os
from html import escape

BRAND = "أكاديمية جمال إتقان"
DESC = "تدرّب على نظام محاسبي حقيقي: قيود ومخزون ومشتريات ومبيعات وقوائم مالية، مع دروس واختبارات وشهادات يمكن التحقق منها."
_LEGAL = json.load(open(os.path.join(os.path.dirname(__file__), "..", "web", "src", "legal.json"), encoding="utf-8"))
PAGES = {"privacy": "/privacy", "terms": "/terms", "subscription": "/subscription"}


def head_tags(base, path="/", title=None, desc=None):
    t = escape(title or f"{BRAND} | تدريب المحاسبين على نظام حقيقي", quote=True); d = escape(desc or DESC, quote=True); u = escape(base + path, quote=True)
    ld = {"@context": "https://schema.org", "@type": "EducationalOrganization", "name": BRAND, "url": base + "/", "description": DESC, "inLanguage": "ar"}
    return (f'<meta name="description" content="{d}"><link rel="canonical" href="{u}">'
            f'<meta property="og:type" content="website"><meta property="og:locale" content="ar_AR"><meta property="og:site_name" content="{BRAND}">'
            f'<meta property="og:title" content="{t}"><meta property="og:description" content="{d}"><meta property="og:url" content="{u}">'
            f'<meta name="twitter:card" content="summary"><meta name="twitter:title" content="{t}"><meta name="twitter:description" content="{d}">'
            f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")}</script>')


NOSCRIPT = ('<noscript><div dir="rtl" style="font-family:Tahoma,Arial,sans-serif;max-width:720px;margin:40px auto;padding:0 16px;line-height:1.9">'
            f'<h1>{BRAND}</h1><p>{DESC}</p><p>تحتاج المنصة إلى تفعيل جافاسكربت في المتصفح.</p>'
            '<p><a href="/privacy">سياسة الخصوصية</a> · <a href="/terms">شروط الاستخدام</a> · <a href="/subscription">سياسة الاشتراك والإلغاء</a></p></div></noscript>')


def home(html, base):
    return html.replace("<!--SEO-->", head_tags(base), 1).replace("</body>", NOSCRIPT + "</body>", 1)


def legal_page(key, base):
    title, secs = _LEGAL[key]
    body = "".join(f"<h2>{escape(h)}</h2><p>{escape(p)}</p>" for h, p in secs)
    t = f"{title} | {BRAND}"
    return ('<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{escape(t)}</title>{head_tags(base, PAGES[key], t, secs[0][1][:150])}'
            '<style>body{font-family:Tahoma,Arial,sans-serif;background:#f7f8fa;color:#222;margin:0}main{max-width:760px;margin:32px auto;padding:0 18px;line-height:2}'
            'h1{font-size:28px}h2{font-size:18px;margin:22px 0 4px}p{margin:0;color:#444}a{color:#1b6b4a}nav{margin-bottom:18px}footer{margin:30px 0;font-size:14px;color:#777}</style></head><body><main>'
            f'<nav><a href="/">← {BRAND}</a></nav><h1>{escape(title)}</h1>{body}'
            '<footer><a href="/#/">افتح المنصة</a> · <a href="/privacy">الخصوصية</a> · <a href="/terms">الشروط</a> · <a href="/subscription">الاشتراك</a></footer></main></body></html>')


def robots(base):
    return f"User-agent: *\nAllow: /\nDisallow: /api/\n\nSitemap: {base}/sitemap.xml\n"


def sitemap(base):
    urls = ["/"] + list(PAGES.values())
    return ('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            + "".join(f"<url><loc>{escape(base + u)}</loc></url>" for u in urls) + "</urlset>")
