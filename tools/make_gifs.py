"""Draw the README GIFs from the measured tree. Usage: python tools/make_gifs.py"""

import pathlib, sys
import cv2, numpy as np
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from contact_sheet import person
from treelights.programs import BANDS, PROGRAMS, load, make

OUT = pathlib.Path(__file__).parent.parent / "docs"
W, H, FPS = 230, 300, 15


def draw(c, o, yaw):
    big = np.zeros((H * 2, W * 2, 3), np.float32)
    cy, sy = np.cos(yaw), np.sin(yaw)
    a = c.x * cy + c.y * sy
    b = -c.x * sy + c.y * cy
    f = 2.6 / (2.6 + b)
    for i in np.argsort(-b):
        if c.off[i]:
            continue
        p = (int(W + a[i] * 480 * f[i]), int(H * 2 - 50 - c.z[i] * 480 * f[i]))
        near = np.clip(0.75 - b[i] * 1.1, 0.3, 1)
        cv2.circle(big, p, int(5 * f[i] + 0.5), (np.clip(o[i], 0, 1) ** 0.7 * 255 * near + 9).tolist(), -1, cv2.LINE_AA)
    return np.clip(
        cv2.resize(big + cv2.GaussianBlur(big, (0, 0), 9) * 1.1, (W, H), interpolation=cv2.INTER_AREA) + [12, 19, 16],
        0,
        255,
    ).astype(np.uint8)


def mover(t):
    """A made-up person who waves, so no real person is in the pictures."""
    p = person()
    m = p["mask"].copy()
    s = int(round(4 * np.sin(t * 4)))
    m[:, :] = np.roll(m, s, 1)
    m[20:34] = np.roll(m[20:34], int(4 * np.sin(t * 8)), 0) if s else m[20:34]
    J = {k: (x + s / 64, y + (0.12 * np.sin(t * 4) if "wrist" in k else 0)) for k, (x, y) in p["joints"].items()}
    return {**p, "mask": m, "joints": J}


def strip(name, keys, seconds=4, turn=True):
    films = []
    for k in keys:
        c = load()
        f = make(k)
        c.dt = 1 / 30
        c.text = "HI"
        film = []
        for n in range(int((seconds + 2) * 30)):
            c.t = n / 30
            c.person = mover(c.t) if "camera" in PROGRAMS[k][3] and n % 2 == 0 else c.person
            a = np.full(BANDS, 0.35)
            a[:3] += 0.4 * np.exp(-((c.t * 2) % 1) * 5)
            a[3:] += 0.3 * np.abs(np.sin(c.t * (2 + np.arange(BANDS - 3) * 0.6)))
            c.sound.feed(a)
            c.sound.step(1 / 30)
            o = f(c)
            if n >= 60 and n % 2 == 0:
                film.append(draw(c, o, (n - 60) / (seconds * 30) * 2 * np.pi if turn else 0))
        films.append(film)
    frames = [Image.fromarray(np.hstack(q)) for q in zip(*films)]
    OUT.mkdir(exist_ok=True)
    pal = Image.fromarray(np.vstack([np.asarray(q) for q in frames[::6]])).quantize(160)
    frames = [q.quantize(palette=pal, dither=Image.Dither.NONE) for q in frames]
    f = OUT / f"{name}.gif"
    frames[0].save(f, save_all=True, append_images=frames[1:], duration=int(1000 / FPS), loop=0, optimize=True)
    print(f.name, f.stat().st_size // 1024, "KB")


STRIPS = {
    "3d": (["whirlpool", "fireworks", "cube", "galaxy"], 4, True),
    "christmas": (["classic", "candy", "sleigh", "fire"], 4, True),
    "music": (["party", "equalizer", "waves", "disco"], 4, False),
    "you": (["dance", "burning", "echo", "dancer"], 4, False),
}
if __name__ == "__main__":
    for k in sys.argv[1:] or STRIPS:
        strip(k, *STRIPS[k])
