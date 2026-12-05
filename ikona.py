# -*- coding: utf-8 -*-
"""Ikona programu: piksel-artowy blok trawy (izometria) na ciemnym tle + plakietka „1.8”."""
import os, random
from PIL import Image, ImageDraw, ImageFilter, ImageFont

GRASS = ['#5cbf3a', '#53b133', '#67c943', '#4aa52e', '#71d24c', '#5fb83b']
DIRT = ['#8b5a33', '#7c4e2b', '#966238', '#6e4425', '#a06b3e', '#835530']

def _shade(hexc, k):
    r, g, b = int(hexc[1:3], 16), int(hexc[3:5], 16), int(hexc[5:7], 16)
    return (max(0, min(255, int(r * k))), max(0, min(255, int(g * k))), max(0, min(255, int(b * k))), 255)

def _face(d, o, ux, uy, vx, vy, n, colfn, k):
    for i in range(n):
        for j in range(n):
            u0, u1, v0, v1 = i / n, (i + 1) / n, j / n, (j + 1) / n
            pts = [(o[0] + u * ux + v * vx, o[1] + u * uy + v * vy) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
            c = _shade(colfn(i, j), k)
            d.polygon(pts, fill=c, outline=c)

def draw_block(d, cx, top, w, n=8, seed=11, outline=True):
    """Izometryczny blok trawy. cx,top - górny wierzchołek; w - połowa szerokości."""
    rnd = random.Random(seed)
    h = w * 0.575; dep = w * 1.12
    cols = {}
    def top_c(i, j):
        return cols.setdefault(('t', i, j), rnd.choice(GRASS))
    drip = [rnd.random() < 0.55 for _ in range(n)]
    def side_c(face):
        def f(i, j):
            if j < 2 or (j == 2 and drip[(i * 3 + (1 if face == 'r' else 0)) % n]): return cols.setdefault((face, i, j), rnd.choice(GRASS))
            return cols.setdefault((face, i, j), rnd.choice(DIRT))
        return f
    A = (cx, top); B = (cx + w, top + h); C = (cx, top + 2 * h); D = (cx - w, top + h)
    _face(d, A, B[0] - A[0], B[1] - A[1], D[0] - A[0], D[1] - A[1], n, top_c, 1.06)
    _face(d, D, C[0] - D[0], C[1] - D[1], 0, dep, n, side_c('l'), 0.92)
    _face(d, C, B[0] - C[0], B[1] - C[1], 0, dep, n, side_c('r'), 0.70)
    if outline:
        lw = max(1, int(w * 0.035))
        d.line([D, A, B], fill=(255, 255, 255, 70), width=lw)
        d.line([D, C, B], fill=(255, 255, 255, 40), width=lw)
        d.line([C, (C[0], C[1] + dep)], fill=(0, 0, 0, 60), width=lw)

def _font(px):
    for f in ('segoeuib.ttf', 'arialbd.ttf', 'seguisb.ttf'):
        try: return ImageFont.truetype(f, px)
        except Exception: pass
    return ImageFont.load_default()

def render(size=256, badge=False, bg=True, ss=4):
    S = size * ss
    img = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    if bg:
        grad = Image.new('RGBA', (S, S))
        gd = ImageDraw.Draw(grad)
        for y in range(S):
            t = y / S
            c = (int(0x22 + (0x10 - 0x22) * t), int(0x29 + (0x13 - 0x29) * t), int(0x35 + (0x19 - 0x35) * t), 255)
            gd.line([(0, y), (S, y)], fill=c)
        mask = Image.new('L', (S, S), 0)
        r = int(S * 0.22)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], r, fill=255)
        img.paste(grad, (0, 0), mask)
        glow = Image.new('RGBA', (S, S), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([S * 0.18, S * 0.16, S * 0.82, S * 0.8], fill=(62, 207, 142, 70))
        glow = glow.filter(ImageFilter.GaussianBlur(S * 0.09))
        img = Image.alpha_composite(img, Image.composite(glow, Image.new('RGBA', (S, S)), mask))
        ImageDraw.Draw(img).rounded_rectangle([2, 2, S - 3, S - 3], r, outline=(255, 255, 255, 28), width=max(2, S // 128))
    d = ImageDraw.Draw(img)
    big = not bg or size <= 24
    w = S * (0.40 if big else (0.33 if badge else 0.355))
    cx = S * 0.5; top = S * (0.08 if big else (0.13 if badge else 0.115))
    sh = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([cx - w * 1.05, top + w * 2.25, cx + w * 1.05, top + w * 2.6], fill=(0, 0, 0, 110))
    img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(S * 0.02)))
    d = ImageDraw.Draw(img)
    draw_block(d, cx, top, w, n=8 if size >= 32 else 6, outline=size >= 32)
    if badge and bg and size >= 32:
        br = S * 0.2; bx, by = S * 0.76, S * 0.76
        d.ellipse([bx - br - S * 0.025, by - br - S * 0.025, bx + br + S * 0.025, by + br + S * 0.025], fill=(14, 16, 20, 255))
        d.ellipse([bx - br, by - br, bx + br, by + br], fill=(62, 207, 142, 255))
        if size >= 48:
            f = _font(int(br * 0.95)); txt = "1.8"
            tb = d.textbbox((0, 0), txt, font=f)
            d.text((bx - (tb[0] + tb[2]) / 2, by - (tb[1] + tb[3]) / 2), txt, font=f, fill=(8, 20, 14, 255))
        else:
            a = br * 0.5
            d.polygon([(bx - a, by - a * 0.4), (bx + a, by - a * 0.4), (bx, by + a * 0.8)], fill=(8, 20, 14, 255))
    return img.resize((size, size), Image.LANCZOS)

def ensure_ico(path):
    """Tworzy plik .ico (16–256 px, małe rozmiary rysowane osobno), jeśli go brak."""
    if os.path.isfile(path) and os.path.getsize(path) > 1000: return path
    sizes = [256, 128, 64, 48, 32, 24, 16]
    imgs = [render(s) for s in sizes]
    imgs[0].save(path, format='ICO', sizes=[(s, s) for s in sizes], append_images=imgs[1:])
    return path

if __name__ == '__main__':
    here = os.path.dirname(os.path.abspath(__file__))
    p = os.path.join(here, 'konwerter.ico')
    if os.path.exists(p): os.remove(p)
    ensure_ico(p); print(p)
