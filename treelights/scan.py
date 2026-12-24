"""Hand-held multi-angle scan. Every light stays on and shows its code as red/blue, so it can be followed while the tablet sways.
Codes are Hamming(15,11): a misread code is rejected instead of being taken for another light. Writes data/views.json."""

import json, os, pathlib, sys, time, urllib.request
import cv2, numpy as np
from .lights import frame, info, photo, state
from .size import N

VIEWS = pathlib.Path(__file__).parent.parent / "data/views.json"
LOCAL = f"http://localhost:{os.environ.get('TREE_LOCAL_PORT', '18791')}"


def hamming():
    out = []
    for d in np.random.default_rng(5).permutation(2048):
        b = np.zeros(16, int)
        b[[3, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15]] = [(d >> j) & 1 for j in range(11)]
        for q in (1, 2, 4, 8):
            b[q] = sum(b[j] for j in range(1, 16) if j & q and j != q) % 2
        if 4 <= b[1:].sum() <= 11:
            out.append(b[1:])
        if len(out) == N:
            return np.array(out)


CODE = hamming()
LOOK = {tuple(c): i for i, c in enumerate(CODE)}
BITS = CODE.shape[1]
NEED = min(45, max(25, N // 6))  # lights a view must show to be useful


def note(text, reset=False):
    h = {"X-Local": "1", **({"X-Reset": "1"} if reset else {})}
    urllib.request.urlopen(urllib.request.Request(LOCAL + "/note", text.encode(), h), timeout=3).read()


def finished():
    try:
        return urllib.request.urlopen(LOCAL + "/done", timeout=3).read() == b"1"
    except OSError:
        return False


def show(bit, level=110):
    f = np.zeros((N, 3), np.uint8)
    on = CODE[:, bit] == 1
    f[on, 0] = level
    f[~on, 2] = level
    return f


def blobs(im):
    g = cv2.GaussianBlur(np.maximum(im[:, :, 0], im[:, :, 2]).astype(np.float32), (0, 0), 1.0)
    hp = g - cv2.GaussianBlur(g, (0, 0), 9)
    ys, xs = np.nonzero((hp >= cv2.dilate(hp, np.ones((7, 7))) - 1e-3) & (hp > 14))
    o = np.argsort(-hp[ys, xs])[: max(900, N * 3 // 2)]
    pts = []
    for x, y in zip(xs[o], ys[o]):
        a, b = max(0, x - 3), max(0, y - 3)
        w = np.clip(hp[b : y + 4, a : x + 4], 0, None) ** 2
        s = w.sum()
        yy, xx = np.mgrid[b : b + w.shape[0], a : a + w.shape[1]]
        pts.append(((w * xx).sum() / s, (w * yy).sum() / s))
    rb = cv2.GaussianBlur(im[:, :, 2].astype(np.float32) - im[:, :, 0], (0, 0), 1.6)
    P = np.array(pts, np.float32).reshape(-1, 2)
    c = rb[P[:, 1].astype(int), P[:, 0].astype(int)] if len(P) else np.zeros(0)
    return P, c, cv2.GaussianBlur(np.clip(hp, 0, 60), (0, 0), 3)


def decode(ims):
    """Follow each spot through the images and read its colours. Returns {light: (x, y)} at the middle image, and total sway."""
    B = [blobs(i) for i in ims]
    if min(len(b[0]) for b in B) < 20:
        return {}, 0
    mid = len(B) // 2
    P0 = B[mid][0]
    tr = np.full((len(P0), len(B)), np.nan)
    tr[:, mid] = B[mid][1]
    sway = 0
    for order in (range(mid + 1, len(B)), range(mid - 1, -1, -1)):
        cur, last, alive = P0.copy(), mid, np.ones(len(P0), bool)
        for j in order:
            (dx, dy), _ = cv2.phaseCorrelate(B[last][2], B[j][2])
            sway += np.hypot(dx, dy)
            Q = B[j][0]
            pred = cur + [dx, dy]
            for tol in (9, 5):
                D = np.linalg.norm(pred[:, None] - Q[None], axis=2)
                n = D.argmin(1)
                ok = (D[np.arange(len(pred)), n] < tol) & (D.argmin(0)[n] == np.arange(len(pred)))
                if ok.sum() < 12:
                    break
                M, _ = cv2.estimateAffinePartial2D(cur[ok], Q[n[ok]], ransacReprojThreshold=3)
                if M is not None:
                    pred = cur @ M[:, :2].T.astype(np.float32) + M[:, 2].astype(np.float32)
            alive &= ok
            tr[ok & alive, j] = B[j][1][n[ok & alive]]
            cur = np.where(ok[:, None], Q[n], pred)
            last = j
    out = {}
    for p, v in zip(P0, tr):
        if np.isnan(v).any():
            continue
        lo, hi = np.sort(v)[:3].mean(), np.sort(v)[-3:].mean()
        m = (lo + hi) / 2
        if hi - lo < 14 or np.abs(v - m).min() < 0.18 * (hi - lo):
            continue
        i = LOOK.get(tuple((v > m).astype(int)))
        if i is not None and (i not in out or hi - lo > out[i][2]):
            out[i] = (float(p[0]), float(p[1]), float(hi - lo))
    return {i: v[:2] for i, v in out.items()}, sway


def grab():
    ims = []
    for b in range(BITS):
        f = show(b)
        frame(f)
        t = time.time()
        time.sleep(0.09)
        frame(f)
        ims.append(photo(after=t + 0.24, wait=3))
    return ims


if __name__ == "__main__":
    limit = float(sys.argv[1]) if len(sys.argv) > 1 else 420
    views = []
    note("Get the whole tree in view and hold still", True)
    info()
    state(on=True, bri=90)
    t0 = time.time()
    fails = 0
    while time.time() - t0 < limit and not finished():
        try:
            if urllib.request.urlopen(LOCAL + "/latest.jpg", timeout=3).headers["X-Source"] != "phone":
                raise RuntimeError
            note(f"HOLD STILL...  ({len(views)} views so far)")
            frame(show(0))
            time.sleep(0.7)
            ims = grab()
        except (RuntimeError, OSError):
            time.sleep(1)
            continue
        v, sway = decode(ims)
        size = [ims[0].shape[1], ims[0].shape[0]]
        print(f"{time.time() - t0:.0f}s view: {len(v)} lights, sway {sway:.0f}px, {size}", flush=True)
        if len(v) >= NEED:
            views.append({"size": size, "pts": v})
            VIEWS.write_text(json.dumps(views))
            fails = 0
            seen = len({i for q in views for i in q["pts"]})
            msg = f"GOT IT! View {len(views)}, {seen} lights found. Take ONE step sideways around the tree"
            frame(np.tile(np.uint8([0, 60, 0]), (N, 1)))
        else:
            fails += 1
            msg = (
                "That one was shaky. Stay there and hold steadier"
                if fails < 3
                else "Not enough lights seen. Get closer, with the whole tree in view"
            )
            frame(np.tile(np.uint8([70, 25, 0]), (N, 1)))
        note(msg)
        for _ in range(4):
            time.sleep(0.8)
            frame(np.tile(np.uint8([0, 60, 0] if len(v) >= NEED else [70, 25, 0]), (N, 1)))
    note("Scan finished. Calculating the 3D map...")
    print("views", len(views))
