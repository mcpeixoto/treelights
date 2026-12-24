"""Minimal DHCP responder for one controller on a direct network cable (macOS). It only ever uses that one interface."""

import re, socket, struct, subprocess, sys, time

IFACE, LEASE = sys.argv[1] if len(sys.argv) > 1 else "en9", "169.254.73.66"
OWN = b""


def own_ip():
    global OWN
    t = subprocess.run(["/sbin/ifconfig", IFACE], capture_output=True, text=True).stdout
    e = re.search(r"ether ([0-9a-f:]{17})", t)
    OWN = bytes.fromhex(e.group(1).replace(":", "")) if e else b""
    m = re.search(r"inet (169\.254\.\d+\.\d+) ", t)
    return m and m.group(1)


IP_BOUND_IF = 25
print("giving addresses on", IFACE, flush=True)
while True:
    SERVER = own_ip()
    if not SERVER or SERVER == LEASE:
        time.sleep(1)
        continue
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.setsockopt(socket.IPPROTO_IP, IP_BOUND_IF, socket.if_nametoindex(IFACE))
    s.bind(("", 67))
    end = time.time() + 20
    while time.time() < end:
        s.settimeout(max(0.1, end - time.time()))
        try:
            d, _ = s.recvfrom(2048)
        except socket.timeout:
            break
        if len(d) < 244 or d[0] != 1 or d[28:34] == OWN:
            continue
        o, i = {}, 240
        while i < len(d) and d[i] != 255:
            if d[i] == 0:
                i += 1
                continue
            o[d[i]] = d[i + 2 : i + 2 + d[i + 1]]
            i += 2 + d[i + 1]
        t = o.get(53, b"\0")[0]
        print("mac", d[28:34].hex(":"), "type", t, "host", o.get(12), "vendor", o.get(60), flush=True)
        if t not in (1, 3):
            continue
        sip = socket.inet_aton(SERVER)
        r = struct.pack("!BBBB", 2, 1, 6, 0) + d[4:8] + b"\0\0" + b"\x80\0" + b"\0" * 4
        r += socket.inet_aton(LEASE) + sip + b"\0" * 4 + d[28:44] + b"\0" * 192 + b"\x63\x82\x53\x63"
        r += bytes([53, 1, 2 if t == 1 else 5, 54, 4]) + sip + bytes([51, 4]) + struct.pack("!I", 604800)
        r += bytes([1, 4, 255, 255, 0, 0, 255])
        s.sendto(r.ljust(300, b"\0"), ("255.255.255.255", 68))
        print("sent", "OFFER" if t == 1 else "ACK", LEASE, flush=True)
    s.close()
