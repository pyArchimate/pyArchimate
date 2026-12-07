# Quickstart: pyArchimate Auto-Layout and Auto-Routing in Archi

**Feature**: 021-jarchi-layout-bridge

## 1. Prerequisites

- Archi 5.8 or later with the jArchi scripting plugin 1.12 or later.
- Python 3.11–3.14.

## 2. Install pyArchimate

```bash
python3 -m venv ~/.venvs/pyarchimate
~/.venvs/pyarchimate/bin/python -m pip install "pyArchimate>=2.5.0"
~/.venvs/pyarchimate/bin/python -m pyArchimate.bridge version
# {"pyarchimate_version": "2.5.0", "protocol": 1, "operations": ["route", "layout"]}
```

On Windows: `py -3 -m venv %USERPROFILE%\.venvs\pyarchimate`, then use
`%USERPROFILE%\.venvs\pyarchimate\Scripts\python.exe`.

## 3. Install the scripts

1. Copy the folder `scripts/jarchi/` from the pyArchimate repository into your jArchi
   scripts folder. Archi shows the folder under *Preferences → Scripting → Scripts folder*.
2. Edit `pyarchimate-settings.js` and set `PYTHON` to the interpreter from step 2, for
   example:
   `var PYTHON = "/Users/me/.venvs/pyarchimate/bin/python";`
3. In Archi, refresh the *Scripts Manager*. The two scripts *pyArchimate Auto-Route* and
   *pyArchimate Auto-Layout* appear.

## 4. Use

| Goal | Do |
|---|---|
| Tidy the connections and keep my placement | Select a view (in the model tree or its open editor), then double-click **pyArchimate Auto-Route**. |
| Rearrange the whole view | Select a view, then run **pyArchimate Auto-Layout**. |
| Several views | Select several views or a folder, then run either script. |
| Undo | *Edit → Undo pyArchimate Auto-…* (one step). |

The console lists each view as updated, unchanged, skipped or failed, followed by a summary
dialog.

## 5. Troubleshooting

| Symptom | Fix |
|---|---|
| "pyArchimate could not be started" | Set `PYTHON` to the absolute path. Archi started from the Dock or Start menu does not see your shell `PATH`. |
| "protocol 1 required" | `<python> -m pip install -U pyArchimate` |
| Timeout | Increase `TIMEOUT_SECONDS`, or process fewer views per run. |
| A connection is listed as skipped | Connections drawn from notes or groups, and connections attached to another connection, are not routed. They are left as drawn. |
| Something looks wrong | Set `KEEP_TEMP_FILES = true`, run again, and attach the request and response files printed in the console to an issue. |

## 6. Acceptance procedure (maintainers, before release)

Run in Archi on the models in `examples/` (at least `ecommerce.archimate`) and on
`tests/fixtures/myModel.archimate`:

1. **Route (SC-002, SC-007)**: run Auto-Route on each view.
   - No node moved.
   - All connections are orthogonal.
   - One Undo restores the view.
2. **Parity (SC-003)**: save a copy of the model after Auto-Route. Then compare it with
   pyArchimate's own `auto_route` on the original file:
   `poetry run pytest tests/integration/test_bridge_parity.py --archi-saved <copy> --original <file>`.
   The bendpoints must be identical.
3. **Layout (SC-004)**: run Auto-Layout on each view.
   - No overlapping siblings.
   - Nested nodes are still inside their parents.
   - Notes, groups and references are kept.
4. **Failure paths (SC-006)**: in turn,
   - set `PYTHON` to a bad path;
   - set `TIMEOUT_SECONDS = 0.001`;
   - set `GRID_SIZE = -1`.

   Each time, check that the message names the cause and that the model is unchanged
   (the Undo menu shows no new entry).
5. **Timing (SC-005)**: on a 100-node view, the run from start to redrawn diagram takes
   under 10 s.
