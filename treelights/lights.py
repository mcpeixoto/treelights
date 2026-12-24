"""Talk to the WLED controller: over a direct network cable, or over Wi-Fi."""

import json, os, pathlib, socket, struct, subprocess, sys, time, urllib.error, urllib.request
import cv2, numpy as np

N = 600
ROOT = pathlib.Path(__file__).parent.parent
CABLE = "169.254.73.66"  # address handed out by dhcp.py on the direct cable
IFACE = os.environ.get("TREE_CABLE", "en9" if sys.platform == "darwin" else "")
SAVED = ROOT / "controller.json"  # remembers the Wi-Fi name of the controller
CAM = f"http://localhost:{os.environ.get('TREE_LOCAL_PORT', '18791')}/latest.jpg"
_link = None  # (address, interface or "") that last answered
_sock = None


def links():
    """Every way to reach the controller, best first."""
    only = os.environ.get("TREE_LIGHTS", "")  # an address or name, or "cable" to never use Wi-Fi
    out = [(only, "")] if only not in ("", "cable") else []
    if IFACE and IFACE in [n for _, n in socket.if_nameindex()]:
        out.append((CABLE, IFACE))
    try:
        only or out.append((json.loads(SAVED.read_text())["host"], ""))
    except (OSError, ValueError, KeyError):
        pass
    return out


def _curl(link, path, body=None):
    """curl, because it can be pinned to one network interface. The body goes through stdin so it never shows in the process list."""
    cmd = [
        "curl",
        "-s",
        "-m",
        "4",
        *(["--interface", link[1]] if link[1] else []),
        *(["-H", "Content-Type: application/json", "--data-binary", "@-"] if body is not None else []),
        f"http://{link[0]}{path}",
    ]
    r = subprocess.run(cmd, input=json.dumps(body) if body is not None else None, capture_output=True, text=True).stdout
    try:
        return json.loads(r)
    except ValueError:
        return None


def info():
    """Find the controller and return its status, or None."""
    global _link, _sock
    for link in ([_link] if _link else []) + [q for q in links() if q != _link]:
        r = _curl(link, "/json/info")
        if r and "ver" in r and "leds" in r:  # sellers rename the brand, so do not check it
            if link != _link:
                try:
                    _link, _sock = (socket.gethostbyname(link[0]) if not link[1] else link[0], link[1]), None
                except OSError:
                    continue
            return r
    _link = _sock = None
    return None


def state(**kw):
    if not _link:
        info()
    r = _link and _curl(_link, "/json/state", kw)
    if not r or "success" not in r:
        raise RuntimeError("the controller did not answer")


def link_kind():
    return "" if not _link else "cable" if _link[1] else "wifi"


def set_wifi(ssid, password):
    """Give the controller a Wi-Fi network. The password goes to the controller only and is not kept here."""
    if not _link:
        raise RuntimeError("the controller did not answer")
    cfg = _curl(_link, "/json/cfg")
    if not cfg or not (_curl(_link, "/json/cfg", {"nw": {"ins": [{"ssid": ssid, "psk": password}]}}) or {}).get(
        "success"
    ):
        raise RuntimeError("the controller did not accept it")
    SAVED.write_text(json.dumps({"host": cfg["id"]["mdns"] + ".local"}))


def _socket():
    """Made on demand, because the cable adapter can be unplugged and come back."""
    global _sock
    if _sock is None:
        _sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if _link[1]:
            _sock.setsockopt(socket.IPPROTO_IP, 25, socket.if_nametoindex(_link[1]))  # 25 = IP_BOUND_IF on macOS
    return _sock


def frame(rgb):
    """Show one frame (DDP). rgb is (N, 3) uint8. WLED returns to its own effect a few seconds after the last one."""
    global _sock
    if not _link:
        return False
    d = np.asarray(rgb, np.uint8).tobytes()
    try:
        for o in range(0, len(d), 1440):
            c = d[o : o + 1440]
            _socket().sendto(
                struct.pack("!BBBBIH", 0x41 if o + 1440 >= len(d) else 0x40, 0, 1, 1, o, len(c)) + c, (_link[0], 4048)
            )
        return True
    except (OSError, TypeError):
        _sock = None
        return False


def photo(after=0.0, wait=4.0):
    """Newest camera image captured after the given time."""
    end = time.time() + wait
    while time.time() < end:
        try:
            with urllib.request.urlopen(CAM, timeout=2) as r:
                if float(r.headers["X-T"]) > after:
                    return cv2.imdecode(np.frombuffer(r.read(), np.uint8), cv2.IMREAD_COLOR)
        except urllib.error.HTTPError:
            pass
        time.sleep(0.02)
    raise RuntimeError("no recent camera image")
