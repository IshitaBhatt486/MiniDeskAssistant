"""Draw the README banner and the repository icon in a hand-drawn ink style.

Everything is drawn procedurally with Pillow: every stroke is a wobbly,
pressure-varying ink line whose wobble is re-rolled every two frames
("line boil"), so the animation feels hand-drawn and slightly chaotic.

Outputs (in media/art/):
  banner.gif / banner.webp   README banner: the robot races a coffee along
                             the desk, its edge sensor slams the brakes, the
                             coffee flies off and a sleepy human catches it.
  icon.gif / icon.webp       Transparent square icon: the robot hops and
                             juggles its coffee, then says "hola!". No table is drawn; the
                             wheels sit on the bottom edge so the icon can be
                             placed on a table drawn separately.

Run from the top of the repository:  python tools/make_readme_art.py
"""

import math
import random
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "media" / "art"
SS = 3  # supersampling factor
INK = (27, 25, 24, 255)
PAPER = (251, 248, 240, 255)
ACCENT = (222, 74, 52, 255)  # the one spot colour, for alarms, the heart and the hola!
FPS = 12


# ---------------------------------------------------------------- ink pen
class Pen:
    """Draws jittered ink strokes. Coordinates are in output pixels."""

    def __init__(self, size, boil, background, k=1.0, origin=(0.0, 0.0)):
        w, h = size
        self.img = Image.new("RGBA", (w * SS, h * SS), background)
        self.d = ImageDraw.Draw(self.img)
        self.boil = boil
        self.k = k
        self.ox, self.oy = origin
        self.n = 0

    def _rng(self):
        self.n += 1
        return random.Random(zlib.crc32(f"{self.n}:{self.boil}".encode()))

    def _px(self, p):
        return ((p[0] * self.k + self.ox) * SS, (p[1] * self.k + self.oy) * SS)

    def _wobble(self, pts, jitter, closed=False, overshoot=True):
        rng = self._rng()
        pts = [tuple(map(float, p)) for p in pts]
        if closed:
            pts = pts + [pts[0]]
        # resample along the path
        out, total = [pts[0]], 0.0
        for a, b in zip(pts, pts[1:]):
            seg = math.dist(a, b)
            steps = max(1, int(seg / 3))
            for i in range(1, steps + 1):
                t = i / steps
                out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            total += seg
        if closed:  # overlap the start a little, like a pen that overshoots
            extra = out[1:max(2, len(out) // 12)]
            out += extra
        # low-frequency sideways wobble
        waves = [(rng.uniform(0.5, 1.0) * jitter, rng.uniform(25, 70), rng.uniform(0, 6.3))
                 for _ in range(2)]
        res, s = [], 0.0
        for i, p in enumerate(out):
            if i:
                s += math.dist(out[i - 1], p)
            a = out[max(0, i - 1)]
            b = out[min(len(out) - 1, i + 1)]
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / ln, dx / ln
            off = sum(A * math.sin(2 * math.pi * s / L + ph) for A, L, ph in waves)
            off += rng.uniform(-0.12, 0.12) * jitter
            res.append((p[0] + nx * off, p[1] + ny * off))
        if overshoot and not closed and len(res) > 2:
            for idx, nb in ((0, 1), (-1, -2)):
                p, q = res[idx], res[nb]
                dx, dy = p[0] - q[0], p[1] - q[1]
                ln = math.hypot(dx, dy) or 1.0
                o = rng.uniform(0.3, 2.2) * jitter
                res[idx] = (p[0] + dx / ln * o, p[1] + dy / ln * o)
        return res, rng

    def stroke(self, pts, w=2.0, jitter=1.0, color=INK, closed=False, fill=None,
               taper=True, overshoot=True):
        pts, rng = self._wobble(pts, jitter, closed, overshoot)
        if fill is not None and len(pts) > 2:
            self.d.polygon([self._px(p) for p in pts], fill=fill)
        n = len(pts)
        f1, ph = rng.uniform(0.05, 0.15), rng.uniform(0, 6.3)
        for i in range(n - 1):
            t = i / max(1, n - 2)
            pressure = 0.55 + 0.45 * math.sin(math.pi * t) if taper else 1.0
            ww = max(0.45, w * pressure * (0.85 + 0.3 * math.sin(i * f1 + ph))) * self.k
            a, b = self._px(pts[i]), self._px(pts[i + 1])
            r = ww * SS / 2
            self.d.line([a, b], fill=color, width=max(1, round(ww * SS)))
            self.d.ellipse([a[0] - r, a[1] - r, a[0] + r, a[1] + r], fill=color)

    def circle(self, c, r, w=2.0, jitter=0.8, color=INK, fill=None, start=None):
        rng = self._rng()
        a0 = rng.uniform(0, 6.28) if start is None else start
        pts = []
        for i in range(29):
            a = a0 + 2 * math.pi * i / 28
            rr = r * (1 + 0.05 * math.sin(3 * a + rng.uniform(0, 0.5)))
            pts.append((c[0] + rr * math.cos(a), c[1] + rr * math.sin(a)))
        if fill is not None:
            self.d.polygon([self._px(p) for p in pts], fill=fill)
        self.stroke(pts + [pts[1], pts[2]], w, jitter, color, taper=False, overshoot=False)

    def dot(self, c, r, color=INK):
        x, y = self._px(c)
        rr = r * self.k * SS
        self.d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=color)

    def poly(self, pts, fill):
        self.d.polygon([self._px(p) for p in pts], fill=fill)

    def result(self, size):
        return self.img.resize(size, Image.LANCZOS)


# ---------------------------------------------------------------- helpers
def lerp(a, b, t):
    return a + (b - a) * t


def clamp(t):
    return max(0.0, min(1.0, t))


def ease(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def seg(f, f0, f1):
    return clamp((f - f0) / float(f1 - f0))


def rot(p, ang, piv=(0, 0)):
    c, s = math.cos(ang), math.sin(ang)
    x, y = p[0] - piv[0], p[1] - piv[1]
    return (piv[0] + x * c - y * s, piv[1] + x * s + y * c)


def dirv(a):
    a = math.radians(a)
    return (math.sin(a), math.cos(a))  # 0 = down, 90 = right, 180 = up


def arc(c, r, a0, a1, n=12):
    return [(c[0] + r * math.cos(math.radians(lerp(a0, a1, i / n))),
             c[1] + r * math.sin(math.radians(lerp(a0, a1, i / n)))) for i in range(n + 1)]


def rrect(x0, y0, x1, y1, r):
    pts = []
    for cx, cy, a in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        pts += arc((cx, cy), r, a, a + 90, 4)
    return pts


# ---------------------------------------------------------------- annotations
def bang(pen, x, y, s=1.0, color=INK):
    pen.stroke([(x - 1 * s, y - 16 * s), (x, y - 2 * s)], 3.6 * s, 0.6, color)
    pen.dot((x + 0.3 * s, y + 4 * s), 2.0 * s, color)


def zee(pen, x, y, s=1.0):
    pen.stroke([(x, y), (x + 7 * s, y), (x, y + 8 * s), (x + 8 * s, y + 7 * s)], 1.6 * s, 0.5)


def note(pen, x, y, s=1.0):
    pen.dot((x, y), 3.2 * s)
    pen.stroke([(x + 3 * s, y), (x + 3.5 * s, y - 16 * s)], 1.6 * s, 0.4, taper=False)
    pen.stroke([(x + 3.5 * s, y - 16 * s), (x + 9 * s, y - 12 * s), (x + 8 * s, y - 7 * s)], 1.5 * s, 0.4)


def sparkle(pen, x, y, s=1.0):
    pen.stroke([(x - 6 * s, y), (x + 6 * s, y)], 1.5 * s, 0.3)
    pen.stroke([(x, y - 6 * s), (x, y + 6 * s)], 1.5 * s, 0.3)


def heart(pen, x, y, s=1.0):
    pts = [(x, y + 7 * s)] + arc((x - 3.5 * s, y - 1 * s), 3.7 * s, 140, 330, 6) \
        + arc((x + 3.5 * s, y - 1 * s), 3.7 * s, 210, 400, 6) + [(x, y + 7 * s)]
    pen.stroke(pts, 1.6 * s, 0.4, ACCENT, fill=ACCENT)


def hola(pen, x, y, s=1.0, slant=-0.12):
    """Hand-lettered "hola!" with its baseline starting at (x, y). Letters are 10 units tall."""
    def g(pts, dx):
        return [(x + (px + dx - py * slant) * s, y + py * s) for px, py in pts]
    w = 1.7
    pen.stroke(g([(0, -10), (0, 0)], 0), w * s, 0.3)                                     # h
    pen.stroke(g([(0, -2.5), (1.5, -5.6), (3.5, -6.1), (5, -4.5), (5.2, 0)], 0), w * s, 0.3)
    pen.stroke(g(arc((3, -3), 3, 200, 560, 10), 7.5), w * s, 0.3, taper=False)          # o
    pen.stroke(g([(1, -10.5), (0.8, -1.2), (2.6, 0)], 15), w * s, 0.3)                   # l
    pen.stroke(g(arc((3, -3), 2.9, -20, 330, 10), 19.5), w * s, 0.3, taper=False)       # a
    pen.stroke(g([(5.9, -6), (5.9, -0.6), (7, 0)], 19.5), w * s, 0.3)
    pen.stroke(g([(1.2, -10.5), (1, -3.2)], 29.5), (w + 0.9) * s, 0.3, ACCENT)          # !
    bx, by = g([(1, 0)], 29.5)[0]
    pen.dot((bx, by), 1.4 * s, ACCENT)


def sweat(pen, x, y, s=1.0):
    pts = [(x, y - 7 * s)] + arc((x, y), 3.5 * s, -30, 210, 8) + [(x, y - 7 * s)]
    pen.stroke(pts, 1.3 * s, 0.3, fill=PAPER)


def puff(pen, x, y, r):
    pen.circle((x, y), r, 1.3, 0.5)


def steam(pen, x, y, f, s=1.0):
    for i, dx in enumerate((-3, 3)):
        ph = f * 0.9 + i * 2
        pen.stroke([(x + dx * s + 2.2 * s * math.sin(ph + j * 1.3), y - j * 4 * s) for j in range(5)],
                   1.2 * s, 0.3)


# ---------------------------------------------------------------- props
def cup(pen, c, ang=0.0, s=1.0, f=0, hot=True):
    """Coffee cup centred at c (the grip point), rotated by ang radians."""
    body = [(-7, -8), (7, -8), (5.5, 8), (-5.5, 8)]
    body = [rot((c[0] + x * s, c[1] + y * s), ang, c) for x, y in body]
    handle = [rot((c[0] + x * s, c[1] + y * s), ang, c) for x, y in arc((7.5, -1), 4.5, -80, 80, 6)]
    pen.stroke(body, 1.8 * s, 0.4, closed=True, fill=PAPER)
    pen.stroke(handle, 1.6 * s, 0.3)
    band = [rot((c[0] + x * s, c[1] + y * s), ang, c) for x, y in ((-6.5, -2), (6.5, -2))]
    pen.stroke(band, 1.0 * s, 0.3)
    if hot and abs(ang) < 0.5:
        top = rot((c[0], c[1] - 10 * s), ang, c)
        steam(pen, top[0], top[1], f, s)


def robot(pen, x, gy, tilt=0.0, pivot=0.0, squash=1.0, bend=0.0, wheel=0.0,
          cup_on=False, cup_lift=0.0, cup_ang=0.0, f=0, s=1.0):
    """Faceless desk robot. (x, gy) is the ground point between its wheels.

    tilt in degrees (+ = nose down, robot faces right), pivot = local x of the
    rotation point on the ground, squash scales the body vertically.
    """
    a = math.radians(tilt)

    def T(p):
        q = (p[0] * s, p[1] * s * (squash if p[1] < -11 else 1.0))
        q = rot(q, a, (pivot * s, 0))
        return (x + q[0], gy + q[1])

    # antenna: springy curve from the roof, ball on top
    base = (8, -58)
    tip = (8 + bend, -82 + abs(bend) * 0.25)
    mid = (8 + bend * 0.2, -70)
    curve = [((1 - t) ** 2 * base[0] + 2 * (1 - t) * t * mid[0] + t * t * tip[0],
              (1 - t) ** 2 * base[1] + 2 * (1 - t) * t * mid[1] + t * t * tip[1]) for t in np.linspace(0, 1, 8)]
    pen.stroke([T(p) for p in curve], 1.8 * s, 0.5)
    pen.circle(T(tip), 4.2 * s, 1.7 * s, 0.4, fill=PAPER)

    # body and blank screen (no face: it acts with its whole body)
    pen.stroke([T(p) for p in rrect(-32, -58, 32, -13, 7)], 2.4 * s, 0.9, closed=True, fill=PAPER)
    pen.stroke([T(p) for p in rrect(-21, -51, 23, -28, 4)], 1.7 * s, 0.6, closed=True)
    pen.stroke([T((10, -47)), T((17, -40))], 1.2 * s, 0.3)  # screen glint
    pen.stroke([T((-26, -21)), T((-12, -21))], 1.2 * s, 0.4)  # vent line
    # sensor nub at the front bottom (the edge sensor)
    pen.stroke([T((32, -17)), T((37, -15)), T((33, -12))], 1.5 * s, 0.3)

    # wheels
    for wx in (-19, 19):
        c = T((wx, -11))
        pen.circle(c, 11 * s, 2.2 * s, 0.6, fill=PAPER)
        for k in range(2):
            ang = wheel + k * math.pi / 2 + a
            dx, dy = math.cos(ang) * 7 * s, math.sin(ang) * 7 * s
            pen.stroke([(c[0] - dx, c[1] - dy), (c[0] + dx, c[1] + dy)], 1.2 * s, 0.3, taper=False)
        pen.dot(c, 1.8 * s)

    if cup_on:
        cc = T((-14, -67 - cup_lift))
        cup(pen, cc, cup_ang + a, s, f)
    return T


def human(pen, hx, fy, P, draw=True):
    """Stick figure standing on the floor at (hx, fy). Faces left. Returns hands."""
    hop, lean = P["hop"], P["lean"]
    hip = (hx, fy - 52 + hop + P["knee"])
    tdir = (math.sin(math.radians(lean)), -math.cos(math.radians(lean)))
    neck = (hip[0] + tdir[0] * 46, hip[1] + tdir[1] * 46)
    sh = (hip[0] + tdir[0] * 40, hip[1] + tdir[1] * 40)
    head = (neck[0] + tdir[0] * 14 + P["hx"], neck[1] + tdir[1] * 14 + P["hy"])
    hands = {}
    for side in ("l", "r"):
        e = (sh[0] + dirv(P[side + "1"])[0] * 23, sh[1] + dirv(P[side + "1"])[1] * 23)
        h = (e[0] + dirv(P[side + "2"])[0] * 21, e[1] + dirv(P[side + "2"])[1] * 21)
        hands[side] = (e, h)
    if not draw:
        return {k: v[1] for k, v in hands.items()}
    feet = [(hx - 12 + P["fx"], fy + min(0, hop)), (hx + 10, fy + min(0, hop))]
    for i, ft in enumerate(feet):
        knee = ((hip[0] + ft[0]) / 2 - P["knee"] * 0.9 - 2, (hip[1] + ft[1]) / 2)
        pen.stroke([hip, knee, ft], 2.4, 0.6)
        pen.stroke([ft, (ft[0] - 7, ft[1] + 0.5)], 2.2, 0.3)
    pen.stroke([hip, neck], 2.6, 0.9)
    pen.circle(head, 12.5, 2.3, 0.6, fill=PAPER)
    for side in ("r", "l"):
        e, h = hands[side]
        pen.stroke([sh, e, h], 2.2, 0.5)
    return {k: v[1] for k, v in hands.items()}


POSES = {
    "slump":   dict(lean=-24, hx=-5, hy=7, l1=-12, l2=-4, r1=4, r2=-2, hop=0, knee=5, fx=0),
    "startle": dict(lean=14, hx=2, hy=-3, l1=-145, l2=-170, r1=150, r2=172, hop=-16, knee=0, fx=-4),
    "catch":   dict(lean=-20, hx=-2, hy=0, l1=-80, l2=-130, r1=-60, r2=-120, hop=0, knee=9, fx=-6),
    "sip":     dict(lean=7, hx=1, hy=-2, l1=-60, l2=-172, r1=48, r2=-55, hop=0, knee=2, fx=0),
    "cheer":   dict(lean=3, hx=0, hy=-3, l1=-60, l2=-172, r1=165, r2=178, hop=-9, knee=0, fx=0),
}


def blend(a, b, t):
    t = ease(t)
    return {k: lerp(POSES[a][k], POSES[b][k], t) for k in POSES[a]}


# ---------------------------------------------------------------- banner
W, H = 720, 300
DESK_Y, EDGE_X, FLOOR_Y, HUMAN_X = 196, 468, 286, 588
STOP_X = EDGE_X - 37
N_BANNER = 54


def human_pose(f):
    if f < 15:
        P = dict(POSES["slump"])
        P["hy"] += 1.5 * math.sin(f * 0.5)  # sleepy breathing
        return P
    if f < 20:
        return blend("slump", "startle", seg(f, 15, 19))
    if f < 27:
        return blend("startle", "catch", seg(f, 20, 25))
    if f < 30:
        P = dict(POSES["catch"])
        if f == 27:
            P["knee"] += 6  # the catch knocks them down a bit
        return P
    if f < 41:
        return blend("catch", "sip", seg(f, 30, 34))
    P = blend("sip", "cheer", seg(f, 41, 44))
    P["hop"] = -9 * abs(math.sin((f - 41) * 0.55))
    return P


CATCH_F = 27


def banner_frame(f):
    pen = Pen((W, H), f // 2, PAPER)

    # ----- set: desk, lamp, floor
    pen.stroke([(-10, DESK_Y), (EDGE_X, DESK_Y + 0.5)], 2.6, 1.0)
    pen.stroke([(-10, DESK_Y + 9), (EDGE_X, DESK_Y + 9)], 2.0, 0.8)
    pen.stroke([(EDGE_X, DESK_Y + 0.5), (EDGE_X + 0.5, DESK_Y + 9)], 2.2, 0.3)
    pen.stroke([(EDGE_X - 16, DESK_Y + 9), (EDGE_X - 18, FLOOR_Y + 2)], 2.4, 0.9)
    pen.stroke([(EDGE_X - 8, DESK_Y + 9), (EDGE_X - 9, FLOOR_Y + 1)], 1.6, 0.7)
    for i in range(5):  # hatching under the desk top
        xh = EDGE_X - 60 - i * 9
        pen.stroke([(xh, DESK_Y + 13), (xh - 7, DESK_Y + 20)], 1.0, 0.3)
    pen.stroke([(EDGE_X - 60, FLOOR_Y + 1), (W + 10, FLOOR_Y)], 2.0, 1.0)
    # desk lamp, slouching over the desk like everyone else
    pen.stroke([(28, DESK_Y), (68, DESK_Y)] + arc((48, DESK_Y), 20, 0, -180, 6)[1:], 2.0, 0.5, closed=True, fill=PAPER)
    pen.stroke([(48, DESK_Y - 20), (66, DESK_Y - 78), (104, DESK_Y - 96)], 2.2, 0.7)
    pen.circle((66, DESK_Y - 78), 3.5, 1.6, 0.3, fill=PAPER)
    shade = [(100, DESK_Y - 104), (126, DESK_Y - 86), (112, DESK_Y - 70), (98, DESK_Y - 84)]
    pen.stroke(shade, 2.2, 0.6, closed=True, fill=PAPER)
    for i in range(3):  # light rays
        pen.stroke([(114 + i * 6, DESK_Y - 66 + i * 3), (124 + i * 9, DESK_Y - 46 + i * 6)], 1.0, 0.4)

    # ----- robot motion
    if f < 14:
        t = f / 13.0
        rx = lerp(-90, STOP_X, t ** 1.15)
        tilt, pivot = -4 + math.sin(f * 1.7) * 1.5, -19  # wheelie-ish lean back while racing
        bend = -12 + math.sin(f * 1.3) * 3
        wheel = f * 1.9
    else:
        rx = STOP_X
        wheel = 13 * 1.9
        g = f - 14
        if f < 24:
            tilt = 24 * math.exp(-g / 2.6) * math.cos(g * 1.15)  # nose-dive, rock back, settle
            pivot = 19 if tilt > 0 else -19
        elif f >= 30:
            tilt = 7 * math.sin((f - 30) * 1.05) * (1 if f < 52 else 0)  # victory wiggle
            pivot = 19 if tilt > 0 else -19
        else:
            tilt, pivot = 0.0, 0.0
        bend = 16 * math.exp(-g / 4.0) * math.cos(g * 1.4)
        if f >= 30:
            bend += 6 * math.sin((f - 30) * 1.05 + 1)
    squash = 1.0
    if f in (14, 15):
        squash = 0.88
    if 30 <= f < 52 and (f - 30) % 6 == 3:
        squash = 0.9

    cup_on = f <= 14
    T = robot(pen, rx, DESK_Y, tilt, pivot, squash, bend, wheel,
              cup_on=cup_on, cup_lift=(3 if f % 4 < 2 else 0) if f < 14 else 4,
              cup_ang=math.radians(-bend * 1.2), f=f)

    # speed lines and dust while racing
    if 2 <= f < 14:
        for i, (yy, ln) in enumerate(((-48, 60), (-32, 80), (-16, 45))):
            x0 = rx - 44 - i * 7
            pen.stroke([(x0 - ln, DESK_Y + yy), (x0, DESK_Y + yy)], 1.4, 0.5)
        puff(pen, rx - 36 - (f % 3) * 6, DESK_Y - 5, 4 + (f % 3))
    # braking: smoke puffs, edge-sensor pings, alarm
    if 14 <= f < 21:
        g = f - 14
        for i in range(3):
            puff(pen, rx - 28 - i * 11 - g * 3, DESK_Y - 4 - i * 3 - g, 3 + i + g * 0.8)
        for r in (7, 13, 19):
            rr = r + g * 2
            pen.stroke(arc((EDGE_X + 3, DESK_Y + 6), rr, 40, 140, 6), 1.2, 0.3, ACCENT)
    if 14 <= f < 22:
        sc = 1.4 if f == 14 else 1.0
        bang(pen, rx + 8, DESK_Y - 112, sc, ACCENT)
        bang(pen, rx + 22, DESK_Y - 106, sc * 0.75, ACCENT)
    if 19 <= f < 30:
        sweat(pen, rx - 38, DESK_Y - 62 + (f - 19) * 1.5, 1.0)

    # ----- human
    P = human_pose(f)
    hands = human(pen, HUMAN_X, FLOOR_Y, P)

    if f < 15:
        for i in range(3):
            ph = (f * 0.08 + i / 3.0) % 1.0
            zee(pen, HUMAN_X + 2 + ph * 26, FLOOR_Y - 150 - ph * 40, 0.7 + ph * 0.6)
    if 16 <= f < 23:
        bang(pen, HUMAN_X + 18, FLOOR_Y - 182, 1.2)

    # ----- cup flight
    catch_hand = human(pen, HUMAN_X, FLOOR_Y, POSES["catch"], draw=False)["l"]
    if 15 <= f < CATCH_F:
        t = (f - 15) / float(CATCH_F - 15)
        start = (STOP_X - 14, DESK_Y - 71)
        cx = lerp(start[0], catch_hand[0], t)
        cy = lerp(start[1], catch_hand[1], t) - 120 * 4 * t * (1 - t)
        ang = -2 * math.pi * ease(t) * 1.0
        cup(pen, (cx, cy), ang, 1.25, f, hot=False)
        # spin lines trailing the cup
        for k in (1, 2):
            tt = max(0.0, t - 0.07 * k)
            px = lerp(start[0], catch_hand[0], tt)
            py = lerp(start[1], catch_hand[1], tt) - 120 * 4 * tt * (1 - tt)
            pen.stroke(arc((px, py), 12 - k * 2, 200, 320, 5), 1.1, 0.3)
        # coffee droplets
        if t > 0.25:
            for k in range(2):
                pen.dot((cx - 12 - k * 9, cy + 6 + k * 7 + t * 6), 1.6 - k * 0.4)
    elif f >= CATCH_F:
        hand = hands["l"]
        tilt_c = 0.0
        if f >= 31 and f < 41:
            tilt_c = 0.55  # tipping it to drink
        cup(pen, hand, tilt_c, 1.25, f, hot=tilt_c == 0)
        if f in (CATCH_F, CATCH_F + 1):  # catch impact burst
            for k in range(7):
                a = math.radians(-160 + k * 30)
                pen.stroke([(hand[0] + math.cos(a) * 15, hand[1] + math.sin(a) * 15),
                            (hand[0] + math.cos(a) * 25, hand[1] + math.sin(a) * 25)], 1.4, 0.3)
        if 31 <= f < 41:
            hd = (HUMAN_X + 6, FLOOR_Y - 168)
            pen.stroke(arc(hd, 20 + (f % 2) * 2, -140, -40, 6), 1.2, 0.4)  # "ahhh" lines
            pen.stroke(arc(hd, 27 + (f % 2) * 2, -130, -50, 6), 1.0, 0.4)
        if f >= 35:
            for i, (sx, sy) in enumerate(((-28, -175), (30, -160), (34, -120))):
                if (f + i) % 3 != 0:
                    sparkle(pen, HUMAN_X + sx, FLOOR_Y + sy, 0.8 + 0.3 * ((f + i) % 2))
        if f >= 41:
            heart(pen, HUMAN_X + 28 + (f - 41) * 1.0, FLOOR_Y - 195 - (f - 41) * 2.2, 1.0)

    # ----- robot celebrates
    if f >= 30:
        for i in range(2):
            ph = ((f - 30) * 0.06 + i * 0.5) % 1.0
            note(pen, rx - 30 + ph * 14 - i * 16, DESK_Y - 95 - ph * 60, 0.8 + 0.2 * i)
        side = 1 if tilt > 0 else -1
        if abs(tilt) > 3:
            ax = rx + side * 40
            pen.stroke(arc((ax, DESK_Y - 40), 18, -60 if side > 0 else 240, 0 if side > 0 else 180, 4), 1.2, 0.4)

    return pen.result((W, H)).convert("RGB")


# ---------------------------------------------------------------- icon
IW = 256
N_ICON = 24


def icon_frame(f):
    k = 2.05
    pen = Pen((IW, IW), f // 2, (0, 0, 0, 0), k=k, origin=(IW / 2 / 1.0, IW - 2))
    t = f / N_ICON
    ph = 2 * math.pi * t
    # hop: crouch (0-3) -> air (4-13) -> land squash (14-16) -> wiggle
    hop, squash, tilt, pivot = 0.0, 1.0, 0.0, 0.0
    if f < 4:
        squash = 1 - 0.12 * math.sin(math.pi * f / 4)
    elif f < 14:
        u = (f - 4) / 10
        hop = -12 * 4 * u * (1 - u)
        squash = 1.06
        tilt = -6 * math.sin(math.pi * u)
    elif f < 17:
        squash = 0.86 + 0.05 * (f - 14)
    else:
        tilt = 5 * math.sin((f - 17) * 1.2) * (24 - f) / 7
        pivot = 19 if tilt > 0 else -19
    bend = 9 * math.sin(ph * 2 + 1)
    # the cup flies a bit higher than the robot and lands back late
    lift = 0.0
    if 4 <= f < 17:
        u = (f - 4) / 13
        lift = 12 * 4 * u * (1 - u)
    cup_ang = 0.35 * math.sin(ph * 2) if 4 <= f < 17 else 0.0
    robot(pen, 0, hop, tilt, pivot, squash, bend, -ph, cup_on=True,
          cup_lift=lift, cup_ang=cup_ang, f=f)
    # annotations around it (kept inside the square)
    if 4 <= f < 14:
        for side in (-1, 1):
            pen.stroke([(side * 30, 2), (side * 40, 6)], 1.3, 0.3)
    if 14 <= f < 18:
        for side in (-1, 1):
            for j in range(2):
                pen.stroke([(side * (34 + j * 6), -3 - j * 5), (side * (44 + j * 7), -7 - j * 7)], 1.3, 0.3)
    if f >= 15:  # pops in big on landing, then settles and bobs
        sc = 1.15 if f == 15 else 1.0
        hola(pen, 12, -96 + 1.5 * math.sin(f * 0.9), sc)
        if f in (15, 16):
            for i in range(3):  # pop lines
                a = math.radians(-150 + i * 40)
                pen.stroke([(6 + math.cos(a) * 3, -104 + math.sin(a) * 3),
                            (6 + math.cos(a) * 8, -104 + math.sin(a) * 8)], 1.2, 0.3)
    if 6 <= f < 15:
        sparkle(pen, -40, -88, 0.7)
    return pen.result((IW, IW))


# ---------------------------------------------------------------- saving
def save_gif_rgb(frames, path, durations):
    pal = [f.quantize(colors=64, method=Image.MEDIANCUT, dither=Image.NONE) for f in frames]
    pal[0].save(path, save_all=True, append_images=pal[1:], duration=durations, loop=0,
                optimize=True, disposal=1)


def save_gif_alpha(frames, path, durations):
    out = []
    for im in frames:
        a = np.array(im)
        mask = a[..., 3] >= 110
        rgb = Image.fromarray(a[..., :3])
        q = rgb.quantize(colors=63, method=Image.MEDIANCUT, dither=Image.NONE)
        idx = np.array(q).astype(np.uint8) + 1
        idx[~mask] = 0
        p = Image.fromarray(idx, "P")
        palette = [255, 0, 255] + q.getpalette()[:63 * 3]
        p.putpalette(palette + [0] * (768 - len(palette)))
        p.info["transparency"] = 0
        out.append(p)
    out[0].save(path, save_all=True, append_images=out[1:], duration=durations, loop=0,
                transparency=0, disposal=2, optimize=False)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    step = round(1000 / FPS)

    frames = [banner_frame(f) for f in range(N_BANNER)]
    dur = [step] * N_BANNER
    dur[13] = step * 2      # a beat of full speed before the brakes
    dur[CATCH_F] = step * 3  # hold on the catch
    dur[-1] = 1400          # hold before the loop restarts
    save_gif_rgb(frames, OUT / "banner.gif", dur)
    frames[0].save(OUT / "banner.webp", save_all=True, append_images=frames[1:], duration=dur,
                   loop=0, quality=80, method=6)

    icons = [icon_frame(f) for f in range(N_ICON)]
    idur = [step] * N_ICON
    idur[-1] = step * 4
    save_gif_alpha(icons, OUT / "icon.gif", idur)
    icons[0].save(OUT / "icon.webp", save_all=True, append_images=icons[1:], duration=idur,
                  loop=0, lossless=True, method=6)
    for p in sorted(OUT.iterdir()):
        print(f"{p.name:14s} {p.stat().st_size / 1024:7.1f} KB")


if __name__ == "__main__":
    main()
