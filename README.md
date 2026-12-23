# LuzesNatal

600 WS2811 lights on a Christmas tree (1-500) and staircase (501-600), driven by a GLEDOPTO GL-C-616WL (WLED) and mapped in 3D with a tablet camera.

| File | What it does |
|---|---|
| `dhcp_en9.py` | Gives the controller its address (169.254.73.66) over the direct network cable |
| `camara.py` | Camera page: `http://<Mac Wi-Fi IP>:8000` on a tablet, `http://localhost:18791` on this Mac |
| `luzes.py` | Sends frames to the lights (DDP) and reads the camera |
| `calibrar.py` | One-angle map with a still camera, writes `arvore.json` |
| `varrer3d.py` | Hand-held scan from many angles, writes `vistas.json` |
| `resolver3d.py` | Computes 3D positions from the scan, writes `arvore3d.json` |
| `espetaculo.py` | Tree show: name, spiral, tree, snow |
| `animar.py` | First effects, for the lights on the floor (`mapa.json`) |
| `backup/` | Factory settings of the controller |

Setup: `uv venv .venv && uv pip install --python .venv/bin/python opencv-python-headless numpy scipy pillow`

Power: keep WLED's limit at 1500 mA until the 5.5 x 2.5 mm, 7 A adapter replaces the 2.1 mm one.
