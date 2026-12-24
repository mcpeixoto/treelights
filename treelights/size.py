"""How many lights there are, and which map belongs to them."""

import json, os, pathlib
import numpy as np

DATA = pathlib.Path(__file__).parent.parent / "data"
SAMPLE = DATA / "tree.json"  # the example tree that comes with the program
OWN = DATA / "my_tree.json"  # written by your own scan, and never part of the repository
MOST = 1976  # the scan has this many safe blink codes


def read_map():
    """Your own map when there is one, else the example."""
    return json.loads((OWN if OWN.exists() else SAMPLE).read_text())["map"]


def cone(n):
    """A tidy made-up tree, for a light count that has not been scanned yet."""
    z = 1 - np.sqrt(np.linspace(1, 0, n))
    a = np.arange(n) * 2.39996
    r = 0.33 * (1 - z) + 0.01
    return {
        "pos": np.c_[r * np.cos(a), r * np.sin(a), z].round(4).tolist(),
        "measured": [],
        "off_tree": [],
        "guess": [],
        "tilt": [0, 0],
    }


def count(env=os.environ):
    n = int(env.get("TREE_COUNT") or len(read_map()["pos"]))
    if not 100 <= n <= MOST:
        raise SystemExit(f"TREE_COUNT must be between 100 and {MOST}, not {n}.")
    return n


def fitting_map(n):
    m = read_map()
    return m if len(m["pos"]) == n else cone(n)


N = count()
