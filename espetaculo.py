"""Tree show based on arvore.json. usage: espetaculo.py [seconds] [scene]"""
import colorsys, json, sys, time
import numpy as np
from luzes import N, frame, state
NAME = "MIGUEL"
raw = {int(i): v for i, v in json.load(open("arvore.json"))["leds"].items()}
def on_tree(x, y): return 30 < y < 712 and abs(x - 462) < 45 + (y - 30) * 0.30
seen = {i: v for i, v in raw.items() if i < 500 and on_tree(*v)}
k = np.array(sorted(seen)); P = np.array([seen[i] for i in k], float)
ALL = np.arange(500); Q = np.stack([np.interp(ALL, k, P[:, c]) for c in (0, 1)], 1)  # hidden lights: guess from neighbours
norm = lambda p: ((p[:, 0] - 462) / 230, (p[:, 1] - 30) / 680)
(U, V), (X, Y) = norm(Q), norm(P); ST = np.arange(500, N); s = (ST - 500) / 100
rnd = np.random.default_rng(3).random(500)
def hsv(h, v=1.0, sat=1.0):
    h, v = np.broadcast_arrays(h, v); return np.array([colorsys.hsv_to_rgb(a % 1, sat, float(np.clip(b, 0, 1))) for a, b in zip(h, v)])
STROKES = {"M": [(0,1,0,0),(0,0,.5,.55),(.5,.55,1,0),(1,0,1,1)], "I": [(.5,0,.5,1)], "G": [(1,.08,.5,0),(.5,0,0,.25),(0,.25,0,.75),(0,.75,.5,1),(.5,1,1,.9),(1,.9,1,.55),(1,.55,.55,.55)],
           "U": [(0,0,0,.8),(0,.8,.5,1),(.5,1,1,.8),(1,.8,1,0)], "E": [(1,0,0,0),(0,0,0,1),(0,1,1,1),(0,.5,.8,.5)], "L": [(0,0,0,1),(0,1,1,1)]}
def letter(c, w=250, h=390, x0=337, y0=290, half=19):
    """Lights within a thin band around the letter's strokes."""
    r = np.zeros(len(P), bool)
    for x1, y1, x2, y2 in STROKES[c]:
        A = np.array([x0 + x1 * w, y0 + y1 * h]); B = np.array([x0 + x2 * w, y0 + y2 * h]); d = B - A
        u = np.clip(((P - A) @ d) / (d @ d), 0, 1); r |= np.hypot(*(P - (A + u[:, None] * d)).T) < half
    return r
LET = [letter(c) for c in NAME]
def nome(t, f):
    n = int(t / 1.5) % (len(NAME) + 1)
    if n < len(NAME): f[k[LET[n]]] = hsv(np.array([n / len(NAME)]))[0]
    else: f[k] = hsv(Y * 0.8 - t)
    f[ST] = hsv(np.full(100, n / len(NAME)), np.clip(np.sin(s * 25 - t * 6), 0.05, 1))
def espiral(t, f): f[ALL] = hsv(V * 1.2 + U * 0.35 - t * 0.3); f[ST] = hsv(s * 1.5 - t * 0.3)
def pinheiro(t, f):
    f[ALL] = [0.0, 0.35, 0.03]; tw = np.clip(np.sin(t * 3 + rnd * 40), 0, 1) ** 6; m = rnd > 0.6
    f[ALL[m]] = np.array([1, 0.55, 0.12]) * tw[m, None] + np.array([0, 0.2, 0]) * (1 - tw[m, None])
    f[ALL[V < 0.12]] = np.array([1, 0.7, 0.2]) * (0.75 + 0.25 * np.sin(t * 5)); f[ST] = np.where((np.arange(100) // 4 + int(t * 3)) % 2 == 0, 1, 0)[:, None] * [1, 0, 0] + 0.02
def neve(t, f):
    d = np.stack([(V - (t * (0.18 + 0.05 * j) + j * 0.23) - 0.15 * np.sin(U * 6 + j * 2)) % 1 for j in range(4)]).min(axis=0)
    f[ALL] = np.exp(-d * 22)[:, None] * [0.7, 0.85, 1] + [0, 0, 0.06]; f[ST] = (np.exp(-((s * 3 - t * 0.6) % 1) * 9))[:, None] * [0.7, 0.85, 1] + [0, 0, 0.05]
SCENES = [("nome", nome, 21), ("espiral", espiral, 12), ("pinheiro", pinheiro, 14), ("neve", neve, 12)]
if __name__ == "__main__":
    total = float(sys.argv[1]) if len(sys.argv) > 1 else 3600; pick = [x for x in SCENES if len(sys.argv) < 3 or x[0] == sys.argv[2]]
    state(on=True, bri=90); print(f"{len(k)} mapped tree lights", flush=True); t0 = time.time(); cyc = sum(x[2] for x in pick)
    while (t := time.time() - t0) < total:
        u = t % cyc
        for _, fn, d in pick:
            if u < d: break
            u -= d
        f = np.zeros((N, 3)); fn(u, f); frame((np.clip(f, 0, 1) ** 1.6 * 255).astype(np.uint8)); time.sleep(1 / 30)
