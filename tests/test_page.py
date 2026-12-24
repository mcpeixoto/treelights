"""Runs the page's own picture loop in Node, with a slow or broken connection."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

JS = (Path(__file__).parent.parent / "web" / "app.js").read_text()

HARNESS = """
let colors = null, n = 0, down = %s;
const document = { hidden: false }, seen = [], waiting = { now: 0, most: 0 };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const get = async () => {
  const id = ++n;
  waiting.most = Math.max(waiting.most, ++waiting.now);
  await wait(id %% 5 ? 200 : 330);
  waiting.now--;
  if (down) throw new Error('gone');
  return { ok: true, arrayBuffer: async () => new Uint8Array([id]).buffer };
};
%s
pull();
setInterval(() => { if (colors && colors[0] !== seen[seen.length - 1]) seen.push(colors[0]); }, 2);
setTimeout(() => { console.log(JSON.stringify({ seen, asked: n, most: waiting.most })); process.exit(); }, 3000);
"""


def run(down):
    if not shutil.which("node"):
        pytest.skip("needs Node")
    loop = JS[JS.index("async function pull() {") : JS.index("const wait = (ms)")]
    out = subprocess.run(["node", "-e", HARNESS % (down, loop)], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_slow_connection_stays_smooth():
    r = run("false")
    assert len(r["seen"]) >= 24  # one at a time gives about 12
    assert r["seen"] == sorted(r["seen"])  # never steps back to an older picture
    assert r["most"] <= 4


def test_broken_connection_is_not_flooded():
    assert run("true")["asked"] <= 10
