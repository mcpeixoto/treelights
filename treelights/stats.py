"""Technical numbers from the light box, for the Stats panel."""

import collections, time

VOLTS = 12
EVERY = 3  # seconds between two readings
SPAN = 1800  # seconds of history on the page


def temperature(info):
    """Degrees, if this controller has a sensor WLED knows about. Many do not."""
    for k, v in (info.get("u") or {}).items():
        if "temperature" in k.lower() and isinstance(v, list) and v and type(v[0]) in (int, float):
            f = len(v) > 1 and "F" in str(v[1])
            return round((v[0] - 32) / 1.8 if f else v[0], 1)
    return None


class Stats:
    def __init__(self):
        self.info = None
        self.at = 0.0
        self.log = collections.deque(maxlen=SPAN // EVERY)  # (time, milliamps)
        self.asked = collections.deque(maxlen=100)  # did it answer the last questions?

    def add(self, info, now=None):
        """One reading: the controller's /json/info, or None when it did not answer."""
        now = now or time.time()
        self.asked.append(bool(info))
        if info:
            self.info, self.at = info, now
            self.log.append((now, info["leds"].get("pwr") or 0))

    def view(self, now=None):
        now = now or time.time()
        i = self.info
        if not i:
            return {"known": False}
        led, wifi, fs = i["leds"], i.get("wifi") or {}, i.get("fs") or {}
        log = [(t, ma) for t, ma in list(self.log) if now - t <= SPAN]
        ma = [q for _, q in log]
        return {
            "known": True,
            "age": round(now - self.at),
            "ma": led.get("pwr") or 0,
            "limit": led.get("maxpwr") or 0,
            "volts": VOLTS,
            "peak": max(ma, default=0),
            "mean": round(sum(ma) / len(ma)) if ma else 0,
            "span": SPAN,
            "history": [[round(t - now), q] for t, q in log],
            "temperature": temperature(i),
            "fps": led.get("fps"),
            "lights": led.get("count"),
            "signal": wifi.get("signal"),
            "rssi": wifi.get("rssi"),
            "channel": wifi.get("channel"),
            "answers": round(100 * sum(self.asked) / len(self.asked)),
            "uptime": i.get("uptime"),
            "memory": i.get("freeheap"),
            "disk": [fs.get("u"), fs.get("t")],
            "clock": i.get("clock"),
            "chip": i.get("arch"),
            "version": i.get("ver"),
            "product": i.get("product") or i.get("brand"),
            "address": i.get("ip"),
        }
