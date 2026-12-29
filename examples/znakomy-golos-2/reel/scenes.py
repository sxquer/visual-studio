"""Визуальные пробы. Для локальной монтажной копии нужны исходники архивиста."""

import functools
import math
import os
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont

cv.setNumThreads(3)
ROOT = Path(os.getenv("ARCHIVE_DIR", "../archivist-proof"))
VO = Path("voice")
W, H, F = 1920, 1080, 24
pi = math.pi
M = "/System/Library/Fonts/"
S = M + "Supplemental/"
fonts = {
    "s": S + "Georgia.ttf",
    "i": S + "Georgia Italic.ttf",
    "h": M + "HelveticaNeue.ttc",
    "b": S + "Arial Bold.ttf",
    "t": S + "Times New Roman.ttf",
    "j": S + "Times New Roman Italic.ttf",
    "m": M + "SFNSMono.ttf",
    "d": S + "Baskerville.ttc",
}
ivory = (244, 227, 190)
paper = (224, 198, 153)
ink = (36, 27, 19)
rust = (156, 47, 28)
gold = (247, 184, 93)
snow = (246, 239, 215)
charcoal = (23, 22, 19)
green = (132, 207, 196)


def cl(a):
    return max(0.0, min(1.0, a))


def ease(x):
    return cl(x) ** 2 * (3 - 2 * cl(x))


def ramp(x, a, b):
    return ease((x - a) / (b - a))


def mix(x, y, t):
    return x + (y - x) * t


def col(x, y, t):
    return tuple(int(mix(i, j, t)) for i, j in zip(x, y))


@functools.lru_cache(None)
def face(id, sz):
    return ImageFont.truetype(fonts[id], int(sz))


def typ(d, x, y, txt, size, k="s", c=ink, a="ls", **kw):
    d.text((round(x), round(y)), txt, font=face(k, size), fill=c, anchor=a, **kw)


def width(string, sz, f):
    return face(f, sz).getlength(string)


def track(d, x, y, s, sz=30, f="b", fill=rust, spacing=4, align=0):
    x -= align * (sum(width(c, sz, f) for c in s) + (len(s) - 1) * spacing)
    for c in s:
        typ(d, x, y, c, sz, f, fill)
        x += width(c, sz, f) + spacing


def line(d, x1, y1, x2, y2, c, w=2):
    d.line((round(x1), round(y1), round(x2), round(y2)), fill=c, width=w)


def pencil(d, x, y, length, p=1, amp=4, c=rust, w=5):
    if p <= 0:
        return
    pts = [
        (
            x + length * z / 100,
            y
            + amp
            * (
                0.45 * math.sin(z * 0.089)
                - 0.22 * math.sin(z * 0.12)
                + 0.075 * math.sin(z * 0.73)
                - 0.017 * z
            ),
        )
        for z in range(1, 1 + int(p * 100))
    ]
    if len(pts) > 1:
        d.line(pts, fill=c, width=w)


def src(name):
    return Image.open(ROOT / name).convert("RGB")


trace = src("traces.jpg")
tag = src("label.jpg").transpose(Image.Transpose.ROTATE_270)
cont = src("contract.jpg")
port = src("portrait.jpg")
title = src("title.jpg")
patent = src("patent.jpg")


def camera(
    im, cx, cy, canvasw, angle=0, shape=(W, H), inter=cv.INTER_LINEAR, fill=charcoal
):
    f = shape[0] / canvasw
    m = cv.getRotationMatrix2D((float(cx), float(cy)), angle, f)
    m[0, 2] += shape[0] * 0.5 - cx
    m[1, 2] += shape[1] * 0.5 - cy
    return Image.fromarray(
        cv.warpAffine(np.asarray(im), m, shape, flags=inter, borderValue=fill)
    )


def blend(a, b, p):
    if p <= 0.0001:
        return a
    if p >= 0.9999:
        return b
    return Image.blend(a, b, p)


def textures():
    rng = np.random.default_rng(173)
    y, x = np.mgrid[0:H, 0:W].astype("float32")
    x /= W
    y /= H

    def n(w, h):
        return cv.resize(
            rng.standard_normal((h, w)).astype("float32"),
            (W, H),
            interpolation=cv.INTER_CUBIC,
        )

    random_tex = n(W, H) * 3 + n(356, 215) * 1.8 + n(42, 26) * 1.2 + n(181, 4) * 0.75
    bank = {}
    for name, base, v in [
        (
            "natural",
            [232, 213, 177],
            1 - 0.22 * (x - 0.4) ** 2 - 0.19 * (y - 0.39) ** 2,
        ),
        ("desk", [44, 36, 29], 1 - 0.9 * (x - 0.34) ** 2 - 0.8 * (y - 0.35) ** 2),
        ("black", [30, 32, 31], 1 - 0.96 * (x - 0.48) ** 2 - 0.83 * (y - 0.5) ** 2),
    ]:
        rel = random_tex.copy() * (1 if name == "natural" else 0.58)
        if name == "desk":
            rel += n(30, 920) * 1.3 + n(12, 45) * 1.5
        if name == "natural":
            rel += n(8, 6) * 2 + n(184, 240) * 1.6
        bank[name] = Image.fromarray(
            np.clip(v[:, :, None] * base + rel[:, :, None], 0, 255).astype(np.uint8)
        )
    bank["vignette"] = Image.fromarray(
        np.clip(
            (1 - 0.48 * (x - 0.49) ** 2 - 0.36 * (y - 0.45) ** 2) * 255, 0, 255
        ).astype(np.uint8)
    )
    return bank


TX = textures()


def vignette(im):
    return Image.composite(im, Image.new("RGB", (W, H), (5, 6, 6)), TX["vignette"])


def rail(d, name, sector, dark=False, offset=0):
    c = snow if dark else ink
    mark = gold if dark else rust
    track(d, 112, 102 + offset, name.upper(), 27, "b", mark, 3)
    track(d, 1807, 102 + offset, sector, 26, "m", c, 1.4, 1)
    line(d, 112, 139 + offset, 1807, 139 + offset, col(c, mark, 0.45), 2)


def vignote(d, bottom, c=snow):
    track(d, 111, 993, bottom, 24, "h", c, 1.1)


def top(d, text, c=ivory):
    typ(d, 110, 97, text, 31, "h", c)


def stamp(im, x, y, txt):
    d = ImageDraw.Draw(im)
    typ(d, x, y, txt, 30, "h", ivory)


def fontchange(d, txt, tail, x, y, k="s", sz=64):
    typ(d, x, y, txt, sz, k)
    typ(d, x + width(txt, sz, k), y, tail, sz, k, rust)


def bookphoto():
    # Relate the title page to the photographed book in the hands of its owner.
    corners = np.float32([[306, 731], [476, 650], [610, 921], [445, 1006]])
    tr = cv.getPerspectiveTransform(
        np.float32([[0, 0], [738, 0], [738, 1100], [0, 1100]]), corners
    )
    return tr


def detect(a, y0, slope):
    data = np.asarray(a.convert("L")).astype(float)
    x = np.arange(a.width)
    base = y0 + x * slope
    idx = base.astype(int)[None, :] + np.arange(-27, 28)[:, None]
    values = np.maximum(0, data[idx, x] - 105) ** 2
    out = (values * idx).sum(0) / np.maximum(1, values.sum(0))
    valid = np.flatnonzero(out > 0)
    return np.interp(x, valid, out[valid])


upper = detect(trace, 449, 0.022)
lower = detect(trace, 519, 0.022)


def intro(t, L, q):
    u = t / L
    cx = mix(265, 940, ease(u))
    im = camera(trace, cx, 451 + cx * 0.022, mix(486, 338, ease(u)), 1.35)
    # A raking band of light follows the document, never inventing a sample.
    upper_mask = np.linspace(-1, 1, W)
    v = 1.08 - 1.18 * (upper_mask - 0.24 + 0.52 * u) ** 2
    v = Image.fromarray(
        (
            np.clip(v[None, :], 0, 1)
            * np.interp(
                np.arange(H), [0, 76, 220, H - 85, H], [0.04, 0.06, 1, 0.86, 0.12]
            )[:, None]
            * 255
        ).astype(np.uint8)
    )
    im = Image.composite(im, Image.new("RGB", (W, H), (12, 12, 10)), v)
    d = ImageDraw.Draw(im)
    typ(d, 104, 109, "Лист № 5", 41, "s", ivory)
    typ(d, 1810, 109, "9 апреля 1860", 32, "h", ivory, "rs")
    return im


def contract(t, L, q):
    cut = q(28)
    u = cl(t / cut)
    if t < cut:
        im = TX["desk"].copy()
        ww = int(1615 + 110 * ease(u))
        hh = round(ww * 165 / 1252)
        x = (W - ww) // 2
        y = (H - hh) // 2
        doc = cont.resize((ww, hh), Image.Resampling.LANCZOS)
        d = ImageDraw.Draw(im)
        # preserve both edges of a facsimile crop, no reconstruction of its margins
        d.rectangle((x + 3, y + 10, x + ww + 8, y + hh + 10), fill=(17, 13, 10))
        im.paste(doc, (x, y))
        track(d, x, y - 58, "ПАРИЖ", 27, "b", gold, 6)
        typ(d, x + ww, y - 58, "30 апреля 1859", 34, "h", ivory, "rs")
        pencil(
            d, x + 0.009 * ww, y + 0.885 * hh, 0.327 * ww, ramp(u, 0.58, 0.75), amp=3
        )
        if u > 0.6:
            typ(
                d,
                x,
                y + hh + 98,
                "Корректор типографии",
                57,
                "i",
                col((34, 28, 25), ivory, ramp(u, 0.6, 0.74)),
            )
        vignote(d, "Договор Скотта и Кёнига   ·   Фрагмент", (202, 182, 148))
        return im
    # An openly staged exercise, printed black on warm paper.
    u = (t - cut) / (L - cut)
    im = TX["natural"].copy()
    d = ImageDraw.Draw(im)
    rail(d, "Проба корректуры", "Иллюстрация")
    t1 = q.part(28, 1, 0.22) + 1.02
    t2 = q.part(28, 2, 0.44) + 0.93
    fix = q.part(28, 3, 0.665)
    a = ramp(t, t1 + 0.45, t1 + 1.15)
    b = ramp(t, t2 + 0.18, t2 + 1.1)
    v = ramp(t, fix - 0.18, fix + 0.35)
    w = ramp(t, fix + 0.37, fix + 1.29)
    sz = 131
    fo = "s"
    x = 360
    y = 450
    typ(d, x, y, "Возьми пл", sz, fo)
    x0 = x + width("Возьми пл", sz, fo)
    if v > 0.05:
        typ(
            d,
            x0,
            y - (1 - v) * 120,
            "а",
            sz,
            fo,
            col(rust, ink, ramp(t, fix + 0.36, fix + 1.36)),
        )
    typ(d, x0 + width("а", sz, fo) * v, y, "щ.", sz, fo)
    if v < 0.95:
        pp = cl(a * (1 - v))
        l = 26
        for k in [-1, 1]:
            line(
                d,
                x0,
                y + 36,
                x0 + k * l * pp,
                y + 36 + 32 * pp,
                rust,
                max(1, round(7 * pp)),
            ) if pp > 0.02 else None
    y = 724
    typ(d, 360, y, "Я жду ", sz, fo)
    x = 360 + width("Я жду ", sz, fo)
    sp = width(" ", sz, fo)
    k = width("у", sz, fo)
    l = width("двери", sz, fo)
    typ(d, x + (k + sp) * w, y, "двери", sz, fo)
    typ(
        d,
        x + (1 - w) * (l + sp),
        y - 135 * math.sin(pi * w),
        "у",
        sz,
        fo,
        col(ink, rust, b - ramp(t, fix + 1.26, fix + 2.0)),
    )
    typ(d, x + l + sp + k, y, ".", sz, fo)
    pencil(d, x + l + sp, y + 45, k, b * (1 - w), 2)
    return im


def patent_scene(t, L, q):
    ramp(t, 0, L)
    im = TX["desk"].copy()
    sheet = patent.resize((1170, 786), Image.Resampling.LANCZOS)
    im.paste(sheet, (655, 145))
    d = ImageDraw.Draw(im)
    track(d, 104, 199, "ФРАНЦИЯ", 28, "b", gold, 5)
    typ(d, 99, 432, "1857", 163, "s", ivory)
    typ(d, 110, 529, "Патентный", 64, "s", ivory)
    typ(d, 110, 607, "рисунок", 64, "s", ivory)
    typ(d, 110, 920, "INPI   ·   1BB31470", 31, "h", ivory)
    a = ramp(t, L * 0.54, L)
    if a < 0.0005:
        return im
    # The tip in the patent drawing leads the eye to the contact point of the model.
    return camera(im, 960 + 432 * a, 540 - 5 * a, 1920 - 1140 * a)


def sheet_scene(t, L, q):
    u = t / L
    # E12 original fragment, with the stamp used as a registration mark.
    im = TX["desk"].copy()
    ww, hh = 1020, 918
    doc = tag.resize((ww, hh), Image.Resampling.LANCZOS)
    im.paste(doc, (803, 81))
    d = ImageDraw.Draw(im)
    track(d, 115, 165, "ПАРИЖ", 27, "b", gold, 6)
    typ(d, 108, 402, "9 апреля", 123, "s", ivory)
    typ(d, 103, 604, "1860", 195, "s", ivory)
    p = ramp(t, q.part(34, 1) - 0.18, q.part(34, 1) + 0.49)
    if p:
        typ(d, 112, 745, "Au clair de la lune", 65, "i", col((34, 27, 23), snow, p))
    typ(d, 115, 950, "Фрагмент листа № 5", 32, "h", ivory)
    # Hold the title and dolly to the dated artefact. Keep the edge intact.
    return camera(im, 960 + 24 * u, 540, W - 62 * u)


def book(t, L, q):
    # The photograph and the facsimile show the very same title page.
    u = t / L
    im = TX["desk"].copy()
    w = 781
    h = 973
    im.paste(port.resize((w, h), Image.Resampling.LANCZOS), (105, 53))
    d = ImageDraw.Draw(im)
    track(d, 1010, 209, "СЕМЕЙНЫЙ ЭКЗЕМПЛЯР", 28, "b", gold, 3)
    typ(d, 1004, 378, "Лоран", 101, "s", ivory)
    typ(d, 1008, 463, "де Мартенвиль", 82, "s", ivory)
    typ(d, 1011, 548, "Правнук изобретателя", 45, "h", ivory)
    typ(d, 1010, 932, "Фотография Рене Рондо", 30, "h", (199, 180, 155))
    if u < 0.5:
        return im
    # Match the photographed cover to the page shown at a readable scale.
    a = ramp(u, 0.5, 0.84)
    im = blend(im, TX["desk"], ramp(u, 0.535, 0.71))
    obj = np.float32([[0, 0], [738, 0], [738, 1100], [0, 1100]])
    ini = np.float32(
        [[306, 731], [476, 650], [610, 921], [445, 1006]]
    ) * 0.743 + np.float32([105, 53])
    dest = np.float32([[193, 54], [845, 54], [845, 1026], [193, 1026]])
    m = cv.getPerspectiveTransform(obj, (ini * (1 - a) + dest * a).astype("float32"))
    canvas = np.array(im)
    cv.warpPerspective(
        np.asarray(title),
        m,
        (W, H),
        dst=canvas,
        flags=cv.INTER_LINEAR,
        borderMode=cv.BORDER_TRANSPARENT,
    )
    im = Image.fromarray(canvas)
    d = ImageDraw.Draw(im)
    p = ramp(u, 0.73, 0.855)
    if p > 0:
        track(d, 1010, 209, "КНИГА СКОТТА", 28, "b", col((42, 30, 24), gold, p), 3)
        typ(d, 1006, 471, "Париж", 86, "s", col((40, 31, 25), ivory, p))
        typ(d, 996, 677, "1878", 208, "s", col((40, 31, 25), ivory, p))
    return im


def scan(t, L, q):
    # Geometric reading of the published detail. Never presented as a soundtrack.
    start = q.part(11, 1, 0.25)
    t / L
    a = ramp(t, 0.1, start + 0.58)
    z = ramp(t, start + 0.4, L - 1.9)
    im = TX["black"].copy()
    w = 1640
    x0 = (W - w) // 2
    y = 300
    cm = camera(
        trace, 557, mix(432, 496, a), mix(1240, 1114, a), 0, (w, 418), fill=(12, 12, 13)
    )
    if t < start + 0.65:
        cm = camera(
            trace,
            557,
            496,
            mix(1114, 1114, a),
            0,
            (w, int(419 + 60 * (1 - a))),
            fill=(12, 12, 13),
        )
    im.paste(cm, (x0, y))
    d = ImageDraw.Draw(im)
    rail(d, "Скан листа № 5", "Париж   /   2008", True)
    if t < start + 0.19:
        typ(d, 140, 235, "9 апреля 1860", 40, "s", ivory)
    p = ramp(t, start + 0.25, start + 0.95)
    if p > 0:
        typ(d, 140, 251, "Голос", 59, "i", col((25, 28, 28), gold, p))
        typ(d, 140, 798, "Камертон", 53, "i", col((27, 30, 28), green, p))
        pt = round(18 + z * 1075)
        X = x0 + pt * (w / 1114)

        def wave(arr, c):
            vv = np.stack(
                [
                    x0 + np.arange(pt + 1) * (w / 1114),
                    y + 209 + (arr[: pt + 1] - 496) * (w / 1114),
                ],
                1,
            )
            d.line([tuple(aa) for aa in vv], fill=c, width=4, joint="curve")
            yy = vv[-1, 1]
            d.ellipse((X - 12, yy - 12, X + 12, yy + 12), fill=c)
            return yy

        line(d, X, y - 14, X, y + 433, ivory, 2)
        yy = wave(upper, gold)
        wave(lower, green)
        # Two pointers stay attached to the two readings.
        if z > 0.78:
            dx = ramp(z, 0.78, 0.93)
            line(d, 1395, yy - 22, 1395, 266, col((40, 40, 40), gold, dx), 2)
            if z > 0.8:
                typ(
                    d,
                    1395,
                    244,
                    "Пауза",
                    47,
                    "s",
                    col((25, 27, 26), gold, ramp(z, 0.8, 0.9)),
                    "ms",
                )
    vignote(
        d,
        "Увеличенный фрагмент   ·   Джованнони, The Phonautogram Diaries",
        (169, 166, 152),
    )
    return im


def speed(t, L, q):
    dtime = q(44)
    song = q(45)
    titlechange = t >= song
    if titlechange:
        t - song
        first = song + 1.25
        steps = cl((t - first) / max(0.4, (L - first - 1.28)))
        a, b = min(1, 2 * steps), steps
        action = True
    elif t < dtime + 0.32:
        a = b = cl(t / max(0.9, dtime - 0.25))
        action = False
    else:
        action = True
        st = dtime + 1.13
        steps = cl((t - st) / max(0.4, (song - st - 1.18)))
        a, b = min(1, 2 * steps), steps
    im = TX["black"].copy()
    d = ImageDraw.Draw(im)
    rail(
        d,
        "Расчёт по камертону",
        ("Песня   /   № 5" if titlechange else "Пьеса   /   № 8"),
        True,
    )
    # Equal ranges, different timebase. No invented acoustic trace.
    x = 517
    span = 1272
    for i, (p, y) in enumerate([(a, 405), (b, 716)]):
        accent = green if i == 0 or not action else gold
        typ(d, 106, y + 29, "500" if i == 0 or not action else "250", 115, "s", accent)
        typ(d, 340, y + 27, "Гц", 50, "h", accent)
        for j in range(11):
            xx = x + j * span / 10
            line(d, xx, y - 53, xx, y + 53, (97, 102, 94), 2)
            if i == 1 and j in (0, 5, 10):
                typ(d, xx, y + 154, str(j), 37, "m", snow, "ms")
        line(d, x, y, x + span, y, (96, 96, 84), 2)
        curve = [
            (x + k * span / 640, y - 34 * math.sin(k / 64 * 2 * pi)) for k in range(641)
        ]
        d.line(curve, fill=(116, 118, 105), width=3)
        d.line(curve[: int(p * 640) + 1], fill=accent, width=4)

        if p > 0:
            line(d, x, y + 81, x + span * p, y + 81, accent, 4)
        xx = x + span * p
        if i == 0:
            d.ellipse((xx - 11, y + 70, xx + 11, y + 92), fill=accent)
        else:
            d.polygon(
                [(xx - 12, y + 81), (xx, y + 67), (xx + 12, y + 81), (xx, y + 95)],
                fill=accent,
            )
        line(d, xx, y - 69, xx, y + 69, accent, 3)
        typ(
            d,
            107,
            y + 98,
            "Первый расчёт" if i == 0 else ("Пересчёт" if action else "Та же копия"),
            34,
            "h",
            snow,
        )
    vignote(d, "Периоды камертона   /   Замедленная схема", (178, 178, 164))
    return im


def proof(t, L, q):
    im = TX["natural"].copy()
    d = ImageDraw.Draw(im)
    rail(d, "Пьеса «Аминта»   ·   Лист № 8", "Расшифровка")
    ramp(t, 0.35, 1.2)
    shift = q.part(40, 1, 0.42)
    v = ramp(t, shift + 1.09, shift + 2.37)
    a = ramp(t, shift - 0.3, shift + 0.5)
    js = q(41)
    reveal = ramp(t, js, js + 0.32)
    left = 529
    sz = 109
    typ(d, 121, 315, "В записи", 41, "h", ink)
    typ(d, left, 323, "forme", sz, "s", ink)
    typ(d, 935, 323, "umane", sz, "s", ink)
    if a:
        c = col(paper, ink, a)
        typ(d, 121, 502, "Поправка", 41, "h", c)
        typ(d, mix(left, 935, v), 504 - 60 * math.sin(v * pi), "forme", sz, "s", c)
        typ(
            d,
            mix(935, left, v),
            504 + 73 * math.sin(v * pi),
            "umane",
            sz,
            "s",
            col(c, rust, v),
        )
    if reveal > 0:
        r = col((220, 205, 171), rust, reveal)
        black = col((220, 205, 171), ink, reveal)
        line(d, 115, 590, 1806, 590, r, 2)
        typ(d, 121, 729, "Помета", 41, "h", black)
        typ(d, 121, 885, "Перевод", 41, "h", black)
        typ(d, left, 733, "je me suis trompé", 99, "i", black)
        typ(d, left, 889, "Я ошибся", 99, "s", black)
        pencil(d, left - 2, 767, 75, ramp(t, js + 0.28, js + 0.77), amp=2, c=r)
        pencil(d, left - 2, 912, 76, ramp(t, js + 0.5, js + 0.92), amp=2, c=r)
    vignote(d, "Патрик Фистер    /    Каталог фоноавтограмм, № 45", (94, 74, 50))
    return im
