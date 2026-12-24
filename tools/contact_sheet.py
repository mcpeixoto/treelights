"""Draw every program on the measured tree, front view, three moments each. Usage: python tools/contact_sheet.py [group] [out.png]"""

import pathlib, sys, time
import cv2, numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from treelights.programs import N, PROGRAMS, load, make


def draw(c, o, w=150, h=230):
    im = np.zeros((h, w, 3), np.float32)
    order = np.argsort(-(-c.x * np.sin(c.front) + c.y * np.cos(c.front)))
    o = np.clip(o, 0, 1)
    for i in order:
        x, y = int(w / 2 + c.side[i] * 190), int(h - 14 - c.z[i] * 200)
        b = 1 if c.face[i] else 0.35
        if 0 <= x < w and 0 <= y < h:
            cv2.circle(im, (x, y), 3, (o[i][::-1] ** 0.6 * 255 * b).tolist(), -1)
    return cv2.addWeighted(im, 1, cv2.GaussianBlur(im, (0, 0), 5), 0.8, 0)


def person():
    yy, xx = np.mgrid[0:96, 0:64]
    m = (
        ((xx - 32) ** 2 + (yy - 12) ** 2 < 90)
        | ((np.abs(xx - 32) < 11) & (yy > 22) & (yy < 58))
        | ((np.abs(np.abs(xx - 32) - 6) < 5) & (yy >= 58))
        | ((np.abs((yy - 26) - -0.8 * (np.abs(xx - 32) - 10)) < 5) & (np.abs(xx - 32) > 9))
    )
    rgb = np.zeros((96, 64, 3)) + [0.8, 0.55, 0.4]
    rgb[22:58] = [0.8, 0.15, 0.1]
    rgb[58:] = [0.15, 0.25, 0.7]
    J = {
        "nose": (0.5, 0.87),
        "neck": (0.5, 0.76),
        "root": (0.5, 0.42),
        "left_shoulder": (0.35, 0.73),
        "right_shoulder": (0.65, 0.73),
        "left_elbow": (0.2, 0.82),
        "right_elbow": (0.8, 0.82),
        "left_wrist": (0.1, 0.97),
        "right_wrist": (0.9, 0.97),
        "left_knee": (0.4, 0.22),
        "right_knee": (0.6, 0.22),
        "left_ankle": (0.38, 0.03),
        "right_ankle": (0.62, 0.03),
    }
    return {"mask": m.astype(float), "rgb": rgb, "joints": J}


if __name__ == "__main__":
    group = sys.argv[1] if len(sys.argv) > 1 else ""
    out = sys.argv[2] if len(sys.argv) > 2 else "contact_sheet.png"
    tiles, slow = [], []
    for k, v in PROGRAMS.items():
        if group and v[1] != group:
            continue
        c = load()
        f = make(k)
        row = []
        c.dt = 1 / 30
        c.person = person() if "camera" in v[3] else None
        T = time.time()
        for n in range(181):
            c.t = n / 30
            c.sound.feed(
                0.35
                + 0.3 * np.abs(np.sin(c.t * (3 + np.arange(12) * 0.7)))
                + 0.25 * ((c.t * 2) % 1 < 0.12) * (np.arange(12) < 3)
            )
            c.sound.step(1 / 30)
            o = f(c)
            assert o.shape == (N, 3) and np.isfinite(o).all(), k
            if n in (40, 95, 150):
                row.append(draw(c, o))
        slow.append(((time.time() - T) / 181 * 1000, k))
        im = np.clip(np.hstack(row), 0, 255).astype(np.uint8)
        cv2.putText(im, v[0], (6, 16), 0, 0.5, (255, 255, 255), 1)
        tiles.append(im)
    while len(tiles) % 4:
        tiles.append(np.zeros_like(tiles[0]))
    cv2.imwrite(out, np.vstack([np.hstack(tiles[i : i + 4]) for i in range(0, len(tiles), 4)]))
    print(len(PROGRAMS), "programs; slowest ms:", [(round(a, 1), b) for a, b in sorted(slow)[-4:]])
