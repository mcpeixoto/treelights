"""Turn data/views.json (light positions seen from many angles) into 3D positions, data/tree.json."""

import itertools, json, pathlib
import cv2, numpy as np
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix

DATA = pathlib.Path(__file__).parent.parent / "data"


def rot(r):
    return cv2.Rodrigues(np.asarray(r, float))[0]


def solve(views, verbose=True):
    V = [{int(i): np.array(p, float) - np.array(v["size"]) / 2 for i, p in v["pts"].items()} for v in views]
    best = None
    for f0 in (800.0, 1000.0, 1250.0):
        r = attempt(V, f0)
        if r and (best is None or (len(r["cams"]), -r["err"]) > (len(best["cams"]), -best["err"])):
            best = r
    return best


def attempt(V, f):
    K = np.diag([f, f, 1.0])
    pairs = []
    for a, b in itertools.combinations(range(len(V)), 2):
        c = sorted(set(V[a]) & set(V[b]))
        if len(c) < 25:
            continue
        A, B = np.array([V[a][i] for i in c]), np.array([V[b][i] for i in c])
        E, m = cv2.findEssentialMat(A, B, K, cv2.RANSAC, 0.999, 3.0)
        if E is None or E.shape != (3, 3):
            continue
        n, R, t, m2, X = cv2.recoverPose(E, A, B, K, distanceThresh=1000, mask=m.copy())
        if n < 20:
            continue
        ang = np.degrees(np.linalg.norm(cv2.Rodrigues(R)[0]))
        pairs.append((n * min(ang, 25), a, b, R, t))
    if not pairs:
        return None
    for _, a, b, R, t in sorted(pairs, key=lambda q: -q[0])[:4]:
        cams = {a: (np.zeros(3), np.zeros(3)), b: (cv2.Rodrigues(R)[0].ravel(), t.ravel())}
        r = grow(V, f, cams)
        if r and len(r["cams"]) >= 0.6 * len(V):
            return r
    return r


def triangulate(V, f, cams):
    pts = {}
    for i in set().union(*[V[c] for c in cams]):
        rows, use = [], [c for c in cams if i in V[c]]
        if len(use) < 2:
            continue
        for c in use:
            P = np.hstack([rot(cams[c][0]), np.reshape(cams[c][1], (3, 1))])
            u = V[c][i] / f
            rows += [u[0] * P[2] - P[0], u[1] * P[2] - P[1]]
        X = np.linalg.svd(np.array(rows))[2][-1]
        X = X[:3] / X[3]
        rays = []
        ok = True
        for c in use:
            Y = rot(cams[c][0]) @ X + cams[c][1]
            ok &= Y[2] > 0 and np.hypot(*(f * Y[:2] / Y[2] - V[c][i])) < 12
            r = rot(cams[c][0]).T @ np.array([*V[c][i] / f, 1])
            rays.append(r / np.linalg.norm(r))
        spread = max(np.degrees(np.arccos(np.clip(p @ q, -1, 1))) for p, q in itertools.combinations(rays, 2))
        if ok and spread > 3:
            pts[i] = X
    return pts


def bundle(V, f, cams, pts, k1=0.0):
    C, I = sorted(cams), sorted(pts)
    ci, ii = {c: n for n, c in enumerate(C)}, {i: n for n, i in enumerate(I)}
    ob = [(ci[c], ii[i], *V[c][i]) for c in C for i in V[c] if i in ii]
    cc, pp = np.array([o[0] for o in ob]), np.array([o[1] for o in ob])
    uv = np.array([o[2:] for o in ob])
    nc = len(C) * 6
    x0 = np.concatenate(
        [np.concatenate([*cams[c]]) for c in C] + [np.array([pts[i] for i in I]).ravel(), [np.log(f), k1]]
    )

    def res(x):
        cam = x[:nc].reshape(-1, 6)
        X = x[nc:-2].reshape(-1, 3)
        R = np.array([rot(c[:3]) for c in cam])
        Y = np.einsum("nij,nj->ni", R[cc], X[pp]) + cam[cc, 3:]
        q = Y[:, :2] / np.maximum(Y[:, 2:], 1e-3)
        r2 = (q**2).sum(1, keepdims=True)
        return (np.exp(x[-2]) * q * (1 + x[-1] * r2) - uv).ravel()

    S = lil_matrix((len(ob) * 2, len(x0)), dtype=int)
    n = np.arange(len(ob))
    for s in range(6):
        for d in (0, 1):
            S[2 * n + d, cc * 6 + s] = 1
    for s in range(3):
        for d in (0, 1):
            S[2 * n + d, nc + pp * 3 + s] = 1
    S[:, -2:] = 1
    s = least_squares(res, x0, jac_sparsity=S, loss="soft_l1", f_scale=2.0, x_scale="jac", max_nfev=60)
    x = s.x
    e = np.hypot(*res(x).reshape(-1, 2).T)
    cam = x[:nc].reshape(-1, 6)
    X = x[nc:-2].reshape(-1, 3)
    bad = {(C[a], I[b]) for a, b, q in zip(cc, pp, e) if q > 8}
    return (
        {c: (cam[n][:3], cam[n][3:]) for c, n in ci.items()},
        {i: X[n] for i, n in ii.items()},
        float(np.exp(x[-2])),
        float(x[-1]),
        e,
        bad,
    )


def grow(V, f, cams):
    V = [dict(v) for v in V]
    pts = triangulate(V, f, cams)
    k1 = 0.0
    e = np.array([99.0])
    if len(pts) < 15:
        return None
    while True:
        cams, pts, f, k1, e, bad = bundle(V, f, cams, pts, k1)
        for c, i in bad:
            V[c].pop(i, None)
        cams = {c: q for c, q in cams.items() if len(set(V[c]) & set(pts)) >= 10}
        pts = {**triangulate(V, f, cams), **{i: p for i, p in pts.items() if sum(i in V[c] for c in cams) >= 2}}
        todo = sorted((c for c in range(len(V)) if c not in cams), key=lambda c: -len(set(V[c]) & set(pts)))
        added = False
        for c in todo:
            k = [i for i in V[c] if i in pts]
            if len(k) < 12:
                break
            ok, r, t, inl = cv2.solvePnPRansac(
                np.array([pts[i] for i in k]),
                np.array([V[c][i] for i in k]),
                np.diag([f, f, 1.0]),
                None,
                reprojectionError=10,
                iterationsCount=500,
                flags=cv2.SOLVEPNP_SQPNP,
            )
            if ok and inl is not None and len(inl) >= max(10, 0.4 * len(k)):
                cams[c] = (r.ravel(), t.ravel())
                added = True
                break
        if not added:
            break
        pts.update({i: p for i, p in triangulate(V, f, cams).items() if i not in pts})
    cams, pts, f, k1, e, bad = bundle(V, f, cams, pts, k1)
    n = {i: sum(i in V[c] and (c, i) not in bad for c in cams) for i in pts}
    return {
        "cams": cams,
        "pts": {i: p for i, p in pts.items() if n[i] >= 2},
        "f": f,
        "k1": k1,
        "err": float(np.median(e)),
        "seen": n,
    }


def upright(r):
    """Axes: x right, y away, z up (from how the tablet was held); tree 0..1 tall, trunk at x=y=0."""
    up = -np.mean([rot(q[0]).T @ [0, 1, 0] for q in r["cams"].values()], axis=0)
    up /= np.linalg.norm(up)
    first = rot(r["cams"][min(r["cams"])][0]).T @ [0, 0, 1]
    y = first - up * (first @ up)
    y /= np.linalg.norm(y)
    M = np.array([np.cross(y, up), y, up])
    P = {i: M @ p for i, p in r["pts"].items()}
    T = np.array([p for i, p in P.items() if i < 500])
    med = np.median(T, 0)
    T = T[np.linalg.norm(T - med, axis=1) < 3.5 * np.median(np.linalg.norm(T - med, axis=1))]
    lo, hi = np.percentile(T[:, 2], [1, 99])
    c = [np.median(T[:, 0]), np.median(T[:, 1])]
    return {i: ((p - [*c, lo]) / (hi - lo)).tolist() for i, p in P.items()}


if __name__ == "__main__":
    r = solve(json.loads((DATA / "views.json").read_text()))
    P = upright(r)
    (DATA / "tree.json").write_text(json.dumps({"leds": P, "seen": r["seen"]}))
    print(
        f"cameras {len(r['cams'])}, lights in 3D {len(P)}, seen from 3+ angles {sum(v > 2 for v in r['seen'].values())}, typical error {r['err']:.2f}px, focal {r['f']:.0f}, k1 {r['k1']:.3f}"
    )
