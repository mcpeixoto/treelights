"""Talk to the WLED box over the direct cable, and read the local camera page."""
import json, socket, struct, subprocess, time, urllib.error, urllib.request
import cv2, numpy as np
IP, IFACE, N = "169.254.73.66", "en9", 600
CAM = "http://localhost:18791/latest.jpg"
_s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
_s.setsockopt(socket.IPPROTO_IP, 25, socket.if_nametoindex(IFACE))
def frame(rgb):
    """Show one frame. rgb is (N, 3) uint8. WLED returns to its own effect a few seconds after the last one."""
    d = np.asarray(rgb, np.uint8).tobytes()
    for o in range(0, len(d), 1440):
        c = d[o:o + 1440]
        _s.sendto(struct.pack("!BBBBIH", 0x41 if o + 1440 >= len(d) else 0x40, 0, 1, 1, o, len(c)) + c, (IP, 4048))
def state(**kw):
    r = subprocess.run(["curl", "-s", "-m", "5", "--interface", IFACE, "-H", "Content-Type: application/json", "-d", json.dumps(kw), f"http://{IP}/json/state"], capture_output=True, text=True)
    if "success" not in r.stdout: raise RuntimeError(f"a caixa nao respondeu: {r.stdout!r}")
def photo(after=0.0, wait=4.0):
    """Newest camera image captured after the given time."""
    end = time.time() + wait
    while time.time() < end:
        try:
            with urllib.request.urlopen(CAM, timeout=2) as r:
                if float(r.headers["X-T"]) > after: return cv2.imdecode(np.frombuffer(r.read(), np.uint8), cv2.IMREAD_COLOR)
        except urllib.error.HTTPError: pass
        time.sleep(0.02)
    raise RuntimeError("sem imagem recente da camara (o separador esta a vista?)")
def show_and_shoot(rgb, settle=0.3):
    frame(rgb); t = time.time() + settle
    time.sleep(settle / 2); frame(rgb)
    return photo(after=t)
