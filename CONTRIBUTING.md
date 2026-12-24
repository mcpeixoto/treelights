# Contributing

New light programs, support for other controllers and bug reports are all welcome. You do not need a tree or any lights:
the page draws the example tree.

## Before you send a change

```bash
.venv/bin/python -m pytest -q
```

```bash
.venv/bin/ruff check . && .venv/bin/ruff format .
```

- Changed the scan or `solve.py`? Also run `.venv/bin/python tools/simulate_scan.py`. The error should stay below 1 cm.
- Added a program? Run `.venv/bin/python tools/contact_sheet.py` and add the picture to the pull request.
- Programs must work with any number of lights, so use `N` and never a fixed light number.

## Reporting a problem

Say which controller and WLED version you have, how many lights, whether the program runs on a Mac or Linux, and what
`app.log` says. Remove your network name and addresses first.
