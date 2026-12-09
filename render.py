#!/usr/bin/env python3
"""VELA — Astral Age (v2). Procedural 60s vertical video, all original.

Eight poster shots x 7.5s at 1080x1920: an 80s New Age space-magic pilot.
Every pixel (fractal nebulae, chrome geometry, glowing sigils, the hooded
traveller Vela and her orb-fox Pip) and every note (synth pads, bells,
bass) is generated here from seeded math with Pillow + numpy + ffmpeg.
No borrowed footage, art, music, logos or characters.

v2 vs v1 (round 1: rank 91/2588): opening is a title close-up, every shot
changes scale / pose / palette, captions are short and large, nebulae are
multi-octave fractal clouds with aurora ribbons and a milky-way band.
"""
import math, os, random, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
BW, BH = 1242, 2208            # plate larger than frame for camera moves
FPS, DUR, SHOTS = 15, 60.0, 8
ROOT = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(ROOT, "build")
SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
GOLD = (255, 214, 130); CYAN = (150, 235, 255); PINK = (255, 150, 220)

# ---------- colour / texture helpers ----------
def lerp(a, b, t): return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def grad(w, h, stops):
    y = np.linspace(0, 1, h); cols = np.zeros((h, 3))
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        m = (y >= p0) & (y <= p1)
        t = np.where(p1 > p0, (y - p0) / max(p1 - p0, 1e-6), 0)
        for i in range(3): cols[m, i] = c0[i] + (c1[i] - c0[i]) * t[m]
    cols[y < stops[0][0]] = stops[0][1]; cols[y > stops[-1][0]] = stops[-1][1]
    return Image.fromarray(np.repeat(cols[:, None, :], w, axis=1).astype(np.uint8))

def fractal(w, h, rng, octaves=(3, 6, 12, 24, 48)):
    """Multi-octave value noise in 0..1 — the nebula body."""
    acc = np.zeros((h, w), np.float32); amp, tot = 1.0, 0.0
    for o in octaves:
        small = np.random.default_rng(rng.randrange(1 << 30)).random((o, max(2, o * w // h))).astype(np.float32)
        up = np.asarray(Image.fromarray((small * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), np.float32) / 255
        acc += up * amp; tot += amp; amp *= 0.55
    acc /= tot
    return np.clip((acc - acc.min()) / max(1e-6, acc.max() - acc.min()), 0, 1)

def nebula(img, rng, palette, strength=1.0):
    """Fractal clouds tinted by two palette colours + a bright core dusting."""
    w, h = img.size
    n1 = fractal(w // 2, h // 2, rng); n2 = fractal(w // 2, h // 2, rng)
    base = np.asarray(img.convert("RGB")).astype(np.float32)
    up = lambda n: np.asarray(Image.fromarray((n * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), np.float32) / 255
    n1, n2 = up(n1), up(n2)
    for n, col, power, gain in [(n1, palette[0], 1.6, 0.85), (n2, palette[1], 2.2, 0.75),
                                (n1 * n2, palette[2], 1.2, 1.15)]:
        m = (np.clip(n, 0, 1) ** power * gain * strength)[..., None]
        base = base * (1 - np.clip(m, 0, 0.92)) + np.array(col, np.float32) * np.clip(m, 0, 0.92)
    out = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).convert("RGBA")
    img.paste(out, (0, 0)); return img

def milkyway(img, rng, angle=-0.62, width=300, alpha=70):
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    cx, cy = img.width // 2, img.height // 2
    for _ in range(900):
        t = rng.uniform(-1, 1); off = rng.gauss(0, width / 2.6)
        x = cx + math.cos(angle) * t * img.height * 0.62 - math.sin(angle) * off
        y = cy + math.sin(angle) * t * img.height * 0.62 + math.cos(angle) * off
        r = rng.choice([1, 1, 2, 2, 3]); b = rng.randint(90, 255)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(225, 238, 255, int(alpha * b / 255)))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(1.2))); return img

def aurora(img, rng, colours, ybase=420, amp=150):
    for ci, col in enumerate(colours):
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
        pts_top, pts_bot = [], []
        for x in range(-40, img.width + 41, 20):
            y = ybase + ci * 90 + amp * math.sin(x / 330 + ci * 1.7) + 46 * math.sin(x / 97 + ci)
            pts_top.append((x, y)); pts_bot.append((x, y + 210 + 60 * math.sin(x / 210 + ci)))
        d.polygon(pts_top + pts_bot[::-1], fill=col + (52,))
        img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(34)))
    return img

def stars(img, rng, n=700):
    d = ImageDraw.Draw(img)
    for _ in range(n):
        x, y = rng.uniform(0, img.width), rng.uniform(0, img.height)
        r = rng.choice([1, 1, 1, 2, 2, 3]); b = rng.randint(110, 255)
        tint = rng.choice([(255, 255, 255), (190, 225, 255), (255, 225, 190), (255, 190, 235)])
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(int(v * b / 255) for v in tint) + (255,))
        if r == 3:
            d.line([x - 10, y, x + 10, y], fill=(255, 255, 255, 150), width=2)
            d.line([x, y - 10, x, y + 10], fill=(255, 255, 255, 150), width=2)
    return img

def glow_dot(img, cx, cy, r, colour, alpha=230):
    pad = int(r * 3.2)
    box = (max(0, int(cx - pad)), max(0, int(cy - pad)), min(img.width, int(cx + pad)), min(img.height, int(cy + pad)))
    if box[2] <= box[0] or box[3] <= box[1]: return img
    lay = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]), (0, 0, 0, 0))
    ImageDraw.Draw(lay).ellipse([cx - box[0] - r, cy - box[1] - r, cx - box[0] + r, cy - box[1] + r],
                                 fill=colour + (alpha,))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(r * 0.9)), box[:2]); return img

def planet(img, cx, cy, r, c_dark, c_mid, c_lite, ring=True, bands=True):
    d = ImageDraw.Draw(img)
    if ring:
        for rr, col, wd in [(1.9, (255, 205, 140, 200), max(7, r // 13)), (1.68, (255, 170, 220, 150), max(4, r // 24))]:
            d.arc([cx - r * rr, cy - r * rr * 0.30, cx + r * rr, cy + r * rr * 0.30], 180, 360, fill=col, width=wd)
    yy, xx = np.mgrid[0:2 * r, 0:2 * r]
    dx, dy = (xx - r) / r, (yy - r) / r
    dist = dx * dx + dy * dy; inside = dist <= 1
    light = np.clip(0.55 + 0.75 * dx - 0.55 * dy, 0, 1.35)          # sun upper-right
    if bands: light = light * (0.88 + 0.16 * np.sin(dy * 9 + 1.2 * np.sin(dx * 3)))
    arr = np.zeros((2 * r, 2 * r, 4), np.uint8)
    for i in range(3):
        c = np.where(light < 0.62, c_dark[i] + (c_mid[i] - c_dark[i]) * np.clip(light / 0.62, 0, 1),
                     c_mid[i] + (c_lite[i] - c_mid[i]) * np.clip((light - 0.62) / 0.6, 0, 1))
        arr[..., i] = np.clip(c, 0, 255)
    arr[..., 3] = np.where(inside, 255, 0)
    img.alpha_composite(Image.fromarray(arr).filter(ImageFilter.GaussianBlur(1.5)), (int(cx - r), int(cy - r)))
    d = ImageDraw.Draw(img)
    d.arc([cx - r, cy - r, cx + r, cy + r], -95, 35, fill=(255, 242, 214, 235), width=max(3, r // 46))
    if ring:
        for rr, col, wd in [(1.9, (255, 214, 150, 240), max(7, r // 13)), (1.68, (255, 178, 226, 190), max(4, r // 24)),
                            (2.12, (170, 225, 255, 130), max(3, r // 34))]:
            d.arc([cx - r * rr, cy - r * rr * 0.30, cx + r * rr, cy + r * rr * 0.30], 0, 180, fill=col, width=wd)
    return img

def chrome_poly(img, pts, lite=(240, 248, 255), mid=(148, 172, 212), dark=(46, 60, 104)):
    d = ImageDraw.Draw(img)
    cx = sum(p[0] for p in pts) / len(pts); cy = sum(p[1] for p in pts) / len(pts)
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        shade = lite if (b[1] < cy and a[0] < cx) else (mid if a[0] < cx else dark)
        d.polygon([a, b, (cx, cy)], fill=shade + (255,))
    d.line(pts + [pts[0]], fill=(255, 255, 255, 225), width=4); return img

_SIGIL_CACHE = {}
def sigil_sprite(r, colour=GOLD, width=None):
    """The Ninth Sigil as a sprite: ring, triangle, nine ticks, eye-dot."""
    width = width or max(4, int(r * 0.075))
    key = (int(r), colour, width)
    if key in _SIGIL_CACHE: return _SIGIL_CACHE[key]
    pad = int(r * 1.5) + 30; size = pad * 2
    lay = Image.new("RGBA", (size, size), (0, 0, 0, 0)); d = ImageDraw.Draw(lay); c = pad
    d.ellipse([c - r, c - r, c + r, c + r], outline=colour + (255,), width=width)
    d.ellipse([c - r * 0.79, c - r * 0.79, c + r * 0.79, c + r * 0.79], outline=colour + (175,), width=max(2, width // 2))
    tri = [(c + r * 0.93 * math.cos(k * 2.094 - 1.571), c + r * 0.93 * math.sin(k * 2.094 - 1.571)) for k in range(3)]
    d.polygon(tri, outline=colour + (255,), width=width)
    for k in range(9):
        a = k * 0.698
        d.line([c + r * 1.07 * math.cos(a), c + r * 1.07 * math.sin(a),
                c + r * 1.24 * math.cos(a), c + r * 1.24 * math.sin(a)], fill=colour + (255,), width=max(3, width - 1))
    d.ellipse([c - r * 0.09, c - r * 0.09, c + r * 0.09, c + r * 0.09], fill=(255, 255, 255, 255))
    glow = lay.filter(ImageFilter.GaussianBlur(max(6, r * 0.09)))
    glow.alpha_composite(lay); _SIGIL_CACHE[key] = glow; return glow

def sigil(img, cx, cy, r, rot=0.0, colour=GOLD):
    sp = sigil_sprite(int(r), colour)
    if rot: sp = sp.rotate(math.degrees(rot), resample=Image.BICUBIC, expand=False)
    img.alpha_composite(sp, (int(cx - sp.width / 2), int(cy - sp.height / 2))); return img

# ---------- the traveller: Vela ----------
def _masked_gradient(size, poly, stops):
    mask = Image.new("L", size, 0); ImageDraw.Draw(mask).polygon(poly, fill=255)
    g = grad(size[0], size[1], stops).convert("RGBA"); g.putalpha(mask); return g

def vela(scale=1.0, pose="stand", wing=0.0):
    """Hooded traveller: chrome crescent mask, gradient star-map cloak,
    chrome pauldrons, gold sigil staff. Poses: stand / cast / reach."""
    w, h = int(900 * scale), int(1240 * scale); s = scale; cx = w // 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    if wing > 0:  # constellation wings, spanning the sprite
        rng = random.Random(7)
        for side in (-1, 1):
            for k in range(7):
                a = -0.05 - k * 0.30
                ex = cx + side * math.cos(a) * 430 * s * wing
                ey = 430 * s + math.sin(a) * 430 * s * wing
                d.polygon([(cx, 430 * s), (ex, ey), (cx + side * 130 * s, 600 * s)],
                          fill=(120, 190, 255, 150) if k % 2 else (255, 150, 220, 118))
                d.line([cx, 410 * s, ex, ey], fill=(190, 235, 255, 240), width=max(2, int(6 * s)))
                glow_dot(img, ex, ey, 13 * s, (255, 230, 160)); d = ImageDraw.Draw(img)
                d.ellipse([ex - 8 * s, ey - 8 * s, ex + 8 * s, ey + 8 * s], fill=(255, 246, 220, 255))
            for _ in range(60):
                x = cx + side * rng.uniform(50, 410) * s * wing; y = rng.uniform(40, 520) * s
                d.ellipse([x - 3 * s, y - 3 * s, x + 3 * s, y + 3 * s], fill=(205, 238, 255, 235))
    # cloak: vertical gradient bell, magenta lining slit, gold double trim
    cloak = [(cx - 98 * s, 310 * s), (cx + 98 * s, 310 * s), (cx + 238 * s, 1150 * s),
             (cx + 130 * s, 1188 * s), (cx, 1148 * s), (cx - 140 * s, 1188 * s), (cx - 248 * s, 1150 * s)]
    img.alpha_composite(_masked_gradient((w, h), cloak,
                        [(0, (126, 76, 205)), (0.45, (74, 42, 148)), (1, (30, 18, 72))]))
    d = ImageDraw.Draw(img)
    d.polygon([(cx - 30 * s, 640 * s), (cx + 44 * s, 640 * s), (cx + 96 * s, 1160 * s),
               (cx - 66 * s, 1160 * s)], fill=(168, 44, 116, 235))          # lining
    d.polygon([(cx - 98 * s, 310 * s), (cx - 18 * s, 310 * s), (cx - 72 * s, 1160 * s),
               (cx - 248 * s, 1150 * s)], fill=(150, 96, 226, 150))          # lit fold
    d.line([cloak[0], cloak[6], cloak[5], cloak[4]], fill=GOLD + (255,), width=max(2, int(7 * s)))
    d.line([cloak[1], cloak[2], cloak[3], cloak[4]], fill=PINK + (220,), width=max(2, int(6 * s)))
    d.line([(cx - 210 * s, 1088 * s), (cx, 1036 * s), (cx + 200 * s, 1088 * s)],
           fill=GOLD + (190,), width=max(2, int(4 * s)))                     # hem band
    rng = random.Random(11)  # star-map embroidery + constellation threads
    pts = []
    for _ in range(120):
        t = rng.random(); y = (380 + 730 * t) * s; spread = (66 + 150 * t) * s
        x = cx + rng.uniform(-spread, spread); r = rng.choice([2, 3, 4, 5]) * s
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 230, 170, 240)); pts.append((x, y))
    for i in range(0, 40, 2):
        d.line([pts[i], pts[i + 1]], fill=(165, 225, 255, 140), width=max(1, int(2 * s)))
    # sash + crystal clasp
    d.polygon([(cx - 112 * s, 572 * s), (cx + 112 * s, 508 * s), (cx + 120 * s, 578 * s),
               (cx - 104 * s, 644 * s)], fill=(214, 56, 128, 255))
    d.line([(cx - 112 * s, 572 * s), (cx + 112 * s, 508 * s)], fill=GOLD + (255,), width=max(2, int(5 * s)))
    glow_dot(img, cx, 566 * s, 34 * s, CYAN); d = ImageDraw.Draw(img)
    d.polygon([(cx, 516 * s), (cx + 38 * s, 566 * s), (cx, 622 * s), (cx - 38 * s, 566 * s)],
              fill=(140, 245, 255, 255), outline=(255, 255, 255, 255), width=max(2, int(4 * s)))
    # chrome pauldrons
    for side in (-1, 1):
        chrome_poly(img, [(cx + side * 66 * s, 330 * s), (cx + side * 196 * s, 392 * s),
                          (cx + side * 168 * s, 492 * s), (cx + side * 74 * s, 452 * s)])
    d = ImageDraw.Draw(img)
    # hood with rim light
    hood = [(cx, 30 * s), (cx + 162 * s, 146 * s), (cx + 138 * s, 376 * s),
            (cx - 138 * s, 376 * s), (cx - 162 * s, 146 * s)]
    img.alpha_composite(_masked_gradient((w, h), hood,
                        [(0, (146, 92, 224)), (0.6, (88, 52, 168)), (1, (52, 32, 112))]))
    d = ImageDraw.Draw(img)
    d.line([hood[0], hood[4], hood[3]], fill=(255, 210, 140, 255), width=max(2, int(8 * s)))
    d.line([hood[0], hood[1], hood[2]], fill=PINK + (210,), width=max(2, int(6 * s)))
    for k in range(5):  # gold hood studs
        a = math.pi * (0.18 + 0.16 * k)
        x, y = cx + 150 * s * math.cos(a + math.pi), 210 * s - 150 * s * math.sin(a)
        d.ellipse([x - 7 * s, y - 7 * s, x + 7 * s, y + 7 * s], fill=GOLD + (255,))
    # face void + chrome crescent mask (gradient) + one lit eye
    d.ellipse([cx - 104 * s, 128 * s, cx + 104 * s, 364 * s], fill=(14, 9, 36, 255))
    mask = Image.new("L", (w, h), 0); md = ImageDraw.Draw(mask)
    md.ellipse([cx - 110 * s, 114 * s, cx + 106 * s, 370 * s], fill=255)
    md.ellipse([cx - 34 * s, 92 * s, cx + 178 * s, 346 * s], fill=0)
    chrome = grad(w, h, [(0, (252, 254, 255)), (0.42, (196, 216, 240)),
                          (0.58, (120, 146, 196)), (1, (226, 238, 252))]).convert("RGBA")
    chrome.putalpha(mask); img.alpha_composite(chrome); d = ImageDraw.Draw(img)
    d.arc([cx - 110 * s, 114 * s, cx + 106 * s, 370 * s], 92, 268, fill=GOLD + (255,), width=max(2, int(8 * s)))
    d.ellipse([cx - 92 * s, 152 * s, cx - 60 * s, 204 * s], fill=(255, 255, 255, 235))
    eye = (cx + 46 * s, 234 * s)
    glow_dot(img, eye[0], eye[1], 22 * s, (140, 240, 255)); d = ImageDraw.Draw(img)
    d.ellipse([eye[0] - 11 * s, eye[1] - 15 * s, eye[0] + 11 * s, eye[1] + 15 * s], fill=(220, 252, 255, 255))
    d.ellipse([cx - 58 * s, 218 * s, cx - 30 * s, 250 * s], fill=(255, 196, 130, 255))
    # staff (right) + arms by pose
    top_y = 70 * s if pose == "cast" else 196 * s
    sx = cx + 262 * s
    d.line([sx, top_y + 96 * s, sx - 30 * s, 1120 * s], fill=(232, 240, 252, 255), width=max(3, int(12 * s)))
    d.line([sx, top_y + 96 * s, sx - 30 * s, 1120 * s], fill=(118, 148, 200, 255), width=max(2, int(4 * s)))
    sigil(img, sx, top_y, 94 * s, 0.4); d = ImageDraw.Draw(img)
    hy = 452 * s if pose == "cast" else 566 * s
    d.polygon([(cx + 84 * s, 392 * s), (sx - 10 * s, hy - 34 * s), (sx + 8 * s, hy + 50 * s),
               (cx + 104 * s, 572 * s)], fill=(92, 56, 166, 255))
    d.ellipse([sx - 26 * s, hy - 24 * s, sx + 26 * s, hy + 28 * s], fill=(240, 208, 182, 255))
    if pose == "reach":   # left arm stretched out, offering the light
        lx, ly = cx - 330 * s, 400 * s
    elif pose == "cast":
        lx, ly = cx - 228 * s, 424 * s
    else:
        lx, ly = cx - 222 * s, 612 * s
    d.polygon([(cx - 88 * s, 402 * s), (lx + 18 * s, ly - 28 * s), (lx + 34 * s, ly + 44 * s),
               (cx - 108 * s, 584 * s)], fill=(72, 44, 138, 255))
    d.ellipse([lx - 24 * s, ly - 22 * s, lx + 26 * s, ly + 26 * s], fill=(240, 208, 182, 255))
    glow_dot(img, lx, ly - 58 * s, 30 * s, (255, 222, 152)); d = ImageDraw.Draw(img)
    d.ellipse([lx - 13 * s, ly - 71 * s, lx + 13 * s, ly - 45 * s], fill=(255, 250, 230, 255))
    return img

def orb_fox(scale=1.0, t=0.0):
    """Pip, the chrome orb-fox companion, with a comet tail."""
    w, h = int(400 * scale), int(340 * scale); s = scale
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    cx, cy = int(215 * s), int(178 * s)
    for k in range(8):  # comet tail behind
        x = cx - (92 + k * 24) * s; y = cy + 46 * s + math.sin(t * 3 + k) * 13 * s
        r = max(3, (22 - k * 2.4) * s)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 170, 220, 205 - k * 23))
    for side in (-1, 1):
        chrome_poly(img, [(cx + side * 56 * s, cy - 66 * s), (cx + side * 104 * s, cy - 182 * s),
                          (cx + side * 8 * s, cy - 98 * s)])
        chrome_poly(img, [(cx + side * 52 * s, cy - 84 * s), (cx + side * 84 * s, cy - 152 * s),
                          (cx + side * 26 * s, cy - 96 * s)],
                    lite=(255, 190, 226), mid=(226, 130, 196), dark=(150, 70, 140))
    d = ImageDraw.Draw(img)
    yy, xx = np.mgrid[0:int(184 * s), 0:int(184 * s)]
    dx, dy = (xx - 92 * s) / (92 * s), (yy - 92 * s) / (92 * s)
    light = np.clip(0.5 + 0.8 * dx - 0.6 * dy, 0, 1.3)
    arr = np.zeros((int(184 * s), int(184 * s), 4), np.uint8)
    for i, (lo, hi) in enumerate(zip((62, 80, 132), (232, 242, 254))):
        arr[..., i] = np.clip(lo + (hi - lo) * light, 0, 255)
    arr[..., 3] = np.where(dx * dx + dy * dy <= 1, 255, 0)
    img.alpha_composite(Image.fromarray(arr), (int(cx - 92 * s), int(cy - 92 * s)))
    d = ImageDraw.Draw(img)
    d.polygon([(cx - 44 * s, cy + 56 * s), (cx + 48 * s, cy + 56 * s), (cx + 2 * s, cy + 114 * s)],
              fill=(246, 249, 255, 255))
    d.ellipse([cx - 11 * s, cy + 90 * s, cx + 15 * s, cy + 110 * s], fill=(30, 24, 60, 255))
    for side in (-1, 1):
        ex = cx + side * 42 * s
        glow_dot(img, ex, cy - 8 * s, 19 * s, (120, 240, 255)); d = ImageDraw.Draw(img)
        d.ellipse([ex - 10 * s, cy - 19 * s, ex + 10 * s, cy + 3 * s], fill=(200, 252, 255, 255))
    sigil(img, cx, cy - 50 * s, 27 * s, t, colour=PINK)
    return img

# ---------- background plates, one poster per shot ----------
def spires(d, rng, base, colour, rim, n=7, hmax=520):
    for i in range(n):
        x = rng.uniform(-60, BW + 60); hh = rng.uniform(hmax * 0.35, hmax); ww = rng.uniform(90, 210)
        d.polygon([(x - ww, base), (x, base - hh), (x + ww, base)], fill=colour + (255,))
        d.line([(x, base - hh), (x - ww, base)], fill=rim + (200,), width=5)

def plate(shot):
    rng = random.Random(400 + shot)
    skies = [
        ([(0, (8, 4, 38)), (0.42, (48, 16, 96)), (0.74, (152, 42, 122)), (1, (255, 140, 92))],
         [(150, 60, 200), (255, 110, 190), (255, 190, 120)]),
        ([(0, (5, 8, 46)), (0.5, (22, 40, 112)), (0.82, (76, 96, 186)), (1, (244, 174, 150))],
         [(60, 110, 220), (130, 90, 255), (255, 180, 150)]),
        ([(0, (14, 3, 42)), (0.52, (74, 16, 116)), (1, (206, 72, 144))],
         [(170, 60, 220), (255, 120, 200), (255, 214, 140)]),
        ([(0, (3, 24, 52)), (0.55, (14, 92, 124)), (1, (110, 236, 202))],
         [(30, 180, 200), (70, 230, 190), (255, 170, 220)]),
        ([(0, (6, 5, 38)), (0.6, (42, 28, 112)), (1, (136, 82, 196))],
         [(90, 90, 230), (170, 110, 255), (150, 235, 255)]),
        ([(0, (18, 3, 34)), (0.5, (100, 20, 98)), (1, (255, 122, 80))],
         [(220, 70, 130), (255, 140, 90), (255, 220, 150)]),
        ([(0, (5, 7, 50)), (0.55, (62, 30, 144)), (1, (255, 172, 120))],
         [(120, 80, 240), (255, 150, 200), (255, 220, 160)]),
        ([(0, (8, 4, 38)), (0.42, (52, 18, 98)), (0.74, (156, 44, 124)), (1, (255, 150, 96))],
         [(150, 60, 200), (255, 110, 190), (255, 200, 130)]),
    ]
    stops, palette = skies[shot]
    img = grad(BW, BH, stops).convert("RGBA")
    nebula(img, rng, palette, strength=1.3)
    milkyway(img, rng, angle=-0.62 + shot * 0.09)
    stars(img, rng, 760)
    d = ImageDraw.Draw(img)
    if shot in (0, 7):   # ringed giant looming behind the title close-up
        planet(img, BW // 2 + 60, 700, 470, (66, 28, 108), (200, 86, 162), (255, 208, 172))
        aurora(img, rng, [(120, 255, 210), (255, 150, 220)], ybase=180, amp=110)
    if shot == 1:        # causeway of moons over a glittering nebula sea
        planet(img, 300, 460, 168, (38, 58, 122), (112, 164, 224), (234, 246, 255), ring=False)
        planet(img, 1020, 690, 104, (92, 42, 92), (224, 124, 174), (255, 224, 204), ring=False)
        planet(img, BW // 2, 980, 300, (50, 44, 120), (150, 110, 220), (255, 214, 190))
        for px, ph in [(150, 700), (1110, 840), (900, 500), (330, 460)]:
            chrome_poly(img, [(px - 260, 1980), (px, 1980 - ph), (px + 260, 1980)])
        d = ImageDraw.Draw(img); d.rectangle([0, 1960, BW, BH], fill=(24, 30, 88, 255))
        for _ in range(240):
            x, y = rng.uniform(0, BW), rng.uniform(1980, BH)
            d.line([x - rng.uniform(8, 30), y, x + rng.uniform(8, 30), y], fill=(175, 228, 255, 175), width=3)
    if shot == 2:        # the astral gate: chrome torus + crystal shards
        glow_dot(img, BW // 2, 900, 330, (255, 190, 220), alpha=120); d = ImageDraw.Draw(img)
        for r, c, wd in [(540, (238, 246, 255), 34), (452, (150, 182, 232), 26), (366, GOLD, 22), (288, CYAN, 14)]:
            d.ellipse([BW // 2 - r, 900 - r, BW // 2 + r, 900 + r], outline=c + (255,), width=wd)
        for k in range(16):
            a = k * 0.393
            chrome_poly(img, [(BW // 2 + 580 * math.cos(a), 900 + 580 * math.sin(a)),
                              (BW // 2 + 712 * math.cos(a + 0.09), 900 + 712 * math.sin(a + 0.09)),
                              (BW // 2 + 580 * math.cos(a + 0.19), 900 + 580 * math.sin(a + 0.19))])
        d = ImageDraw.Draw(img)
        d.polygon([(0, BH), (BW, BH), (BW, 2080), (0, 2180)], fill=(28, 15, 68, 255))
        spires(d, rng, BH, (36, 22, 84), PINK, n=6, hmax=340)
    if shot == 3:        # crystal reaches: floating islands, neon flora
        aurora(img, rng, [(90, 255, 205), (140, 220, 255)], ybase=300, amp=170)
        for ix, iy, iw in [(230, 640, 380), (1030, 500, 440), (640, 360, 300), (170, 1420, 320), (1100, 1330, 380), (620, 1620, 260)]:
            chrome_poly(img, [(ix - iw // 2, iy), (ix + iw // 2, iy), (ix, iy + int(iw * 1.15))],
                        lite=(226, 252, 246), mid=(110, 200, 210), dark=(30, 90, 116))
            d = ImageDraw.Draw(img)
            d.ellipse([ix - iw // 2, iy - 26, ix + iw // 2, iy + 26], fill=(24, 120, 110, 255))
            for _ in range(9):
                fx = ix + rng.uniform(-iw / 2.4, iw / 2.4); fh = rng.uniform(60, 170)
                d.line([fx, iy - 8, fx, iy - fh], fill=(110, 255, 205, 255), width=7)
                glow_dot(img, fx, iy - fh - 16, 17, (255, 150, 226)); d = ImageDraw.Draw(img)
                d.ellipse([fx - 15, iy - fh - 31, fx + 15, iy - fh - 1], fill=(255, 165, 232, 255))
        d.rectangle([0, 2100, BW, BH], fill=(9, 52, 68, 255))
        for _ in range(200):
            x, y = rng.uniform(0, BW), rng.uniform(1780, BH)
            d.line([x - rng.uniform(8, 26), y, x + rng.uniform(8, 26), y], fill=(150, 255, 225, 150), width=3)
    if shot == 4:        # the star-whale, vast and gentle, diagonal across frame
        whale = Image.new("RGBA", (BW, BH), (0, 0, 0, 0)); wd = ImageDraw.Draw(whale)
        wd.ellipse([-340, 380, 1300, 1230], fill=(84, 98, 196, 255), outline=(175, 228, 255, 255), width=8)
        wd.ellipse([-340, 720, 1300, 1320], fill=(168, 186, 246, 255))
        wd.polygon([(1120, 640), (1400, 380), (1350, 900)], fill=(52, 64, 154, 255))
        wd.polygon([(430, 1120), (760, 1480), (880, 1100)], fill=(64, 80, 176, 255))
        for _ in range(340):
            x, y = rng.uniform(0, 1220), rng.uniform(500, 1180)
            wd.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(224, 242, 255, 240))
        for k in range(7):
            wd.arc([150 + k * 52, 660, 580 + k * 52, 1160], 298, 62, fill=(145, 242, 255, 225), width=9)
        img.alpha_composite(whale); d = ImageDraw.Draw(img)
        glow_dot(img, 300, 830, 84, (150, 245, 255)); d = ImageDraw.Draw(img)
        d.ellipse([252, 782, 348, 878], fill=(242, 255, 255, 255))
        d.ellipse([284, 814, 318, 848], fill=(13, 15, 46, 255))
        chrome_poly(img, [(700, BH), (1242, BH), (1100, 1620), (820, 1620)],
                    lite=(210, 226, 252), mid=(110, 130, 196), dark=(44, 52, 110))
        d = ImageDraw.Draw(img); d.rectangle([0, 2060, BW, BH], fill=(22, 19, 72, 255))
    if shot == 5:        # eclipse altar with corona rays
        for k in range(24):
            a = k * 0.2618; ln = 600 if k % 2 else 460
            d.line([BW // 2 + 250 * math.cos(a), 680 + 250 * math.sin(a),
                    BW // 2 + ln * math.cos(a), 680 + ln * math.sin(a)],
                   fill=(255, 186, 120, 84), width=8)
        for r in range(560, 260, -72):
            d.ellipse([BW // 2 - r, 680 - r, BW // 2 + r, 680 + r], outline=(255, 172, 122, 88), width=9)
        glow_dot(img, BW // 2, 680, 250, (255, 200, 140), alpha=170); d = ImageDraw.Draw(img)
        d.ellipse([BW // 2 - 232, 448, BW // 2 + 232, 912], fill=(11, 5, 28, 255))
        d.ellipse([BW // 2 - 232, 448, BW // 2 + 232, 912], outline=(255, 218, 146, 255), width=12)
        chrome_poly(img, [(210, 2080), (1032, 2080), (850, 1740), (392, 1740)])
        d = ImageDraw.Draw(img); d.rectangle([0, 2080, BW, BH], fill=(36, 14, 58, 255))
        spires(d, rng, BH, (44, 20, 70), GOLD, n=6, hmax=380)
    if shot == 6:        # ascent: dawn planet, chrome spires far below
        planet(img, BW // 2, 540, 290, (82, 38, 112), (224, 114, 164), (255, 228, 184))
        aurora(img, rng, [(255, 180, 220), (150, 230, 255)], ybase=1050, amp=130)
        d = ImageDraw.Draw(img)
        for px, ph in [(120, 980), (400, 660), (880, 820), (1160, 1100)]:
            chrome_poly(img, [(px - 170, BH), (px, BH - ph), (px + 170, BH)])
    return img

PLATES = [plate(i) for i in range(SHOTS)]
VELA = {p: vela(1.0, p) for p in ("stand", "cast", "reach")}
VELA_WING = vela(1.0, "cast", wing=1.0)
_yy, _xx = np.mgrid[0:H, 0:W]
VIGNETTE = (1 - 0.30 * (((_xx - W / 2) / (W * 0.74)) ** 2 + ((_yy - H / 2) / (H * 0.74)) ** 2)).astype(np.float32)
GRAIN = [np.random.default_rng(50 + i).integers(-6, 7, (H, W)).astype(np.float32) for i in range(10)]

_PASTE = {}
def paste(img, sprite, cx, cy, scale=1.0, flip=False):
    key = (id(sprite), round(scale, 3), flip)
    sp = _PASTE.get(key)
    if sp is None:
        sp = sprite.transpose(Image.FLIP_LEFT_RIGHT) if flip else sprite
        if scale != 1.0: sp = sp.resize((max(1, int(sp.width * scale)), max(1, int(sp.height * scale))), Image.LANCZOS)
        _PASTE[key] = sp
    img.alpha_composite(sp, (int(cx - sp.width / 2), int(cy - sp.height / 2)))

_ORB = {}
def orb(scale, t):
    key = (scale, int(t * 3) % 12)
    if key not in _ORB: _ORB[key] = orb_fox(scale, key[1] / 3)
    return _ORB[key]

# ---------- typography: chrome title + big short captions ----------
def spaced_text(img, text, cy, size, colour=(255, 240, 214), spacing=14, font=SERIF, chrome=False):
    f = ImageFont.truetype(font, size); d = ImageDraw.Draw(img)
    widths = [d.textlength(ch, font=f) for ch in text]
    total = sum(widths) + spacing * (len(text) - 1)
    while total > W - 70 and size > 30:
        size -= 6; f = ImageFont.truetype(font, size)
        widths = [d.textlength(ch, font=f) for ch in text]
        total = sum(widths) + spacing * (len(text) - 1)
    if chrome:  # gradient-filled letters on a dark outline, 80s poster style
        lay = Image.new("RGBA", (W, int(size * 1.7)), (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
        x = (W - total) / 2
        for ch, wd in zip(text, widths):
            ld.text((x, size * 0.28), ch, font=f, fill=(255, 255, 255, 255),
                    stroke_width=max(3, size // 22), stroke_fill=(26, 10, 52, 255))
            x += wd + spacing
        mask = lay.split()[3]
        g = grad(W, lay.height, [(0, (255, 252, 240)), (0.38, (255, 214, 140)),
                                 (0.52, (214, 120, 190)), (0.66, (140, 200, 255)), (1, (255, 240, 210))]).convert("RGBA")
        g.putalpha(mask); img.alpha_composite(g, (0, int(cy - size * 0.85))); return size
    x = (W - total) / 2
    for ch, wd in zip(text, widths):
        d.text((x, cy - size * 0.62), ch, font=f, fill=colour + (255,),
               stroke_width=4, stroke_fill=(22, 9, 46, 255))
        x += wd + spacing
    return size

def caption(img, text, cy=1745, size=80):
    f = ImageFont.truetype(SERIF, size); d = ImageDraw.Draw(img)
    tw = d.textlength(text, font=f) + 10 * (len(text) - 1)
    while tw > W - 120 and size > 40:
        size -= 6; f = ImageFont.truetype(SERIF, size)
        tw = d.textlength(text, font=f) + 10 * (len(text) - 1)
    pill = Image.new("RGBA", (W, H), (0, 0, 0, 0)); pd = ImageDraw.Draw(pill)
    pd.rounded_rectangle([(W - tw) / 2 - 44, cy - size * 0.78, (W + tw) / 2 + 44, cy + size * 0.72],
                         radius=int(size * 0.62), fill=(16, 8, 42, 168), outline=GOLD + (190,), width=3)
    img.alpha_composite(pill)
    spaced_text(img, text, cy, size, spacing=10)

CAPTIONS = [None, "CAUSEWAY OF MOONS", "THE ASTRAL GATE", "CRYSTAL REACHES",
            "THE STAR-WHALE", "NINE SIGILS · ONE ECLIPSE", "WINGS OF STARS", None]

def frame(t):
    shot = min(SHOTS - 1, int(t / (DUR / SHOTS)))
    local = (t - shot * DUR / SHOTS) / (DUR / SHOTS)
    zoom = 1.0 + 0.06 * local if shot % 2 == 0 else 1.06 - 0.06 * local
    cw, ch = int(BW / (1.15 * zoom)), int(BH / (1.15 * zoom))
    x0 = (BW - cw) // 2 + int(30 * math.sin(local * 3.0 + shot * 1.3))
    y0 = (BH - ch) // 2 + int(24 * math.cos(local * 2.5 + shot))
    x0 = max(0, min(BW - cw, x0)); y0 = max(0, min(BH - ch, y0))
    img = PLATES[shot].crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS)
    bob = math.sin(t * 1.7) * 12
    # foreground crystal silhouettes + drifting sparkles: depth in every shot
    fg = ImageDraw.Draw(img)
    for bx, bh, bc in [(-36, 350, (22, 14, 58)), (96, 220, (36, 22, 84)),
                       (W + 36, 380, (22, 14, 58)), (W - 116, 232, (42, 26, 92))]:
        fg.polygon([(bx - 100, H), (bx, H - bh), (bx + 100, H)], fill=bc + (255,))
        fg.line([(bx, H - bh), (bx - 100, H)], fill=(255, 190, 230, 205), width=5)
    rng = random.Random(int(t * FPS)); d = ImageDraw.Draw(img)
    for _ in range(46):
        x, y = rng.uniform(0, W), rng.uniform(0, H); r = rng.uniform(2, 5)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 242, 208, 195))
    if shot == 0:        # opening grab: title close-up, sigil igniting
        paste(img, VELA["cast"], 462, 972 + bob, 1.56)
        sigil(img, 862, 408, 132 + 24 * math.sin(t * 2.4), t * 0.7)
        paste(img, orb(1.05, t), 852, 1180 + math.sin(t * 2.2) * 20)
        if local > 0.10:
            spaced_text(img, "VELA", 1608, 236, spacing=34, chrome=True)
            spaced_text(img, "ASTRAL AGE", 1788, 72, colour=CYAN, spacing=30, font=SANS)
    elif shot == 1:      # wide establishing: small traveller, huge moons
        d = ImageDraw.Draw(img)
        d.polygon([(300, H), (780, H), (600, 1300), (480, 1300)], fill=(128, 148, 226, 255))
        d.line([(540, H), (540, 1300)], fill=GOLD + (255,), width=9)
        for k in range(6):
            y = 1360 + k * 96; ww = 26 + k * 26
            d.line([(540 - ww, y), (540 + ww, y)], fill=CYAN + (200,), width=6)
        paste(img, VELA["stand"], 540, 1030 + bob, 0.94)
        paste(img, orb(0.78, t), 812, 806 + math.sin(t * 2.6) * 24)
    elif shot == 2:      # casting into the gate
        paste(img, VELA["cast"], 356, 1266 + bob, 1.08)
        sigil(img, 686, 664, 248, t * 0.5)
        sigil(img, 686, 664, 154, -t * 0.75, colour=CYAN)
        paste(img, orb(0.85, t), 866, 1446 + math.sin(t * 2.4) * 22)
    elif shot == 3:      # riding a light ribbon between islands
        pts = [(x, 1340 + 118 * math.sin(x / 250 + t * 1.3)) for x in range(-40, W + 41, 22)]
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(lay).line(pts, fill=(255, 205, 130, 255), width=30)
        img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(24)))
        ImageDraw.Draw(img).line(pts, fill=(255, 248, 224, 255), width=10)
        ry = 1340 + 118 * math.sin(520 / 250 + t * 1.3)
        paste(img, VELA["stand"], 520, ry - 528 + bob, 0.92)
        paste(img, orb(0.9, t), 848, ry - 706 + math.sin(t * 3) * 22)
    elif shot == 4:      # offering the light to the whale
        d = ImageDraw.Draw(img)
        d.line([(392, 1030), (300, 800)], fill=(255, 240, 200, 190), width=7)
        paste(img, VELA["reach"], 716, 1396 + bob, 1.02)
        sigil(img, 336, 1010, 138, t * 0.6)
        paste(img, orb(0.8, t), 930, 1050 + math.sin(t * 2.5) * 22)
    elif shot == 5:      # eclipse ritual, nine sigils orbiting
        paste(img, VELA["cast"], W // 2, 1210 + bob, 1.16)
        for k in range(9):
            a = t * 0.62 + k * 0.698
            sigil(img, W // 2 + 418 * math.cos(a), 1010 + 418 * math.sin(a), 66, -t,
                  colour=GOLD if k % 2 else CYAN)
        paste(img, orb(0.82, t), 178, 1480 + math.sin(t * 2.6) * 20)
    elif shot == 6:      # transformation: constellation wings
        paste(img, VELA_WING, W // 2, 1046 + bob - 70 * local, 1.24)
        sigil(img, 862, 372, 124, t * 0.7)
        paste(img, orb(0.95, t), 820, 1406 + math.sin(t * 2.8) * 24)
    else:                # finale: the remembered traveller, wings lit, title returns
        paste(img, VELA_WING, 512, 986 + bob, 1.42)
        sigil(img, 872, 396, 118 + 20 * math.sin(t * 2.2), t * 0.7)
        paste(img, orb(1.12, t), 196, 1408 + math.sin(t * 2.3) * 20)
        if local > 0.10:
            spaced_text(img, "VELA", 1622, 196, spacing=30, chrome=True)
            spaced_text(img, "ONE MINUTE OF STAR MAGIC", 1786, 54, colour=CYAN, spacing=16, font=SANS)
    if CAPTIONS[shot] and local > 0.12:
        caption(img, CAPTIONS[shot], size=80 if len(CAPTIONS[shot]) < 20 else 66)
    arr = np.asarray(img.convert("RGB")).astype(np.float32)
    arr += GRAIN[int(t * FPS) % len(GRAIN)][..., None]
    return Image.fromarray(np.clip(arr * VIGNETTE[..., None], 0, 255).astype(np.uint8))

# ---------- original synth score: pads, bells, bass ----------
def score(path):
    sr, n = 44100, int(DUR * 44100); t = np.arange(n) / sr; out = np.zeros((n, 2))
    chords = [(110.0, 164.81, 261.63, 329.63), (87.31, 174.61, 261.63, 349.23),
               (98.0, 196.0, 293.66, 392.0), (110.0, 220.0, 329.63, 440.0)]
    for bar in range(8):
        seg = slice(int(bar * 7.5 * sr), int((bar + 1) * 7.5 * sr)); tt = t[seg] - bar * 7.5
        env = np.minimum(1, tt / 1.6) * np.minimum(1, (7.5 - tt) / 1.8)
        for f in chords[bar % 4]:
            for det, amp in [(1.0, 0.16), (1.003, 0.11), (0.5, 0.10)]:
                out[seg, 0] += amp * env * (np.sin(2 * np.pi * f * det * tt) + 0.35 * np.sin(4 * np.pi * f * det * tt))
                out[seg, 1] += amp * env * np.sin(2 * np.pi * f * det * tt + 0.7)
        scale = [440, 523.25, 587.33, 659.25, 783.99, 880]; rng = random.Random(bar)
        for k in range(15):
            start = int((bar * 7.5 + k * 0.5) * sr); f = scale[rng.randrange(len(scale))]
            ln = int(1.4 * sr); tt2 = np.arange(ln) / sr
            bell = 0.14 * np.exp(-tt2 * 3.2) * (np.sin(2 * np.pi * f * tt2) + 0.4 * np.sin(2 * np.pi * f * 2.76 * tt2))
            end = min(n, start + ln)
            out[start:end, 0] += bell[:end - start] * 0.8; out[start:end, 1] += bell[:end - start]
            ln2 = int(0.42 * sr); tt3 = np.arange(ln2) / sr
            pulse = 0.20 * np.exp(-tt3 * 7) * np.sin(2 * np.pi * chords[bar % 4][0] / 2 * tt3)
            end2 = min(n, start + ln2); out[start:end2] += pulse[:end2 - start, None]
    out *= 0.72 / max(1e-6, np.abs(out).max())
    fade = int(1.2 * sr)
    out[:fade] *= np.linspace(0, 1, fade)[:, None]; out[-fade:] *= np.linspace(1, 0, fade)[:, None]
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes((out * 32767).astype(np.int16).tobytes())

def sheet_from_video(video, out_jpg):
    """keyframes.jpg exactly as the bounty prescribes (8 stills, tile 4x2)."""
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "csv=p=0", video]).decode().strip())
    for i in range(8):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{(i + 0.5) * dur / 8:.3f}",
                        "-i", video, "-frames:v", "1", "-vf",
                        "scale=248:441:force_original_aspect_ratio=decrease,"
                        "pad=248:441:(ow-iw)/2:(oh-ih)/2:black",
                        os.path.join(BUILD, f"still-{i}.png")], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(BUILD, "still-%d.png"),
                    "-vf", "tile=4x2:padding=4:color=black", "-frames:v", "1", "-q:v", "3",
                    out_jpg], check=True)

def main():
    os.makedirs(BUILD, exist_ok=True)
    if "--stills" in sys.argv:   # the 8 sampling instants, for self-audit / duel
        frames = [frame((i + 0.5) * DUR / 8) for i in range(8)]
        for i, fr in enumerate(frames): fr.save(os.path.join(BUILD, f"audit-{i}.jpg"), quality=90)
        sheet = Image.new("RGB", (1004, 886), (0, 0, 0))
        for i, fr in enumerate(frames):
            sheet.paste(fr.resize((248, 441), Image.LANCZOS), (4 + (i % 4) * 252, 4 + (i // 4) * 445))
        sheet.save(os.path.join(BUILD, "audit-sheet.jpg"), quality=92)
        print("stills written"); return
    wav = os.path.join(BUILD, "score.wav"); score(wav)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav,
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "26", "-preset", "medium",
           "-maxrate", "6M", "-bufsize", "12M", "-c:a", "aac", "-b:a", "160k",
           "-shortest", "-movflags", "+faststart", os.path.join(ROOT, "video.mp4")]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE); total = int(DUR * FPS)
    for f in range(total):
        proc.stdin.write(frame(f / FPS).tobytes())
        if f % 150 == 0: print(f"frame {f}/{total}", flush=True)
    proc.stdin.close(); proc.wait()
    if proc.returncode: raise SystemExit(f"ffmpeg failed {proc.returncode}")
    sheet_from_video(os.path.join(ROOT, "video.mp4"), os.path.join(ROOT, "keyframes.jpg"))
    print(os.path.join(ROOT, "video.mp4"))

if __name__ == "__main__":
    main()
