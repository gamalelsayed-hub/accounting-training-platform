# -*- coding: utf-8 -*-
"""يولّد أيقونات PWA (حساب على شكل T على خلفية متدرجة بلون الشعار) بلا خطوط. التشغيل: python3 web/pwa/make_icons.py"""
import os
from PIL import Image, ImageDraw
HERE = os.path.dirname(__file__)


def icon(size, pad):
    im = Image.new("RGB", (size, size)); px = im.load()
    a, b = (167, 139, 250), (99, 102, 241)
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2 * size - 2); px[x, y] = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
    d = ImageDraw.Draw(im); s = size; m = int(s * pad); w = max(2, int(s * 0.045))
    top, bot, l, r, mid = m + s * 0.17, s - m - s * 0.17, m + s * 0.10, s - m - s * 0.10, s / 2
    d.rounded_rectangle([l, top, r, bot], radius=int(s * 0.05), outline="white", width=w)       # إطار دفتر الأستاذ
    d.line([(l, top + s * 0.14), (r, top + s * 0.14)], fill="white", width=w)                  # خط رأس حساب T
    d.line([(mid, top + s * 0.14), (mid, bot)], fill="white", width=w)                          # الفاصل بين المدين والدائن
    for k, (x0, x1) in enumerate(((l + s * 0.05, mid - s * 0.05), (mid + s * 0.05, r - s * 0.05))):
        for j in range(3):
            y = top + s * (0.15 + 0.085 * j + 0.0); d.line([(x0, y), (x1 - (s * 0.07 if (j + k) % 2 else 0), y)], fill="white", width=max(2, w // 2))
    return im


if __name__ == "__main__":
    icon(192, 0.10).save(os.path.join(HERE, "icon-192.png"))
    icon(512, 0.10).save(os.path.join(HERE, "icon-512.png"))
    icon(512, 0.20).save(os.path.join(HERE, "icon-maskable-512.png"))   # هامش آمن أكبر للقص الدائري
    print("ok")
