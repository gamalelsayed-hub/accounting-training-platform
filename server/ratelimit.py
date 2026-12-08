"""حدّ بسيط لمحاولات التحقق العامة (بالذاكرة، لكل عنوان). يكفي لإبطاء التخمين على نسخة واحدة."""
import time, threading

_LOCK = threading.Lock()
_MISS = {}                      # ip -> [timestamps of misses]
WINDOW = 600                    # 10 دقائق
MAX_MISS = 15                   # الإخفاقات المسموحة في النافذة


def ip_of(req):
    xf = req.headers.get("x-forwarded-for", "")
    if xf:
        return xf.split(",")[0].strip()
    return req.client.host if req.client else "?"


def blocked(ip, now=None):
    now = now or time.time()
    with _LOCK:
        v = [t for t in _MISS.get(ip, []) if now - t < WINDOW]
        if v:
            _MISS[ip] = v
        else:
            _MISS.pop(ip, None)
        if len(_MISS) > 5000:                      # لا ينمو بلا حد
            for k in list(_MISS)[:1000]:
                _MISS.pop(k, None)
        return len(v) >= MAX_MISS


def miss(ip, now=None):
    with _LOCK:
        _MISS.setdefault(ip, []).append(now or time.time())


def reset():
    with _LOCK:
        _MISS.clear()
