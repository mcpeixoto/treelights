# Tree lights

Turn a real Christmas tree into a 3D display. Walk around it with a tablet camera once, and the program works out where
every light is in space. Then pick a show from any phone or tablet, play music to it, or stand in front of the camera
and see yourself on the tree.

![3D shows: whirlpool, fireworks, cube and galaxy](docs/3d.gif)

**58 programs in six groups:** 3D, Christmas, Nature, Words, You (camera) and Music (microphone).

| Christmas and nature | Music |
|---|---|
| ![Classic tree, candy cane, Santa's sleigh and fire](docs/christmas.gif) | ![Party, equalizer, beat waves and disco](docs/music.gif) |

**You, on the tree:** dance to the beat, catch fire, leave echoes, or become a stick figure.

![Dance with me, human torch, time echo and stick dancer](docs/you.gif)

*The pictures are drawn from a real scanned tree. The person in them is made up.*

## What you need

- Addressable LED strings (WS2811 or similar) on a [WLED](https://kno.wled.ge) controller. This one is a GLEDOPTO GL-C-616WL with 600 lights.
- A Mac or a Linux computer on the same network. It does all the work, and camera pictures never leave it.
- A phone or tablet with a normal browser. There is nothing to install on it.

## Start

Linux needs Python 3.11 or 3.12. A Mac can also use 3.13.

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -e '.[dev]'
```

```bash
./start.sh
```

It prints an address such as `http://192.168.1.20:8000`. Open it on the tablet. The browser warns about the certificate
because the computer made it itself. Accept it: browsers only allow the camera and microphone on a secure page.

`./start.sh stop` stops it. To keep it running on a Linux server, see [deploy/treelights.service](deploy/treelights.service).

## Connect the controller

| How | What to do |
|---|---|
| Wi-Fi | On the page: Setup, then "Wi-Fi for the light box". Or set `TREE_LIGHTS=wled-abc123.local` |
| Direct network cable (Mac) | Plug it in. The program gives the controller an address. Set `TREE_CABLE` if the adapter is not `en9` |

| Setting (environment) | Default | Meaning |
|---|---|---|
| `TREE_LIGHTS` | | Controller address or name, or `cable` to never use Wi-Fi |
| `TREE_CABLE` | `en9` on a Mac | Network adapter with the direct cable |
| `TREE_PORT` | `8000` | Port for phones and tablets |
| `TREE_LOCAL_PORT` | `18791` | Port for this computer only |

## Map your own tree

`data/tree.json` is the map of our tree, so everything runs before you have scanned yours. For your own: Setup, then
Recalibrate. Hold still when it asks, take a small step sideways, and repeat for 12 or more views. A new map replaces
the old one only if it is clearly good.

The number of lights is fixed at 600 (`N` in `treelights/lights.py` and `treelights/programs.py`).

Presents and other landmarks in the 3D view come from `data/scene.json`. Edit it so the view looks like your room.

## The default

Choose a program, set its colour, speed and brightness, and tap **Make this the default**. The routine or shuffle can be
the default too. The tree shows it when the light box is plugged in, when Hours say so, and when a camera or music program
has been without a tablet for two minutes. Tap **Default** to go back to it at any time.

## Routine and hours

Tap **Routine** to choose which programs play, in what order and for how long. Under **Hours**, set when the tree turns on
and off by itself, on which days, and what it plays. It uses the clock of the computer that runs the program. The buttons
always work: what you choose by hand stays until the next start or end time.

## Power

**Check this before you raise the brightness.** The program reads the current limit set in WLED (LED Preferences,
"Maximum PSU current") and keeps its own estimate just under it. Raise that limit only if the power supply, the plug and
the wires are all rated for it, and go up in steps. A plug that gets warm is a reason to stop.

## Stats

Tap **Stats** under the 3D view for the current, power, limit, a 30 minute chart, Wi-Fi signal, memory and more. The current
is WLED's own estimate, not a measurement. A temperature shows only if the controller has a sensor that WLED reports.

If the controller becomes slow after you change its current limit, restart it.

## How it works

| File | Job |
|---|---|
| `treelights/programs.py` | All the shows, and the beat detection |
| `treelights/app.py` | Runs the show 40 times a second, limits power, serves the page |
| `treelights/stats.py` | Keeps the numbers for the Stats panel |
| `treelights/person.py` | Finds a person in the picture (Apple Vision on a Mac, MediaPipe on Linux) |
| `treelights/lights.py`, `dhcp.py` | Talks to the controller (DDP) |
| `treelights/scan.py`, `solve.py`, `treemap.py` | Scan, 3D reconstruction, clean-up |
| `web/` | The page, in plain JavaScript |
| `tools/` | Preview sheet, README GIFs, solver simulation |

During a scan every light blinks its own number as red and blue, in a code that rejects misread numbers. The positions
seen from each view are then solved together, the way photos become a 3D model.

## Add a program

Write a function in `treelights/programs.py` that returns 600 colours, and list it in `PROGRAMS`:

```python
def rainbow(c):
    return hsv(c.z - c.t * 0.2)  # c.z is height 0..1, c.t is seconds
```

Then look at it and run the tests:

```bash
.venv/bin/python tools/contact_sheet.py 3D
```

```bash
.venv/bin/python -m pytest -q
```

## Privacy

The page answers only on your home network and has no password, so anyone on that network can use it. Pictures and sound
are used at once and not saved. During a scan, only the light positions are written to disk.

## Licence

[MIT](LICENSE)
