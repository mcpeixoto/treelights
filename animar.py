"""Play effects that depend on where each light really is. usage: animar.py [seconds] [effect]"""
import colorsys, json, sys, time
import numpy as np
from luzes import N, frame, state
leds = json.load(open("mapa.json"))["leds"]
ids = np.array([int(i) for i in leds]); P = np.array([v[:2] for v in leds.values()], float)
lo, hi = np.percentile(P, 3, axis=0), np.percentile(P, 97, axis=0)
X, Y = ((P - (lo + hi) / 2) / ((hi - lo) / 2)).T
R, A = np.hypot(X, Y), np.arctan2(Y, X)
def hsv(h, v): return np.array([colorsys.hsv_to_rgb(a % 1, 1, min(1, max(0, b))) for a, b in zip(h, v)])
def aneis(t): return hsv(0.5 + 0.12 * np.sin(t * 0.7) + R * 0.12, np.clip(np.sin(R * 5 - t * 4), 0, 1) ** 2)
def radar(t): return hsv(np.full(len(X), 0.33), np.exp(-((t * 2.2 - A) % (2 * np.pi)) * 1.1))
def coracao(t):
    s = 0.88 + 0.16 * max(0, np.sin(t * 5)) ** 3; x, y = X / s * 1.15, -Y / s * 1.15 + 0.1
    inside = (x * x + y * y - 1) ** 3 - x * x * y ** 3 <= 0
    return np.where(inside[:, None], [1.0, 0.0, 0.05], [0.0, 0.0, 0.10])
def espiral(t): return hsv(A / (2 * np.pi) + R * 0.5 - t * 0.35, np.ones(len(X)))
SHOW = {"aneis": aneis, "radar": radar, "coracao": coracao, "espiral": espiral}
if __name__ == "__main__":
    total = float(sys.argv[1]) if len(sys.argv) > 1 else 1200; only = sys.argv[2] if len(sys.argv) > 2 else None
    state(on=True, bri=110); t0 = time.time(); names = [only] if only else list(SHOW)
    print("a mostrar", names, "em", len(ids), "luzes", flush=True)
    while (t := time.time() - t0) < total:
        f = np.zeros((N, 3)); f[ids] = SHOW[names[int(t // 10) % len(names)]](t)
        frame((np.clip(f, 0, 1) ** 1.8 * 255).astype(np.uint8)); time.sleep(1 / 40)
