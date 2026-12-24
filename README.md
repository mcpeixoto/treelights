# Tree lights

[![Tests](https://github.com/mcpeixoto/treelights/actions/workflows/test.yml/badge.svg)](https://github.com/mcpeixoto/treelights/actions/workflows/test.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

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

The page works in any browser, with a live 3D view of your tree:

![The page: 3D view on the left, programs on the right](docs/page.jpg)

## What you need

- Addressable LED strings (WS2811 or similar) on a [WLED](https://kno.wled.ge) controller. Ours is a GLEDOPTO GL-C-616WL with 600 lights. Between 100 and 1976 lights work.
- A Mac or a Linux computer on the same network. It does all the work, and camera pictures never leave it.
- A phone or tablet with a normal browser. There is nothing to install on it.

You can try it without any lights: the page draws the example tree.

## Start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), git, curl and openssl.

```bash
git clone https://github.com/mcpeixoto/treelights.git && cd treelights
```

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
| Already on your Wi-Fi | `TREE_LIGHTS=wled-abc123.local ./start.sh`, with the name or address of your WLED |
| Direct network cable (Mac) | Plug it in. The program gives the controller an address. Set `TREE_CABLE` if the adapter is not `en9` |

While it is on the cable, you can put it on Wi-Fi from the page: Setup, then "Wi-Fi for the light box".

| Setting (environment) | Default | Meaning |
|---|---|---|
| `TREE_LIGHTS` | | Controller address or name, or `cable` to never use Wi-Fi |
| `TREE_CABLE` | `en9` on a Mac | Network adapter with the direct cable |
| `TREE_COUNT` | from the map | How many lights you have, for example `300` |
| `TREE_PORT` | `8000` | Port for phones and tablets |
| `TREE_LOCAL_PORT` | `18791` | Port for this computer only |

## Map your own tree

The program comes with the map of our tree, so everything runs before you have scanned yours.

1. In WLED, set the right number of lights. If it is not 600, start with `TREE_COUNT=300 ./start.sh` (your number).
   Until you scan, the program uses a made-up cone.
2. On the tablet: Setup, then Recalibrate. Hold still when it asks, take a small step sideways, and repeat for 12 or
   more views.

Your map is saved in `data/my_tree.json`, which git ignores. A new map replaces the old one only if it is clearly good.
After that the count comes from your map, so you can leave out `TREE_COUNT`.

The presents and stairs in the 3D view are ours and disappear after your first scan. To add your own, copy
`data/scene.json` to `data/my_scene.json` and edit it.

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
| `treelights/size.py` | How many lights there are, and which map to use |
| `treelights/lights.py`, `dhcp.py` | Talks to the controller (DDP) |
| `treelights/scan.py`, `solve.py`, `treemap.py` | Scan, 3D reconstruction, clean-up |
| `web/` | The page, in plain JavaScript |
| `tools/` | Preview sheet, README GIFs, solver simulation |

During a scan every light blinks its own number as red and blue, in a code that rejects misread numbers. The positions
seen from each view are then solved together, the way photos become a 3D model.

## Add a program

Write a function in `treelights/programs.py` that returns one colour per light, and list it in `PROGRAMS`:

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

See [CONTRIBUTING.md](CONTRIBUTING.md) before you send a change.

## Privacy and safety

The page answers only on your home network and has no password, so anyone on that network can use it. Do not open its port to the
internet. Pictures and sound
are used at once and not saved. During a scan, only the light positions are written to disk.

## Licence

[MIT](LICENSE)
