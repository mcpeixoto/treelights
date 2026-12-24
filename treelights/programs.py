"""All light programs. Each is a function p(c) or class with __call__(c) returning (N, 3) colours, 0..1.
c is the Scene: c.t seconds, c.dt step, c.P positions (z up, tree 0..1 tall, trunk at 0,0), c.u/c.v front coordinates.
Add one: write a function here and list it in PROGRAMS at the bottom."""

import json, pathlib
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

TAU = 2 * np.pi
N = 600


def hsv(h, s=1.0, v=1.0):
    h, s, v = np.broadcast_arrays(np.asarray(h, float) % 1, np.asarray(s, float), np.asarray(v, float))
    k = (np.array([5, 3, 1]) + h[..., None] * 6) % 6
    return v[..., None] * (1 - s[..., None] * np.clip(np.minimum(k, 4 - k), 0, 1))


def glow(d, w):
    return np.exp(-((d / w) ** 2))


def mix(a, b, m):
    m = np.asarray(m)[..., None]
    return np.asarray(a, float) * (1 - m) + np.asarray(b, float) * m


def noise(P, t, seed=0):
    """Smooth moving 3D noise, about -1..1."""
    g = np.random.default_rng(seed)
    o = np.zeros(len(P))
    for i in range(5):
        d = g.normal(size=3)
        o += np.sin(P @ (d * (3 + 2.2 * i)) + t * g.uniform(0.5, 1.6) + g.uniform(0, TAU)) / (1 + 0.5 * i)
    return o / 2.1


BANDS = 12


class Sound:
    """Turns the raw loudness of 12 pitch bands (0..1, low to high) into levels that suit any volume, plus a beat."""

    def __init__(self):
        self.raw = np.zeros(BANDS)
        self.lo = np.full(BANDS, 0.3)
        self.hi = np.full(BANDS, 0.45)
        self.bands = np.zeros(BANDS)
        self.fresh = False
        self.clock = 0.0
        self.heard = -9.0
        self.loud = -9.0
        self.avg = 0.0
        self.last = -9.0
        self.beat = 0.0
        self.count = 0

    def feed(self, a):
        self.raw = np.asarray(a, float)
        self.fresh = True

    def step(self, dt):
        self.clock += dt
        if self.fresh:
            a = self.raw
            self.heard = self.clock
            self.lo = np.minimum(self.lo + 0.012 * dt, a)
            self.hi = np.maximum(self.hi - 0.03 * dt, a)
            low = a[:3].mean()
            if float((a - self.lo).max()) > 0.05:
                self.loud = self.clock
            if low > self.avg + 0.035 and self.clock - self.last > 0.24 and self.active:
                self.beat = 1.0
                self.count += 1
                self.last = self.clock
            self.avg += (low - self.avg) * 0.22
            self.fresh = False
        elif self.clock - self.heard > 0.6:
            self.raw = np.minimum(self.raw, self.lo)
        self.bands = np.maximum(
            np.clip((self.raw - self.lo) / np.maximum(self.hi - self.lo, 0.14), 0, 1) ** 1.4,
            self.bands * np.exp(-dt * 6),
        )
        self.beat *= np.exp(-dt * 5)

    @property
    def active(self):
        """True while there is something to hear, bridging the quiet between two beats."""
        return self.clock - self.loud < 1.5

    @property
    def bass(self):
        return float(self.bands[:3].mean())

    @property
    def mid(self):
        return float(self.bands[4:8].mean())

    @property
    def high(self):
        return float(self.bands[9:].mean())


class Scene:
    def __init__(self, m):
        self.P = np.array(m["pos"])
        self.off = np.zeros(N, bool)
        self.off[m["off_tree"]] = True
        self.guess = np.zeros(N, bool)
        self.guess[m["guess"]] = True
        self.on = ~self.off
        self.x, self.y, self.z = self.P.T
        self.ang = np.arctan2(self.y, self.x)
        self.r = np.hypot(self.x, self.y)
        self.half = np.clip(0.345 - 0.24 * self.z, 0.1, None)
        self.rnd = np.random.default_rng(1).random((N, 4))
        D = np.linalg.norm(self.P[:, None] - self.P[None], axis=2)
        np.fill_diagonal(D, 9)
        D[:, self.off] = 9
        self.near = np.argsort(D, 1)[:, :7]
        self.t = 0.0
        self.dt = 0.03
        self.color = np.array([1.0, 0.1, 0.1])
        self.text = "HELLO"
        self.person = None
        self.sound = Sound()
        self.front = 0.0
        self.set_front(0.0)

    def set_front(self, a):
        """a: which way the audience stands, in radians around the trunk. u is -1..1 left to right, v is height."""
        self.front = a
        self.side = self.x * np.cos(a) + self.y * np.sin(a)
        depth = -self.x * np.sin(a) + self.y * np.cos(a)
        self.u = self.side / self.half
        self.v = self.z
        self.face = self.on & (depth < 0.06)


def around(c):
    return (c.ang - c.front + 1.5 * np.pi) % TAU - np.pi


def soft(c, m):
    return np.clip(m, 0, 1) * c.face


# ---- 3D showpieces
def vortex(c):
    return hsv(
        c.ang / TAU + c.z * 1.6 - c.t * 0.3, 1, 0.35 + 0.65 * np.clip(np.sin(c.ang * 2 + c.z * 14 - c.t * 3), 0, 1)
    )


def slicer(c):
    a = c.t * 0.45
    n = np.array([np.cos(a) * np.sin(a * 0.7), np.sin(a) * np.sin(a * 0.7), np.cos(a * 0.7)])
    d = (c.P - [0, 0, 0.5]) @ n
    return hsv(c.t * 0.06, 1, glow(d - 0.5 * np.sin(c.t * 1.3), 0.075)) + hsv(c.t * 0.06 + 0.5, 1, 0.05)


def pulse(c):
    d = np.linalg.norm(c.P - [0, 0, 0.45], axis=1)
    return hsv(d * 1.1 - c.t * 0.15, 1, np.clip(np.sin(d * 16 - c.t * 4), 0, 1) ** 2)


def lighthouse(c):
    d = np.abs((c.ang - c.t * 1.8 + np.pi) % np.pi - np.pi / 2)
    return hsv(np.where((c.ang - c.t * 1.8) % TAU < np.pi, 0.55, 0.08), 0.75, glow(np.pi / 2 - d, 0.42)) + [0, 0, 0.035]


def helix(c):
    o = np.zeros((N, 3))
    for k in (0, 1):
        d = np.abs((c.ang - c.z * 9 + c.t * 1.5 + k * np.pi + np.pi) % TAU - np.pi)
        o += hsv(0.58 if k else 0.93, 0.95, glow(d, 0.5))
    return o + np.array([0.9, 0.8, 0.3]) * (glow((c.z * 7 + c.t * 0.4) % 1 - 0.5, 0.1) * 0.25)[:, None]


def planets(c):
    o = np.ones((N, 3)) * [0.0, 0.0, 0.03]
    o += np.array([1, 0.6, 0.08]) * glow(np.linalg.norm(c.P - [0, 0, 0.5], axis=1), 0.17)[:, None]
    for h, R, w, tilt, s in (
        (0.55, 0.24, 1.7, 0.35, 0.11),
        (0.0, 0.3, -1.1, -0.5, 0.1),
        (0.33, 0.2, 2.3, 0.9, 0.09),
        (0.8, 0.27, 0.8, -0.2, 0.12),
    ):
        a = c.t * w
        z = 0.5 + np.sin(a + tilt) * tilt * 0.6
        o += hsv(h, 0.9, glow(np.linalg.norm(c.P - [R * np.cos(a), R * np.sin(a), z], axis=1), s * 1.25))
    return o


def cube(c):
    a, b = c.t * 0.7, c.t * 0.43
    R = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]]) @ np.array(
        [[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]]
    )
    q = (c.P - [0, 0, 0.42]) @ R
    k = np.abs(q).argmax(1)
    f = np.abs(q).max(1)
    s = q[np.arange(N), k] > 0
    return hsv((k * 2 + s) / 6.0, 1, 0.08 + 0.92 * (f < 0.16 + 0.1 * np.sin(c.t * 1.1) + 0.06))


class Bodies:
    """Shared base for programs made of moving glowing points."""

    def __init__(self):
        self.b = []
        self.next = 0.0

    def paint(self, c, o):
        for q in self.b:
            o += np.asarray(q["c"]) * (glow(np.linalg.norm(c.P - q["p"], axis=1), q["s"]) * q.get("l", 1))[:, None]
        return o


class Fireworks(Bodies):
    def __call__(self, c):
        g = np.random.default_rng(int(c.t * 1000) % 2**31)
        if c.t > self.next:
            self.next = c.t + g.uniform(0.5, 1.1)
            self.b.append(
                {
                    "p": np.array([*g.uniform(-0.1, 0.1, 2), -0.05]),
                    "v": np.array([0, 0, g.uniform(0.95, 1.25)]),
                    "c": [1, 0.8, 0.4],
                    "s": 0.08,
                    "k": "r",
                    "l": 1.5,
                    "top": g.uniform(0.45, 0.85),
                    "h": g.random(),
                }
            )
        new = []
        for q in self.b:
            q["p"] = q["p"] + q["v"] * c.dt
            q["v"] = q["v"] * (1 - 0.9 * c.dt) + [0, 0, -0.35 * c.dt]
            if q["k"] == "r" and q["p"][2] > q["top"]:
                D = g.normal(size=(16, 3))
                D /= np.linalg.norm(D, axis=1)[:, None]
                new += [
                    {
                        "p": q["p"].copy(),
                        "v": d * g.uniform(0.45, 0.6),
                        "c": hsv(q["h"] + g.uniform(-0.05, 0.05)),
                        "s": 0.09,
                        "k": "s",
                        "l": 1.7,
                    }
                    for d in D
                ]
            elif q["k"] == "s":
                q["l"] -= 1.0 * c.dt
                q["l"] > 0 and new.append(q)
            else:
                new.append(q)
        self.b = new[-160:]
        return self.paint(c, np.zeros((N, 3)) + [0.004, 0, 0.018])


class Balls(Bodies):
    def __init__(self):
        super().__init__()
        g = np.random.default_rng(4)
        self.b = [
            {
                "p": np.array([*g.uniform(-0.1, 0.1, 2), g.uniform(0.4, 1)]),
                "v": np.array([*g.uniform(-0.35, 0.35, 2), 0.0]),
                "c": hsv(i / 6),
                "s": 0.1,
            }
            for i in range(6)
        ]

    def __call__(self, c):
        for q in self.b:
            q["v"][2] -= 1.1 * c.dt
            q["p"] = q["p"] + q["v"] * c.dt
            R = np.hypot(*q["p"][:2])
            lim = max(0.06, 0.3 - 0.24 * q["p"][2])
            if q["p"][2] < 0.04 and q["v"][2] < 0:
                q["p"][2] = 0.04
                q["v"][2] = np.random.uniform(0.85, 1.4)
                q["v"][:2] = np.random.uniform(-0.35, 0.35, 2)
            if R > lim:
                n = q["p"][:2] / R
                q["v"][:2] -= 2 * max(0, q["v"][:2] @ n) * n
                q["p"][:2] = n * lim
        return self.paint(c, np.full((N, 3), 0.012))


class Comets:
    def __init__(self):
        self.f = np.zeros((N, 3))

    def __call__(self, c):
        self.f *= np.exp(-c.dt * 1.7)
        for k in range(4):
            a = c.t * (1.5 + 0.35 * k) * (-1) ** k + k * 1.6
            z = 0.5 + 0.47 * np.sin(c.t * (0.55 + 0.13 * k) + k * 2)
            R = max(0.05, 0.32 - 0.24 * z)
            self.f = np.maximum(
                self.f,
                hsv(
                    k / 4 + c.t * 0.02,
                    0.85,
                    glow(np.linalg.norm(c.P - [R * np.cos(a), R * np.sin(a), z], axis=1), 0.115),
                ),
            )
        return self.f


class Snake:
    """A snake that really crawls from light to neighbouring light, hunting apples."""

    def __init__(self):
        self.body = [300]
        self.goal = 100
        self.wait = 0.0
        self.size = 14
        self.boom = 0.0

    def __call__(self, c):
        self.wait -= c.dt
        self.boom = max(0, self.boom - c.dt * 1.5)
        while self.wait <= 0:
            self.wait += 0.055
            h = self.body[0]
            opts = [i for i in c.near[h] if i not in self.body[: self.size]] or list(c.near[h])
            self.body.insert(
                0, min(opts, key=lambda i: np.linalg.norm(c.P[i] - c.P[self.goal]) + 0.02 * np.random.random())
            )
            self.body = self.body[: self.size]
            if np.linalg.norm(c.P[self.body[0]] - c.P[self.goal]) < 0.06:
                self.goal = int(np.random.choice(np.nonzero(c.on & ~c.guess)[0]))
                self.size = self.size + 5 if self.size < 70 else 14
                self.boom = 1
        o = np.zeros((N, 3)) + [0, 0.012, 0.02]
        o += hsv(c.t * 0.5, 0.6, 0.12 * self.boom)
        for n, i in enumerate(reversed(self.body)):
            f = (n + 1) / len(self.body)
            o[i] = hsv(0.33 - 0.2 * f, 1, 0.25 + 0.75 * f)
        o[self.body[0]] = [1, 1, 0.7]
        a = glow(np.linalg.norm(c.P - c.P[self.goal], axis=1), 0.06) * (0.7 + 0.3 * np.sin(c.t * 8))
        return np.maximum(o, a[:, None] * [1, 0, 0])


def spin(P, a, b):
    """Turn points around the trunk by a and tip them by b."""
    x, y, z = P.T
    x, y = x * np.cos(a) - y * np.sin(a), x * np.sin(a) + y * np.cos(a)
    return np.stack([x, y * np.cos(b) - z * np.sin(b), y * np.sin(b) + z * np.cos(b)], 1)


def sweep(c):
    """Flat walls of colour crossing the tree: from the side, from the front, from below, then corner to corner."""
    ways = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [0.7, 0, 0.7], [-0.7, 0, 0.7], [0, 0.7, 0.7]])
    turn, f = divmod(c.t / 1.7, 1)
    d = (c.P - [0, 0, 0.45]) @ ways[int(turn) % 6]
    if int(turn) % 2:
        d = -d
    edge = -0.6 + 1.2 * f
    new, old = hsv(turn * 0.17, 1, 0.3), hsv((turn - 1) * 0.17, 1, 0.3)
    return np.where((d < edge)[:, None], new, old) + hsv(turn * 0.17, 0.35, glow(d - edge, 0.05))


def door(c):
    """Two crossed sheets of light turning like a revolving door, tilting as they go."""
    q = spin(c.P - [0, 0, 0.45], c.t * 1.1, 0.5 * np.sin(c.t * 0.6))
    a = hsv(c.t * 0.07, 0.95, glow(q[:, 0], 0.05))
    return np.maximum(a, hsv(c.t * 0.07 + 0.45, 0.95, glow(q[:, 1], 0.05))) + [0.003, 0, 0.014]


def whirlpool(c):
    """Three twisted sheets spinning faster near the trunk, pulling everything down."""
    a = c.ang + 7 * c.z + 5 * np.exp(-c.r * 7) + c.t * 2.6
    d = np.abs((a * 3 / 2 + np.pi / 2) % np.pi - np.pi / 2) / 1.5
    foam = np.clip(np.sin(c.z * 26 + c.t * 9 + c.ang * 2), 0, 1) ** 4
    return (
        hsv(0.5 + 0.22 * c.z + 0.05 * np.sin(c.t * 0.5), 0.9, glow(d, 0.36))
        + foam[:, None] * glow(d, 0.36)[:, None] * 0.5
        + [0, 0.002, 0.03]
    )


def tornado(c):
    """A funnel, narrow at the bottom, wandering as it spins."""
    q = c.P - np.stack([0.07 * np.sin(c.t * 0.9 + c.z * 3), 0.07 * np.cos(c.t * 0.7 + c.z * 3), 0 * c.z], 1)
    r, a = np.hypot(q[:, 0], q[:, 1]), np.arctan2(q[:, 1], q[:, 0])
    wall = glow(r - (0.02 + 0.2 * np.clip(c.z, 0, 1) ** 1.6), 0.055)
    return hsv(0.5 + 0.2 * c.z, 0.85, wall * (0.25 + 0.75 * np.clip(np.sin(a * 2 + c.z * 12 - c.t * 9), 0, 1))) + [
        0,
        0.004,
        0.02,
    ]


def galaxy(c):
    q = spin(c.P - [0, 0, 0.45], c.t * 0.25, 0.5 + 0.35 * np.sin(c.t * 0.3))
    r, a = np.hypot(q[:, 0], q[:, 1]), np.arctan2(q[:, 1], q[:, 0])
    disc = glow(q[:, 2], 0.13)
    arms = np.clip(np.cos(2 * a - 16 * r + c.t * 2.2), 0, 1) ** 1.5
    core = glow(np.linalg.norm(q, axis=1), 0.11)
    return (
        hsv(0.62 + 0.9 * r, 0.8, disc * (0.1 + 0.9 * arms))
        + np.array([1, 0.8, 0.45]) * core[:, None]
        + [0.004, 0, 0.014]
    )


def plasma(c):
    a, b = noise(c.P * 1.5, c.t * 1.1, 21), noise(c.P * 1.2 + 3, c.t * 0.8, 22)
    return hsv(0.5 * a + c.t * 0.05, 0.95, 0.25 + 0.75 * np.clip(0.5 + b, 0, 1))


def atom(c):
    q = c.P - [0, 0, 0.45]
    d = np.linalg.norm(q, axis=1)
    o = np.array([1, 0.35, 0.1]) * (glow(d, 0.1) * (0.8 + 0.2 * np.sin(c.t * 9)))[:, None]
    for k in range(3):
        w = spin(q, c.t * 0.3 + k * TAU / 3, 1.05)
        ring = glow(np.hypot(np.hypot(w[:, 0], w[:, 1]) - 0.25, w[:, 2]), 0.055)
        e = c.t * (2.6 + 0.5 * k) + k
        ball = glow(np.linalg.norm(w - [0.25 * np.cos(e), 0.25 * np.sin(e), 0], axis=1), 0.09)
        o = np.maximum(o, hsv(0.5 + 0.13 * k, 0.9, 0.22 * ring) + ball[:, None] * hsv(0.5 + 0.13 * k, 0.5, 1))
    return o


def donut(c):
    q = spin(c.P - [0, 0, 0.42], c.t * 0.5, c.t * 0.8)
    a = np.arctan2(q[:, 1], q[:, 0])
    return hsv(a / TAU + c.t * 0.1, 0.9, glow(np.hypot(np.hypot(q[:, 0], q[:, 1]) - 0.21, q[:, 2]), 0.1)) + [
        0.004,
        0,
        0.012,
    ]


def meteors(c):
    """Streaks falling diagonally through the tree."""
    o = np.zeros((N, 3)) + [0.002, 0.004, 0.02]
    for k in range(9):
        g = c.rnd[k + 80]
        cycle = c.t * (0.35 + 0.25 * g[0]) + g[1]
        h = c.rnd[(k * 37 + int(cycle) * 11) % N]
        head = np.array([(h[0] - 0.5) * 0.5, (h[1] - 0.5) * 0.5, 1.15]) + np.array([0.12, 0.05, -1.5]) * (cycle % 1)
        d = c.P - head
        back = d @ np.array([-0.08, -0.03, 0.996])
        side = np.sqrt(np.clip((d**2).sum(1) - back**2, 0, None))
        o = np.maximum(
            o, hsv(0.55 + 0.5 * h[2], 0.45, glow(side, 0.055) * np.where(back > 0, np.exp(-back * 5), glow(back, 0.04)))
        )
    return o


class Ripples:
    """Bubbles of light that open at random places inside the tree."""

    def __init__(self):
        self.b = []
        self.next = 0.0

    def __call__(self, c):
        if c.t >= self.next:
            self.next = c.t + np.random.uniform(0.5, 1.0)
            self.b.append((c.t, c.P[np.random.choice(np.nonzero(c.on)[0])], np.random.random()))
        self.b = [q for q in self.b if c.t - q[0] < 2]
        o = np.zeros((N, 3)) + [0, 0.004, 0.016]
        for t, p, h in self.b:
            age = c.t - t
            o = o + hsv(h, 0.9, glow(np.linalg.norm(c.P - p, axis=1) - age * 0.4, 0.06) * (1 - age / 2))
        return o


class Spread:
    """One light catches a colour and passes it to its neighbours until the whole tree has it."""

    def __init__(self):
        self.h = np.full(N, 0.6)
        self.new = np.zeros(N, bool)
        self.age = np.full(N, 9.0)
        self.hue = 0.6
        self.wait = 0.0

    def __call__(self, c):
        self.age += c.dt
        self.wait -= c.dt
        if self.new[c.on].mean() > 0.97 or not self.new.any():
            self.hue = (self.hue + np.random.uniform(0.25, 0.6)) % 1
            self.new[:] = False
            i = np.random.choice(np.nonzero(c.on)[0])
            self.new[i] = True
            self.h[i] = self.hue
            self.age[i] = 0
            self.start = c.P[i]
            self.reach = 0.0
        self.reach += c.dt * 0.45
        near = self.new[c.near].any(1) & (np.random.random(N) < c.dt * 9)
        now = ~self.new & (near | (np.linalg.norm(c.P - self.start, axis=1) < self.reach - 0.25))
        self.new |= now
        self.h[now] = self.hue
        self.age[now] = 0
        flash = np.exp(-self.age * 4)
        return hsv(self.h, 1 - 0.7 * flash, 0.4 + 0.6 * flash)


def path(c, a, z, reach=0.02):
    """The point on the outside of the tree at angle a and height z."""
    r = max(0.05, 0.345 - 0.24 * z - reach)
    return np.array([r * np.cos(a), r * np.sin(a), z])


def pacman(c):
    """Eats the dots around the tree, with four ghosts behind."""
    lane = glow(c.z - 0.4 - 0.05 * np.sin(c.ang * 2), 0.07) * c.on
    a = (c.t * 1.1) % TAU
    ahead = (c.ang - a) % TAU
    dots = lane * (np.sin(c.ang * 14) > 0.3) * (ahead < TAU - 1.9)
    o = np.zeros((N, 3)) + [0, 0, 0.02] + np.array([0.35, 0.3, 0.2]) * dots[:, None]
    for k, col in enumerate(([1, 0.85, 0], [1, 0, 0], [1, 0.3, 0.6], [0, 0.8, 1], [1, 0.4, 0])):
        b = a - k * 0.52 - (0.25 if k else 0)
        d = np.linalg.norm(c.P - path(c, b, 0.4 + 0.05 * np.sin(b * 2)), axis=1)
        size = 0.13 if k == 0 else 0.09
        chomp = 1 if k else 0.75 + 0.25 * np.sign(np.sin(c.t * 12))
        o = np.where((d < size * chomp)[:, None], col, o)
    return o


# ---- nature
def fire(c):
    n = noise(c.P * [1.6, 1.6, 1.1] - [0, 0, c.t * 0.75], c.t * 1.5, 2)
    h = np.clip(1.15 - c.z * 1.15 + n * 0.5, 0, 1.2)
    return np.stack([np.clip(h * 1.5, 0, 1), np.clip(h * 1.25 - 0.5, 0, 1) * 0.75, np.clip(h - 1, 0, 1)], 1)


def snowfall(c):
    o = np.zeros((N, 3)) + [0.0, 0.012, 0.05]
    for k in range(26):
        g = c.rnd[k]
        sp = 0.13 + 0.12 * g[0]
        z = 1.05 - (c.t * sp + g[1] * 1.15) % 1.15
        a = g[2] * TAU + np.sin(c.t * 0.8 + k) * 0.5
        R = (0.34 - 0.24 * z) * (0.6 + 0.4 * g[3])
        o += (
            np.array([0.85, 0.93, 1])
            * glow(np.linalg.norm(c.P - [R * np.cos(a), R * np.sin(a), z], axis=1), 0.052)[:, None]
        )
    return np.maximum(o, np.array([0.5, 0.6, 0.75]) * np.clip((0.1 - c.z) * 8, 0, 0.7)[:, None])


def aurora(c):
    n = noise(c.P * [1, 1, 0.35], c.t * 0.6, 7)
    m = noise(c.P * [1.3, 1.3, 0.3] + 5, c.t * 0.4, 9)
    return hsv(0.42 + 0.16 * m + 0.12 * c.z, 0.9, np.clip(0.25 + n * 0.9, 0, 1) * np.clip(0.35 + c.z, 0, 1))


def ocean(c):
    s = 0.45 + 0.13 * np.sin(c.ang * 2 + c.t * 1.6) + 0.06 * np.sin(c.ang * 5 - c.t * 2.3) + 0.12 * np.sin(c.t * 0.5)
    d = s - c.z
    w = hsv(0.56 + 0.06 * np.sin(c.z * 9 + c.t), 0.95, np.clip(0.25 + d * 0.6, 0, 0.8)) * (d > 0)[:, None]
    return w + np.array([0.8, 1, 1]) * glow(d, 0.035)[:, None] + np.array([0.1, 0.02, 0.12]) * ((d <= 0) * c.z)[:, None]


def lava(c):
    f = np.zeros(N)
    for k in range(6):
        g = c.rnd[k + 40]
        f += 0.012 / (
            (
                (
                    c.P
                    - [
                        0.13 * np.cos(c.t * 0.4 * (1 + g[0]) + k),
                        0.13 * np.sin(c.t * 0.33 * (1 + g[1]) + k * 2),
                        0.5 + 0.5 * np.sin(c.t * (0.22 + 0.2 * g[2]) + k * 1.7),
                    ]
                )
                ** 2
            ).sum(1)
            + 0.006
        )
    m = np.clip((f - 0.9) * 1.6, 0, 1)
    return mix([0.10, 0, 0.16], hsv(0.02 + 0.07 * c.z, 1, 1), m)


class Storm:
    def __init__(self):
        self.f = 0.0
        self.next = 1.0
        self.a = 0.0

    def __call__(self, c):
        self.f *= np.exp(-c.dt * 5)
        if c.t > self.next:
            self.next = c.t + np.random.choice([0.12, 1.4, 2.8])
            self.f = 1.0
            self.a = np.random.uniform(-np.pi, np.pi)
        drop = (c.z * 1.6 + c.t * 1.5 + c.rnd[(np.floor(c.ang * 6)).astype(int) % N, 0]) % 1
        o = np.array([0.05, 0.2, 0.65]) * (np.clip(1 - drop * 4, 0, 1) ** 2)[:, None] + [0, 0.005, 0.03]
        d = np.abs((c.ang - self.a - 0.5 * np.sin(c.z * 17 + self.a * 9) + np.pi) % TAU - np.pi)
        return o + self.f * (np.array([0.8, 0.85, 1]) * (glow(d, 0.3) + 0.16)[:, None])


# ---- christmas
def classic(c):
    tw = np.clip(np.sin(c.t * (1 + 2 * c.rnd[:, 1]) + c.rnd[:, 0] * 40), 0, 1) ** 5
    ball = c.rnd[:, 2] < 0.24
    o = np.array([0.0, 0.3, 0.025]) * (0.75 + 0.25 * noise(c.P, c.t * 0.5, 3))[:, None]
    o[ball] = hsv(
        np.array([0, 0.12, 0.6, 0.85])[(c.rnd[ball, 3] * 4).astype(int)],
        0.95,
        0.55 + 0.45 * np.sin(c.t + c.rnd[ball, 0] * 20),
    )
    g = (~ball) & (c.rnd[:, 2] > 0.8)
    o[g] = np.array([1, 0.62, 0.2]) * tw[g][:, None]
    o[c.z > 0.93] = np.array([1, 0.75, 0.2]) * (0.8 + 0.2 * np.sin(c.t * 5))
    return o


def candy(c):
    m = (c.ang / TAU + c.z * 2.6 - c.t * 0.3) % 1
    return np.where((m < 0.5)[:, None], [1, 0.0, 0.0], [0.55, 0.5, 0.42])


def twinkle(c):
    return (
        np.array([1, 0.55, 0.14])
        * (0.07 + 0.93 * np.clip(np.sin(c.t * (0.8 + 2.2 * c.rnd[:, 0]) + c.rnd[:, 1] * 60), 0, 1) ** 7)[:, None]
    )


def gift(c):
    d = np.minimum(np.abs((c.ang + c.t * 0.4 + np.pi) % (np.pi / 2) - np.pi / 4), 9)
    rib = np.maximum(glow(d, 0.16), glow((c.z - 0.42), 0.06))
    return mix(hsv(0.97 + 0.03 * np.sin(c.t), 1, 0.45), [1, 0.72, 0.15], np.clip(rib + glow(c.z - 1, 0.1), 0, 1))


def fairy(c):
    s = (c.t * 0.11) % 1.25
    z = s
    a = s * 26
    q = np.array([(0.33 - 0.24 * z) * np.cos(a), (0.33 - 0.24 * z) * np.sin(a), z])
    lit = c.z < z - 0.02
    o = np.where(
        lit[:, None], hsv(c.z * 1.2 + c.t * 0.05, 0.85, 0.3 + 0.3 * np.sin(c.t * 4 + c.rnd[:, 0] * 30) ** 2), 0.01
    )
    return (
        o
        + np.array([1, 0.95, 0.7]) * glow(np.linalg.norm(c.P - q, axis=1), 0.11)[:, None]
        + (hsv(c.t, 0.4, 1) * max(0, np.sin((s - 1) * np.pi * 4)) if s > 1 else 0)
    )


def train(c):
    """A little train that winds up the tree, with a headlight and coloured wagons."""
    o = np.array([0.0, 0.09, 0.012]) * np.ones((N, 3))
    turns = 3.2
    s = (c.t * 0.07) % 1.25
    for k in range(9):
        u = s - 0.022 * k - (0.012 if k else 0)
        if 0 < u < 1:
            q = path(c, u * TAU * turns, 0.03 + 0.9 * u)
            col = [1, 0.9, 0.6] if k == 0 else [1, 0.02, 0.02] if k == 1 else hsv(k * 0.21, 1)
            o = np.where((np.linalg.norm(c.P - q, axis=1) < 0.06)[:, None], col, o)
    return o


def sleigh(c):
    """Santa's red sleigh flies around, pulled by reindeer, leaving gold dust. Rudolph leads."""
    o = np.array([0.0, 0.02, 0.09]) * (0.6 + 0.4 * np.clip(np.sin(c.t + c.rnd[:, 0] * 40), 0, 1))[:, None]
    a = c.t * 0.9
    height = lambda b: 0.5 + 0.25 * np.sin(b * 0.5)
    back = (a - c.ang) % TAU
    dust = (
        np.exp(-back * 1.3)
        * glow(c.z - height(a - back), 0.09)
        * (c.rnd[(np.arange(N) + int(c.t * 8) * 7) % N, 1] > 0.4)
    )
    o = o + np.array([1, 0.6, 0.12]) * dust[:, None]
    for k in range(5):
        b = a + 0.42 * k
        d = np.linalg.norm(c.P - path(c, b, height(b)), axis=1)
        o = np.where((d < (0.11 if k == 0 else 0.055))[:, None], [1, 0, 0] if k in (0, 4) else [0.7, 0.35, 0.1], o)
    return o


def heart(c):
    s = 1.0 + 0.13 * max(0, np.sin(c.t * 5.2)) ** 3
    X = c.side / 0.175 / s
    Y = (c.v - 0.4) / 0.24 / s
    m = (X * X + Y * Y - 1) ** 3 - X * X * Y**3 <= 0
    return np.where((m & c.face)[:, None], [1, 0.0, 0.05], [0.035, 0.0, 0.05])


def portugal(c):
    m = c.side < -0.05
    o = np.where(m[:, None], [0, 0.4, 0.03], [0.85, 0.0, 0.0])
    d = np.hypot(c.side + 0.05, c.v - 0.42)
    o = np.where((np.abs(d - 0.1) < 0.035)[:, None], [1, 0.75, 0], o)
    o = np.where((d < 0.06)[:, None], [0.9, 0.1, 0.1], o)
    return o * (0.75 + 0.25 * np.sin(c.ang * 3 - c.t * 3 + c.z * 4))[:, None]


# ---- words
_cache = {}


def font(size):
    for f in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def raster(s):
    if s not in _cache:
        f = font(90)
        b = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), s, font=f)
        im = Image.new("L", (max(8, b[2] - b[0]), 66))
        ImageDraw.Draw(im).text((-b[0], -(90 * 0.905 - 65)), s, 255, font=f)
        _cache.clear() if len(_cache) > 80 else None
        _cache[s] = np.asarray(im.filter(ImageFilter.GaussianBlur(1.2)), float) / 255
    return _cache[s]


def sample(a, fx, fy):
    h, w = a.shape[:2]
    ok = (fx >= 0) & (fx < 1) & (fy >= 0) & (fy < 1)
    o = np.zeros((len(fx),) + a.shape[2:])
    o[ok] = a[(fy[ok] * h).astype(int), (fx[ok] * w).astype(int)]
    return o


def letters(c):
    s = [q for q in c.text.upper() if not q.isspace()] or ["?"]
    n = int(c.t / 1.25) % (len(s) + 2)
    if n >= len(s):
        return hsv(c.z * 0.8 - c.t * 0.6, 1, 0.7)
    a = raster(s[n])
    asp = a.shape[1] / 66 * 0.62
    w = np.clip(asp, 0.12, 0.5)
    m = sample(a, (c.side + w / 2) / w, (0.70 - c.v) / 0.62)
    k = min(1, (c.t % 1.25) * 6, (1.25 - c.t % 1.25) * 6)
    return hsv(n / len(s) + 0.02, 1, 1)[None] * (soft(c, m > 0.5) * k)[:, None] + [0, 0, 0.006]


def marquee(c):
    s = c.text.upper() + "  "
    h = 0.5
    wid = np.array([raster(q).shape[1] / 66 * h * 0.8 + 0.05 if q != " " else 0.16 for q in s])
    edge = np.concatenate([[0], np.cumsum(wid)])
    arc = around(c) * 0.27
    x = (arc + c.t * 0.22) % max(edge[-1], TAU * 0.27)
    o = np.zeros((N, 3)) + [0, 0, 0.008]
    for i, q in enumerate(s):
        if q != " ":
            m = (sample(raster(q), (x - edge[i]) / (wid[i] - 0.05), (0.68 - c.z) / h) > 0.5) & c.on
            o[m] = c.color if i % 2 == 0 else [0.75, 0.75, 0.75]
    return o


# ---- people
def idle(c):
    return hsv(0.6 + 0.1 * c.z, 0.8, 0.05 + 0.25 * np.clip(np.sin(c.t * 2 + c.rnd[:, 0] * 30), 0, 1) ** 4)


def fit(c, p):
    return (c.u * 0.92 + 1) / 2, np.clip(1 - (c.v - 0.02) / 0.97, 0, 0.999)


def mirror(c):
    p = c.person
    if p is None:
        return idle(c)
    x, y = fit(c, p)
    m = soft(c, sample(p["mask"], x, y))
    col = sample(p["rgb"], x, y)
    g = col.mean(1, keepdims=True)
    col = np.clip(g + (col - g) * 2.4, 0, None)
    col = col / np.maximum(col.max(1, keepdims=True), 0.25)
    return mix(hsv(0.62, 1, 0.03), col, m > 0.45)


def shadow(c):
    p = c.person
    if p is None:
        return idle(c)
    x, y = fit(c, p)
    m = soft(c, sample(p["mask"], x, y))
    return mix(hsv(0.7, 1, 0.04), hsv(c.v * 0.7 - c.t * 0.35, 1, 1), m > 0.45)


BONES = [
    ("neck", "root"),
    ("left_shoulder", "right_shoulder"),
    ("left_shoulder", "left_elbow"),
    ("left_elbow", "left_wrist"),
    ("right_shoulder", "right_elbow"),
    ("right_elbow", "right_wrist"),
    ("root", "left_knee"),
    ("left_knee", "left_ankle"),
    ("root", "right_knee"),
    ("right_knee", "right_ankle"),
]


def dancer(c):
    p = c.person
    if p is None or len(p["joints"]) < 4:
        return idle(c)
    J = p["joints"]
    q = np.stack([c.u * 0.5, c.v], 1)
    o = np.zeros((N, 3)) + [0, 0, 0.02]
    at = lambda n: np.array([J[n][0] - 0.5, J[n][1]])
    for n, (a, b) in enumerate(BONES):
        if a in J and b in J:
            A, B = at(a), at(b)
            d = B - A
            s = np.clip((q - A) @ d / (d @ d + 1e-6), 0, 1)
            o = np.maximum(
                o,
                hsv(
                    0.33 if n < 2 else 0.55 if "left" in a + b else 0.9,
                    1,
                    glow(np.linalg.norm(q - A - s[:, None] * d, axis=1), 0.055),
                ),
            )
    if "nose" in J:
        o = np.maximum(o, np.array([1, 0.7, 0.1]) * glow(np.linalg.norm(q - at("nose"), axis=1), 0.085)[:, None])
    return o * c.face[:, None]


class Magic:
    """Hands leave trails of light; both hands up sets the tree off."""

    def __init__(self):
        self.f = np.zeros((N, 3))
        self.boom = 0.0
        self.armed = True

    def __call__(self, c):
        self.f *= np.exp(-c.dt * 2.2)
        self.boom = max(0.0, self.boom - c.dt * 0.8)
        J = c.person["joints"] if c.person else {}
        q = np.stack([c.u * 0.5, c.v], 1)
        for h, n in ((0.52, "left_wrist"), (0.06, "right_wrist")):
            if n in J:
                self.f = np.maximum(
                    self.f,
                    hsv(
                        h + 0.12 * np.sin(c.t * 2),
                        1,
                        glow(np.linalg.norm(q - [J[n][0] - 0.5, J[n][1]], axis=1), 0.09) * c.face,
                    ),
                )
        up = (
            all(n in J for n in ("left_wrist", "right_wrist", "nose"))
            and min(J["left_wrist"][1], J["right_wrist"][1]) > J["nose"][1]
        )
        if up and self.armed:
            self.boom = 1.0
            self.armed = False
        self.armed |= not up
        d = np.linalg.norm(c.P - [0, 0, 0.5], axis=1)
        return (
            (idle(c) if not J else np.zeros((N, 3)) + [0.01, 0, 0.025])
            + self.f
            + hsv(d * 2 - c.t, 0.8, glow(d - (1 - self.boom) * 0.9, 0.12) * (self.boom > 0))
        )


class Echo:
    """Your last seconds stay on the tree in other colours."""

    def __init__(self):
        self.old = []
        self.seen = None

    def __call__(self, c):
        if c.person is None and not self.old:
            return idle(c)
        if c.person is not None and c.person is not self.seen:
            self.seen = c.person
            self.old.append((c.t, c.person["mask"]))
        self.old = [q for q in self.old if c.t - q[0] < 1.5]
        o = np.zeros((N, 3)) + [0.01, 0, 0.03]
        x, y = fit(c, c.person)
        for age, h in ((1.2, 0.75), (0.8, 0.6), (0.4, 0.45), (0, 0.1)):
            m = min(self.old, key=lambda q: abs(c.t - age - q[0]), default=None)
            if m and abs(c.t - age - m[0]) < 0.3:
                o = mix(o, hsv(h, 1, 1 - age * 0.5), soft(c, sample(m[1], x, y)) > 0.45)
        return o


class Burning:
    """You, on fire: flames rise from your outline."""

    def __init__(self):
        self.h = np.zeros((96, 64))
        self.k = 0.0

    def __call__(self, c):
        self.k += c.dt * 55
        while self.k >= 1:
            self.k -= 1
            g = np.random.default_rng(int(c.t * 9973 + self.k * 77) % 2**31)
            up = np.vstack([self.h[1:], np.zeros((1, 64))])
            up = (up * 2 + np.roll(up, 1, 1) + np.roll(up, -1, 1)) / 4
            self.h = np.clip(up - g.random((96, 64)) * 0.075, 0, 1)
            if c.person is not None:
                self.h = np.maximum(self.h, (c.person["mask"] > 0.5) * (0.55 + 0.45 * g.random((96, 64))))
        if c.person is None and self.h.max() < 0.05:
            return idle(c)
        x, y = fit(c, c.person)
        h = soft(c, sample(self.h, x, y))
        return np.stack(
            [
                np.clip(h * 1.7, 0, 1),
                np.clip(h * 1.3 - 0.45, 0, 1) * 0.8,
                np.clip(0.05 - h * 0.1, 0, 1) + np.clip(h - 0.9, 0, 1) * 3,
            ],
            1,
        )


def triplets(c):
    p = c.person
    if p is None:
        return idle(c)
    w = TAU / 3
    k = np.floor((around(c) + w / 2) / w)
    x = np.clip((around(c) + w / 2) / w - k, 0, 0.999)
    _, y = fit(c, p)
    m = sample(p["mask"], x, y) * c.on
    return mix(hsv(0.7, 1, 0.03), hsv(k / 3 + c.t * 0.08 + 0.15 * c.z, 1, 1), m > 0.45)


class Conductor:
    """Raise a hand to fill the tree with light. The other hand picks the colour."""

    def __init__(self):
        self.level = 0.0
        self.hue = 0.5

    def __call__(self, c):
        J = c.person["joints"] if c.person else {}
        w = [J[n] for n in ("left_wrist", "right_wrist") if n in J]
        if not J and self.level < 0.02:
            return idle(c)
        if w:
            top, low = max(w, key=lambda q: q[1]), min(w, key=lambda q: q[1])
            goal = np.clip((top[1] - 0.4) / 0.52, 0.04, 1.05)
            self.hue += (low[0] * 0.9 - self.hue) * min(1, c.dt * 6)
        else:
            goal = 0.0
        self.level += (goal - self.level) * min(1, c.dt * 7)
        d = self.level - c.z + 0.025 * np.sin(c.ang * 3 + c.t * 5)
        return (
            hsv(self.hue + 0.25 * c.z, 1, 0.75 + 0.25 * np.sin(c.z * 20 - c.t * 6)) * (d > 0)[:, None]
            + np.array([1, 0.95, 0.8]) * glow(d, 0.035)[:, None]
            + [0, 0, 0.012]
        )


class Stars:
    """A game: touch the star with a hand. Every fifth one sets the whole tree off."""

    SPOTS = np.array([(0.1, 0.78), (0.9, 0.78), (0.5, 0.95), (0.22, 0.9), (0.78, 0.9), (0.1, 0.55), (0.9, 0.55)])

    def __init__(self):
        self.k = 0
        self.score = 0
        self.boom = 0.0
        self.at = self.SPOTS[0]

    def __call__(self, c):
        J = c.person["joints"] if c.person else {}
        q = np.stack([c.u * 0.5 + 0.5, c.v], 1)
        self.boom = max(0, self.boom - c.dt * 1.1)
        if not J:
            return idle(c)
        o = np.zeros((N, 3)) + hsv(0.62 + 0.02 * self.score, 1, 0.035)
        x, y = fit(c, c.person)
        o = mix(o, hsv(0.6 + 0.04 * self.score, 0.9, 0.22), soft(c, sample(c.person["mask"], x, y)) > 0.45)
        for n in ("left_wrist", "right_wrist"):
            if n in J:
                o = np.maximum(o, hsv(0.4, 0.8, glow(np.linalg.norm(q - J[n], axis=1), 0.08) * c.face))
                if self.boom < 0.55 and np.linalg.norm(self.at - J[n]) < 0.15:
                    self.score += 1
                    self.boom = 1.0
                    self.k = (self.k + 1 + int(np.random.randint(len(self.SPOTS) - 1))) % len(self.SPOTS)
                    self.at = self.SPOTS[self.k]
        if self.boom < 0.55:
            o = np.maximum(
                o,
                np.array([1, 0.75, 0.1])
                * (glow(np.linalg.norm(q - self.at, axis=1), 0.1) * c.face * (0.75 + 0.25 * np.sin(c.t * 9)))[:, None],
            )
        if self.boom > 0:
            d = np.linalg.norm(c.P - [0, 0, 0.5], axis=1)
            o = np.maximum(
                o,
                hsv(d * 2 - c.t, 0.9, self.boom)
                if self.score % 5 == 0
                else hsv(0.13, 0.9, glow(d - (1 - self.boom) * 0.8, 0.1) * self.boom),
            )
        return o


class Dance:
    """Your outline changes colour on every beat, and each beat sends a wave out of you."""

    def __init__(self):
        self.w = Waves()

    def __call__(self, c):
        o = self.w(c) * 0.3
        p = c.person
        if p is None:
            return o
        x, y = fit(c, p)
        return mix(
            o,
            hsv(c.sound.count * 0.28 + c.v * 0.25, 1, 0.6 + 0.4 * c.sound.beat),
            soft(c, sample(p["mask"], x, y)) > 0.45,
        )


# ---- music
class Party:
    def __init__(self):
        self.k = 0.0

    def __call__(self, c):
        s = c.sound
        self.k += c.dt * (0.05 + 0.3 * s.bass)
        o = hsv(self.k + c.z * 0.35, 1, 0.05 + np.clip((s.bass * 1.1 - c.z) * 7, 0, 1) * 0.9)
        o += hsv(self.k + 0.5, 0.9, glow(np.linalg.norm(c.P - [0, 0, 0.5], axis=1) - 0.5 * s.mid, 0.06) * s.mid * 0.6)
        return o + (((c.rnd[:, 0] + c.t * 3.1) % 1) < s.high * 0.12)[:, None] * 1.0


class Equalizer:
    """Eight bars across the front (and again at the back), low notes on the left."""

    def __init__(self):
        self.top = np.zeros(8)

    def __call__(self, c):
        v = np.interp(np.linspace(0, BANDS - 1, 8), np.arange(BANDS), c.sound.bands)
        self.top = np.maximum(self.top - c.dt * 0.45, v)
        k = np.clip(((c.u + 1) * 4).astype(int), 0, 7)
        z = np.clip(c.z, 0, 1)
        o = hsv(0.36 - 0.36 * z, 1, 1) * (z < v[k] * 0.95 + 0.02)[:, None] + [0, 0.004, 0.012]
        return np.maximum(
            o, np.array([0.9, 0.9, 1]) * (glow(z - self.top[k] * 0.95, 0.035) * (self.top[k] > 0.08))[:, None]
        )


class Waves:
    """Every beat sends a ring of light out from the trunk."""

    def __init__(self):
        self.w = []
        self.n = None

    def __call__(self, c):
        s = c.sound
        if self.n is not None and s.count != self.n:
            self.w.append([0.0, s.count * 0.19])
        self.n = s.count
        d = np.linalg.norm(c.P - [0, 0, 0.3], axis=1)
        o = hsv(0.68 + 0.1 * c.z, 1, 0.03 + 0.1 * s.mid)
        for q in self.w:
            q[0] += c.dt * 1.15
            o = np.maximum(o, hsv(q[1], 0.95, glow(d - q[0], 0.1) * max(0, 1.15 - q[0])))
        self.w = [q for q in self.w if q[0] < 1.1][-6:]
        return o


def disco(c):
    k = (np.floor(c.ang / TAU * 7).astype(int) * 31 + np.floor(c.z * 6).astype(int) * 17 + c.sound.count * 7) % N
    h = c.rnd[k, 0]
    return hsv(
        np.round(h * 6) / 6, 1, np.where(c.rnd[k, 1] < 0.62, 0.3 + 0.7 * c.sound.beat, 0.04 + 0.12 * c.sound.high)
    )


class River:
    """The last second and a half of music flowing up the tree: bass red, voices green, cymbals blue."""

    def __init__(self):
        self.h = np.zeros((48, 3))
        self.k = 0.0

    def __call__(self, c):
        self.k += c.dt * 30
        while self.k >= 1:
            self.k -= 1
            self.h = np.vstack([[c.sound.bass, c.sound.mid, c.sound.high], self.h[:-1]])
        d = np.clip(c.z, 0, 1) * 46
        i = d.astype(int)
        f = (d - i)[:, None]
        v = self.h[i] * (1 - f) + self.h[i + 1] * f
        v = v * (v / (v.max(1, keepdims=True) + 1e-6)) ** 3
        return v**1.4 @ np.array([[1, 0.05, 0.12], [0.1, 0.9, 0.05], [0.1, 0.25, 1]]) + [0.004, 0, 0.012]


def bassfire(c):
    h = np.clip(
        0.22 + 1.05 * c.sound.bass - c.z + noise(c.P * [1.6, 1.6, 1.1] - [0, 0, c.t * 1.1], c.t * 2, 2) * 0.28, 0, 1
    )
    return np.stack([np.clip(h * 2.4, 0, 1), np.clip(h * 1.8 - 0.4, 0, 1) * 0.75, np.clip(h - 0.75, 0, 1) + 0.02], 1)


class BeatFireworks(Fireworks):
    """One burst per beat."""

    def __init__(self):
        super().__init__()
        self.next = 1e9
        self.n = None

    def __call__(self, c):
        if self.n is not None and c.sound.count != self.n:
            g = np.random.default_rng()
            D = g.normal(size=(14, 3))
            D /= np.linalg.norm(D, axis=1)[:, None]
            h = g.random()
            z = g.uniform(0.2, 0.8)
            p = np.array([*g.uniform(-0.12, 0.12, 2), z])
            self.b += [
                {
                    "p": p.copy(),
                    "v": d * g.uniform(0.4, 0.6),
                    "c": hsv(h + g.uniform(-0.05, 0.05)),
                    "s": 0.09,
                    "k": "s",
                    "l": 1.6,
                }
                for d in D
            ]
        self.n = c.sound.count
        return super().__call__(c)


def solid(c):
    return np.tile(c.color, (N, 1))


# id: (name, group, what it does, needs, function or class)
PROGRAMS = {
    k: v
    for k, *v in [
        ("vortex", "Rainbow vortex", "3D", "Colour spinning up the trunk", "", vortex),
        ("fireworks", "Fireworks", "3D", "Rockets that burst inside the tree", "", Fireworks),
        ("slicer", "Light blade", "3D", "A flat blade cutting through at every angle", "", slicer),
        ("comets", "Comets", "3D", "Four comets chasing around the tree", "", Comets),
        ("planets", "Solar system", "3D", "Planets orbiting a sun at the centre", "", planets),
        ("cube", "Tumbling cube", "3D", "A solid cube rotating inside the tree", "", cube),
        ("balls", "Bouncing balls", "3D", "Six balls with real gravity", "", Balls),
        ("snake", "Snake", "3D", "Crawls light to light, hunting apples", "", Snake),
        ("helix", "DNA", "3D", "Two strands twisting around each other", "", helix),
        ("pulse", "Shockwave", "3D", "Spheres expanding from the centre", "", pulse),
        ("lighthouse", "Lighthouse", "3D", "Two beams sweeping around", "", lighthouse),
        ("sweep", "Moving walls", "3D", "Walls of colour crossing from every side", "", sweep),
        ("door", "Revolving door", "3D", "Two crossed sheets of light turning", "", door),
        ("whirlpool", "Whirlpool", "3D", "Twisted sheets spinning down the trunk", "", whirlpool),
        ("tornado", "Tornado", "3D", "A spinning funnel that wanders", "", tornado),
        ("galaxy", "Galaxy", "3D", "Spiral arms turning around a bright core", "", galaxy),
        ("atom", "Atom", "3D", "Electrons racing around a nucleus", "", atom),
        ("donut", "Donut", "3D", "A glowing ring tumbling in space", "", donut),
        ("meteors", "Meteors", "3D", "Shooting stars falling through the tree", "", meteors),
        ("ripples", "Bubbles", "3D", "Bubbles of light opening everywhere", "", Ripples),
        ("spread", "Colour spread", "3D", "One light passes its colour to all the others", "", Spread),
        ("plasma", "Plasma", "3D", "Colours melting into each other", "", plasma),
        ("pacman", "Pac chase", "3D", "Eats the dots with four ghosts behind", "", pacman),
        ("classic", "Classic tree", "Christmas", "Green tree, baubles, golden star", "", classic),
        ("candy", "Candy cane", "Christmas", "Red and white stripes climbing", "", candy),
        ("snowfall", "Snowfall", "Christmas", "Flakes drifting down and settling", "", snowfall),
        ("twinkle", "Golden twinkle", "Christmas", "Warm, calm sparkle", "", twinkle),
        ("gift", "Gift wrap", "Christmas", "The tree as a wrapped present", "", gift),
        ("fairy", "Fairy", "Christmas", "A fairy lights the tree as she climbs", "", fairy),
        ("sleigh", "Santa's sleigh", "Christmas", "Santa flies around leaving gold dust", "", sleigh),
        ("train", "Christmas train", "Christmas", "A little train winds up the tree", "", train),
        ("solid", "One colour", "Christmas", "A calm, single colour", "color", solid),
        ("fire", "Fire", "Nature", "Flames rising from the base", "", fire),
        ("aurora", "Aurora", "Nature", "Slow northern lights", "", aurora),
        ("ocean", "Ocean", "Nature", "Waves filling the tree", "", ocean),
        ("lava", "Lava lamp", "Nature", "Blobs merging and splitting", "", lava),
        ("storm", "Thunderstorm", "Nature", "Rain and lightning", "", Storm),
        ("letters", "Big letters", "Words", "Your text, one letter at a time", "text", letters),
        ("marquee", "Text around", "Words", "Your text circling the tree", "text color", marquee),
        ("heart", "Heartbeat", "Words", "A beating heart at the front", "", heart),
        ("portugal", "Portugal", "Words", "The flag, waving", "", portugal),
        ("mirror", "Living mirror", "You", "Shows the person in their own colours", "camera", mirror),
        ("shadow", "Rainbow shadow", "You", "Your silhouette in moving rainbow", "camera", shadow),
        ("dancer", "Stick dancer", "You", "A stick figure copies your moves", "camera", dancer),
        ("magic", "Magic hands", "You", "Paint with your hands, raise both to explode", "camera", Magic),
        ("dance", "Dance with me", "You", "You plus the music: new colour on every beat", "camera mic", Dance),
        ("stars", "Catch the stars", "You", "Touch the star with your hand", "camera", Stars),
        ("conductor", "Conductor", "You", "Lift a hand to fill the tree with light", "camera", Conductor),
        ("burning", "Human torch", "You", "Flames rise from your outline", "camera", Burning),
        ("echo", "Time echo", "You", "Your last moves follow you in colour", "camera", Echo),
        ("triplets", "Three of you", "You", "Seen from every side of the tree", "camera", triplets),
        ("party", "Party", "Music", "Bass fills the tree, voices ring, cymbals sparkle", "mic", Party),
        ("equalizer", "Equalizer", "Music", "Bars for low to high notes", "mic", Equalizer),
        ("waves", "Beat waves", "Music", "A ring of light on every beat", "mic", Waves),
        ("disco", "Disco ball", "Music", "Tiles change colour on the beat", "mic", disco),
        ("river", "Sound river", "Music", "The music flows up the tree", "mic", River),
        ("bassfire", "Bass fire", "Music", "Flames jump with the bass", "mic", bassfire),
        ("beatworks", "Beat fireworks", "Music", "One firework per beat", "mic", BeatFireworks),
    ]
}


def make(k):
    f = PROGRAMS[k][4]
    return f() if isinstance(f, type) else f


def load():
    return Scene(json.loads((pathlib.Path(__file__).parent.parent / "data/tree.json").read_text())["map"])
