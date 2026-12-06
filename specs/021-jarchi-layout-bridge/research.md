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
  `_parse_connection` (FR-008 parity).
- So are connection-to-connection links, which pyArchimate cannot represent.
- Both are returned as `skipped` with a reason and left untouched by the script (spec edge
  case).
- Their end nodes are still obstacles.

---

## R-7 Locating Python

**Decision**:
- A user settings file `scripts/jarchi/pyarchimate-settings.js` holds `PYTHON` (absolute
  path recommended), `TIMEOUT_SECONDS` (default 120), `SPACING`, `LAYER_DIRECTION` and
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

**Status**: OPEN, to be filled by the inventory task in Phase 2 of `tasks.md`.
