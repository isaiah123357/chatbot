"""ASRS flyer maker: draws on-brand flyers for ASRS initiatives and events as PNG images.

Everything is drawn from the exact text you give it, so dates, names and numbers
are never misspelled. Brand colors, contact details and fonts live at the top of this file.
To use the official logo, add it as assets/logo.png; until then a plain "ASRS" mark is drawn.
"""
import io
import math
import random
import re
import threading
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ASSETS = Path(__file__).parent / "assets"
FONTS = ASSETS / "fonts"

# ── Designs ─────────────────────────────────────────────────────────
# Each design is a palette plus an optional decoration drawn behind the text. The names on the
# left are the colour "slots" the drawing code uses: BLACK is the background, WHITE the main text,
# GOLD the accent text, RED the big-number block, BAR_A/BAR_B the two ends of the highlight bar
# and INK the text on that bar. To add a design, copy one entry and change its colours.
THEMES = {
    "ASRS Classic": dict(
        BLACK=(33, 33, 33), WHITE=(255, 255, 255), GOLD=(250, 163, 7), GOLD_DARK=(232, 93, 4),
        RED=(214, 40, 40), GRAY=(170, 170, 170), SOFT=(225, 225, 225), PANEL=(47, 47, 47),
        EDGE=(84, 84, 84), INK=(33, 20, 4), BAR_A=(232, 93, 4), BAR_B=(250, 163, 7),
        LOGO_BG=(74, 74, 74), STRIPE=[(214, 40, 40), (232, 93, 4), (244, 140, 6), (250, 163, 7)],
        decor=None),
    "Light": dict(
        BLACK=(250, 246, 240), WHITE=(33, 33, 33), GOLD=(206, 78, 0), GOLD_DARK=(214, 40, 40),
        RED=(33, 33, 33), GRAY=(110, 110, 110), SOFT=(70, 70, 70), PANEL=(255, 255, 255),
        EDGE=(222, 212, 198), INK=(255, 255, 255), BAR_A=(214, 40, 40), BAR_B=(232, 93, 4),
        LOGO_BG=(47, 47, 47), STRIPE=[(214, 40, 40), (232, 93, 4), (244, 140, 6), (250, 163, 7)],
        decor=None),
    "Bold Orange": dict(
        BLACK=(226, 88, 0), WHITE=(255, 255, 255), GOLD=(255, 236, 179), GOLD_DARK=(33, 33, 33),
        RED=(120, 28, 8), GRAY=(255, 222, 196), SOFT=(255, 240, 225), PANEL=(200, 74, 0),
        EDGE=(255, 160, 96), INK=(255, 255, 255), BAR_A=(33, 33, 33), BAR_B=(70, 44, 30),
        LOGO_BG=(33, 33, 33), STRIPE=[(33, 33, 33), (255, 255, 255), (255, 236, 179), (120, 28, 8)],
        decor=None),
    "Celebration": dict(
        BLACK=(24, 24, 28), WHITE=(255, 255, 255), GOLD=(250, 190, 40), GOLD_DARK=(232, 93, 4),
        RED=(214, 40, 40), GRAY=(170, 170, 170), SOFT=(225, 225, 225), PANEL=(40, 40, 46),
        EDGE=(84, 84, 92), INK=(33, 20, 4), BAR_A=(232, 93, 4), BAR_B=(250, 190, 40),
        LOGO_BG=(64, 64, 72), STRIPE=[(214, 40, 40), (232, 93, 4), (250, 190, 40), (255, 255, 255)],
        decor="confetti"),
    "Fall": dict(
        BLACK=(54, 29, 16), WHITE=(255, 245, 232), GOLD=(245, 166, 35), GOLD_DARK=(217, 83, 20),
        RED=(140, 28, 22), GRAY=(214, 180, 150), SOFT=(240, 220, 198), PANEL=(76, 43, 24),
        EDGE=(120, 72, 40), INK=(46, 22, 8), BAR_A=(217, 83, 20), BAR_B=(245, 166, 35),
        LOGO_BG=(92, 52, 30), STRIPE=[(153, 27, 27), (217, 83, 20), (245, 166, 35), (202, 138, 4)],
        decor="leaves"),
    "Winter": dict(
        BLACK=(14, 30, 58), WHITE=(242, 248, 255), GOLD=(147, 205, 255), GOLD_DARK=(96, 165, 250),
        RED=(200, 36, 48), GRAY=(160, 184, 214), SOFT=(214, 228, 246), PANEL=(24, 46, 82),
        EDGE=(54, 84, 130), INK=(10, 24, 50), BAR_A=(96, 165, 250), BAR_B=(186, 226, 255),
        LOGO_BG=(34, 58, 100), STRIPE=[(96, 165, 250), (186, 226, 255), (255, 255, 255), (200, 36, 48)],
        decor="snow"),
    "Spring": dict(
        BLACK=(18, 60, 42), WHITE=(246, 255, 246), GOLD=(253, 224, 71), GOLD_DARK=(244, 114, 182),
        RED=(190, 36, 110), GRAY=(170, 206, 184), SOFT=(220, 240, 226), PANEL=(26, 80, 56),
        EDGE=(58, 116, 86), INK=(20, 48, 30), BAR_A=(163, 230, 53), BAR_B=(253, 224, 71),
        LOGO_BG=(36, 92, 66), STRIPE=[(244, 114, 182), (253, 224, 71), (163, 230, 53), (255, 255, 255)],
        decor="blossoms"),
    "Summer": dict(
        BLACK=(8, 74, 94), WHITE=(255, 253, 240), GOLD=(253, 224, 71), GOLD_DARK=(251, 146, 60),
        RED=(222, 78, 10), GRAY=(160, 204, 214), SOFT=(220, 240, 244), PANEL=(14, 96, 120),
        EDGE=(48, 132, 154), INK=(44, 28, 4), BAR_A=(251, 146, 60), BAR_B=(253, 224, 71),
        LOGO_BG=(18, 104, 128), STRIPE=[(251, 146, 60), (253, 224, 71), (45, 212, 191), (255, 255, 255)],
        decor="sun"),
}
LAYOUTS = ["Standard", "Centered"]
ON_ACCENT = (255, 255, 255)                 # text on the big-number block
_LOCK = threading.Lock()                    # one flyer is drawn at a time: the palette is shared state
globals().update({k: v for k, v in THEMES["ASRS Classic"].items() if k != "decor"})

SIZES = {"Instagram post (square)": (1080, 1080), "Story (tall)": (1080, 1920)}

DEFAULTS = {
    "kicker": "ADVANCE STUDENT RESOURCE SYSTEMS",
    "headline": "Invest in students",
    "headline_gold": "Enrich. Develop. Educate. Uplift.",
    "date": "", "time": "", "location": "",
    "price": "", "price_note": "",
    "highlights": [],            # up to 3 short lines in the orange bar
    "chips_title": "OUR INITIATIVES",
    "chips": [],                 # up to 6 short tags
    "cta_label": "LEARN MORE",
    "cta": "asrssuccess.org",
    "phone": "(315) 450-3027",
    "email": "contact@asrssuccess.org",
    "social": "@asrs.success",
    "legal": "Advance Student Resource Systems, Inc. • 801 Woods Rd., Solvay, NY 13209",
}


@lru_cache(maxsize=512)
def font(weight, size):
    return ImageFont.truetype(str(FONTS / f"Inter-{weight}.ttf"), int(size))


def clean(text):
    """Drop emoji and other characters the font can't draw; tidy spaces."""
    text = "".join(ch for ch in str(text or "") if ch.isprintable() and ord(ch) < 0x2190
                   or ch in "™®•·–—’‘“”…")
    return re.sub(r"\s+", " ", text).strip()


def width(text, f, tracking=0):
    return f.getlength(text) + tracking * max(len(text) - 1, 0)


def wrap(text, f, max_w):
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and f.getlength(trial) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + ([cur] if cur else [])


def fit(text, weight, max_w, max_lines, size, min_size):
    """Largest font size at which the text fits the box; shortens with … as a last resort."""
    for s in range(int(size), int(min_size) - 1, -2):
        f = font(weight, s)
        lines = wrap(text, f, max_w)
        if len(lines) <= max_lines and all(f.getlength(ln) <= max_w for ln in lines):
            return f, lines
    f = font(weight, min_size)
    lines = wrap(text, f, max_w)[:max_lines]
    while lines and f.getlength(lines[-1] + "…") > max_w and len(lines[-1]) > 1:
        lines[-1] = lines[-1][:-1]
    if lines and " ".join(lines) != text:
        lines[-1] = lines[-1].rstrip() + "…"
    return f, lines


def fit_few(text, weight, max_w, max_lines, size, min_size):
    """Like fit(), but prefers fewer lines: shrinks a little before it wraps."""
    for n in range(1, max_lines):
        f, lines = fit(text, weight, max_w, n, size, max(min_size, size * 0.72))
        if " ".join(lines) == text:
            return f, lines
    return fit(text, weight, max_w, max_lines, size, min_size)


def draw_text(d, xy, text, f, fill, tracking=0, anchor="ls"):
    """Text with optional letter-spacing. xy is the left (or centre) point of the baseline."""
    x, y = xy
    if anchor == "ms":
        x -= width(text, f, tracking) / 2
    elif anchor == "rs":
        x -= width(text, f, tracking)
    if not tracking:
        d.text((x, y), text, font=f, fill=fill, anchor="ls")
        return
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill, anchor="ls")
        x += f.getlength(ch) + tracking


def gold_gradient(w, h):
    grad = Image.linear_gradient("L").rotate(90, expand=True).resize((w, h))   # left → right
    return Image.composite(Image.new("RGB", (w, h), BAR_A), Image.new("RGB", (w, h), BAR_B), grad)


def rounded_mask(w, h, r):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255)
    return m


def stripe(img, x0, x1, y):
    """The four-colour ASRS band: red, orange, deep amber, amber."""
    d = ImageDraw.Draw(img)
    gap = 10
    seg = (x1 - x0 - gap * (len(STRIPE) - 1)) / len(STRIPE)
    for i, color in enumerate(STRIPE):
        left = x0 + i * (seg + gap)
        d.rounded_rectangle((left, y - 4, left + seg, y + 4), 4, fill=color)


@lru_cache(maxsize=64)
def logo(size, theme="ASRS Classic"):
    """Square logo tile with see-through corners. Uses assets/logo.png on a white card when present."""
    S = 4                                            # draw large, shrink for smooth edges
    big = size * S
    tile = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    path = ASSETS / "logo.png"
    if path.exists():
        d.rounded_rectangle((0, 0, big - 1, big - 1), big // 8, fill=(255, 255, 255, 255))
        im = Image.open(path).convert("RGBA")
        pad = big // 10
        im.thumbnail((big - 2 * pad, big - 2 * pad), Image.LANCZOS)
        tile.paste(im, ((big - im.width) // 2, (big - im.height) // 2), im)
    else:
        t = THEMES[theme]
        d.rounded_rectangle((0, 0, big - 1, big - 1), big // 8, fill=t["LOGO_BG"] + (255,))
        f = font("ExtraBold", big * 0.30)
        d.text((big / 2, big * 0.60), "ASRS", font=f, fill=(255, 255, 255, 255), anchor="ms")
        x0, x1, y = big * 0.14, big * 0.86, big * 0.74
        gap = big * 0.025
        seg = (x1 - x0 - gap * 3) / 4
        for i, color in enumerate(THEMES["ASRS Classic"]["STRIPE"]):
            left = x0 + i * (seg + gap)
            d.rounded_rectangle((left, y, left + seg, y + big * 0.045), big * 0.02, fill=color + (255,))
    return tile.resize((size, size), Image.LANCZOS)


# ── decorations: drawn behind the text, tone-on-tone so the words stay easy to read ──
def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _rot(points, cx, cy, ang):
    c, sn = math.cos(ang), math.sin(ang)
    return [(cx + x * c - y * sn, cy + x * sn + y * c) for x, y in points]


def _spots(rng, W, H, n, edge=0.0):
    """n random points; edge > 0 keeps them away from the middle of the flyer."""
    out = []
    while len(out) < n:
        x, y = rng.random(), rng.random()
        if max(abs(x - .5), abs(y - .5)) * 2 >= edge or rng.random() < 0.04:
            out.append((x * W, y * H))
    return out


def decorate(img, kind, t, seed=0):
    """Paint the design's decoration onto the background. A different seed scatters it differently."""
    if not kind:
        return
    W0, H0 = img.size
    S = 2
    W, H = W0 * S, H0 * S
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rng = random.Random(f"{kind}-{W0}x{H0}-{seed}")
    bg, unit = t["BLACK"], W / 1080 / S * S
    if kind == "leaves":
        tones = [(190, 80, 24), (222, 120, 20), (160, 48, 22), (214, 160, 40), (120, 62, 28)]
        for x, y in _spots(rng, W, H, 36, edge=0.76):
            L, wd = rng.uniform(46, 96) * unit, rng.uniform(.30, .42)
            ang, col = rng.uniform(0, math.tau), _mix(bg, rng.choice(tones), rng.uniform(.34, .62))
            us = [i / 12 * 2 - 1 for i in range(13)]
            top = [(u * L, -wd * L * (1 - u * u) * (1 + .25 * u)) for u in us]
            bot = [(u * L, wd * L * (1 - u * u) * (1 + .25 * u)) for u in reversed(us)]
            d.polygon(_rot(top + bot, x, y, ang), fill=col + (255,))
            d.line(_rot([(-L * 1.25, 0), (L * .9, 0)], x, y, ang), fill=_mix(col, bg, .45) + (255,),
                   width=round(3 * unit))
    elif kind == "snow":
        for x, y in _spots(rng, W, H, 28, edge=0.7):
            r, col = rng.uniform(18, 46) * unit, _mix(bg, (255, 255, 255), rng.uniform(.16, .36))
            a0, wd = rng.uniform(0, math.pi / 3), max(round(3 * unit), 2)
            for i in range(6):
                a = a0 + i * math.pi / 3
                ex, ey = x + r * math.cos(a), y + r * math.sin(a)
                d.line((x, y, ex, ey), fill=col + (255,), width=wd)
                for side in (-1, 1):
                    bx, by = x + .6 * r * math.cos(a), y + .6 * r * math.sin(a)
                    d.line((bx, by, bx + .32 * r * math.cos(a + side * 1.0), by + .32 * r * math.sin(a + side * 1.0)),
                           fill=col + (255,), width=wd)
        for x, y in _spots(rng, W, H, 90):
            r = rng.uniform(2, 6) * unit
            d.ellipse((x - r, y - r, x + r, y + r), fill=_mix(bg, (255, 255, 255), rng.uniform(.15, .4)) + (255,))
    elif kind == "blossoms":
        tones = [(244, 114, 182), (253, 224, 71), (255, 255, 255), (163, 230, 53)]
        for x, y in _spots(rng, W, H, 30, edge=0.8):
            r, col = rng.uniform(12, 26) * unit, _mix(bg, rng.choice(tones), rng.uniform(.2, .42))
            a0 = rng.uniform(0, math.tau)
            for i in range(5):
                px, py = x + 1.05 * r * math.cos(a0 + i * math.tau / 5), y + 1.05 * r * math.sin(a0 + i * math.tau / 5)
                d.ellipse((px - r, py - r, px + r, py + r), fill=col + (255,))
            d.ellipse((x - r * .55, y - r * .55, x + r * .55, y + r * .55), fill=_mix(col, (253, 224, 71), .6) + (255,))
    elif kind == "confetti":
        tones = t["STRIPE"] + [(255, 255, 255)]
        for x, y in _spots(rng, W, H, 110, edge=0.8):
            col = _mix(bg, rng.choice(tones), rng.uniform(.3, .62))
            if rng.random() < .3:
                r = rng.uniform(5, 10) * unit
                d.ellipse((x - r, y - r, x + r, y + r), fill=col + (255,))
            else:
                a, b = rng.uniform(10, 22) * unit, rng.uniform(4, 8) * unit
                d.polygon(_rot([(-a, -b), (a, -b), (a, b), (-a, b)], x, y, rng.uniform(0, math.pi)), fill=col + (255,))
    elif kind == "sun":
        cx, cy, R = W * .96, H0 * S * .02, W * .26
        for i, f in enumerate((1.0, .74, .5)):
            col = _mix(bg, (253, 224, 71), .16 + .12 * i)
            d.ellipse((cx - R * f, cy - R * f, cx + R * f, cy + R * f), fill=col + (255,))
        for i in range(14):
            a = math.pi * .5 + i * math.pi / 13 * 1.05
            d.polygon(_rot([(R * 1.1, -R * .035), (R * 1.55, 0), (R * 1.1, R * .035)], cx, cy, a),
                      fill=_mix(bg, (253, 224, 71), .2) + (255,))
        for j in range(3):                                   # waves along the bottom
            y0, amp = H - (60 + j * 70) * unit, 22 * unit
            pts = [(x, y0 + amp * math.sin(x / (150 * unit) + j * 1.7)) for x in range(0, W + 40, 20)]
            d.line(pts, fill=_mix(bg, (45, 212, 191), .22 + .08 * j) + (255,), width=round(16 * unit), joint="curve")
    img.paste(layer.resize((W0, H0), Image.LANCZOS), (0, 0), layer.resize((W0, H0), Image.LANCZOS))


def backdrop(size, t, photo, seed=0):
    """The flyer background: the design's colour and decoration, or the user's photo under a veil."""
    img = Image.new("RGB", size, t["BLACK"])
    if photo:
        pic = ImageOps.exif_transpose(Image.open(io.BytesIO(photo))).convert("RGB")
        pic = ImageOps.fit(pic, size, Image.LANCZOS)
        light = sum(t["BLACK"]) > 420                # light designs need a heavier veil to stay readable
        img = Image.blend(pic, img, 0.84 if light else 0.66)
    else:
        decorate(img, t["decor"], t, seed)
    return img


def render(spec, size=(1080, 1080), theme="ASRS Classic", layout="Standard", photo=None, seed=0):
    """Draw one flyer. spec has the keys in DEFAULTS; theme is a name in THEMES; photo is optional
    image bytes used as the background. Returns PNG bytes."""
    theme = theme if theme in THEMES else "ASRS Classic"
    with _LOCK:
        globals().update({k: v for k, v in THEMES[theme].items() if k != "decor"})
        return _render(spec, size, theme, layout, photo, seed)


def _render(spec, size, theme, layout, photo, seed):
    s = {**DEFAULTS, **{k: v for k, v in (spec or {}).items() if v is not None}}
    for k, v in list(s.items()):
        s[k] = [c for c in (clean(x) for x in v) if c] if isinstance(v, (list, tuple)) else clean(v)
    W, H = size
    tall = H > W * 1.3
    centered = tall or layout == "Centered"
    m = 64                                  # side margin
    top, bottom = (190, 200) if tall else (56, 44)   # stories keep clear of the app's buttons
    cw = W - 2 * m
    k0 = 1.22 if tall else 1.0              # stories get larger type
    img = backdrop((W, H), THEMES[theme], photo, seed)
    d = ImageDraw.Draw(img)

    def build(z):
        blocks = []                             # (height, draw(y))
        k = k0 * z

        # ── header: logo, kicker, two-colour headline ───────────────────
        head = s["headline"] + ("" if not s["headline"] or s["headline"][-1] in ".!?" else ".")
        if centered:
            lg = logo(round((250 if tall else 132) * z), theme)
            tw = cw
            hf, hl = fit(head, "ExtraBold", tw, 3 if tall else 2, (118 if tall else 92) * z, 46 if tall else 36)
            gf, gl = fit_few(s["headline_gold"], "ExtraBold", tw, 3, hf.size, 40) if s["headline_gold"] else (hf, [])
            kf = font("Bold", 25)
            kh = 48 if s["kicker"] else 0
            lgap = 34 if tall else 20
            hh = lg.height + lgap + kh + round(hf.size * 1.08) * len(hl) + round(gf.size * 1.08) * len(gl)

            def header(y):
                img.paste(lg, ((W - lg.width) // 2, y), lg)
                y += lg.height + lgap
                if s["kicker"]:
                    tr = 5 if width(s["kicker"], kf, 5) <= cw else 1
                    draw_text(d, (W / 2, y + 26), s["kicker"], kf, GOLD, tr, "ms")
                    y += kh
                y = headline(y, hf, hl, gf, gl, W / 2, "ms")
        else:
            lg = logo(round(190 * z), theme)
            tx = m + lg.width + 34
            tw = W - m - tx
            hf, hl = fit(head, "ExtraBold", tw, 2, 86 * z, 36)
            gf, gl = fit_few(s["headline_gold"], "ExtraBold", tw, 2, hf.size, 30) if s["headline_gold"] else (hf, [])
            kf, _ = fit(s["kicker"], "Bold", tw - 4 * len(s["kicker"]), 1, 21, 13)
            kh = 40 if s["kicker"] else 0
            th = kh + round(hf.size * 1.08) * len(hl) + round(gf.size * 1.08) * len(gl)
            hh = max(lg.height, th)

            def header(y):
                img.paste(lg, (m, y + (hh - lg.height) // 2), lg)
                ty = y + (hh - th) // 2
                if s["kicker"]:
                    draw_text(d, (tx, ty + 22), s["kicker"], kf, GOLD, 4)
                    ty += kh
                headline(ty, hf, hl, gf, gl, tx, "ls")

        def headline(y, hf, hl, gf, gl, x, anchor):
            for i, ln in enumerate(hl):
                base = y + round(hf.size * 0.84)
                if i == len(hl) - 1 and ln.endswith("."):          # an orange full stop
                    body = ln[:-1]
                    full = width(ln, hf)
                    left = x - full / 2 if anchor == "ms" else x
                    d.text((left, base), body, font=hf, fill=WHITE, anchor="ls")
                    d.text((left + hf.getlength(body), base), ".", font=hf, fill=GOLD_DARK, anchor="ls")
                else:
                    draw_text(d, (x, base), ln, hf, WHITE, 0, anchor)
                y += round(hf.size * 1.08)
            for ln in gl:
                draw_text(d, (x, y + round(gf.size * 0.84)), ln, gf, GOLD, 0, anchor)
                y += round(gf.size * 1.08)
            return y

        blocks.append((hh, header))
        blocks.append((round(60 * z), lambda y: stripe(img, m, W - m, y + round(30 * z))))

        # ── when and where ──────────────────────────────────────────────
        rows = []
        if s["date"]:
            rows.append((*fit_few(s["date"], "ExtraBold", cw - 30, 2, 62 * k, 30), WHITE))
        if s["time"]:
            rows.append((*fit(s["time"], "Bold", cw - 30, 1, 42 * k, 24), GOLD))
        if s["location"]:
            rows.append((*fit(s["location"], "SemiBold", cw - 30, 2, 34 * k, 22), SOFT))
        if rows:
            dh = sum(round(f.size * 1.22) * len(lines) for f, lines, _ in rows) + 8 * (len(rows) - 1)

            def details(y):
                if not centered:
                    d.rounded_rectangle((m, y + 4, m + 7, y + dh - 2), 4, fill=GOLD)
                for f, lines, color in rows:
                    for ln in lines:
                        draw_text(d, (W / 2 if centered else m + 30, y + round(f.size * 0.92)), ln, f, color, 0,
                                  "ms" if centered else "ls")
                        y += round(f.size * 1.22)
                    y += 8
            blocks.append((dh, details))

        # ── big-number block and orange bar ────────────────────────────────────
        hi = s["highlights"][:3]
        if s["price"] or hi:
            bh = round(176 * k)
            pw = (round(cw * 0.32) if hi else cw) if s["price"] else 0

            def bar(y):
                panel = gold_gradient(cw, bh)
                pd = ImageDraw.Draw(panel)
                if pw:
                    pd.rectangle((0, 0, pw, bh), fill=RED)
                    note_f, note_l = fit(s["price_note"], "SemiBold", pw - 36, 2, 25 * k, 16) if s["price_note"] else (None, [])
                    nh = round(note_f.size * 1.2) * len(note_l) if note_l else 0
                    pf, pl = fit(s["price"], "ExtraBold", pw - 40, 1, bh - nh - 46, 34)
                    ph = round(pf.size * 0.74)
                    ty = (bh - ph - (nh + 12 if nh else 0)) // 2
                    draw_text(pd, (pw / 2, ty + ph), pl[0], pf, ON_ACCENT, 0, "ms")
                    ty += ph + 14
                    for ln in note_l:
                        draw_text(pd, (pw / 2, ty + round(note_f.size * 0.9)), ln, note_f, ON_ACCENT, 0, "ms")
                        ty += round(note_f.size * 1.2)
                if hi:
                    x0, rw = pw + 40, cw - pw - 76
                    fits = [fit(t, "Bold", rw - 30, 1, 33 * k, 18) for t in hi]
                    f = font("Bold", min(ft.size for ft, _ in fits))
                    step = round(f.size * 1.5)
                    ty = (bh - step * len(hi)) // 2
                    for t in hi:
                        ln = fit(t, "Bold", rw - 30, 1, f.size, f.size)[1][0]
                        cy = ty + step // 2
                        pd.ellipse((x0, cy - 6, x0 + 12, cy + 6), fill=INK)
                        pd.text((x0 + 30, cy), ln, font=f, fill=INK, anchor="lm")
                        ty += step
                img.paste(panel, (m, y), rounded_mask(cw, bh, 22))
            blocks.append((bh, bar))

        # ── chips ───────────────────────────────────────────────────────
        chips = s["chips"][:6]
        if chips:
            cols = 2 if tall or len(chips) in (2, 4) else 3
            gap, ch = 16, round(68 * k)
            chip_w = (cw - gap * (cols - 1)) // cols
            n_rows = -(-len(chips) // cols)
            title_h = 44 if s["chips_title"] else 0
            gh = title_h + n_rows * ch + (n_rows - 1) * gap
            fits = [fit(t, "Bold", chip_w - 40, 1, 28 * k, 15) for t in chips]
            cf = font("Bold", min(ft.size for ft, _ in fits))

            def grid(y):
                if s["chips_title"]:
                    draw_text(d, (m, y + 22), s["chips_title"], font("Bold", 21), GOLD, 5)
                    y += title_h
                for i, t in enumerate(chips):
                    x = m + (i % cols) * (chip_w + gap)
                    yy = y + (i // cols) * (ch + gap)
                    d.rounded_rectangle((x, yy, x + chip_w, yy + ch), 14, fill=PANEL, outline=EDGE, width=2)
                    d.ellipse((x + 20, yy + ch // 2 - 6, x + 32, yy + ch // 2 + 6), fill=STRIPE[i % 4])
                    ln = fit(t, "Bold", chip_w - 64, 1, cf.size, 13)
                    d.text((x + 46, yy + ch // 2), ln[1][0], font=ln[0], fill=WHITE, anchor="lm")
            blocks.append((gh, grid))

        # ── footer: how to register and contact ─────────────────────────
        contact = [c for c in (s["phone"], s["email"], s["social"]) if c]
        lf, ll = fit(s["legal"], "Regular", cw, 1, 18 * k, 12) if s["legal"] else (None, [])
        if centered:
            if not tall and contact:                 # a square flyer has room for one contact line
                contact = ["  •  ".join(contact).replace("  ", "\u00a0 ")]
            cf2, cl = fit(s["cta"], "ExtraBold", cw, 2 if tall else 1, (74 if tall else 58) * z, 26)
            fh = 3 + 40 + (40 if s["cta_label"] else 0) + round(cf2.size * 1.12) * len(cl) + 20 \
                + 46 * len(contact) + (34 if ll else 0)

            def footer(y):
                d.rectangle((m, y, W - m, y + 2), fill=GOLD)
                y += 43
                if s["cta_label"]:
                    draw_text(d, (W / 2, y + 20), s["cta_label"], font("Bold", 24), SOFT, 5, "ms")
                    y += 40
                for ln in cl:
                    draw_text(d, (W / 2, y + round(cf2.size * 0.86)), ln, cf2, GOLD, 0, "ms")
                    y += round(cf2.size * 1.12)
                y += 20
                for c in contact:
                    draw_text(d, (W / 2, y + 30), c, fit(c, "SemiBold", cw, 1, 32, 18)[0], WHITE, 0, "ms")
                    y += 46
                if ll:
                    draw_text(d, (W / 2, y + 26), ll[0], lf, GRAY, 0, "ms")
        else:
            label_f = font("Bold", 19)
            label_w = width(s["cta_label"], label_f, 4) + 30 if s["cta_label"] else 0
            cf2, cl = fit(s["cta"], "ExtraBold", cw - label_w, 1, 60 * z, 24)
            fh = 3 + 22 + round(cf2.size * 1.05) + (50 if contact else 0) + (30 if ll else 0)

            def footer(y):
                d.rectangle((m, y, W - m, y + 2), fill=GOLD)
                y += 25
                base = y + round(cf2.size * 0.82)
                if s["cta_label"]:
                    draw_text(d, (m, base - 6), s["cta_label"], label_f, SOFT, 4)
                draw_text(d, (W - m, base), cl[0], cf2, GOLD, 0, "rs")
                y += round(cf2.size * 1.05)
                if contact:
                    line = "     ".join(contact)
                    f = fit(line, "SemiBold", cw, 1, 27, 15)[0]
                    if len(contact) == 3:                       # left, centre, right
                        draw_text(d, (m, y + 34), contact[0], f, WHITE)
                        draw_text(d, (W / 2, y + 34), contact[1], f, WHITE, 0, "ms")
                        draw_text(d, (W - m, y + 34), contact[2], f, WHITE, 0, "rs")
                    else:
                        draw_text(d, (W / 2, y + 34), line, f, WHITE, 0, "ms")
                    y += 50
                if ll:
                    draw_text(d, (W / 2, y + 22), ll[0], lf, GRAY, 0, "ms")
        blocks.append((fh, footer))

        return blocks

    # ── shrink the type until everything fits; only then drop a block ──
    def spare(blocks):
        return H - top - bottom - sum(h for h, _ in blocks) - 20 * (len(blocks) - 1)

    for z in (1, .93, .86, .8, .74, .68, .62, .56):
        blocks = build(z)
        if spare(blocks) >= 0:
            break
    while spare(blocks) < 0 and len(blocks) > 3:
        blocks.pop(-2)
    free = H - top - bottom - sum(h for h, _ in blocks)
    gap = min(max(free / (len(blocks) - 1), 10), 120 if tall else 70)
    y = top + max((free - gap * (len(blocks) - 1)) / 2, 0)
    for i, (h, fn) in enumerate(blocks):
        if i == len(blocks) - 1 and not centered:
            y = max(y, H - bottom - h)                       # footer sits on the bottom edge
        fn(round(y))
        y += h + gap

    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()
