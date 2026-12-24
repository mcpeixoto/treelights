"""The tree app. Tablet: http://<this computer's address>:8000   This computer: http://localhost:18791
Draws the programs, sends them to the lights, serves the page, and tracks people from the tablet camera."""

import datetime, hashlib, http.server, json, os, pathlib, random, signal, socket, ssl, subprocess, sys, threading, time
import numpy as np
from . import lights, treemap
from .programs import BANDS, N, PROGRAMS, load, make
from .size import fitting_map
from .stats import Stats

HERE = pathlib.Path(__file__).parent.parent
PORT = int(os.environ.get("TREE_PORT", 8000))
LOCAL = int(os.environ.get("TREE_LOCAL_PORT", 18791))
NAME = (
    subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True).stdout.strip()
    if sys.platform == "darwin"
    else socket.gethostname()
).lower() + ".local"


def lan():
    """This computer's address on the home network, or ''."""
    if sys.platform == "darwin":
        for i in ("en0", "en1"):
            a = subprocess.run(["/usr/sbin/ipconfig", "getifaddr", i], capture_output=True, text=True).stdout.strip()
            if a:
                return a
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as q:
        try:
            q.connect(("192.0.2.1", 9))
            return q.getsockname()[0]  # nothing is sent, this only asks which address would be used
        except OSError:
            return ""


SAVE = HERE / "settings.json"
IDLE_MA = N  # what the lights use while dark, about 1 mA each
ROUTINE = [
    ["vortex", 60],
    ["spread", 60],
    ["whirlpool", 60],
    ["slicer", 45],
    ["lighthouse", 45],
    ["fireworks", 60],
    ["galaxy", 45],
]
ROUTINE += [["storm", 45], ["sweep", 45], ["door", 45], ["comets", 45], ["cube", 45], ["sleigh", 60], ["donut", 45]]
ROUTINE += [["plasma", 45], ["helix", 45], ["ripples", 45]]
NOTE = {"text": "", "done": False}
EMPTY = {"jpg": b"", "t": 0.0, "n": 0}
SRC = {"mac": dict(EMPTY), "phone": dict(EMPTY)}


def pool(k):
    """Shuffle stays with programs that need the same thing: music with music, camera with camera, the rest together."""
    kind = lambda q: "camera" if "camera" in PROGRAMS[q][3] else "mic" if "mic" in PROGRAMS[q][3] else "show"
    return [q for q, v in PROGRAMS.items() if kind(q) == kind(k) and "text" not in v[3] and q != "solid"]


def minutes(s):
    h, m = s.split(":")
    if len(s) != 5 or not (0 <= int(h) <= 23 and 0 <= int(m) <= 59):
        raise ValueError(s)
    return int(h) * 60 + int(m)


def window(hours, now):
    """The first time window that is open now, or None. A window that ends after midnight belongs to the day it starts."""
    t, day = now.hour * 60 + now.minute, now.weekday()
    for w in hours:
        a, b = minutes(w["from"]), minutes(w["to"])
        if (a <= t < b if a < b else t >= a) and day in w["days"]:
            return w
        if a > b and t < b and (day - 1) % 7 in w["days"]:
            return w
    return None


def scenery():
    """Presents and stairs around the tree. Only for the picture on the page."""
    own = HERE / "data/my_scene.json"
    if own.exists() or not treemap.OWN.exists():  # our presents make no sense around your tree
        try:
            return json.loads((own if own.exists() else HERE / "data/scene.json").read_text())
        except (OSError, ValueError):
            pass
    return {"floor": -0.06, "gifts": []}


class Engine:
    def __init__(self):
        self.lock = threading.RLock()
        self.cfg = {
            "program": "vortex",
            "on": True,
            "auto": False,
            "every": 25,
            "bri": 0.8,
            "speed": 1.0,
            "color": "#ff2a1a",
            "text": "HELLO",
            "front": 0.0,
            "mirror": True,
            "routine_on": False,
            "routine": ROUTINE,
            "hours_on": False,
            "hours": [{"from": "18:00", "to": "00:00", "days": [0, 1, 2, 3, 4, 5, 6], "play": "routine"}],
            "window": None,
            "home": {
                "play": "one",
                "program": "classic",
                "color": "#ff2a1a",
                "text": "HELLO",
                "speed": 1.0,
                "bri": 1.0,
            },
            "home_after": 0,
        }
        try:
            self.cfg.update({k: v for k, v in json.loads(SAVE.read_text()).items() if k in self.cfg})
        except (OSError, ValueError):
            pass
        self.limit(1500)
        self.stats = Stats()
        self.scene = load()
        self.out = np.zeros((N, 3), np.uint8)
        self.gain = 1.0
        self.paused = False
        self.online = False
        self.person_t = 0.0
        self.fps = 0.0
        self.prev = None
        self.fade = 1.0
        self.since = time.time()
        self.error = ""
        self.step = -1
        self.touched = self.fed = time.time()  # last choice by a person, last picture or sound
        self.pick(self.cfg["program"] if self.cfg["program"] in PROGRAMS else "vortex")
        self.apply()

    def limit(self, ma):
        """Follow the power limit set in the controller, and stay just under it."""
        self.budget = max(ma, IDLE_MA + 100) - 50
        self.wled_bri = 128 if ma <= 2000 else 255  # half range gives smoother dim colours when power is short

    def pick(self, k):
        self.prev = getattr(self, "fn", None)
        self.fn = make(k)
        self.cfg["program"] = k
        self.fade = 0.0 if self.prev else 1.0
        self.since = time.time()
        self.scene.t = 0.0

    def go_home(self):
        """Show the default look: a program with its settings, the routine, or shuffle."""
        h = self.cfg["home"]
        with self.lock:
            self.cfg.update({k: h[k] for k in ("color", "text", "speed", "bri")})
            self.cfg["routine_on"], self.cfg["auto"] = h["play"] == "routine", h["play"] == "shuffle"
            self.step = -1
            if h["play"] == "routine":
                self.next_step()
            elif self.cfg["program"] != h["program"]:
                self.pick(h["program"])
            self.apply()

    def at_home(self):
        c, h = self.cfg, self.cfg["home"]
        play = "routine" if c["routine_on"] else "shuffle" if c["auto"] else "one"
        same = all(c[k] == h[k] for k in ("speed", "bri"))
        needs = PROGRAMS[h["program"]][3]
        if play == "one":
            same = same and c["program"] == h["program"] and all(c[k] == h[k] for k in ("color", "text") if k in needs)
        return play == h["play"] and same

    def go_home_when_idle(self, now=None):
        """Go back when a camera or music program lost its tablet, or when nobody has chosen anything for a while."""
        now = now or time.time()
        if not self.cfg["on"] or Scan.busy:
            return
        needs = set(PROGRAMS[self.cfg["program"]][3].split())
        lost = needs & {"camera", "mic"} and now - max(self.fed, self.touched) > 120
        after = self.cfg["home_after"] * 60
        playing = self.cfg["auto"] or self.cfg["routine_on"]
        idle = after and not playing and not (needs & {"camera", "mic"}) and now - self.touched > after
        if (lost or idle) and not self.at_home():
            self.go_home()
            self.save()

    def next_step(self):
        steps = self.cfg["routine"]
        if steps:
            self.step = (self.step + 1) % len(steps)
            self.pick(steps[self.step][0])
        else:
            self.cfg["routine_on"] = False

    def save(self):
        tmp = SAVE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.cfg))
        tmp.replace(SAVE)

    def follow_hours(self, now=None):
        """Act only when a window opens or closes, so what somebody chooses by hand stays until then."""
        w = window(self.cfg["hours"], now or datetime.datetime.now()) if self.cfg["hours_on"] else None
        key = json.dumps(w, sort_keys=True) if w else "closed" if self.cfg["hours_on"] else None
        if key == self.cfg["window"]:
            return
        with self.lock:
            self.cfg["window"] = key
            if w:
                self.cfg["on"] = True
                if w["play"] == "home":
                    self.go_home()
                elif w["play"] in ("routine", "shuffle"):
                    self.cfg["routine_on"], self.cfg["auto"] = w["play"] == "routine", w["play"] == "shuffle"
                    self.step = -1
                    if w["play"] == "routine":
                        self.next_step()
                    elif PROGRAMS[self.cfg["program"]][3]:
                        self.pick("classic")
            elif key == "closed":
                self.cfg["on"] = False
            self.save()

    def apply(self):
        c = self.cfg["color"].lstrip("#")
        self.scene.color = (np.array([int(c[i : i + 2], 16) for i in (0, 2, 4)]) / 255) ** 2.0
        self.scene.text = self.cfg["text"].strip() or "TREE"
        self.scene.set_front(self.cfg["front"])

    def update(self, d):
        def steps(v):
            good = lambda q: len(q) == 2 and PROGRAMS[q[0]] and not set(PROGRAMS[q[0]][3].split()) & {"camera", "mic"}
            return isinstance(v, list) and len(v) <= 60 and all(good(q) and 5 <= float(q[1]) <= 3600 for q in v)

        def hours(v):
            good = lambda q: (
                set(q) == {"from", "to", "days", "play"}
                and minutes(q["from"]) != minutes(q["to"])
                and all(type(d) is int and 0 <= d <= 6 for d in q["days"])
                and q["play"] in ("home", "routine", "shuffle", "same")
            )
            return isinstance(v, list) and len(v) <= 12 and all(good(q) for q in v)

        def home(v):
            needs = set(PROGRAMS[v["program"]][3].split())
            return (
                set(v) == {"play", "program", "color", "text", "speed", "bri"}
                and v["play"] in ("one", "routine", "shuffle")
                and not needs & {"camera", "mic"}
                and all(ok[k](v[k]) for k in ("color", "text", "speed", "bri"))
            )

        ok = {
            "home": home,
            "home_after": lambda v: type(v) is int and 0 <= v <= 1440,
            "go_home": lambda v: v is True,
            "step": lambda v: type(v) is int and 0 <= v < len(d.get("routine", self.cfg["routine"])),
            "routine": steps,
            "routine_on": lambda v: isinstance(v, bool),
            "hours": hours,
            "hours_on": lambda v: isinstance(v, bool),
            "program": lambda v: v in PROGRAMS,
            "on": lambda v: isinstance(v, bool),
            "auto": lambda v: isinstance(v, bool),
            "mirror": lambda v: isinstance(v, bool),
            "bri": lambda v: 0 <= float(v) <= 1,
            "speed": lambda v: 0.1 <= float(v) <= 3,
            "every": lambda v: 5 <= float(v) <= 600,
            "color": lambda v: len(v) == 7 and v[0] == "#" and int(v[1:], 16) >= 0,
            "text": lambda v: isinstance(v, str) and len(v) <= 60,
            "front": lambda v: abs(float(v)) < 100,
        }
        for k, v in d.items():
            if k not in ok or not ok[k](v):
                raise ValueError(k)
        self.touched = time.time()
        with self.lock:
            for k, v in d.items():
                if k == "step":
                    continue
                if k == "go_home":
                    self.go_home()
                elif k == "program":
                    self.pick(v) if v != self.cfg["program"] else None
                else:
                    self.cfg[k] = v
            if d.get("auto"):
                self.cfg["routine_on"] = False
            if d.get("routine_on"):
                self.cfg["auto"] = False
                self.step = -1
                self.next_step()
            if "step" in d:  # play the routine from here
                self.cfg.update(routine_on=True, auto=False, on=True)
                self.step = d["step"] - 1
                self.next_step()
            self.apply()
            self.save()
        if "hours" in d or "hours_on" in d:
            if self.cfg["hours_on"] and not window(self.cfg["hours"], datetime.datetime.now()):
                self.cfg["window"] = "closed"  # setting this up at another time of day must not switch the lights off
                self.save()
            else:
                self.follow_hours()

    def frame(self, dt):
        s, c = self.scene, self.cfg
        s.sound.step(dt)
        s.dt = dt * float(c["speed"])
        s.t += s.dt
        o = np.nan_to_num(self.fn(s))
        o = np.broadcast_to(o, (N, 3)) if o.shape != (N, 3) else o
        if self.fade < 1 and self.prev is not None:
            self.fade = min(1, self.fade + dt / 0.7)
            o = np.nan_to_num(self.prev(s)) * (1 - self.fade) + o * self.fade
        o = np.clip(o, 0, 1) * (1 - 0.7 * s.off[:, None])
        lin = o**1.8 * float(c["bri"]) ** 1.5 * bool(c["on"])
        ma = lin.sum() * 18.4 * self.wled_bri / 255
        want = min(1.0, (self.budget - IDLE_MA) / max(ma, 1e-6))
        self.gain = want if want < self.gain else min(want, self.gain + dt * 0.5)
        return (lin * self.gain * 255 + 0.5).astype(np.uint8)

    def run(self):
        last = time.time()
        n, t0 = 0, last
        while True:
            now = time.time()
            dt = min(0.1, now - last)
            last = now
            if not self.paused:
                with self.lock:
                    if self.cfg["auto"] and now - self.since > float(self.cfg["every"]):
                        self.pick(random.choice([k for k in pool(self.cfg["program"]) if k != self.cfg["program"]]))
                    steps, i = self.cfg["routine"], max(0, self.step)
                    if self.cfg["routine_on"] and (i >= len(steps) or now - self.since > float(steps[i][1])):
                        self.next_step()
                    if now - self.person_t > 1.2:
                        self.scene.person = None
                    try:
                        self.out = self.frame(dt)
                    except Exception as e:
                        self.error = f"{self.cfg['program']}: {e!r}"
                        print(self.error, flush=True)
                        self.pick("classic")
                lights.frame(self.out)
            n += 1
            if now - t0 > 2:
                self.fps = n / (now - t0)
                n, t0 = 0, now
            time.sleep(max(0.002, 1 / 40 - (time.time() - now)))

    def clock(self):
        while True:
            try:
                self.follow_hours()
                self.go_home_when_idle()
            except Exception as e:
                self.error = f"hours: {e!r}"
                print(self.error, flush=True)
            time.sleep(2)

    def watch(self):
        """Notice when the controller restarts or the cable comes back, and set it up again."""
        up = 1e9
        while True:
            i = lights.info()
            self.stats.add(i)
            before = self.wled_bri
            if i:
                self.limit(i["leds"].get("maxpwr") or 1500)
            if i and i["uptime"] < up and i["uptime"] < 90 and not self.paused:
                self.go_home()  # the light box was just plugged in
                self.save()
            if i and not self.paused and (not self.online or i["uptime"] < up or before != self.wled_bri):
                try:
                    lights.state(on=True, bri=self.wled_bri, transition=0)
                    print("lights connected", flush=True)
                except RuntimeError:
                    i = None
            self.online = bool(i)
            up = i["uptime"] if i else up
            time.sleep(3)

    def see(self):
        try:
            from .person import Tracker

            track, last = Tracker(), 0.0
        except Exception as e:
            self.error = f"person tracking is not available: {e}"
            print(self.error, flush=True)
            return
        while True:
            d = max(SRC.values(), key=lambda q: q["t"])
            if (
                "camera" in PROGRAMS[self.cfg["program"]][3]
                and d["jpg"]
                and d["t"] != last
                and time.time() - d["t"] < 2
            ):
                last = d["t"]
                try:
                    p = track(d["jpg"], bool(self.cfg["mirror"]))
                except Exception as e:
                    p = None
                    self.error = f"camera: {e!r}"
                    print(self.error, flush=True)
                if p:
                    self.scene.person = p
                    self.person_t = time.time()
            else:
                time.sleep(0.01)


class Scan:
    """New 3D calibration, guided on the tablet. The old map stays unless the new one is clearly good."""

    busy = False

    def run(self):
        f = treemap.OWN
        old = f.read_text() if f.exists() else None
        before = fitting_map(N)
        good = False
        E.paused = True
        try:
            (HERE / "data/views.json").unlink(missing_ok=True)
            subprocess.run([sys.executable, "-m", "treelights.scan", "900"], cwd=HERE, timeout=960)
            NOTE["text"] = "Calculating the 3D map. This takes a few minutes..."
            subprocess.run([sys.executable, "-m", "treelights.solve"], cwd=HERE, timeout=900, check=True)
            d = json.loads(f.read_text())
            d["map"] = treemap.same_way(treemap.build(d["leds"]), before)
            q = treemap.quality(d["map"])
            print(q, flush=True)
            good = q["measured"] >= N * 5 // 12 and q["neighbour95"] < 0.2
            if good:
                f.write_text(json.dumps(d))
        except Exception as e:
            print("scan failed", repr(e), flush=True)
        if not good:
            f.write_text(old) if old else f.unlink(missing_ok=True)
            NOTE["text"] = (
                "That scan was not good enough, so I kept the old map. Try again with 12 or more steady views."
            )
        else:
            with E.lock:
                E.scene = load()
                E.apply()
                E.pick(E.cfg["program"])
            NOTE["text"] = f"3D map ready: {q['measured']} lights measured."
            for g in (110, 0) * 3:
                [(lights.frame(np.tile(np.uint8([0, g, 0]), (N, 1))), time.sleep(0.1)) for _ in range(5)]
        E.paused = False
        E.online = False
        Scan.busy = False


def status():
    p = E.scene.person
    return {
        **E.cfg,
        "online": bool(E.online),
        "link": lights.link_kind(),
        "hearing": bool(E.scene.sound.active),
        "fps": round(E.fps),
        "person": p is not None,
        "scanning": Scan.busy,
        "at_home": E.at_home(),
        "version": VERSION,
        "step": E.step,
        "note": NOTE["text"],
        "limited": bool(E.gain < 0.97),
        "ma": (E.stats.info or {"leds": {}})["leds"].get("pwr") if E.online else None,
        "error": E.error,
    }


STATIC = {
    "": ("web/index.html", "text/html; charset=utf-8"),
    "app.js": ("web/app.js", "text/javascript; charset=utf-8"),
    "icon.svg": ("web/icon.svg", "image/svg+xml"),
    "app.css": ("web/app.css", "text/css; charset=utf-8"),
}


# pages that are already open reload themselves when this changes
VERSION = hashlib.sha256(b"".join((HERE / f).read_bytes() for f, _ in STATIC.values())).hexdigest()[:12]


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60
    wbufsize = 65536
    src = "mac"
    hosts = (f"localhost:{LOCAL}", f"127.0.0.1:{LOCAL}")
    scheme = "http"

    def out(self, body=b"", code=200, kind="text/plain", extra=()):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
            kind = "application/json"
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; media-src 'self' blob:"
        )
        for k, x in extra:
            self.send_header(k, x)
        self.end_headers()
        self.wfile.write(body)

    def name(self):
        return self.path[1:].split("?")[0] if self.headers.get("Host") in self.hosts else None

    def do_GET(self):
        n = self.name()
        if n in STATIC:
            return self.out((HERE / STATIC[n][0]).read_bytes(), kind=STATIC[n][1])
        if n == "time":
            return self.out(repr(time.time()).encode())
        if n == "status":
            return self.out(status())
        if n == "stats":
            return self.out(
                {
                    **E.stats.view(),
                    "online": bool(E.online),
                    "link": lights.link_kind(),
                    "sent": round(E.fps),
                    "expected": N,
                }
            )
        if n == "colors":
            return self.out(E.out.tobytes(), kind="application/octet-stream")
        if n == "map":
            return self.out(
                {
                    "pos": E.scene.P.round(4).tolist(),
                    "scene": scenery(),
                    "off": np.nonzero(E.scene.off)[0].tolist(),
                    "programs": [
                        {"id": k, "name": v[0], "group": v[1], "about": v[2], "needs": v[3].split()}
                        for k, v in PROGRAMS.items()
                    ],
                }
            )
        if self.src == "mac" and n == "done":
            return self.out(b"1" if NOTE["done"] else b"0")
        if self.src == "mac" and n == "latest.jpg":
            k = "phone" if time.time() - SRC["phone"]["t"] < 3 else "mac"
            d = SRC[k]
            if d["jpg"]:
                return self.out(
                    d["jpg"], kind="image/jpeg", extra=[("X-T", str(d["t"])), ("X-N", str(d["n"])), ("X-Source", k)]
                )
        self.out(code=404)

    def do_POST(self):
        n = self.name()
        size = int(self.headers.get("Content-Length") or 0)
        note = self.src == "mac" and n == "note" and self.headers.get("X-Local") == "1"
        if (
            n is None
            or size > 4_000_000
            or not (note or self.headers.get("Origin") in [f"{self.scheme}://{h}" for h in self.hosts])
        ):
            self.close_connection = True
            return self.out(code=403)
        body = self.rfile.read(size)
        try:
            if note:
                NOTE.update(text=body.decode(), done=False if self.headers.get("X-Reset") else NOTE["done"])
                return self.out()
            if n in ("frame", "audio"):
                E.fed = time.time()
            if n == "frame":
                SRC[self.src] = {"jpg": body, "t": float(self.headers["X-T"]), "n": SRC[self.src]["n"] + 1}
                return self.out({"note": NOTE["text"], "person": E.scene.person is not None, "scanning": Scan.busy})
            if n == "set":
                E.update(json.loads(body))
                return self.out(status())
            if n == "audio":
                a = np.array(json.loads(body), float)
                assert a.shape == (BANDS,)
                E.scene.sound.feed(np.clip(np.nan_to_num(a), 0, 1))
                return self.out()
            if n == "scan":
                if not Scan.busy:
                    Scan.busy = True
                    NOTE.update(text="Starting...", done=False)
                    threading.Thread(target=Scan().run, daemon=True).start()
                return self.out(status())
            if n == "done":
                NOTE["done"] = True
                return self.out()
            if n == "wifi":
                d = json.loads(body)
                assert (
                    isinstance(d["ssid"], str)
                    and isinstance(d["password"], str)
                    and 1 <= len(d["ssid"].encode()) <= 32
                    and (d["password"] == "" or 8 <= len(d["password"]) <= 63)
                )
                try:
                    lights.set_wifi(d["ssid"], d["password"])
                except RuntimeError as e:
                    return self.out(str(e).encode(), 503)
                return self.out()
        except (ValueError, TypeError, KeyError, AssertionError, AttributeError):
            return self.out(code=400)
        self.out(code=404)

    def log_message(self, *a):
        pass


class Phone(H):
    src = "phone"
    hosts = ()
    scheme = "https"


class Quiet(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    def handle_error(self, *a):
        e = sys.exc_info()[1]
        if not isinstance(e, (OSError, ssl.SSLError)):
            print("request error", repr(e), flush=True)


class TLS(Quiet):
    def finish_request(self, sock, addr):
        sock.settimeout(15)
        if sock.recv(1, socket.MSG_PEEK) != b"\x16":  # typed without https: send them to it
            sock.recv(4096)
            return sock.sendall(
                f"HTTP/1.1 302 Found\r\nLocation: https://{self.server_address[0]}:{PORT}/\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode()
            )
        with self.ctx.wrap_socket(sock, server_side=True) as s:
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.RequestHandlerClass(s, addr, self)


def certificate(ip):
    d = HERE / ".cert"
    d.mkdir(mode=0o700, exist_ok=True)
    have = subprocess.run(
        ["openssl", "x509", "-in", d / "cert.pem", "-noout", "-text", "-checkend", "86400"],
        capture_output=True,
        text=True,
    )
    if have.returncode or f"IP Address:{ip}\n" not in have.stdout:
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "90",
                "-subj",
                "/CN=Tree lights",
                "-addext",
                f"subjectAltName=DNS:{NAME},IP:{ip}",
                "-keyout",
                d / "key.pem",
                "-out",
                d / "cert.pem",
            ],
            check=True,
            capture_output=True,
        )
        (d / "key.pem").chmod(0o600)
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    c.load_cert_chain(d / "cert.pem", d / "key.pem")
    return c


def serve_tablet():
    """Serve the home network, and follow this computer when it changes network."""
    here, web = "", None
    while True:
        ip = lan()
        if ip != here:
            if web:
                web.shutdown()
                web.server_close()
                web = None
            here = ""
            if ip:
                try:
                    web = TLS((ip, PORT), Phone)
                    web.ctx = certificate(ip)
                    Phone.hosts = (f"{ip}:{PORT}", f"{NAME}:{PORT}")
                    threading.Thread(target=web.serve_forever, daemon=True).start()
                    here = ip
                    print(f"tablet: http://{ip}:{PORT}", flush=True)
                except (OSError, subprocess.CalledProcessError) as e:
                    print("cannot serve the tablet yet:", e, flush=True)
                    web and web.server_close()
                    web = None
        time.sleep(5)


def main():
    global E
    try:
        local = Quiet(("127.0.0.1", LOCAL), H)
    except OSError:
        sys.exit("The tree app is already running on this computer.")
    E = Engine()
    dhcp = (
        subprocess.Popen(
            [sys.executable, "-I", str(HERE / "treelights/dhcp.py"), lights.IFACE], stdout=subprocess.DEVNULL
        )
        if sys.platform == "darwin" and lights.IFACE
        else None
    )
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
    print(f"this computer: http://localhost:{LOCAL}", flush=True)
    for f in (E.run, E.watch, E.see, E.clock, serve_tablet):
        threading.Thread(target=f, daemon=True).start()
    try:
        local.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        dhcp and dhcp.terminate()
