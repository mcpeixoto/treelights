"""Clean the raw 3D positions and prepare them for effects. Reads and updates data/tree.json."""

import json, pathlib
import numpy as np
from scipy.optimize import least_squares

FILE = pathlib.Path(__file__).parent.parent / "data/tree.json"
N = 600


def straighten(P):
    """Stand the tree up: find the trunk line that best explains the lights as a cone, and make it the z axis."""

    def turn(q):
        a, b = q[:2]
        Rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
        Ry = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
        return Rx @ Ry

    def res(q):
        Y = P @ turn(q).T - [q[2], q[3], 0]
        return np.hypot(Y[:, 0], Y[:, 1]) - q[4] * np.clip(q[5] - Y[:, 2], 0, None)

    s = least_squares(
        res,
        [0, 0, 0, 0, 0.25, 1.15],
        loss="soft_l1",
        f_scale=0.05,
        bounds=([-0.3, -0.3, -0.3, -0.3, 0.05, 1.0], [0.3, 0.3, 0.3, 0.3, 0.6, 1.8]),
    )
    return turn(s.x), np.array([s.x[2], s.x[3], 0]), s.x


def build(leds):
    L = {int(i): np.array(p, float) for i, p in leds.items()}
    near = lambda i: [np.linalg.norm(L[i] - L[j]) for j in (i - 2, i - 1, i + 1, i + 2) if j in L]
    L = {i: p for i, p in L.items() if not near(i) or min(near(i)) < 0.22}
    k = np.array(sorted(L))
    P = np.array([L[i] for i in k])
    core = np.hypot(P[:, 0], P[:, 1]) < 0.42
    R, c, q = straighten(P[core])
    P = P @ R.T - c
    Z = P[core]
    lo, hi = np.percentile(Z[:, 2], [1, 99.5])
    P = (P - [0, 0, lo]) / (hi - lo)
    cone = q[4] * np.clip((q[5] - lo) / (hi - lo) - P[:, 2], 0.05, None)
    off = np.hypot(P[:, 0], P[:, 1]) > cone * 1.9 + 0.1
    full = np.stack([np.interp(np.arange(N), k, P[:, a]) for a in range(3)], 1)
    far = np.array([np.abs(k - i).min() for i in range(N)])
    offs = np.interp(np.arange(N), k, off.astype(float)) > 0.5
    return {
        "pos": full.round(4).tolist(),
        "measured": [int(i) for i in k],
        "off_tree": np.nonzero(offs)[0].tolist(),
        "guess": np.nonzero(far > 5)[0].tolist(),
        "tilt": [float(v) for v in q[:2]],
    }


def same_way(new, old):
    """Turn a new map so it faces like the old one, wherever the scan started. The scenery and the front then still fit."""
    A, B = np.array(new["pos"])[:, :2], np.array(old["pos"])[:, :2]
    both = [
        i for i in set(new["measured"]) & set(old["measured"]) if i not in set(new["off_tree"]) | set(old["off_tree"])
    ]
    if len(both) < 30:
        return new
    z = (A[both] @ [1, 1j]).conj() * (B[both] @ [1, 1j])
    if abs(z.sum()) < 0.5 * np.abs(z).sum():
        return new  # the lights were moved around, so there is no old direction to keep
    t = np.angle(z.sum())
    A = A @ np.array([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]])
    new["pos"] = [[round(float(x), 4), round(float(y), 4), p[2]] for (x, y), p in zip(A, new["pos"])]
    return new


def quality(m):
    P = np.array(m["pos"])
    k = m["measured"]
    d = [np.linalg.norm(P[i] - P[i + 1]) for i in k if i + 1 in set(k)]
    return {
        "measured": len(k),
        "neighbour": float(np.median(d)),
        "neighbour95": float(np.percentile(d, 95)),
        "tilt_deg": float(np.degrees(np.hypot(*m["tilt"]))),
    }


if __name__ == "__main__":
    d = json.loads(FILE.read_text())
    d["map"] = build(d["leds"])
    FILE.write_text(json.dumps(d))
    print(quality(d["map"]), "off tree", len(d["map"]["off_tree"]), "guessed", len(d["map"]["guess"]))
