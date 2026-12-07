# pyArchimate for Archi (jArchi scripts)

Two [jArchi](https://www.archimatetool.com/plugins/) scripts that run pyArchimate's
auto-routing and auto-layout on the views of the model open in Archi:

- **pyArchimate Auto-Route**: redraws the connections with right angles, around the boxes.
  No box moves.
- **pyArchimate Auto-Layout**: places the boxes in rows by ArchiMate layer, then routes
  the connections.

Both change only positions, sizes and connection paths, and one *Edit → Undo* reverts a run.

## Install

With Python 3.11–3.14 installed, run the installer: download the stand-alone
`pyArchimate-jArchi-installer-*` file for your system from the
[latest release](https://github.com/pyArchimate/pyArchimate/releases/latest), or run the
script from the repository (or its unzipped ZIP download):

```console
python3 scripts/jarchi/install.py
```

It creates a Python environment with pyArchimate (default `~/.venvs/pyarchimate`), copies
the scripts into Archi's scripts folder (default: the one set in *Preferences → Scripting*,
else `~/Documents/Archi/scripts`) under `pyArchimate/`, and sets `PYTHON` in
`pyarchimate-settings.js`. It asks before using each default; `--yes` accepts them all.
Run it again to update: your settings are kept. Then refresh the *Scripts Manager*.

To install by hand:

1. Install pyArchimate 2.5.0 or later in its own environment:

   ```console
   python3 -m venv ~/.venvs/pyarchimate
   ~/.venvs/pyarchimate/bin/python -m pip install "pyArchimate>=2.5"
   ~/.venvs/pyarchimate/bin/python -m pyArchimate.bridge version
   ```

2. Copy this folder into Archi's scripts folder and name the copy `pyArchimate`.
3. In `pyarchimate-settings.js`, set `PYTHON` to the full path of that Python, for example
   `var PYTHON = "/Users/me/.venvs/pyarchimate/bin/python";`.
4. Refresh the *Scripts Manager*.

## Use

Select one or more views (or a folder, or an open view), then double-click a script in the
*Scripts Manager*. The *Scripts* console lists each view as updated, unchanged, skipped or
failed.

## Files

| File | Purpose |
| --- | --- |
| `pyArchimate Auto-Route.ajs` | Re-routes connections; never moves a box |
| `pyArchimate Auto-Layout.ajs` | Lays out the boxes, then routes |
| `pyarchimate-settings.js` | Your settings: the only file to edit |
| `lib/bridge.js` | Shared code |
| `install.py` | Installer (not copied into Archi) |

## Learn more

- [Getting started](../../docs/guides/jarchi-getting-started.rst): step-by-step install
  and two examples, with the example model
  [`examples/jarchi/getting-started.archimate`](../../examples/jarchi/getting-started.archimate).
- [Guide](../../docs/guides/jarchi.rst): all settings, messages, troubleshooting and
  limits.
- Online: <https://pyarchimate.readthedocs.io>
