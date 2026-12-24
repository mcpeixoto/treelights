import datetime
import http.client, json, os, pathlib, subprocess, sys, threading
import numpy as np, pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from treelights import app, lights, scan, size, stats, treemap
from treelights.programs import BANDS, N, PROGRAMS, Sound, load, make


@pytest.fixture(scope="module")
def eng(tmp_path_factory):
    app.SAVE = tmp_path_factory.mktemp("s") / "a.json"
    app.E = app.Engine()
    return app.E


@pytest.fixture(scope="module")
def web(eng):
    s = app.Quiet(("127.0.0.1", 0), app.H)
    app.H.hosts = (f"127.0.0.1:{s.server_port}",)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s.server_port
    s.shutdown()


def call(port, method, path, body=None, **h):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request(method, path, body, h)
    r = c.getresponse()
    return r.status, r.read()


def fake_person():
    m = np.zeros((96, 64))
    m[5:, 20:44] = 1
    J = {
        "nose": (0.5, 0.9),
        "neck": (0.5, 0.8),
        "root": (0.5, 0.45),
        "left_shoulder": (0.35, 0.75),
        "left_elbow": (0.2, 0.85),
        "left_wrist": (0.1, 0.78),
        "right_wrist": (0.9, 0.97),
    }
    return {"mask": m, "rgb": np.full((96, 64, 3), 0.5), "joints": J}


def kick(t, bpm=120, floor=0.3):
    a = np.full(BANDS, floor + 0.1)
    a[:3] += 0.35 * np.exp(-((t * bpm / 60) % 1) * 5)
    a[4:] += 0.05 * np.sin(t * 9)
    return a


@pytest.mark.parametrize("bpm", [90, 120, 150])
@pytest.mark.parametrize("floor", [0.1, 0.35, 0.5])
def test_beats_are_counted(bpm, floor):
    s = Sound()
    for n in range(40 * 5):
        s.feed(kick(n / 40, bpm, floor))
        s.step(1 / 40)
    a = s.count
    for n in range(200, 40 * 25):
        s.feed(kick(n / 40, bpm, floor))
        s.step(1 / 40)
    assert abs((s.count - a) - bpm / 3) <= 2


def test_silence_and_steady_noise_make_no_beats():
    g = np.random.default_rng(0)
    s = Sound()
    for _ in range(1200):
        s.feed(0.3 + g.normal(0, 0.008, BANDS))
        s.step(1 / 40)
    assert s.count <= 1
    for _ in range(80):
        s.step(1 / 40)
    assert not s.active and s.bass < 0.05


def test_echo_shows_older_moves():
    c = load()
    f = make("echo")
    for n in range(60):
        c.t = n / 30
        p = fake_person()
        p["mask"] = np.roll(p["mask"], n // 2 - 15, 1)
        c.person = p
        o = f(c)
    assert len(np.unique(np.round(o, 2), axis=0)) >= 4


def test_shuffle_stays_in_kind():
    assert (
        set(app.pool("party")) == {k for k, v in PROGRAMS.items() if v[3] == "mic"}
        and "party" not in app.pool("vortex")
        and "dance" in app.pool("mirror")
        and "letters" not in app.pool("vortex")
    )


def test_wifi_goes_to_the_controller_and_password_is_not_stored(monkeypatch, tmp_path):
    sent = []
    monkeypatch.setattr(lights, "_link", ("1.2.3.4", ""))
    monkeypatch.setattr(lights, "SAVED", tmp_path / "c.json")
    monkeypatch.setattr(
        lights,
        "_curl",
        lambda l, p, b=None: (sent.append((p, b)) or {"success": True}) if b else {"id": {"mdns": "wled-test"}},
    )
    lights.set_wifi("Home", "secret-pass")
    assert (
        sent == [("/json/cfg", {"nw": {"ins": [{"ssid": "Home", "psk": "secret-pass"}]}})]
        and (tmp_path / "c.json").read_text() == '{"host": "wled-test.local"}'
    )


def test_rebranded_controllers_are_found(monkeypatch):
    monkeypatch.setenv("TREE_LIGHTS", "10.0.0.9")
    monkeypatch.setattr(lights, "_link", None)
    monkeypatch.setattr(lights, "_curl", lambda *a: {"brand": "GLEDOPTO", "ver": "0.15.4", "leds": {}, "uptime": 5})
    assert lights.info() and lights.link_kind() == "wifi"


def test_cable_only(monkeypatch, tmp_path):
    f = tmp_path / "c.json"
    f.write_text('{"host": "x.local"}')
    monkeypatch.setattr(lights, "SAVED", f)
    monkeypatch.setattr(lights, "IFACE", "")
    monkeypatch.setenv("TREE_LIGHTS", "cable")
    assert lights.links() == []
    monkeypatch.delenv("TREE_LIGHTS")
    assert lights.links() == [("x.local", "")]


@pytest.mark.parametrize("k", PROGRAMS)
def test_program_is_finite_and_visible(k):
    c = load()
    f = make(k)
    lit = 0
    c.person = fake_person() if "camera" in PROGRAMS[k][3] else None
    for n in range(240):
        c.dt = 1 / 30
        c.t = n / 30
        c.sound.feed(kick(n / 30))
        c.sound.step(1 / 30)
        o = np.asarray(f(c))
        assert o.shape == (N, 3) and np.isfinite(o).all()
        lit = max(lit, o.max())
    assert lit > 0.2


@pytest.mark.parametrize("k", ["solid", "candy", "fire", "vortex"])
@pytest.mark.parametrize("ma", [1500, 3000, 6000])
def test_power_budget_is_never_exceeded(eng, k, ma):
    eng.limit(ma)
    eng.update({"program": k, "bri": 1.0, "color": "#ffffff", "on": True})
    eng.fade = 1
    for _ in range(60):
        out = eng.frame(1 / 30)
        assert app.IDLE_MA + out.sum() / 255 * 18.4 * eng.wled_bri / 255 <= ma


def test_off_is_dark(eng):
    eng.update({"on": False})
    assert eng.frame(0.03).max() == 0
    eng.update({"on": True})


def test_empty_and_odd_text(eng):
    for s in ("", "   ", "é ñ ! 2027", "x" * 60):
        for k in ("letters", "marquee"):
            eng.update({"text": s, "program": k})
            [eng.frame(0.1) for _ in range(30)]


def test_map_quality():
    q = treemap.quality(load_map())
    assert q["measured"] >= 250 and q["neighbour95"] < 0.2


def load_map():
    return json.loads(treemap.FILE.read_text())["map"]


def test_scan_codes_detect_errors():
    C = scan.CODE
    D = (C[:, None] != C[None]).sum(2)
    np.fill_diagonal(D, 99)
    assert D.min() >= 3


def test_web(web):
    o = f"http://127.0.0.1:{web}"
    for p in ("/", "/app.js", "/app.css", "/map", "/status"):
        assert call(web, "GET", p)[0] == 200
    assert len(call(web, "GET", "/colors")[1]) == 1800 and call(web, "GET", "/../app.py")[0] == 404
    assert (
        call(web, "POST", "/set", '{"program":"fire"}', Origin=o)[0] == 200
        and json.loads(call(web, "GET", "/status")[1])["program"] == "fire"
    )


def test_web_refuses_strangers_and_nonsense(web):
    o = f"http://127.0.0.1:{web}"
    assert (
        call(web, "POST", "/set", '{"on":false}', Origin="https://evil.test")[0] == 403
        and call(web, "POST", "/set", '{"on":false}')[0] == 403
    )
    assert call(web, "GET", "/status", Host="evil.test")[0] == 404
    for b in ('{"bri":9}', '{"program":"nope"}', '{"color":"red"}', '{"x":1}', "nope", '{"speed":"fast"}'):
        assert call(web, "POST", "/set", b, Origin=o)[0] == 400, b
    assert (
        call(web, "POST", "/audio", json.dumps([0.5] * BANDS), Origin=o)[0] == 200
        and call(web, "POST", "/audio", "[1,2]", Origin=o)[0] == 400
    )
    for b in ('{"ssid":"x"}', '{"ssid":"","password":"12345678"}', '{"ssid":"x","password":"short"}'):
        assert call(web, "POST", "/wifi", b, Origin=o)[0] == 400


def test_hearing_does_not_flicker_between_beats():
    s = Sound()
    seen = []
    for n in range(400):
        s.feed(np.r_[np.full(3, 0.7 if n % 20 < 3 else 0.0), np.zeros(BANDS - 3)])
        s.step(1 / 40)
        seen.append(s.active)
    assert all(seen[20:])


def at(day, hhmm):  # 2026-12-21 is a Monday
    return datetime.datetime(2026, 12, 21 + day, int(hhmm[:2]), int(hhmm[3:]))


def test_hours_open_and_close():
    late = [{"from": "18:00", "to": "01:30", "days": [4], "play": "same"}]  # Friday night
    assert (
        app.window(late, at(4, "17:59")) is None
        and app.window(late, at(4, "18:00"))
        and app.window(late, at(5, "01:29"))
    )
    assert app.window(late, at(5, "01:30")) is None and app.window(late, at(4, "00:30")) is None
    day = [{"from": "08:00", "to": "09:00", "days": [0], "play": "same"}]
    assert (
        app.window(day, at(0, "08:30"))
        and app.window(day, at(0, "09:00")) is None
        and app.window(day, at(1, "08:30")) is None
    )


def test_hours_switch_the_lights_but_respect_people(eng, monkeypatch):
    monkeypatch.setattr(eng, "follow_hours", lambda now=None: None)
    eng.update(
        {"hours": [{"from": "17:00", "to": "23:00", "days": list(range(7)), "play": "routine"}], "hours_on": True}
    )
    monkeypatch.undo()
    eng.cfg["window"] = None
    eng.follow_hours(at(0, "16:00"))
    assert eng.cfg["on"] is False
    eng.follow_hours(at(0, "17:00"))
    assert eng.cfg["on"] and eng.cfg["routine_on"] and eng.cfg["program"] == eng.cfg["routine"][0][0]
    eng.update({"on": False})
    eng.follow_hours(at(0, "18:00"))
    assert eng.cfg["on"] is False  # switched off by hand, stays off until the next window
    eng.follow_hours(at(0, "23:00"))
    eng.follow_hours(at(1, "17:00"))
    assert eng.cfg["on"] is True
    monkeypatch.setattr(eng, "follow_hours", lambda now=None: None)
    eng.update({"hours_on": False, "routine_on": False})


def test_routine_goes_around_and_shuffle_replaces_it(eng):
    eng.update({"routine": [["fire", 10], ["candy", 20]], "routine_on": True})
    seen = [eng.cfg["program"]]
    for _ in range(3):
        eng.next_step()
        seen.append(eng.cfg["program"])
    assert seen == ["fire", "candy", "fire", "candy"]
    eng.update({"auto": True})
    assert not eng.cfg["routine_on"]
    eng.update({"auto": False})


def test_bad_routines_and_hours_are_refused(eng):
    w = {"from": "17:00", "to": "23:00", "days": [0], "play": "same"}
    bad = [{"routine": [["nope", 10]]}, {"routine": [["fire", 1]]}, {"routine": [["mirror", 30]]}, {"routine": "x"}]
    bad += [
        {"hours": [{**w, **q}]}
        for q in ({"from": "25:00"}, {"to": "17:00"}, {"days": [7]}, {"play": "x"}, {"from": "9:00"})
    ]
    for d in bad:
        with pytest.raises((ValueError, KeyError, TypeError, AttributeError)):
            eng.update(d)


def test_scenery_is_well_formed():
    s = app.scenery()
    assert len(s["gifts"]) >= 3 and all({"x", "y", "w", "h", "color", "ribbon"} <= set(g) for g in s["gifts"])


def test_new_scan_keeps_facing_the_same_way():
    old = load_map()
    a = 1.1
    P = np.array(old["pos"])
    P[:, :2] = P[:, :2] @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    new = treemap.same_way({**old, "pos": P.tolist()}, old)
    assert np.abs(np.array(new["pos"]) - old["pos"]).max() < 1e-3


HOME = {"play": "one", "program": "marquee", "color": "#00ff00", "text": "HI", "speed": 1.5, "bri": 0.6}


def test_default_restores_the_whole_look(eng):
    eng.update({"home": HOME, "program": "fire", "color": "#ff0000", "text": "X", "speed": 0.5, "bri": 1.0, "on": True})
    assert not eng.at_home()
    eng.update({"go_home": True})
    assert eng.at_home() and {k: eng.cfg[k] for k in HOME if k != "play"} == {
        k: v for k, v in HOME.items() if k != "play"
    }
    eng.update({"speed": 2.0})
    assert not eng.at_home()


@pytest.mark.parametrize("play", ["routine", "shuffle"])
def test_routine_and_shuffle_can_be_the_default(eng, play):
    eng.update({"home": {**HOME, "play": play}, "auto": False, "routine_on": False})
    eng.update({"go_home": True})
    assert eng.at_home() and eng.cfg["routine_on"] == (play == "routine") and eng.cfg["auto"] == (play == "shuffle")
    eng.update({"routine_on": False, "auto": False, "home": HOME})


def test_left_alone_goes_back_to_the_default(eng):
    eng.update({"home": HOME, "home_after": 0, "program": "party"})
    t = eng.touched = eng.fed = 1000.0
    eng.go_home_when_idle(t + 100)
    assert eng.cfg["program"] == "party"
    eng.fed = t + 100  # the tablet is still sending sound
    eng.go_home_when_idle(t + 200)
    assert eng.cfg["program"] == "party"
    eng.go_home_when_idle(t + 230)
    assert eng.at_home()
    eng.update({"program": "fire"})
    eng.touched = t
    eng.go_home_when_idle(t + 99999)
    assert eng.cfg["program"] == "fire"  # "never" means never
    eng.update({"home_after": 10})
    eng.touched = t
    eng.go_home_when_idle(t + 599)
    assert eng.cfg["program"] == "fire"
    eng.go_home_when_idle(t + 601)
    assert eng.at_home()
    eng.update({"home_after": 0})


def test_bad_defaults_are_refused(eng):
    for q in ({"program": "mirror"}, {"program": "nope"}, {"play": "x"}, {"speed": 99}, {"color": "red"}, {"extra": 1}):
        with pytest.raises((ValueError, KeyError)):
            eng.update({"home": {**HOME, **q}})


def test_hours_can_show_the_default(eng):
    eng.cfg.update(
        hours_on=True, window="closed", on=False, hours=[{"from": "17:00", "to": "23:00", "days": [0], "play": "home"}]
    )
    eng.follow_hours(at(0, "18:00"))
    assert eng.cfg["on"] and eng.at_home()
    eng.cfg.update(hours_on=False, window=None)


def test_routine_can_start_at_any_step(eng):
    eng.update({"routine": [["fire", 10], ["candy", 20], ["cube", 20]], "on": False})
    eng.update({"step": 1})
    assert eng.cfg["on"] and eng.cfg["routine_on"] and eng.cfg["program"] == "candy" and eng.step == 1
    with pytest.raises(ValueError):
        eng.update({"step": 3})
    eng.update({"routine_on": False})


def test_setting_hours_outside_them_leaves_the_lights_alone(eng):
    now = datetime.datetime.now()
    other = [{"from": "10:00", "to": "11:00", "days": [(now.weekday() + 3) % 7], "play": "same"}]
    eng.update({"on": True, "hours": other, "hours_on": True})
    eng.follow_hours()
    assert eng.cfg["on"] is True
    eng.update({"hours_on": False})


def test_six_to_midnight_every_day():
    w = [{"from": "18:00", "to": "00:00", "days": list(range(7)), "play": "routine"}]
    for d in range(6):
        assert app.window(w, at(d, "18:00")) and app.window(w, at(d, "23:59"))
        assert not app.window(w, at(d, "00:00")) and not app.window(w, at(d, "17:59"))


INFO = {
    "ver": "0.15.4",
    "leds": {"count": 600, "pwr": 3400, "fps": 40, "maxpwr": 6000},
    "wifi": {"rssi": -57, "signal": 86, "channel": 1},
    "uptime": 100,
    "u": {"AGC Gain": [4.8, "x"]},
}


def test_stats_keep_half_an_hour_and_count_missed_answers():
    s = stats.Stats()
    assert s.view(0) == {"known": False}
    for n in range(1000):
        s.add({**INFO, "leds": {**INFO["leds"], "pwr": 9000 if n == 0 else 2000 + n}}, 1000 + 3 * n)
    s.add(None, 4001)
    v = s.view(4003)
    assert v["ma"] == 2999 and v["peak"] == 2999 and v["limit"] == 6000 and v["answers"] == 99 and v["age"] == 6
    assert -stats.SPAN <= v["history"][0][0] < v["history"][-1][0] <= 0


def test_temperature_is_never_made_up():
    assert stats.temperature(INFO) is None
    assert stats.temperature({}) is None
    assert stats.temperature({"u": {"Temperature": ["Error!"]}}) is None
    assert stats.temperature({"u": {"Temperature": [41.26, "°C"]}}) == 41.3
    assert stats.temperature({"u": {"Internal Temperature": [122, "°F"]}}) == 50


def test_stats_page(web, eng):
    eng.stats.add(INFO)
    code, body = call(web, "GET", "/stats")
    d = json.loads(body)
    assert code == 200 and d["ma"] == 3400 and d["temperature"] is None and "sent" in d and "online" in d


def test_light_count_comes_from_the_map_or_the_setting():
    assert size.count({}) == len(size.read_map()["pos"])
    assert size.count({"TREE_COUNT": "250"}) == 250
    for bad in ("5", "5000"):
        with pytest.raises(SystemExit):
            size.count({"TREE_COUNT": bad})
    assert len(size.fitting_map(250)["pos"]) == 250


@pytest.mark.parametrize("n", [100, 1976])
def test_every_program_works_with_other_light_counts(n):
    code = f"""
import numpy as np
from treelights.programs import PROGRAMS, load, make
from treelights.scan import CODE
from tools.contact_sheet import person
assert len(set(map(tuple, CODE))) == {n}
c = load()
for k, v in PROGRAMS.items():
    f = make(k)
    c.person = person() if "camera" in v[3] else None
    for i in range(3):
        c.t, c.dt = i / 5, 0.2
        o = f(c)
        assert o.shape == ({n}, 3) and np.isfinite(o).all(), k
"""
    root = pathlib.Path(__file__).parent.parent
    env = {**os.environ, "TREE_COUNT": str(n), "PYTHONPATH": str(root)}
    r = subprocess.run([sys.executable, "-c", code], cwd=root, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_own_scan_replaces_the_example_and_its_presents(monkeypatch, tmp_path):
    own = tmp_path / "my_tree.json"
    monkeypatch.setattr(size, "OWN", own)
    monkeypatch.setattr(treemap, "OWN", own)
    example = size.read_map()
    assert app.scenery()["gifts"]
    own.write_text(json.dumps({"map": size.cone(300)}))
    assert len(size.read_map()["pos"]) == 300 != len(example["pos"])
    if not (app.HERE / "data/my_scene.json").exists():
        assert app.scenery()["gifts"] == []
