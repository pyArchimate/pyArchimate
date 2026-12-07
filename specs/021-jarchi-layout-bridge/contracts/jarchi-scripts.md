# Contract: Archi scripts (`scripts/jarchi/`)

**Feature**: 021-jarchi-layout-bridge | **Requires**: Archi ≥ 5.8, jArchi ≥ 1.12 (GraalJS),
pyArchimate with protocol 1.

## Files delivered

```text
scripts/jarchi/
├── pyArchimate Auto-Route.ajs     # user entry: operation "route"
├── pyArchimate Auto-Layout.ajs    # user entry: operation "layout"
├── pyarchimate-settings.js        # the only file users edit (PYTHON, TIMEOUT_SECONDS, GRID_SIZE, …)
├── lib/bridge.js                  # shared logic: collect → run → validate → apply → report
└── README.md                      # install + usage (mirrors docs/guides/jarchi.rst)
```

Each `.ajs` file is about 10 lines: `load(__DIR__ + "pyarchimate-settings.js")`,
`load(__DIR__ + "lib/bridge.js")`, then `runBridge("route")` or `runBridge("layout")`.

## Settings file

| Name | Default | Meaning |
|---|---|---|
| `PYTHON` | `""` | Absolute path of the Python interpreter that has pyArchimate installed. Empty means auto-discovery (`python3`, `py -3`, `python`). |
| `TIMEOUT_SECONDS` | `300` | Kill the bridge process after this many seconds (research R-13: a 500-node auto-route takes about 100 s). |
| `GRID_SIZE` | `80` | → `settings.grid_size`; 10 to 1000. Bigger means more space between nodes (research R-12) |
| `LAYER_DIRECTION` | `"vertical"` | → `settings.layer_direction` |
| `ROUTING` | `{}` | → `settings.routing` |
| `KEEP_TEMP_FILES` | `false` | Keep the request/response/stderr files and print their paths. |
| `ASK_BEFORE_RUN` | `false` | If true, show a `window.prompt` for grid size and direction before running. |

The script validates the settings before it starts Python (Story 4, scenario 2). The bridge
validates them again (`INVALID_SETTING`).

## Behaviour of `runBridge(operation)`

1. **Selection → views** (research R-8). If there is no view, `window.alert("Select a view
   or open one, then run the script again.")` and exit with no change.
2. **Writable models**: jArchi exposes no read-only or locked flag (spike 2026-12-06), so
   nothing is checked up front. A change that Archi refuses while applying (step 7) is caught:
   that view is reported `failed` with the error, and the message tells the user to use
   Edit > Undo to revert anything already applied.
3. **Collect**: build one request with every remaining view, each with all its nodes
   (parent-first) and connections (data-model `ViewDescription`). Read Archi's default
   figure size from the preferences when possible and send it as `settings.default_size`.
4. **Locate Python** (R-7): run `<python> -m pyArchimate.bridge version`. On failure, or on a
   protocol other than 1, alert with the tried commands and the found/required versions and
   exit with no change.
5. **Run**: `console.log("pyArchimate: <operation> on N view(s)…")`, then `ProcessBuilder`
   with stdin, stdout and stderr redirected to temp files (R-1). Wait at most
   `TIMEOUT_SECONDS`.
   - On timeout, kill the process and alert. No change.
   - On exit code ≠ 0, alert `error.message`, or the tail of stderr when there is no JSON.
     No change.
6. **Validate**: parse the response. Check `protocol`. For each `updated` view, check that
   every `nodes[].id` and `connections[].id` exists in that view. On a mismatch, mark the
   view `failed` and do not apply it.
7. **Apply** (one script run means one Undo entry, R-4):
   - `layout`: set `obj.bounds = {x, y, width, height}` for each returned node, parents
     before children.
   - both: for each returned connection, call `deleteAllBendpoints()`, then
     `addRelativeBendpoint(bp, i)` for each bendpoint in order.
   - Never touch any other property (FR-007, spec assumption on styles).
8. **Report** (FR-013): one console line per view (data-model *Run report*), then a
   `window.alert` summary (`3 updated, 1 unchanged, 1 skipped, 0 failed`). Clean up the temp files
   unless `KEEP_TEMP_FILES` is set.

## User-visible messages (constitution III: actionable)

| Situation | Message (gist) |
|---|---|
| Python not found | "pyArchimate could not be started. Tried: … . Set PYTHON in pyarchimate-settings.js to the full path of the Python that has pyArchimate installed (see README)." |
| pyArchimate too old | "pyArchimate X found; protocol 1 (pyArchimate ≥ 2.5.0) required. Run: `<python> -m pip install -U pyArchimate`." |
| Timeout | "pyArchimate did not finish in N s. Nothing was changed. Increase TIMEOUT_SECONDS or process fewer views." |
| Invalid setting | "Invalid setting. Nothing was changed. GRID_SIZE must be a number from 10 to 1000 (got …)." |
| Change refused while applying | "<view>: failed - the view could not be changed (<error>). Use Edit > Undo to revert any part already applied." |
