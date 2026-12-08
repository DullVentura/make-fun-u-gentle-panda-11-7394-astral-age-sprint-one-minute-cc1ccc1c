#!/usr/bin/env python3
"""VELA — Astral Age pilot. Procedural 60s vertical video, all original.
Renders 8 shots x 7.5s at 1080x1920, synth-pad score, muxes video.mp4,
then builds keyframes.jpg with the exact sampling the bounty specifies.
Only Pillow + numpy + ffmpeg (system) are used; every pixel and note is
generated here from seeded math — no borrowed art, footage or music.
"""
import math, os, random, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
BW, BH = 1296, 2304          # background plate, larger than frame for pan/zoom
FPS, DUR, SHOTS = 24, 60.0, 8
ROOT = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(ROOT, "build")
SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# ---------- colour helpers ----------
def lerp(a, b, t): return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
def grad(w, h, stops):
    """Vertical multi-stop gradient as an RGB image."""
    y = np.linspace(0, 1, h)
    cols = np.zeros((h, 3))
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        m = (y >= p0) & (y <= p1)
        t = np.where(p1 > p0, (y - p0) / max(p1 - p0, 1e-6), 0)
        for i in range(3):
            cols[m, i] = c0[i] + (c1[i] - c0[i]) * t[m]
    cols[y < stops[0][0]] = stops[0][1]; cols[y > stops[-1][0]] = stops[-1][1]
    return Image.fromarray(np.repeat(cols[:, None, :], w, axis=1).astype(np.uint8))

def glow_layer(size, draw_fn, blur):
    lay = Image.new("RGBA", size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(lay))
    return lay.filter(ImageFilter.GaussianBlur(blur))

def add(base, lay): base.alpha_composite(lay); return base

def nebula(img, rng, palette, n=26, alpha=90):
    """Airbrushed nebula: soft coloured clouds screened over the sky."""
    small = Image.new("RGBA", (162, 288), (0, 0, 0, 0))
    d = ImageDraw.Draw(small)
    for _ in range(n):
        cx, cy = rng.uniform(0, 162), rng.uniform(0, 288)
        r = rng.uniform(18, 70); c = rng.choice(palette)
        d.ellipse([cx - r, cy - r * 0.62, cx + r, cy + r * 0.62], fill=c + (alpha,))
    clouds = small.resize(img.size, Image.BICUBIC).filter(ImageFilter.GaussianBlur(28))
    img.alpha_composite(clouds)
    return img

def stars(img, rng, n=520, ymax=1.0):
    d = ImageDraw.Draw(img)
    for _ in range(n):
        x, y = rng.uniform(0, img.width), rng.uniform(0, img.height * ymax)
        r = rng.choice([1, 1, 1, 2, 2, 3]); b = rng.randint(120, 255)
        tint = rng.choice([(255, 255, 255), (190, 225, 255), (255, 225, 190), (255, 190, 235)])
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(int(v * b / 255) for v in tint) + (255,))
        if r == 3:  # sparkle cross on the brightest
            d.line([x - 9, y, x + 9, y], fill=(255, 255, 255, 160), width=2)
            d.line([x, y - 9, x, y + 9], fill=(255, 255, 255, 160), width=2)
    return img

def planet(img, cx, cy, r, c_dark, c_mid, c_lite, ring=True, ring_c=(255, 205, 140)):
    d = ImageDraw.Draw(img)
    if ring:  # back half of the ring
        d.arc([cx - r * 1.85, cy - r * 0.52, cx + r * 1.85, cy + r * 0.52],
              180, 360, fill=ring_c + (210,), width=max(6, r // 14))
    for i in range(r, 0, -4):  # shaded sphere, light from upper right
        t = 1 - i / r
        c = lerp(c_dark, c_mid, min(1, t * 1.7)) if t < 0.55 else lerp(c_mid, c_lite, (t - 0.55) / 0.45)
        off = int(r * 0.34 * t)
        d.ellipse([cx - i + off, cy - i - off // 2, cx + i + off, cy + i - off // 2], fill=c + (255,))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 240, 210, 120), width=3)
    if ring:  # front half
        d.arc([cx - r * 1.85, cy - r * 0.52, cx + r * 1.85, cy + r * 0.52],
              0, 180, fill=ring_c + (235,), width=max(6, r // 14))
        d.arc([cx - r * 1.55, cy - r * 0.42, cx + r * 1.55, cy + r * 0.42],
              0, 180, fill=(255, 170, 220, 180), width=max(3, r // 26))
    return img

def chrome_poly(img, pts, lite=(235, 245, 255), mid=(140, 165, 205), dark=(52, 66, 110)):
    """Faceted chrome: each facet a flat shade, bright rim on top edges."""
    d = ImageDraw.Draw(img)
    cx = sum(p[0] for p in pts) / len(pts); cy = sum(p[1] for p in pts) / len(pts)
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        shade = lite if b[1] < cy and a[0] < cx else (mid if a[0] < cx else dark)
        d.polygon([a, b, (cx, cy)], fill=shade + (255,))
    d.line(pts + [pts[0]], fill=(255, 255, 255, 220), width=4)
    return img

def sigil(img, cx, cy, r, rot, colour=(255, 214, 110), width=7, glow=18):
    """The Ninth Sigil: triangle in a ring, nine ticks, inner eye-dot."""
    def draw(d):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=colour + (255,), width=width)
        d.ellipse([cx - r * 0.78, cy - r * 0.78, cx + r * 0.78, cy + r * 0.78],
                  outline=colour + (170,), width=max(2, width // 2))
        tri = [(cx + r * 0.92 * math.cos(rot + k * 2.094 - 1.571),
                cy + r * 0.92 * math.sin(rot + k * 2.094 - 1.571)) for k in range(3)]
        d.polygon(tri, outline=colour + (255,), width=width)
        for k in range(9):
            a = rot * 0.6 + k * 0.698
            d.line([cx + r * 1.06 * math.cos(a), cy + r * 1.06 * math.sin(a),
                    cx + r * 1.22 * math.cos(a), cy + r * 1.22 * math.sin(a)],
                   fill=colour + (255,), width=max(3, width - 2))
        d.ellipse([cx - r * 0.09, cy - r * 0.09, cx + r * 0.09, cy + r * 0.09], fill=(255, 255, 255, 255))
    pad = int(r * 1.45) + glow * 3
    box = (max(0, int(cx - pad)), max(0, int(cy - pad)),
           min(img.width, int(cx + pad)), min(img.height, int(cy + pad)))
    if box[2] > box[0] and box[3] > box[1]:
        crop = img.crop(box)
        ccx, ccy = cx - box[0], cy - box[1]
        # glow: blur a copy of the sigil strokes on the crop only
        lay = Image.new("RGBA", crop.size, (0, 0, 0, 0))
        ld = ImageDraw.Draw(lay)
        ld.ellipse([ccx - r, ccy - r, ccx + r, ccy + r], outline=colour + (255,), width=width)
        tri = [(ccx + r * 0.92 * math.cos(rot + k * 2.094 - 1.571),
                ccy + r * 0.92 * math.sin(rot + k * 2.094 - 1.571)) for k in range(3)]
        ld.polygon(tri, outline=colour + (255,), width=width)
        crop.alpha_composite(lay.filter(ImageFilter.GaussianBlur(glow)))
        img.paste(crop, box[:2])
    draw(ImageDraw.Draw(img))
    return img

# ---------- the traveller: Vela ----------
def vela(scale=1.0, pose="stand", wing=0.0, lit=1.0):
    """Original hooded traveller sprite (transparent), drawn once, reused.
    Chrome crescent mask, violet star-map cloak, gold sigil staff."""
    w, h = int(760 * scale), int(1180 * scale)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    cx = w // 2; s = scale
    if wing > 0:  # constellation wings (shot 7-8)
        rng = random.Random(7)
        for side in (-1, 1):
            for k in range(6):
                a = -0.15 - k * 0.32
                ex, ey = cx + side * math.cos(a) * 365 * s * wing, 350 * s + math.sin(a) * 365 * s * wing
                d.polygon([(cx, 380 * s), (ex, ey), (cx + side * 120 * s, 520 * s)],
                          fill=(130, 190, 255, 92))
                d.line([cx, 360 * s, ex, ey], fill=(170, 230, 255, 235), width=max(2, int(6 * s)))
                d.ellipse([ex - 9 * s, ey - 9 * s, ex + 9 * s, ey + 9 * s], fill=(255, 230, 160, 255))
            for _ in range(46):
                x = cx + side * rng.uniform(40, 340) * s * wing
                y = rng.uniform(60, 430) * s
                d.ellipse([x - 3 * s, y - 3 * s, x + 3 * s, y + 3 * s], fill=(200, 235, 255, 230))
    # cloak: layered violet bell with a lit left edge
    cloak = [(cx - 92 * s, 300 * s), (cx + 92 * s, 300 * s), (cx + 215 * s, 1120 * s),
             (cx + 120 * s, 1150 * s), (cx, 1115 * s), (cx - 130 * s, 1150 * s), (cx - 225 * s, 1120 * s)]
    d.polygon(cloak, fill=(58, 34, 110, 255))
    d.polygon([(cx - 92 * s, 300 * s), (cx - 10 * s, 300 * s), (cx - 60 * s, 1130 * s),
               (cx - 225 * s, 1120 * s)], fill=(96, 58, 168, 255))
    d.polygon([(cx + 92 * s, 300 * s), (cx + 215 * s, 1120 * s), (cx + 120 * s, 1150 * s),
               (cx + 55 * s, 340 * s)], fill=(34, 20, 72, 255))
    d.line([cloak[0], cloak[6], cloak[5]], fill=(255, 196, 110, 255), width=max(2, int(6 * s)))
    d.line([cloak[1], cloak[2], cloak[3]], fill=(255, 150, 220, 200), width=max(2, int(5 * s)))
    rng = random.Random(11)  # star-map embroidery
    for _ in range(90):
        t = rng.random(); y = (360 + 740 * t) * s
        spread = (70 + 140 * t) * s; x = cx + rng.uniform(-spread, spread)
        r = rng.choice([2, 3, 4]) * s
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 226, 160, 235))
    for _ in range(9):  # constellation threads
        x0, y0 = cx + rng.uniform(-150, 150) * s, rng.uniform(430, 1000) * s
        d.line([x0, y0, x0 + rng.uniform(-90, 90) * s, y0 + rng.uniform(40, 130) * s],
               fill=(160, 220, 255, 150), width=max(1, int(2 * s)))
    # sash + crystal clasp
    d.polygon([(cx - 105 * s, 560 * s), (cx + 105 * s, 500 * s), (cx + 112 * s, 565 * s),
               (cx - 98 * s, 628 * s)], fill=(198, 52, 120, 255))
    d.polygon([(cx, 512 * s), (cx + 34 * s, 556 * s), (cx, 606 * s), (cx - 34 * s, 556 * s)],
              fill=(120, 240, 255, 255), outline=(255, 255, 255, 255), width=max(2, int(4 * s)))
    # hood
    d.polygon([(cx, 38 * s), (cx + 150 * s, 150 * s), (cx + 128 * s, 360 * s),
               (cx - 128 * s, 360 * s), (cx - 150 * s, 150 * s)], fill=(74, 44, 138, 255))
    d.polygon([(cx, 38 * s), (cx - 150 * s, 150 * s), (cx - 128 * s, 360 * s), (cx - 40 * s, 360 * s)],
              fill=(112, 70, 190, 255))
    d.line([(cx, 38 * s), (cx - 150 * s, 150 * s), (cx - 128 * s, 360 * s)],
           fill=(255, 205, 130, 255), width=max(2, int(7 * s)))
    # face void + chrome crescent mask + one lit eye
    d.ellipse([cx - 96 * s, 128 * s, cx + 96 * s, 352 * s], fill=(16, 10, 38, 255))
    mask = Image.new("RGBA", (w, h), (0, 0, 0, 0)); md = ImageDraw.Draw(mask)
    md.ellipse([cx - 102 * s, 116 * s, cx + 98 * s, 358 * s], fill=(228, 240, 252, 255))
    md.ellipse([cx - 34 * s, 96 * s, cx + 166 * s, 338 * s], fill=(0, 0, 0, 0))
    img.alpha_composite(mask); d = ImageDraw.Draw(img)
    d.arc([cx - 102 * s, 116 * s, cx + 98 * s, 358 * s], 95, 265,
          fill=(255, 214, 110, 255), width=max(2, int(7 * s)))
    d.ellipse([cx - 88 * s, 150 * s, cx - 58 * s, 196 * s], fill=(255, 255, 255, 255))
    eye = (cx + 42 * s, 228 * s)
    add(img, glow_layer((w, h), lambda dd: dd.ellipse(
        [eye[0] - 16 * s, eye[1] - 16 * s, eye[0] + 16 * s, eye[1] + 16 * s],
        fill=(140, 240, 255, int(220 * lit))), int(14 * s)))
    d = ImageDraw.Draw(img)
    d.ellipse([eye[0] - 10 * s, eye[1] - 13 * s, eye[0] + 10 * s, eye[1] + 13 * s],
              fill=(210, 250, 255, 255))
    d.ellipse([cx - 56 * s, 214 * s, cx - 30 * s, 242 * s], fill=(255, 190, 120, 255))
    # staff with the sigil, held right; raised when casting
    top_y = 96 * s if pose == "cast" else 210 * s
    sx = cx + 238 * s
    d.line([sx, top_y + 90 * s, sx - 26 * s, 1080 * s], fill=(226, 236, 250, 255), width=max(3, int(11 * s)))
    d.line([sx, top_y + 90 * s, sx - 26 * s, 1080 * s], fill=(120, 150, 200, 255), width=max(2, int(4 * s)))
    sigil(img, sx, top_y, 86 * s, 0.4, width=max(3, int(8 * s)), glow=int(16 * s))
    d = ImageDraw.Draw(img)  # sleeve + hand on the staff
    hy = 470 * s if pose == "cast" else 560 * s
    d.polygon([(cx + 80 * s, 380 * s), (sx - 8 * s, hy - 30 * s), (sx + 6 * s, hy + 46 * s),
               (cx + 96 * s, 560 * s)], fill=(84, 50, 152, 255))
    d.ellipse([sx - 24 * s, hy - 22 * s, sx + 24 * s, hy + 26 * s], fill=(238, 205, 178, 255))
    # left hand open, holding a small light
    lx, ly = cx - 205 * s, (430 if pose == "cast" else 600) * s
    d.polygon([(cx - 84 * s, 390 * s), (lx + 16 * s, ly - 24 * s), (lx + 30 * s, ly + 40 * s),
               (cx - 100 * s, 570 * s)], fill=(66, 40, 128, 255))
    d.ellipse([lx - 22 * s, ly - 20 * s, lx + 24 * s, ly + 24 * s], fill=(238, 205, 178, 255))
    add(img, glow_layer((w, h), lambda dd: dd.ellipse(
        [lx - 26 * s, ly - 66 * s, lx + 26 * s, ly - 14 * s], fill=(255, 220, 150, 230)), int(18 * s)))
    return img

def orb_fox(scale=1.0, t=0.0):
    """Pip, the chrome orb-fox companion."""
    w, h = int(340 * scale), int(300 * scale); s = scale
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    cx, cy = w // 2, int(160 * s)
    for side in (-1, 1):  # tall chrome ears
        chrome_poly(img, [(cx + side * 52 * s, cy - 62 * s), (cx + side * 96 * s, cy - 168 * s),
                          (cx + side * 8 * s, cy - 92 * s)])
    d = ImageDraw.Draw(img)
    for i in range(86, 0, -4):  # chrome sphere head
        tt = 1 - i / 86
        c = lerp((70, 88, 140), (215, 232, 250), tt ** 1.4)
        d.ellipse([cx - i * s + 20 * s * tt, cy - i * s, cx + i * s + 20 * s * tt, cy + i * s], fill=c + (255,))
    d.polygon([(cx - 40 * s, cy + 52 * s), (cx + 44 * s, cy + 52 * s), (cx + 2 * s, cy + 104 * s)],
              fill=(245, 248, 255, 255))  # muzzle
    d.ellipse([cx - 10 * s, cy + 82 * s, cx + 14 * s, cy + 100 * s], fill=(30, 24, 60, 255))
    for side in (-1, 1):
        ex = cx + side * 38 * s
        add(img, glow_layer((w, h), lambda dd, ex=ex: dd.ellipse(
            [ex - 15 * s, cy - 22 * s, ex + 15 * s, cy + 8 * s], fill=(120, 240, 255, 220)), int(10 * s)))
        d = ImageDraw.Draw(img)
        d.ellipse([ex - 9 * s, cy - 16 * s, ex + 9 * s, cy + 4 * s], fill=(190, 250, 255, 255))
    sigil(img, cx, cy - 44 * s, 24 * s, t, colour=(255, 170, 220), width=max(2, int(4 * s)), glow=int(8 * s))
    d = ImageDraw.Draw(img)  # comet tail
    for k in range(7):
        x = cx - (86 + k * 22) * s; y = cy + 40 * s + math.sin(t * 3 + k) * 12 * s
        r = (20 - k * 2.2) * s
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 170, 220, 200 - k * 24))
    return img

# ---------- background plates, one per shot ----------
def plate(shot):
    rng = random.Random(100 + shot)
    skies = [
        [(0, (10, 6, 42)), (0.45, (52, 18, 96)), (0.75, (150, 44, 120)), (1, (255, 138, 92))],
        [(0, (6, 10, 48)), (0.5, (24, 42, 110)), (0.8, (72, 90, 180)), (1, (240, 170, 150))],
        [(0, (16, 4, 44)), (0.5, (70, 16, 110)), (1, (200, 70, 140))],
        [(0, (4, 26, 54)), (0.55, (16, 90, 120)), (1, (120, 230, 200))],
        [(0, (8, 6, 40)), (0.6, (44, 30, 110)), (1, (130, 80, 190))],
        [(0, (20, 4, 36)), (0.5, (96, 20, 96)), (1, (255, 120, 80))],
        [(0, (6, 8, 52)), (0.55, (60, 30, 140)), (1, (255, 170, 120))],
        [(0, (10, 6, 42)), (0.45, (52, 18, 96)), (0.75, (150, 44, 120)), (1, (255, 150, 96))],
    ]
    img = grad(BW, BH, skies[shot]).convert("RGBA")
    nebula(img, rng, [(255, 110, 200), (120, 90, 255), (70, 200, 255), (255, 180, 110)], 30, 74)
    stars(img, rng, 620)
    d = ImageDraw.Draw(img)
    if shot in (0, 7):  # ringed planet looming behind the close-up
        planet(img, BW // 2, 760, 430, (70, 30, 110), (196, 84, 160), (255, 205, 170))
    if shot == 1:  # twin moons + chrome pyramids over a nebula sea
        planet(img, 300, 430, 150, (40, 60, 120), (110, 160, 220), (230, 245, 255), ring=False)
        planet(img, 1010, 640, 96, (90, 40, 90), (220, 120, 170), (255, 220, 200), ring=False)
        for px, ph in [(180, 620), (1080, 760), (880, 460)]:
            chrome_poly(img, [(px - 240, 1900), (px, 1900 - ph), (px + 240, 1900)])
        d.rectangle([0, 1880, BW, BH], fill=(26, 30, 84, 255))
        for _ in range(160):  # glitter on the sea
            x, y = rng.uniform(0, BW), rng.uniform(1900, BH)
            d.line([x - 16, y, x + 16, y], fill=(170, 225, 255, 170), width=3)
    if shot == 2:  # the sigil gate: chrome torus rings + crystal shards
        for r, c in [(520, (235, 245, 255)), (440, (150, 180, 230)), (360, (255, 205, 140))]:
            d.ellipse([BW // 2 - r, 980 - r, BW // 2 + r, 980 + r], outline=c + (255,), width=26)
        for k in range(12):
            a = k * 0.524
            chrome_poly(img, [(BW // 2 + 560 * math.cos(a), 980 + 560 * math.sin(a)),
                              (BW // 2 + 660 * math.cos(a + 0.1), 980 + 660 * math.sin(a + 0.1)),
                              (BW // 2 + 560 * math.cos(a + 0.2), 980 + 560 * math.sin(a + 0.2))])
        d.polygon([(0, BH), (BW, BH), (BW, 2050), (0, 2150)], fill=(30, 16, 70, 255))
    if shot == 3:  # floating crystal islands, neon flora
        for ix, iy, iw in [(240, 700, 300), (1020, 560, 360), (640, 420, 240), (180, 1400, 260), (1120, 1350, 300)]:
            chrome_poly(img, [(ix - iw // 2, iy), (ix + iw // 2, iy), (ix, iy + iw)])
            for _ in range(7):
                fx = ix + rng.uniform(-iw / 2.4, iw / 2.4)
                d.line([fx, iy, fx, iy - rng.uniform(50, 130)], fill=(90, 255, 200, 255), width=6)
                d.ellipse([fx - 16, iy - 150, fx + 16, iy - 118], fill=(255, 140, 220, 255))
        d.rectangle([0, 2080, BW, BH], fill=(10, 50, 66, 255))
    if shot == 4:  # the star-whale, vast and gentle
        whale = Image.new("RGBA", (BW, BH), (0, 0, 0, 0)); wd = ImageDraw.Draw(whale)
        wd.ellipse([-260, 470, 1220, 1200], fill=(66, 78, 168, 255), outline=(170, 225, 255, 255), width=7)
        wd.ellipse([-260, 760, 1220, 1280], fill=(128, 148, 228, 255))
        wd.polygon([(1080, 700), (1330, 480), (1280, 900)], fill=(60, 70, 160, 255))   # tail fluke
        wd.polygon([(420, 1120), (700, 1420), (820, 1100)], fill=(70, 84, 180, 255))   # fin
        for _ in range(240):
            x, y = rng.uniform(0, 1150), rng.uniform(560, 1150)
            wd.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(220, 240, 255, 235))
        for k in range(6):  # glowing gill arcs
            wd.arc([180 + k * 46, 700, 560 + k * 46, 1120], 300, 60, fill=(140, 240, 255, 220), width=8)
        img.alpha_composite(whale); d = ImageDraw.Draw(img)
        add(img, glow_layer((BW, BH), lambda dd: dd.ellipse([250, 760, 360, 870], fill=(150, 245, 255, 255)), 26))
        d = ImageDraw.Draw(img)
        d.ellipse([278, 788, 332, 842], fill=(240, 255, 255, 255))
        d.ellipse([296, 806, 316, 826], fill=(14, 16, 48, 255))
        d.rectangle([0, 2020, BW, BH], fill=(24, 20, 74, 255))
    if shot == 5:  # eclipse altar, vortex sky
        for r in range(560, 120, -46):
            d.ellipse([BW // 2 - r, 720 - r, BW // 2 + r, 720 + r],
                      outline=(255, 170, 120, 120), width=10)
        d.ellipse([BW // 2 - 210, 510, BW // 2 + 210, 930], fill=(12, 6, 30, 255))
        d.ellipse([BW // 2 - 210, 510, BW // 2 + 210, 930], outline=(255, 214, 140, 255), width=10)
        chrome_poly(img, [(240, 2060), (1056, 2060), (880, 1760), (416, 1760)])
        d.rectangle([0, 2060, BW, BH], fill=(36, 14, 58, 255))
    if shot == 6:  # ascent: chrome spires below, dawn above
        for px, ph in [(140, 900), (420, 620), (900, 760), (1180, 1020)]:
            chrome_poly(img, [(px - 150, BH), (px, BH - ph), (px + 150, BH)])
        planet(img, BW // 2, 520, 260, (80, 36, 110), (220, 110, 160), (255, 224, 180))
    return img

PLATES = [plate(i) for i in range(SHOTS)]
_yy, _xx = np.mgrid[0:H, 0:W]
VIGNETTE = (1 - 0.34 * (((_xx - W / 2) / (W * 0.72)) ** 2
                        + ((_yy - H / 2) / (H * 0.72)) ** 2)).astype(np.float32)
GRAIN = [np.random.default_rng(50 + i).integers(-7, 8, (H, W)).astype(np.float32)
         for i in range(12)]
VELA = {p: vela(1.0, p) for p in ("stand", "cast")}
VELA_WING = vela(1.0, "cast", wing=1.0)

_PASTE_CACHE = {}
def paste(img, sprite, cx, cy, scale=1.0, flip=False):
    key = (id(sprite), round(scale, 3), flip)
    sp = _PASTE_CACHE.get(key)
    if sp is None:
        sp = sprite.transpose(Image.FLIP_LEFT_RIGHT) if flip else sprite
        if scale != 1.0:
            sp = sp.resize((int(sp.width * scale), int(sp.height * scale)), Image.LANCZOS)
        _PASTE_CACHE[key] = sp
    img.alpha_composite(sp, (int(cx - sp.width / 2), int(cy - sp.height / 2)))

_ORB_CACHE = {}
def orb(scale, t):
    key = (scale, int(t * 4) % 16)
    if key not in _ORB_CACHE:
        _ORB_CACHE[key] = orb_fox(scale, key[1] / 4)
    return _ORB_CACHE[key]

def caption(img, text, y, size=54, colour=(255, 240, 214)):
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(SERIF, size)
    tw = d.textlength(text, font=f)
    while tw > W - 90 and size > 26:
        size -= 4; f = ImageFont.truetype(SERIF, size); tw = d.textlength(text, font=f)
    ImageDraw.Draw(img).text(((W - tw) / 2, y), text, font=f, fill=colour + (255,),
                             stroke_width=3, stroke_fill=(24, 10, 48, 255))

CAPTIONS = ["VELA, KEEPER OF THE NINTH SIGIL", "THE CAUSEWAY OF MOONS",
            "SHE OPENS THE ASTRAL GATE", "ACROSS THE CRYSTAL REACHES",
            "THE STAR-WHALE REMEMBERS HER", "NINE SIGILS, ONE ECLIPSE",
            "HER CLOAK BECOMES THE SKY", "VELA — ASTRAL AGE"]

def frame(t):
    shot = min(SHOTS - 1, int(t / (DUR / SHOTS)))
    local = (t - shot * DUR / SHOTS) / (DUR / SHOTS)     # 0..1 in shot
    plate_img = PLATES[shot]
    zoom = 1.0 + 0.07 * local if shot % 2 == 0 else 1.07 - 0.07 * local
    cw, ch = int(BW / zoom), int(BH / zoom)
    x0 = (BW - cw) // 2 + int(26 * math.sin(local * 3.1 + shot))
    y0 = (BH - ch) // 2 + int(20 * math.cos(local * 2.6 + shot))
    img = plate_img.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS)
    bob = math.sin(t * 1.7) * 12
    if shot == 0:      # opening grab: huge close-up, sigil igniting
        paste(img, VELA["cast"], W // 2 - 40, 1010 + bob, 1.62)
        sigil(img, 838, 430, 120 + 26 * math.sin(t * 2.4), t * 0.7, width=10)
        paste(img, orb(0.85, t), 196, 1560 + math.sin(t * 2.2) * 18)
    elif shot == 1:    # wide: causeway walk toward camera-right
        d = ImageDraw.Draw(img)
        d.polygon([(330, H), (750, H), (590, 1330), (490, 1330)], fill=(120, 140, 220, 255))
        d.line([(540, H), (540, 1330)], fill=(255, 214, 140, 255), width=8)
        paste(img, VELA["stand"], 540, 1040 + bob, 1.04)
        paste(img, orb(0.7, t), 800, 760 + math.sin(t * 2.6) * 22)
    elif shot == 2:    # casting at the gate
        paste(img, VELA["cast"], 430, 1240 + bob, 1.05)
        sigil(img, W // 2 + 90, 700, 270, t * 0.55, width=9)
        sigil(img, W // 2 + 90, 700, 168, -t * 0.8, colour=(150, 235, 255), width=6)
        paste(img, orb(0.75, t), 860, 1420 + math.sin(t * 2.4) * 20)
    elif shot == 3:    # riding a light ribbon between islands
        d = ImageDraw.Draw(img)
        pts = [(x, 1180 + 190 * math.sin(x / 260 + t * 1.4)) for x in range(-40, W + 40, 24)]
        add(img, glow_layer((W, H), lambda dd: dd.line(pts, fill=(255, 205, 130, 255), width=26), 22))
        ImageDraw.Draw(img).line(pts, fill=(255, 246, 220, 255), width=9)
        ry = 1180 + 190 * math.sin(540 / 260 + t * 1.4)
        paste(img, VELA["stand"], 540, ry - 430 + bob, 0.88)
        paste(img, orb(0.8, t), 830, ry - 640 + math.sin(t * 3) * 20)
    elif shot == 4:    # offering the light to the whale
        paste(img, VELA["cast"], 700, 1400 + bob, 1.0)
        sigil(img, 330, 900, 130, t * 0.6, width=8)
        paste(img, orb(0.7, t), 920, 980 + math.sin(t * 2.5) * 20)
    elif shot == 5:    # eclipse ritual, nine sigils orbiting
        paste(img, VELA["cast"], W // 2, 1180 + bob, 1.08)
        for k in range(9):
            a = t * 0.65 + k * 0.698
            sigil(img, W // 2 + 400 * math.cos(a), 980 + 400 * math.sin(a), 62, -t,
                  colour=(255, 205, 130) if k % 2 else (150, 235, 255), width=5, glow=12)
    elif shot == 6:    # transformation / ascent
        paste(img, VELA_WING, W // 2, 1020 + bob - 60 * local, 1.18)
        sigil(img, W // 2 + 330, 360, 128, t * 0.7, width=9)
        paste(img, orb(0.9, t), 800, 1330 + math.sin(t * 2.8) * 24)
    else:              # finale: the remembered traveller, wings lit
        paste(img, VELA_WING, W // 2 - 30, 1040 + bob, 1.34)
        sigil(img, 850, 420, 110 + 20 * math.sin(t * 2.2), t * 0.7, width=9)
        paste(img, orb(0.95, t), 190, 1500 + math.sin(t * 2.3) * 18)
    # foreground crystal silhouettes for depth (bottom corners)
    fg = ImageDraw.Draw(img)
    for bx, bh, bc in [(-30, 330, (24, 16, 62)), (90, 210, (38, 24, 88)),
                       (W + 30, 360, (24, 16, 62)), (W - 110, 220, (44, 28, 96))]:
        fg.polygon([(bx - 95, H), (bx, H - bh), (bx + 95, H)], fill=bc + (255,))
        fg.line([(bx, H - bh), (bx - 95, H)], fill=(255, 190, 230, 200), width=5)
    # drifting sparkles + gentle vignette, every shot alive
    rng = random.Random(int(t * FPS))
    d = ImageDraw.Draw(img)
    for _ in range(42):
        x, y = rng.uniform(0, W), rng.uniform(0, H); r = rng.uniform(2, 5)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 240, 205, 190))
    if local > 0.12:
        caption(img, CAPTIONS[shot], 1668 if shot != 7 else 1608,
                62 if shot in (0, 7) else 50)
    if shot == 7 and local > 0.12:
        caption(img, "ONE MINUTE OF STAR MAGIC", 1706, 40, (170, 230, 255))
    arr = np.asarray(img.convert("RGB")).astype(np.float32)
    arr += GRAIN[int(t * FPS) % len(GRAIN)][..., None]            # film grain
    return Image.fromarray(np.clip(arr * VIGNETTE[..., None], 0, 255).astype(np.uint8))

# ---------- original synth score ----------
def score(path):
    sr, n = 44100, int(DUR * 44100)
    t = np.arange(n) / sr
    out = np.zeros((n, 2))
    chords = [(110.0, 164.81, 261.63, 329.63),   # Am(add9-ish pads)
              (87.31, 174.61, 261.63, 349.23),   # F
              (98.0, 196.0, 293.66, 392.0),      # G
              (110.0, 220.0, 329.63, 440.0)]     # Am up
    for bar in range(8):
        seg = slice(int(bar * 7.5 * sr), int((bar + 1) * 7.5 * sr))
        tt = t[seg] - bar * 7.5
        env = np.minimum(1, tt / 1.6) * np.minimum(1, (7.5 - tt) / 1.8)
        for f in chords[bar % 4]:
            for det, amp in [(1.0, 0.16), (1.003, 0.11), (0.5, 0.10)]:
                wave_ = np.sin(2 * np.pi * f * det * tt) + 0.35 * np.sin(4 * np.pi * f * det * tt)
                out[seg, 0] += amp * env * wave_
                out[seg, 1] += amp * env * np.sin(2 * np.pi * f * det * tt + 0.7)
        # bell arpeggio, pentatonic sparkle
        scale = [440, 523.25, 587.33, 659.25, 783.99, 880]
        rng = random.Random(bar)
        for k in range(15):
            start = int((bar * 7.5 + k * 0.5) * sr); f = scale[rng.randrange(len(scale))]
            ln = int(1.4 * sr); tt2 = np.arange(ln) / sr
            bell = 0.14 * np.exp(-tt2 * 3.2) * (np.sin(2 * np.pi * f * tt2)
                                                + 0.4 * np.sin(2 * np.pi * f * 2.76 * tt2))
            end = min(n, start + ln)
            out[start:end, 0] += bell[:end - start] * 0.8
            out[start:end, 1] += bell[:end - start]
        # soft bass pulse each beat
        for k in range(15):
            start = int((bar * 7.5 + k * 0.5) * sr); ln = int(0.42 * sr)
            tt2 = np.arange(ln) / sr
            pulse = 0.20 * np.exp(-tt2 * 7) * np.sin(2 * np.pi * chords[bar % 4][0] / 2 * tt2)
            end = min(n, start + ln); out[start:end] += pulse[:end - start, None]
    out *= 0.72 / max(1e-6, np.abs(out).max())
    fade = int(1.2 * sr)
    out[:fade] *= np.linspace(0, 1, fade)[:, None]
    out[-fade:] *= np.linspace(1, 0, fade)[:, None]
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes((out * 32767).astype(np.int16).tobytes())

def main():
    os.makedirs(BUILD, exist_ok=True)
    if "--stills" in sys.argv:   # the 8 sampling instants, for self-audit
        for i in range(8):
            frame((i + 0.5) * DUR / 8).save(os.path.join(BUILD, f"audit-{i}.jpg"), quality=90)
        print("stills written"); return
    wav = os.path.join(BUILD, "score.wav"); score(wav)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav,
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "27", "-preset", "medium",
           "-maxrate", "6M", "-bufsize", "12M",
           "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart",
           os.path.join(ROOT, "video.mp4")]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total = int(DUR * FPS)
    for f in range(total):
        proc.stdin.write(frame(f / FPS).tobytes())
        if f % 240 == 0: print(f"frame {f}/{total}", flush=True)
    proc.stdin.close(); proc.wait()
    if proc.returncode: raise SystemExit(f"ffmpeg failed {proc.returncode}")
    # keyframes.jpg exactly as the rules prescribe
    dur = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "csv=p=0", os.path.join(ROOT, "video.mp4")]).decode().strip()
    for i in range(8):
        ts = f"{(i + 0.5) * float(dur) / 8:.3f}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", ts, "-i",
                        os.path.join(ROOT, "video.mp4"), "-frames:v", "1", "-vf",
                        "scale=248:441:force_original_aspect_ratio=decrease,"
                        "pad=248:441:(ow-iw)/2:(oh-ih)/2:black",
                        os.path.join(BUILD, f"still-{i}.png")], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(BUILD, "still-%d.png"),
                    "-vf", "tile=4x2:padding=4:color=black", "-frames:v", "1", "-q:v", "3",
                    os.path.join(ROOT, "keyframes.jpg")], check=True)
    print(os.path.join(ROOT, "video.mp4"))

if __name__ == "__main__":
    main()
