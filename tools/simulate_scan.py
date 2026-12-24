"""Check the 3D solver on a simulated tree with camera noise and wrong readings. Usage: python tools/simulate_scan.py [lights]"""

import pathlib, sys, time
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from treelights.solve import solve

N = int(sys.argv[1]) if len(sys.argv) > 1 else 600
M = N * 5 // 6  # the rest hang beside the tree
g = np.random.default_rng(0)
h = np.sort(g.random(M)) * 1.8
a = np.arange(M) * 0.35
rr = (1.9 - h) * 0.35 * (0.75 + 0.3 * g.random(M))
X = np.vstack(
    [
        np.c_[rr * np.cos(a), rr * np.sin(a), h],
        np.c_[0.8 + g.random(N - M), 0.3 + g.random(N - M) * 0.5, g.random(N - M) * 1.6],
    ]
)


def test(arc, n, noise, wrong):
    vs = []
    for th in np.linspace(-arc / 2, arc / 2, n):
        th = np.radians(th)
        c = np.array([2.6 * np.sin(th), -2.6 * np.cos(th), 1.3 + g.normal(0, 0.1)])
        z = np.array([0, 0, 0.9]) - c
        z /= np.linalg.norm(z)
        x = np.cross(z, [0, 0, 1])
        x /= np.linalg.norm(x)
        R = np.array([x, np.cross(z, x), z])
        Y = (X - c) @ R.T
        uv = (
            1000 * Y[:, :2] / Y[:, 2:] * (1 + 0.05 * ((Y[:, :2] / Y[:, 2:]) ** 2).sum(1, keepdims=True))
            + [640, 360]
            + g.normal(0, noise, (N, 2))
        )
        vis = ((X[:, :2] @ (c[:2] / np.linalg.norm(c[:2]))) > -0.05) | (np.arange(N) >= M)
        vis &= g.random(N) < 0.5
        vis &= (uv > [0, 0]).all(1) & (uv < [1280, 720]).all(1)
        p = {int(i): uv[i].tolist() for i in np.nonzero(vis)[0]}
        for i in g.choice(list(p), int(wrong * len(p)), False):
            p[int(i)] = [float(g.random() * 1280), float(g.random() * 720)]
        vs.append({"size": [1280, 720], "pts": p})
    t = time.time()
    r = solve(vs)
    P = r["pts"]
    k = sorted(P)
    A = np.array([P[i] for i in k])
    B = X[k]
    good = np.ones(len(k), bool)
    for _ in range(5):
        ca, cb = A[good].mean(0), B[good].mean(0)
        U, S, Vt = np.linalg.svd((B[good] - cb).T @ (A[good] - ca))
        D = np.diag([1, 1, np.linalg.det(U @ Vt)])
        s = (S * np.diag(D)).sum() / ((A[good] - ca) ** 2).sum()
        e = np.linalg.norm((A - ca) @ (s * U @ D @ Vt).T + cb - B, axis=1)
        good = e < max(0.03, 3 * np.median(e))
    print(
        f"arc {arc} views {n}: cams {len(r['cams'])}/{n}, lights {len(k)}, median err {np.median(e) * 100:.1f}cm, 95% {np.percentile(e, 95) * 100:.1f}cm, focal {r['f']:.0f} (1000), {time.time() - t:.0f}s",
        flush=True,
    )


test(120, 10, 1.0, 0.03)
test(320, 16, 1.5, 0.03)
