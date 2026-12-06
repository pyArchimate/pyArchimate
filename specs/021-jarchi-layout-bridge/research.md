# Research: Run pyArchimate Auto-Layout and Auto-Routing from Archi Scripts

**Feature**: 021-jarchi-layout-bridge | **Date**: 2026-12-06

Sources: jArchi wiki (Home, jArchi Collection, Console/Dialogs/Utilities, Visual Objects,
Visual Connections, Change Log, Model; read 2026-12-06) and the pyArchimate source on
`develop` at `7cf0844`. Facts the wiki does not document are marked **VERIFY**. They are
settled by the spike task (T001 in `tasks.md`) before any other script work.

---

## R-1 How the Archi script runs pyArchimate

**Decision**: The script starts Python with `java.lang.ProcessBuilder`, reached through the
GraalJS host interop (`Java.type`). The request goes in through a temp file redirected to
stdin. The response comes back through a temp file redirected from stdout, and stderr goes
to a third temp file. The script waits with `waitFor(timeout, SECONDS)` and calls
`destroyForcibly()` when the timeout expires.

**Rationale**:
- `$.child_process.exec(cmd, args...)` is the only process API jArchi documents. Its return
  value, exit-code handling and output capture are not documented, so a script cannot rely
  on it to read a result.
- GraalJS has been jArchi's default engine since 1.2. Java interop (`Java.type`) appears in
  the jArchi wiki examples.
- Redirecting stdin/stdout to files avoids pipe-buffer deadlocks on large views. No reader
  thread is needed in JavaScript.
- The temp files give the user something concrete to attach to a bug report.

**Alternatives considered**:
- `$.child_process.exec`: rejected; no way to read the output (VERIFY in the spike; if
  it returns stdout and the exit code, it can replace ProcessBuilder without changing the
  protocol).
- A local HTTP server in Python: rejected. It adds a long-running process, a port,
  firewall prompts and a lifecycle to manage, for no gain on a call that lasts seconds.
- Saving the model with `model.save(path)` and running pyArchimate on the file: rejected.
  `save(path)` re-targets the open model's file, the result would have to be merged back,
  and undo would be lost (spec FR-003, FR-004).

**VERIFY (spike)**: `Java.type("java.lang.ProcessBuilder")`, `java.nio.file.Files` and
`java.util.concurrent.TimeUnit` are reachable from a jArchi 1.12 script on Archi 5.8+.

---

## R-2 Where the geometry is computed

**Decision**: All coordinate conversions are done in Python. The script sends the raw
values jArchi returns: bounds relative to the parent and Archi relative bendpoints. It
receives values it can assign directly. The JavaScript only collects, sends, validates
identifiers and assigns.

**Rationale**:
- Python already has the exact conversions, tested by features 018–019:
  - Archi's integer reference point is `Node.archi_reference_point`.
  - Offsets are rounded half away from zero (`archiWriter._round_offset`).
  - Bendpoints are decoded in `_archireader_helpers`.
  - Parent-relative coordinates are `Node.rx`/`Node.ry`.
- Reusing these conversions makes FR-008 (results identical to pyArchimate's own output)
  true by construction instead of by a second implementation.
- JavaScript inside Archi cannot be unit-tested in CI. Keeping it free of arithmetic leaves
  little in it that can be wrong.

**Alternatives considered**: computing absolute coordinates in JavaScript and sending
absolute values. Rejected: it duplicates the reader and writer logic in a language the CI
does not test.

**Refactor implied**:
- Move `_reference_point` and `_round_offset` (duplicated today in `archiWriter.py` and
  `_archireader_helpers.py`) to `src/pyArchimate/helpers/diagram.py`.
- Move the bendpoint decoding to the same file.
- The reader, the writer and the bridge then share one implementation (constitution I, DRY).

---

## R-3 Bendpoint and bounds semantics in jArchi

**Decision**:
- jArchi `relativeBendpoints` and `setRelativeBendpoint`/`addRelativeBendpoint` use the same
  `{startX, startY, endX, endY}` fields as the `.archimate` `<bendpoint>` element. They are
  integer offsets from the source and target reference points (the integer centre).
- `.bounds` is relative to the parent object, as in the file format.
- To apply a route, the script calls `deleteAllBendpoints()` and then adds the bendpoints
  in order with `addRelativeBendpoint(bp, i)`.

**Rationale**: jArchi exposes Archi's model objects directly, and the file format stores
exactly these fields. The wiki example `{ startX: 200, startY: 200, endX: 10, endY: 10 }`
matches that shape.

**VERIFY (spike)**:
1. `.bounds` of a nested object is parent-relative.
2. Bendpoint offsets set through jArchi land identically in a saved `.archimate`
   (round-trip check against `archiWriter`).

**Width/height `-1`**: Archi stores `-1` to mean the default size from the preferences.
- The user can change that default in Archi's preferences. The script reads it through Java
  interop when it can (the Archi preference store, VERIFY in the spike) and sends it as
  `settings.default_size`.
- When the preference cannot be read, the bridge uses 120 × 55, Archi's factory default and
  pyArchimate's `Node` default, and the guide documents the limit. A wrong size would shift
  the reference point and therefore every bendpoint of that node's connections.
- The request carries the raw `-1` so the bridge knows the size was implicit.
- Auto-route never writes bounds back (FR-005).
- Auto-layout writes explicit sizes only for nodes whose bounds it changes.

---

## R-4 Undo granularity

**Decision**: Rely on jArchi recording every change of one script run as a single entry
labelled with the script name in Archi's Undo menu (Change Log 0.3.0, 1.11). Before any
change, the script validates the whole response: every identifier exists and every value is
an integer. It also applies nothing for a view whose result is not `ok`. A failed
computation therefore never leaves a partial change (FR-009).

**VERIFY (spike)**: after one run that moves several nodes and re-routes several
connections, a single Undo restores everything.

**Fallback if not one step**:
- The scripts process one view per command-stack transaction where jArchi allows it.
- `quickstart.md` documents "Undo until the script name disappears".
- FR-004 / SC-007 are re-scoped in `spec.md` through `/speckit.clarify`.

---

## R-5 Entry point on the pyArchimate side

**Decision**:
- A new subpackage `pyArchimate.bridge` is run as `python -m pyArchimate.bridge`.
- `pyproject.toml` also declares a console script `pyarchimate-bridge`.
- Subcommands: `run` (reads a request from stdin or `--in`, writes a response to stdout or
  `--out`) and `version` (prints the pyArchimate and protocol versions as JSON).
- The JSON protocol is versioned (`"protocol": 1`).
- The in-process API is `pyArchimate.bridge.run_request(dict) -> dict`, which the tests and
  other tools (for example the MCP server) can call.

**Rationale**:
- `-m` works with any interpreter the user points to, including a venv `python`, without
  relying on `PATH` scripts. GUI-started Archi on macOS does not inherit the shell `PATH`.
- A stable JSON protocol lets scripts and library evolve separately and detect mismatches
  (FR-010).

**Alternatives considered**: positional CLI flags per setting. Rejected: there are too many
settings for flags, and a JSON body maps one-to-one onto the request and response entities.

---

## R-6 Building a pyArchimate view from the request

**Decision**:
- The bridge builds an in-memory `Model` that holds only what layout and routing read:
  - one element per referenced ArchiMate element (id, type, name);
  - one relationship per connection that has a relationship (id, type, source, target);
  - one `View` with nodes added via `View.add` / `Node.add` (types `Element`, `Container`,
    `Label`, `Model`), parent-first so that nesting and absolute coordinates follow the
    reader's rules.
- It then calls the existing `auto_route(view, RoutingConfig)` for operation `route`, or
  `apply_layout(view, LayoutConfig)` for operation `layout`.
- No new layout or routing code is written.

**Rationale**: these are the same calls as `tests/integration/routing_corpus.py` and the
tutorial. Parity (SC-003) is tested by comparing the bridge output with these calls on views
read from `.archimate` files.

**Connections the bridge does not route**:
- Connections without a relationship (note/group connectors) are dropped by today's reader,
  `_parse_connection`; the builder drops them too (FR-008 parity).
- Connections attached to another connection: the builder mirrors the reader (loads those
  whose target is a connection, drops those whose source is one; corrected by R-11). Neither
  kind is routed.
- Both are returned as `skipped` with a reason and left untouched by the script (spec edge
  case).
- Their end nodes are still obstacles.

---

## R-7 Locating Python

**Decision**:
- A user settings file `scripts/jarchi/pyarchimate-settings.js` holds `PYTHON` (absolute
  path recommended), `TIMEOUT_SECONDS` (default 300, R-13), `GRID_SIZE` (R-12), `LAYER_DIRECTION` and
  `KEEP_TEMP_FILES`.
- If `PYTHON` is empty, the script tries `python3`, then `py -3` (Windows), then `python`.
  It picks the first that answers `-m pyArchimate.bridge version` with a compatible protocol.
- On failure, the script shows the commands it tried and links to the guide (FR-011).

**Rationale**: GUI applications on macOS and Windows often lack the user's shell `PATH`, and
Poetry and venv installs are not on `PATH` at all. An explicit absolute path is the
reliable default. Auto-discovery is a convenience.

---

## R-8 Selection rules

**Decision**:
- A selected `archimate-diagram-model` is processed.
- A selected diagram object (from an open editor) resolves to its view through the object's
  `.view` property.
- A selected folder contributes every `archimate-diagram-model` it contains.
- `sketch-model` and `canvas-model` views are reported as skipped (spec assumption).
- The resulting views are de-duplicated by id.

**VERIFY (spike)**: `.view` on a diagram object; `$(folder).find("archimate-diagram-model")`
or an equivalent recursion.

---

## R-9 Testing JavaScript that runs only inside Archi

**Decision**:
- Keep the `.ajs` files thin (R-2). Share their logic in one `lib/bridge.js` loaded with
  `load(__DIR__ + "lib/bridge.js")`.
- Write the JavaScript helpers that do not touch jArchi as pure functions:
  - building the request from plain objects;
  - validating a response;
  - choosing the Python candidates.
- These pure functions are not unit-tested in CI: the project adds no Node toolchain for
  this feature. They are covered by the manual acceptance run (decision taken 2026-12-06 to
  remove an open conditional; a Node test job is a possible follow-up together with the
  headless-Archi job below).
- Run the manual acceptance procedure (`quickstart.md` §Acceptance) on `examples/` models
  in Archi before release.

**Rationale**: the CI has no Archi. Headless Archi (`--script.runScript`) needs a full Archi
install plus jArchi in CI (100+ MB, licence check of jArchi builds), which is out of
proportion for this feature. Recorded in Complexity Tracking.

**Alternative kept for later**: a headless-Archi CI job (Archi CLI with
`--loadModel … --script.runScript … --saveModel`) that diffs the saved file against the
bridge output. This covers SC-002 to SC-004 end to end. It is a candidate follow-up feature.

---

## R-10 Performance

**Decision**: there is no new optimisation. Measured budget for SC-005:
- Python start-up and import: about 0.5–1 s.
- Routing on the 018 corpus (up to 40 nodes): well under 5 s today.
- The 100-node and 500-node budgets are checked by a synthetic-view benchmark test
  (`tests/integration/test_bridge_performance.py`, marked `slow`).

The script blocks Archi's UI while it waits. This is accepted for runs of a few seconds:
- the script writes "Running pyArchimate on N view(s)…" to the console before it starts;
- the timeout bounds the wait.

This is a justified exception to constitution IV (see plan Complexity Tracking).

---

## R-11 Inputs layout and routing read from a view

**Decision**: before the request format is frozen, list every attribute that
`pyArchimate.view.layout` (`apply_layout`, `auto_layout`, `auto_route` and their helpers)
reads from `View`, `Node`, `Connection` and the model concepts they point to. Each attribute
must either be carried by the request (`NodeDescription`, `ConnectionDescription`,
`Settings`) or be recorded here as not needed, with the reason.

**Rationale**: the parity guarantee (FR-008) holds only if the view rebuilt from the request
gives layout and routing the same inputs as a view read from the `.archimate` file. The
parity tests compare against rebuilt views, so a missing input (node order, label text,
`nested_rel_type`, fonts, …) could pass the tests and still give different results in Archi.

**Status**: DONE (T006, 2026-12-06). Inventory taken with a grep for attribute access and
`getattr` in `src/pyArchimate/view/layout/` (excluding `export/`, which only renders SVG),
cross-checked against `readers/_archireader_helpers.py`.

| Attribute read | Read where | Carried by / not needed because |
|---|---|---|
| `view.nodes`, `view.nodes_dict`, `node.nodes`, `node.nodes_dict` (nesting) | `auto_layout`, `auto_route` (`_collect_all_nodes`), `validation._iter_nodes` | `NodeDescription.parent` |
| **order** of `view.nodes` / `nodes_dict` | grid assignment ties (`layout_engine.assign_grid_cells`), routing order | Request order. Must be Archi's document order: depth-first pre-order of the view's children, as `get_node` reads them. The script collects with a recursive `children()` walk; the builder adds nodes in request order. |
| `node.uuid` (`id` fallback) | everywhere (keys, tie-breaks) | `NodeDescription.id` (passed as `uuid=`) |
| `node.x`, `y`, `w`, `h`, `cx`, `cy`, `archi_reference_point` | layout, obstacle map, anchors, bendpoint encoding | `NodeDescription.bounds` (parent-relative → absolute as `_parse_node_attributes` does); `-1` → `settings.default_size` (**differs from the reader**, which keeps `-1`; no corpus file has `-1` sizes, so parity is unaffected) |
| `node.type` (= concept type for `Element` nodes, else `None`) | `layout_engine` layer priority, hierarchical/force-directed algorithms, `validation._is_junction_type` | `NodeDescription.element_type` → `ArchiType` on the model element |
| `node.name` | `validation` messages only | `NodeDescription.name` (cosmetic) |
| `node.cat` / `node_type` | `Node.type` (only `Element` has a type) | `NodeDescription.kind` |
| `view.conns` and its **order** | `auto_route` (routing order, penalties on cells used by earlier routes) | Request order. Must be Archi's document order: for each node in pre-order, its source connections in order (`get_connection`). The script uses `outRels()` per diagram object in the same walk. |
| `conn.uuid` | routing keys, anchors, fan ordering | `ConnectionDescription.id` |
| `conn._source`, `conn._target` (node **or connection** uuid) | routing endpoints | `ConnectionDescription.source/target`. A connection whose **target** is a connection is loaded by the reader (`conns_dict`), so the builder loads it too (parity). A connection whose **source** is a connection is stored by Archi inside that connection's element, which `get_connection` never visits, so the builder drops it too. Both are reported as skipped ("attached to a connection") and never get bendpoints. |
| `conn.bendpoints` | `validation` only (and the unchanged check) | `ConnectionDescription.bendpoints` (decoded with `decode_bendpoint`) |
| `conn.type` (relationship type) | not read by layout/routing (export only) | `ConnectionDescription.relationship_type`, used only to build the model relationship |
| fonts, colours, label expressions, `text_position`, properties, documentation | `export/` (SVG) only | not needed: geometry is independent of styling |
| `nested_rel_type` | `View.add`/`Node.add` when creating nested relationships, not read by layout/routing | not needed: the bridge never creates relationships beyond those in the request |

**Consequence for the protocol**: no new field is needed. Two ordering rules and one
connection rule are added to `data-model.md` (`ViewDescription`).

## Spike results (2026-12-06-1)
[env] engine=com.oracle.truffle.js.scriptengine.GraalJSScriptEngine platform=macosx
[env.jarchi] undefined archi=undefined
[a.child_process.exec] typeof=undefined value=undefined
[a.ProcessBuilder] exit=0 ms=43 stdout={"echo": {"hello": "\u00e9"}, "exe": "/Library/Developer/CommandLineTools/usr/bin/python3", "ver": "3.9.6"} stderr=stderr-ok utf8_roundtrip=true
[a.timeout_kill] finished=false (expect false) alive_after_kill=true
Script Error: javax.script.ScriptException: org.graalvm.polyglot.PolyglotException: TypeError: invokeMember (map) on com.archimatetool.script.dom.model.Selection@5a438c0a failed due to: Unknown identifier: map

**Interpretation of run 1** (macOS, GraalJS):

| Item | Outcome |
|---|---|
| (a) ProcessBuilder via `Java.type`, temp-file redirection, `waitFor` | ✅ exit 0 in 43 ms; UTF-8 round trip ok (R-1 confirmed) |
| (a) `$.child_process.exec` | returns `undefined`: no output capture, so it cannot replace ProcessBuilder (R-1 confirmed) |
| (a) timeout + `destroyForcibly()` | ✅ `waitFor(1 s)` false while running; process terminated after the kill |
| `$.process.release` | `undefined` on this jArchi: scripts must not rely on it (guarded in `lib/bridge.js`) |
| (b)–(g) | not reached: the spike called `.map()` on a jArchi collection, which has no `map` (jArchi collections offer `each`, `filter`, `first`, `size`…). Spike fixed; `lib/bridge.js` converts collections and Java lists with `pyaToArray`. |

Note: `python3` on this Mac is the Command Line Tools Python 3.9.6, below pyArchimate's
3.11 minimum; `PYTHON` must point to a 3.11+ interpreter with pyArchimate installed.

### Run 2 (2026-12-06, macOS, Java 21.0.9, GraalJS)

| Item | Outcome |
|---|---|
| (a) | ✅ as run 1 (exit 0, 42 ms, UTF-8 ok, timeout + kill ok) |
| (b) `.bounds` of a nested object | ✅ **parent-relative**: child `{x:164, y:62}` inside a parent at `{x:192, y:119, w:392, h:206}`; absolute 164 would lie left of the parent (R-3 confirmed) |
| (c) bendpoints | ✅ `deleteAllBendpoints()` + `addRelativeBendpoint(bp, i)` read back exactly as written; `relativeBendpoints` is a Java list for which `Array.isArray()` is true, converted with `Java.from` in `lib/bridge.js`. Saved file: ✅ **exact** `<bendpoint>` attributes (user check) — R-3 confirmed |
| (d) single Undo | ✅ one Edit → Undo reverted both node moves of the run (user check); FR-004 holds, no `/speckit.clarify` needed. Reversion of the bendpoint changes in the same step: to confirm during acceptance (T028) |
| (e) `.view`, folder `find()` | ✅ `.view` on selected diagram objects returns their `archimate-diagram-model` (`spike-e.ajs`); two objects of one view → de-duplicated by id. Folder selection not run: `lib/bridge.js` uses `find()` with a recursive `children()` fallback; verified in US3 acceptance (T037) |
| (f) default size | no `-1` object found (Archi writes explicit sizes); `ArchiPlugin.PREFERENCES` does not exist; `ArchiPlugin.getInstance().getPreferenceStore().getInt("defaultFigureWidth"/"defaultFigureHeight")` returns 0, i.e. unknown key. The script sends no `default_size`; the bridge uses 120 × 55 (R-3 fallback) |
| (g) read-only (coArchi not used by the tester: locked-model behaviour verified in T041 if available) | the model object has no `locked` / `readOnly` property (both `undefined`): no up-front detection is possible. Decision: catch the exception while applying and report it (contract step 2, spec edge case updated) |
| versions | `$.process.release` and `eclipse.buildId` are unavailable: the request's `client` carries the script name only |

---

## R-12 `spacing` is not read by `apply_layout`

**Finding (T038, 2026-12-06)**: `apply_layout` places nodes on a grid
(`layout_engine.apply_node_positions(view, cells, config.grid_size, config.margin)`).
`LayoutConfig.spacing` is only copied into `LayoutResult.quality_metrics`, so a request with
`spacing: 120` gives exactly the same layout as `spacing: 50`. The gap between nodes is
governed by `grid_size`: with 120 × 55 nodes, `grid_size` 80 gives a 40 px gap and 120 gives
a 120 px gap.

**Decision (user, 2026-12-06)**: option A. The scripts expose `GRID_SIZE` (default 80,
10–1000) instead of `SPACING`. The bridge still accepts `spacing` (protocol 1 is unchanged)
but adds the warning "spacing is not used: … set grid_size …" to every view result when a
request sends it. No layout behaviour changes. Whether `apply_layout` should honour
`spacing`, or the option be deprecated as in feature 020, is left to a separate feature.

---

## R-13 Measured run times (SC-005), 2026-12-06

Bridge CLI (`python -m pyArchimate.bridge run`, including Python start-up) on generated views
with randomly scattered 120 × 55 nodes (`routing_corpus._scatter`, 40 px gap, seed 21):

| View | route | layout (grid + route) |
|---|---|---|
| 100 nodes / 150 connections | 3.2 s ✅ | 3.0 s ✅ |
| 500 nodes / 750 connections | 99.4 s ❌ (budget 60 s) | 38.8 s ✅ |

Direct `auto_route` on the 500-node view takes 97.9 s, so the bridge adds about 1.5 s; the
cost is the routing itself, a known limit (feature 013 FR-018 status: 500 nodes / 1000
connections route in about 17 s on grid-placed views; scattered views are harder). Laying
out first is faster because the grid leaves wide, regular channels.

**Decision (user, 2026-12-06)**: SC-005 is recorded as "not met for 500-node auto-route on
scattered views" (spec status note, as feature 013 did for FR-018). The default
`TIMEOUT_SECONDS` goes from 120 to 300 s so such views finish instead of timing out. Routing
speed is left to a separate feature.
