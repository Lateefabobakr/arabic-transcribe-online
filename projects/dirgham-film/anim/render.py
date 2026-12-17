"""Animated Dirgham & Sam: cut-out characters moving over painted sets, timed to the narration.

  python3 anim/render.py [--jobs 4] [--from S --to S] [--still T ...]
Writes out/film.mp4 (picture only; title.py adds the title card, captions and the mix).
"""
import argparse, json, math, subprocess, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import skia

P = Path(__file__).resolve().parent.parent
A = P / "anim"
W, H, FPS = 1920, 1080, 30
T = json.load(open(P / "audio/timing.json"))
S = {s["id"]: s["start"] for s in T["segments"]}
E = {s["id"]: s["end"] for s in T["segments"]}
DUR = 95.04  # length of audio/mix.wav
SAMP = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)


def Wt(i, f):  # a moment inside narration line i
    return S[i] + f * (E[i] - S[i])


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ss(a, b, t):  # smoothstep
    x = clamp((t - a) / (b - a)) if b != a else float(t >= a)
    return x * x * (3 - 2 * x)


def lerp(a, b, k):
    return a + (b - a) * k


# ---------------------------------------------------------------- assets
IMG, META = {}, {}


def load():
    if IMG:
        return
    for k, f in [("forest", "assets/photos/p02.png"), ("grey", "assets/photos/p04.png"), ("cave", "anim/cave_bg.png")]:
        IMG[k] = skia.Image.open(str(P / f))
    META.update(json.load(open(A / "parts/parts.json")))
    for k in META:
        IMG[k] = skia.Image.open(str(A / f"parts/{k}.png"))
    fog = A / "fog.png"
    if not fog.exists():
        from PIL import Image
        from scipy import ndimage
        rng = np.random.default_rng(7)
        n = ndimage.gaussian_filter(rng.random((600, 1200)), 22, mode="wrap")  # wraps so tiles join seamlessly
        n = np.asarray(Image.fromarray(((n - n.min()) / (n.max() - n.min()) * 255).astype(np.uint8)).resize((2400, 1200), Image.BICUBIC), float) / 255
        y = np.linspace(0, 1, 1200)[:, None]
        taper = np.clip(y / 0.35, 0, 1) ** 1.5 * np.clip((1 - y) / 0.15, 0, 1)  # soft top and bottom edges
        a = np.clip((n - 0.3) * 2.2, 0, 1) * 210 * taper
        rgba = np.dstack([np.full_like(a, 205), np.full_like(a, 208), np.full_like(a, 222), a]).astype(np.uint8)
        Image.fromarray(rgba).save(fog)
    IMG["fog"] = skia.Image.open(str(fog))


# ---------------------------------------------------------------- drawing helpers
def color_matrix(sat=1.0, bright=1.0, tint=(1, 1, 1)):
    r, g, b = 0.2126, 0.7152, 0.0722
    m = []
    for row, tt in enumerate(tint):
        coeffs = [(1 - sat) * r, (1 - sat) * g, (1 - sat) * b]
        coeffs[row] += sat
        m += [c * bright * tt for c in coeffs] + [0, 0]
    m += [0, 0, 0, 1, 0]
    return skia.ColorFilters.Matrix(m)


def draw_bg(c, key, cf=None, alpha=1.0):
    p = skia.Paint(Alphaf=alpha)
    if cf:
        p.setColorFilter(cf)
    c.drawImageRect(IMG[key], skia.Rect.MakeWH(W, H), SAMP, p)


def part(c, name, x, y, s, rot=0.0, dx=0.0, dy=0.0, paint=None, flip=False):
    """Draw a part placed relative to its character origin (x, y = feet), scaled s, rotated about its pivot."""
    m = META[name]
    c.save()
    c.translate(x, y)
    c.scale(-s if flip else s, s)
    c.translate(m["x"] + dx, m["y"] + dy)
    if rot:
        c.rotate(rot, m.get("px", m["w"] / 2), m.get("py", m["h"] / 2))
    c.drawImage(IMG[name], 0, 0, SAMP, paint)
    c.restore()


def shadow(c, x, y, w, alpha=0.32):
    p = skia.Paint(Color=skia.ColorSetARGB(int(255 * alpha), 20, 12, 5), AntiAlias=True,
                   MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 14))
    c.drawOval(skia.Rect.MakeXYWH(x - w / 2, y - w * 0.07, w, w * 0.14), p)


def lion(c, x, y, s, t, walk=0.0, phase=0.0, talk=0.0, pose="stand", tint=None):
    shadow(c, x, y + 4, 640 * s)
    paint = skia.Paint(ColorFilter=tint) if tint else None
    breathe = 1 + 0.012 * math.sin(t * 2.4)
    if pose in ("roar", "cheer"):
        name = "lion_roar" if pose == "roar" else "lion_cheer"
        k = 949 / META[name]["h"] * 0.98
        c.save(); c.translate(x, y); c.scale(1, breathe); c.translate(-x, -y)
        part(c, name, x, y, s * k, paint=paint)
        c.restore()
        return
    sw = math.sin(phase)
    bob = -14 * abs(sw) * walk
    liftA = 16 * max(sw, 0) * walk
    liftB = 16 * max(-sw, 0) * walk
    tail = 9 * math.sin(t * 2.6) + 10 * sw * walk
    head = 1.6 * math.sin(t * 1.3) + talk * 4.0 * math.sin(t * 9.0) - 2.0 * walk * abs(sw)
    c.save(); c.translate(x, y); c.scale(1, breathe); c.translate(-x, -y)
    part(c, "lion_tail", x, y + bob, s, rot=tail, paint=paint)
    part(c, "lion_legsB", x, y, s, dy=-liftB / s, dx=4 * liftB / s, paint=paint)
    part(c, "lion_body", x, y + bob, s, rot=1.2 * sw * walk, paint=paint)
    part(c, "lion_legsA", x, y, s, dy=-liftA / s, dx=4 * liftA / s, paint=paint)
    part(c, "lion_head", x, y + bob - talk * 5 * abs(math.sin(t * 9.0)), s, rot=head, paint=paint)
    c.restore()


_SNAKE_IDX = None


def snake(c, x, y, s, t, slither=0.0, talk=0.0, tint=None, flip=False):
    """Mesh-warped snake: the neck sways, and when slithering a wave runs down the body."""
    global _SNAKE_IDX
    shadow(c, x, y + 2, 420 * s, 0.28)
    img, m = IMG["snake"], META["snake"]
    w, h = img.width(), img.height()
    N, M = 10, 28
    pos, tex = [], []
    for j in range(M + 1):
        v = j / M
        sway = (18 + 10 * talk) * (1 - v) ** 1.4 * math.sin(t * 2.2 - v * 2.5)
        wave = slither * 34 * math.sin(v * 9 - t * 11) * (0.35 + 0.65 * v)
        nod = talk * 10 * (1 - v) ** 3 * abs(math.sin(t * 8.5))
        for i in range(N + 1):
            u = i / N
            px = (m["x"] + u * w + sway + wave) * s
            py = (m["y"] + v * h + nod * (1 - v)) * s
            pos.append(skia.Point(x + (-px if flip else px), y + py))
            tex.append(skia.Point(u * w, v * h))
    if _SNAKE_IDX is None:
        idx = []
        for j in range(M):
            for i in range(N):
                a = j * (N + 1) + i
                idx += [a, a + 1, a + N + 1, a + 1, a + N + 2, a + N + 1]
        _SNAKE_IDX = idx
    vert = skia.Vertices(skia.Vertices.kTriangles_VertexMode, pos, tex, None, _SNAKE_IDX)
    p = skia.Paint(Shader=img.makeShader(skia.TileMode.kDecal, skia.TileMode.kDecal, SAMP), AntiAlias=True)
    if tint:
        p.setColorFilter(tint)
    c.drawVertices(vert, p, skia.BlendMode.kModulate)


def monster(c, x, y, s, t, seed, alpha=1.0, stretch=1.0, rot=0.0):
    """A fog monster: wobbling blurred cloud, glowing eyes, little frown."""
    if alpha <= 0.01:
        return
    rng = np.random.default_rng(seed)
    blobs = [(rng.uniform(-70, 70), rng.uniform(-60, 50), rng.uniform(55, 85), rng.uniform(0, 6)) for _ in range(6)]
    c.save(); c.translate(x, y); c.rotate(rot); c.scale(s * stretch, s / math.sqrt(stretch))
    soft = skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 16)
    for k, (bx, by, r, ph) in enumerate(blobs):
        wx = bx + 10 * math.sin(t * 1.7 + ph); wy = by + 8 * math.cos(t * 1.3 + ph)
        shade = 150 + k * 9
        c.drawCircle(wx, wy, r * (1 + 0.06 * math.sin(t * 2 + ph)),
                     skia.Paint(Color=skia.ColorSetARGB(int(150 * alpha), shade, shade + 4, shade + 18),
                                MaskFilter=soft, AntiAlias=True))
    # wispy tail
    for k in range(4):
        c.drawCircle(-20 + 18 * math.sin(t * 2 + k), 70 + k * 28, 40 - k * 8,
                     skia.Paint(Color=skia.ColorSetARGB(int(90 * alpha), 170, 174, 190), MaskFilter=soft))
    eye = 26 + 3 * math.sin(t * 3 + seed)
    blink = 0.15 if (t * 0.7 + seed * 0.37) % 4 < 0.12 else 1.0
    glow = skia.Paint(Color=skia.ColorSetARGB(int(160 * alpha), 255, 220, 90), AntiAlias=True,
                      MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 10))
    for ex in (-30, 30):
        c.drawOval(skia.Rect.MakeXYWH(ex - eye * 0.8, -25 - eye * 0.8 * blink, eye * 1.6, eye * 1.6 * blink), glow)
        c.drawOval(skia.Rect.MakeXYWH(ex - eye / 2, -25 - eye / 2 * blink, eye, eye * blink),
                   skia.Paint(Color=skia.ColorSetARGB(int(255 * alpha), 255, 236, 140), AntiAlias=True))
        c.drawCircle(ex + 3, -24, 6, skia.Paint(Color=skia.ColorSetARGB(int(255 * alpha), 40, 30, 50), AntiAlias=True))
    c.drawOval(skia.Rect.MakeXYWH(-16, 18, 32, 12 + 4 * math.sin(t * 4 + seed)),
               skia.Paint(Color=skia.ColorSetARGB(int(200 * alpha), 55, 50, 70), AntiAlias=True))
    c.restore()


def butterflies(c, t, alpha=1.0, n=6):
    if alpha <= 0.01:
        return
    cols = [(255, 140, 60), (90, 170, 255), (255, 210, 70), (240, 110, 200), (140, 230, 120), (255, 120, 120)]
    for k in range(n):
        x = 300 + k * 270 + 110 * math.sin(t * 0.45 + k * 1.7) + 60 * math.sin(t * 1.1 + k)
        y = 300 + 160 * math.sin(t * 0.38 + k * 2.3) + 40 * math.cos(t * 1.3 + k)
        flap = abs(math.sin(t * 13 + k * 0.9)) * 0.85 + 0.15
        r, g, b = cols[k % len(cols)]
        p = skia.Paint(Color=skia.ColorSetARGB(int(235 * alpha), r, g, b), AntiAlias=True)
        c.save(); c.translate(x, y); c.rotate(15 * math.sin(t * 0.9 + k))
        for side in (-1, 1):
            c.save(); c.scale(side * flap, 1)
            c.drawOval(skia.Rect.MakeXYWH(0, -26, 34, 28), p)
            c.drawOval(skia.Rect.MakeXYWH(0, 0, 24, 20), p)
            c.restore()
        c.drawRect(skia.Rect.MakeXYWH(-2, -18, 4, 34), skia.Paint(Color=skia.ColorSetARGB(int(255 * alpha), 60, 40, 30)))
        c.restore()


def sparkles(c, t, region, alpha=1.0, n=22, seed=3, color=(255, 250, 200)):
    if alpha <= 0.01:
        return
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = region
    glow = skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 5)
    for k in range(n):
        x, y, ph, sp = rng.uniform(x0, x1), rng.uniform(y0, y1), rng.uniform(0, 6.28), rng.uniform(1.5, 3.5)
        tw = max(0.0, math.sin(t * sp + ph)) ** 3
        if tw < 0.05:
            continue
        a = int(255 * alpha * tw)
        c.drawCircle(x, y - 10 * math.sin(t * 0.5 + ph), 3 + 6 * tw,
                     skia.Paint(Color=skia.ColorSetARGB(a, *color), MaskFilter=glow, AntiAlias=True))


def fog(c, t, alpha, speed=40, y=420):
    if alpha <= 0.01:
        return
    img = IMG["fog"]
    off = (t * speed) % img.width()
    p = skia.Paint(Alphaf=clamp(alpha))
    for k in (-1, 0):
        c.drawImageRect(img, skia.Rect.MakeXYWH(off + k * img.width(), y - 150, img.width(), 850), SAMP, p)


def rings(c, x, y, t0, t, alpha=1.0):
    for k in range(4):
        age = t - t0 - k * 0.25
        if age < 0 or age > 1.6:
            continue
        r = 60 + age * 700
        a = int(255 * alpha * (1 - age / 1.6) * 0.8)
        c.drawCircle(x, y, r, skia.Paint(Color=skia.ColorSetARGB(a, 255, 230, 160), Style=skia.Paint.kStroke_Style,
                                         StrokeWidth=14 * (1 - age / 1.6) + 2, AntiAlias=True,
                                         MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 4)))


def camera(c, cx, cy, z, shake=(0, 0)):
    z = max(z, 1.0)
    cx = clamp(cx, W / (2 * z), W - W / (2 * z)); cy = clamp(cy, H / (2 * z), H - H / (2 * z))
    c.translate(W / 2 + shake[0], H / 2 + shake[1]); c.scale(z, z); c.translate(-cx, -cy)


def shake_at(t, t0, dur, amp):
    k = clamp(1 - (t - t0) / dur) if t >= t0 else 0
    return (amp * k * math.sin(t * 57), amp * k * math.cos(t * 43)) if k else (0, 0)


def walk_x(t, t0, t1, x0, x1):
    k = ss(t0, t1, t) if t1 > t0 else 1.0
    moving = 1.0 if t0 < t < t1 else 0.0
    return lerp(x0, x1, k), moving


# ---------------------------------------------------------------- the film
A_END = S[4] - 0.3
B_END = S[8] - 0.3
C_END = S[13] - 0.3
CAVE_MOUTH = (1650, 455)


def frame(c, t):
    c.clear(skia.ColorBLACK)
    c.save()
    if t < A_END:
        scene_a(c, t)
    elif t < B_END:
        scene_b(c, t)
    elif t < C_END:
        scene_c(c, t)
    else:
        scene_d(c, t)
    c.restore()
    # fades and the white flash between the cave and the restored forest
    flash = ss(S[12] + 1.9, C_END, t) if t < C_END else 1 - ss(C_END, C_END + 0.9, t)
    if flash > 0:
        c.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Color=skia.ColorSetARGB(int(255 * flash), 255, 250, 235)))
    black = max(1 - ss(0, 0.8, t), ss(DUR - 1.4, DUR - 0.1, t))
    if black > 0:
        c.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Color=skia.ColorSetARGB(int(255 * black), 0, 0, 0)))


def scene_a(c, t):
    night = ss(S[2], S[2] + 3, t)
    sat = 1 - ss(S[3] + 0.5, S[3] + 3.5, t)
    to_grey = ss(S[3] + 3.6, S[3] + 4.8, t)
    z = lerp(1.0, 1.08, ss(0, S[2], t)) + 0.04 * ss(S[3], A_END, t)
    camera(c, 960, 560, z)
    draw_bg(c, "forest", color_matrix(sat, 1 - 0.42 * night, (1 - 0.1 * night, 1 - 0.05 * night, 1 + 0.12 * night)))
    if to_grey > 0:
        draw_bg(c, "grey", color_matrix(1, 0.75 + 0.25 * to_grey), alpha=to_grey)
    sparkles(c, t, (620, 560, 1000, 980), alpha=1 - night)
    butterflies(c, t, alpha=1 - ss(S[2], S[2] + 2, t))
    fog(c, t, 0.75 * night * (1 - 0.5 * to_grey))
    # three fog monsters rise, swirl round the forest, then dive into the cave
    for k in range(3):
        appear = ss(S[2] + 0.6 + k * 0.5, S[2] + 2.2 + k * 0.5, t)
        if appear <= 0:
            continue
        home = (1250 + k * 230, 620 - k * 60)
        x = home[0] + 40 * math.sin(t * 0.8 + k); y = home[1] + 1100 * (1 - appear) + 25 * math.sin(t * 1.4 + k)
        swirl = ss(S[3], S[3] + 3, t)
        ang = t * 1.6 + k * 2.1
        x = lerp(x, 960 + 380 * math.cos(ang), swirl); y = lerp(y, 520 + 170 * math.sin(ang), swirl)
        dive = ss(S[3] + 3.8 + k * 0.35, S[3] + 6.0 + k * 0.35, t)
        x = lerp(x, CAVE_MOUTH[0], dive); y = lerp(y, CAVE_MOUTH[1], dive)
        monster(c, x, y, 0.9 * (1 - 0.85 * dive), t, seed=k + 1, alpha=appear * (1 - ss(0.85, 1.0, dive)))


def scene_b(c, t):
    # Dirgham walks in, roars; Sam slithers in; they talk; they set off for the cave
    go = Wt(7, 0.6)
    cx = 960 + 190 * ss(S[6], S[6] + 3, t) + 330 * ss(go, B_END + 0.4, t)
    z = 1.0 + 0.06 * ss(S[6], S[6] + 3, t) + 0.1 * ss(go, B_END + 0.4, t)
    roar_t = Wt(4, 0.62)
    camera(c, cx, 560, z, shake_at(t, roar_t, 1.4, 16))
    draw_bg(c, "grey", color_matrix(1, 0.92))
    fog(c, t, 0.35, speed=25, y=520)
    gy = 990
    lx, lw = walk_x(t, S[4], S[4] + 3.6, -380, 640)
    sx, sw_ = walk_x(t, S[5] + 0.2, S[5] + 3.9, 2200, 1080)
    sc = 0.62
    if t > go:
        k = ss(go, B_END + 0.4, t)
        lx = lerp(640, 1560, k); sx = lerp(1080, 1880, k)
        lw = sw_ = 1.0
        gy -= 60 * k; sc -= 0.12 * k
    if t >= S[5]:
        snake(c, sx, gy + 6, sc * 0.95, t, slither=sw_, talk=float(S[7] <= t < go))
    pose = "roar" if roar_t <= t < roar_t + 1.5 else "stand"
    lion(c, lx, gy, sc, t, walk=lw, phase=(lx / 38.0), talk=float(S[6] <= t < E[6]), pose=pose)
    if pose == "roar":
        rings(c, lx + 120, gy - 470, roar_t, t, 0.6)


def scene_c(c, t):
    # into the cave; monsters guard the jar; Sam whispers; the roar; the monsters flee
    roar_t = Wt(11, 0.05)
    flee_t = S[12]
    cx = lerp(700, 980, ss(S[8] - 0.3, S[9], t)) + 60 * ss(S[9], S[10], t)
    z = 1.14 + 0.06 * ss(S[9], S[10], t) - 0.06 * ss(roar_t, roar_t + 1, t)
    camera(c, cx, 610, z, shake_at(t, roar_t, 2.2, 26))
    glow = 0.6 + 0.25 * math.sin(t * 3) + 1.2 * ss(flee_t, flee_t + 2, t)
    draw_bg(c, "cave", color_matrix(1, 0.85 + 0.1 * ss(flee_t, flee_t + 2, t)))
    jar = (1305, 640)
    c.drawCircle(*jar, 90 + 120 * ss(flee_t, C_END, t),
                 skia.Paint(Color=skia.ColorSetARGB(int(clamp(70 * glow, 0, 255)), 255, 200, 255),
                            MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 40), AntiAlias=True))
    fog(c, t, 0.25, speed=18, y=650)
    gy = 1000
    sx, sw_ = walk_x(t, S[8], S[8] + 4.5, -250, 820)
    lx, lw = walk_x(t, S[8] + 0.6, S[8] + 5.6, -620, 430)
    whisper = ss(S[10], S[10] + 1.2, t) * (1 - ss(roar_t - 0.6, roar_t, t))
    sx = lerp(sx, 650, whisper)
    # monsters around the jar
    homes = [(1080, 520), (1520, 500), (1290, 380), (1660, 650)]
    for k, (hx, hy) in enumerate(homes):
        appear = ss(S[9] + 0.3 + k * 0.4, S[9] + 1.8 + k * 0.4, t)
        lean = -40 * ss(S[10], S[10] + 2, t)
        push = 160 * ss(roar_t, roar_t + 1.2, t)
        flee = ss(flee_t + k * 0.2, flee_t + 1.6 + k * 0.2, t)
        x = hx + lean + push + 1400 * flee + 20 * math.sin(t * 1.5 + k)
        y = hy - 700 * flee * (0.5 + 0.2 * k) + 15 * math.cos(t * 1.2 + k)
        stretch = 1 + 0.5 * ss(roar_t, roar_t + 0.4, t) * (1 - ss(roar_t + 1.6, roar_t + 2.6, t))
        monster(c, x, y, 0.72 * (1 - 0.5 * flee), t, seed=k + 11, alpha=appear * (1 - flee), stretch=stretch,
                rot=200 * flee)
    snake(c, sx, gy + 4, 0.56, t, slither=max(sw_, 0.6 * whisper * (t < S[10] + 1.2)),
          talk=float(S[10] + 0.6 <= t < E[10]))
    pose = "roar" if roar_t <= t < roar_t + 3.2 else "stand"
    lion(c, lx, gy, 0.6 * (1 + 0.08 * ss(roar_t, roar_t + 0.3, t) * (pose == "roar")), t, walk=lw,
         phase=lx / 34.0, pose=pose)
    if pose == "roar":
        rings(c, lx + 110, gy - 450, roar_t, t, 1.0)
        rings(c, lx + 110, gy - 450, roar_t + 1.2, t, 0.7)


def scene_d(c, t):
    # colours flow back from the centre; the friends walk on together; a happy roar at the end
    reveal = ss(C_END, S[13] + 3.0, t)
    z = 1.0 + 0.07 * ss(S[15] - 1, DUR, t)
    camera(c, 960, 600, z)
    draw_bg(c, "grey", color_matrix(1, 0.95))
    r = 80 + reveal * 2300
    c.saveLayer(None, None)
    draw_bg(c, "forest")
    mask = skia.GradientShader.MakeRadial(skia.Point(960, 620), r, [skia.ColorBLACK, skia.ColorBLACK, skia.ColorTRANSPARENT],
                                          [0, 0.82, 1.0])
    c.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Shader=mask, BlendMode=skia.BlendMode.kDstIn))
    c.restore()
    sparkles(c, t, (620, 560, 1000, 980), alpha=ss(S[13] + 1, S[13] + 3, t))
    sparkles(c, t, (0, 0, 1920, 1080), alpha=1 - ss(S[13] + 2, S[13] + 4, t), n=40, seed=9, color=(255, 240, 255))
    butterflies(c, t, alpha=ss(S[13] + 1.2, S[13] + 3.5, t))
    gy = 1010
    lx, lw = walk_x(t, S[14], S[14] + 3.8, 520, 900)
    sx, sw_ = walk_x(t, S[14] + 0.2, S[14] + 4.0, 1000, 1400)
    snake(c, sx, gy + 4, 0.6, t, slither=sw_)
    cheer = (S[13] + 0.6 <= t < S[13] + 2.8) or t >= S[15] + 0.2
    lion(c, lx, gy, 0.64, t, walk=lw, phase=lx / 38.0, pose="cheer" if cheer else "stand")


# ---------------------------------------------------------------- rendering
def render_range(args):
    f0, f1, out = args
    load()
    surf = skia.Surface(W, H)
    c = surf.getCanvas()
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "17", "-preset", "medium",
                           "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    for f in range(f0, f1):
        frame(c, f / FPS)
        ff.stdin.write(surf.makeImageSnapshot().tobytes())
    ff.stdin.close()
    assert ff.wait() == 0, f"ffmpeg failed on {out}"
    return out


def still(t, path):
    load()
    surf = skia.Surface(W, H)
    frame(surf.getCanvas(), t)
    from PIL import Image
    a = surf.makeImageSnapshot().toarray()
    Image.fromarray(a[..., [2, 1, 0]]).save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--still", type=float, nargs="*")
    ap.add_argument("--from", dest="t0", type=float, default=0.0)
    ap.add_argument("--to", dest="t1", type=float, default=DUR)
    ap.add_argument("--out", default=str(P / "out/film.mp4"))
    a = ap.parse_args()
    if a.still is not None:
        for t in a.still:
            p = str(A / f"still_{t:06.2f}.png"); still(t, p); print(p)
        return
    tmp = P / "out/tmp_anim"; tmp.mkdir(parents=True, exist_ok=True)
    f0, f1 = int(a.t0 * FPS), int(a.t1 * FPS)
    n = a.jobs * 3
    cuts = [f0 + (f1 - f0) * k // n for k in range(n + 1)]
    parts = [(cuts[k], cuts[k + 1], str(tmp / f"part{k:02d}.mp4")) for k in range(n)]
    with ProcessPoolExecutor(a.jobs) as ex:
        outs = list(ex.map(render_range, parts))
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{o}'\n" for o in outs))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", a.out],
                   check=True)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
