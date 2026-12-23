"""Calibrate with a still camera: all lights blink a binary number, twice with different codes.
A light counts only if both passes put it in the same place. Writes arvore.json."""
import json, sys, time
import cv2, numpy as np
from luzes import N, frame, photo, show_and_shoot, state
BITS, LEVEL = 10, 90
def gray(im): return cv2.GaussianBlur(im.max(axis=2), (3, 3), 0).astype(np.float32)
def wait_still(limit):
    t0, calm, prev = time.time(), 0, None; f = np.full((N, 3), 40, np.uint8)
    while time.time() - t0 < limit:
        try: g = gray(show_and_shoot(f, 0.25))
        except RuntimeError: calm = 0; continue
        if prev is not None and prev.shape == g.shape:
            (dx, dy), r = cv2.phaseCorrelate(prev, g); calm = calm + 1 if np.hypot(dx, dy) < 0.6 and r > 0.3 else 0
        prev = g
        if calm >= 5: print(f"still after {time.time()-t0:.0f}s, image {g.shape[1]}x{g.shape[0]}"); return True
    print("camera kept moving"); return False
def one(ids):
    def shot(m):
        f = np.zeros((N, 3), np.uint8); f[m] = LEVEL; return gray(show_and_shoot(f, 0.28))
    pairs = [(shot((ids >> b) & 1 == 1), shot((ids >> b) & 1 == 0)) for b in range(BITS)]
    D = np.array([a - b for a, b in pairs]); sig = cv2.GaussianBlur(np.abs(D).mean(axis=0).astype(np.float32), (0, 0), 1.2)
    top = (sig >= cv2.dilate(sig, np.ones((7, 7))) - 1e-3) & (sig > 12)
    back = {int(v): i for i, v in enumerate(ids)}; out = {}
    ys, xs = np.nonzero(top)
    for x, y in zip(xs, ys):
        v = D[:, max(0, y-1):y+2, max(0, x-1):x+2].mean(axis=(1, 2)); q = np.abs(v).min() / (np.abs(v).max() + 1e-6)
        i = back.get(int(sum(1 << b for b in range(BITS) if v[b] > 0)))
        if i is not None and q > 0.2: out.setdefault(i, []).append((float(sig[y, x]), float(x), float(y)))
    return out, len(xs), sig.shape
if __name__ == "__main__":
    state(on=True, bri=60)
    if not wait_still(float(sys.argv[1]) if len(sys.argv) > 1 else 45): sys.exit(1)
    rng = np.random.default_rng(1); A, na, sh = one(rng.permutation(1022)[:N] + 1); B, nb, _ = one(rng.permutation(1022)[:N] + 1)
    leds = {}
    for i in set(A) & set(B):
        s, x, y = max(((a[0] + b[0], (a[1] + b[1]) / 2, (a[2] + b[2]) / 2) for a in A[i] for b in B[i] if np.hypot(a[1] - b[1], a[2] - b[2]) < 5), default=(0, 0, 0))
        if s: leds[i] = [x, y]
    json.dump({"size": [sh[1], sh[0]], "leds": leds}, open("arvore.json", "w"))
    print(f"spots {na}/{nb}, decoded {len(A)}/{len(B)}, agreed: tree {sum(i < 500 for i in leds)}, stairs {sum(i >= 500 for i in leds)}")
    f = np.zeros((N, 3), np.uint8); f[:500] = (0, 40, 0); f[500:] = (40, 0, 0); im = show_and_shoot(f, 0.8)
    for i, (x, y) in leds.items(): cv2.circle(im, (int(x), int(y)), 5, (0, 255, 255) if i < 500 else (255, 0, 255), 1)
    cv2.imwrite("capturas/arvore.jpg", im)
