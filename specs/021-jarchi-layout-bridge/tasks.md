---
description: "Task list for feature 021-jarchi-layout-bridge"
---

# Tasks: Run pyArchimate Auto-Layout and Auto-Routing from Archi Scripts

**Input**: Design documents from `specs/021-jarchi-layout-bridge/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/ (bridge-protocol.schema.json, cli.md, jarchi-scripts.md), quickstart.md

**Tests**: Included. Constitution II mandates TDD: write each test task first, see it fail, then implement.

**Organization**: grouped by user story (spec.md). US1 = auto-route (P1, MVP), US2 = auto-layout (P2), US3 = multi-view (P3), US4 = settings (P3).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1–US4, user-story phases only

## Path adjustments vs plan.md

- Docs page: `docs/guides/jarchi.rst`. Sphinx guides are `.rst` and are listed in the `docs/index.rst` toctree, so the plan's `docs/jarchi.md` becomes this file.
- Performance test: `tests/performance/test_bridge_performance.py`, next to the existing `slow` benchmarks.
- `pyArchimate` has no `__version__`. The bridge reads its version with `importlib.metadata.version("pyArchimate")`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: settle the open jArchi facts, then create the skeletons.

- [X] T001 Spike in Archi (manual, blocking): write a throw-away script `../../scripts/spike` (not committed) that checks the items below. Record each outcome (✅/❌, plus the exact API used) under a new "## Spike results (2026-12-06)" section in `specs/021-jarchi-layout-bridge/research.md`.
  - (a) `Java.type("java.lang.ProcessBuilder")` can start `python3 -c "print(1)"` with stdin, stdout and stderr redirected to temp files from `java.nio.file.Files.createTempFile`, and `waitFor(5, TimeUnit.SECONDS)`.
  - (b) `.bounds` of a nested object is relative to its parent.
  - (c) After `deleteAllBendpoints()` + `addRelativeBendpoint({startX,startY,endX,endY}, i)`, saving the model gives the same `<bendpoint>` attributes.
  - (d) One script run that moves 2 nodes and re-routes 2 connections is undone by a single Edit → Undo.
  - (e) A selected diagram object exposes `.view`, and a selected folder yields its `archimate-diagram-model` children through `$(folder).find("archimate-diagram-model")` or a recursion.
  - (f) What `width`/`height` return for a default-size object (expect `-1`), and whether Archi's default figure size preference can be read through Java interop (record the exact class and preference keys).
  - (g) How a read-only or locked model or view shows up in jArchi (for example a model under a collaboration plugin, or a read-only file), and what an attempted change does there.
  - If (d) fails, stop and run `/speckit.clarify` on FR-004 before Phase 3.
- [X] T002 Create the package skeleton `src/pyArchimate/bridge/__init__.py`, with a module docstring and `PROTOCOL_VERSION = 1` only, plus empty modules `src/pyArchimate/bridge/protocol.py`, `type_names.py`, `view_builder.py`, `result_extractor.py`, `__main__.py`.
- [X] T003 [P] Create the test folders `tests/unit/bridge/`, `tests/contract/` and `tests/fixtures/bridge/`, and the helper module `tests/helpers/bridge_request.py`. Create `tests/helpers/` if it is missing, and mirror the existing `tests/unit/helpers/` layout (no `__init__.py` unless sibling folders have one).
- [X] T004 [P] Add `jsonschema` as a dev dependency: `poetry add --group dev jsonschema`, which updates `pyproject.toml` and `poetry.lock`.
- [X] T005 [P] Create the script skeleton `scripts/jarchi/` with empty `lib/bridge.js`, `pyarchimate-settings.js` and `README.md`. Add a `../../scripts/spike` entry to `.gitignore`.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: one implementation of the Archi bendpoint and reference-point math (research R-2), plus the protocol types every story uses.

**⚠️ CRITICAL**: no user-story work starts before this phase is green.

### Inventory (research R-11)

- [X] T006 List every attribute that `src/pyArchimate/view/layout/` (`apply_layout`, `auto_layout`, `auto_route` and the helpers they call) reads from `View`, `Node`, `Connection` and the concepts they reference: grep for attribute access and `getattr` on those objects. For each attribute, record in `specs/021-jarchi-layout-bridge/research.md` §R-11 a table row "attribute | read where | carried by (request field) / not needed because …". Add any missing field to `data-model.md`, `contracts/bridge-protocol.schema.json` and the T013 dataclasses before T013 starts. Set R-11's status to DONE.

### Tests first

- [X] T007 [P] Write `tests/unit/helpers/test_diagram_bendpoints.py`:
  - `reference_point(node)` equals `(x + w//2, y + h//2)`, also for odd sizes;
  - `round_offset` rounds half away from zero (±0.5, ±1.5, 0);
  - `encode_bendpoint(point, src, tgt)` returns `{startX,startY,endX,endY}` ints;
  - `decode_bendpoint(attrs, src, tgt)` inverts it for whole-pixel points;
  - decoding with missing attributes matches `_archireader_helpers` today.

  Must fail (functions not yet in `helpers/diagram.py`).
- [X] T008 [P] Write `tests/unit/bridge/test_protocol.py`:
  - a valid minimal request parses;
  - a missing `views` gives `BAD_REQUEST`;
  - `protocol: 2` gives `PROTOCOL_MISMATCH` with `details.supported == [1]`;
  - an unknown settings key (`foo`) or routing key gives `INVALID_SETTING` with `details.setting`;
  - `spacing: -1` and `layer_direction: "diagonal"` give `INVALID_SETTING` carrying the `LayoutConfig` `ValueError` text;
  - duplicate node ids in a view give a view-level `INVALID_VIEW`, not a request error;
  - `default_size` defaults to 120×55, and `{width: 0}` gives `INVALID_SETTING`;
  - `to_dict()` of a response contains every field required by `#/$defs/response`.
- [X] T009 [P] Write `tests/unit/bridge/test_type_names.py`:
  - every `ArchiType` element type round-trips through `to_jarchi()`/`from_jarchi()` (`BusinessActor` ⇄ `business-actor`, `ApplicationComponent` ⇄ `application-component`);
  - every relationship type round-trips (`Serving` ⇄ `serving-relationship`, `Influence` ⇄ `influence-relationship`);
  - `junction` maps to the junction type;
  - an unknown name raises `ValueError` naming it.
- [X] T010 [P] Write `tests/contract/test_bridge_schema.py`:
  - load `specs/021-jarchi-layout-bridge/contracts/bridge-protocol.schema.json`;
  - validate every `tests/fixtures/bridge/*.request.json` against `#/$defs/request` and every `*.response.json` against `#/$defs/response`;
  - check that `protocol.PROTOCOL_VERSION` equals the schema's `const`.

### Implementation

- [X] T011 Move `_reference_point` and `_round_offset` from `src/pyArchimate/writers/archiWriter.py`, plus the bendpoint decoding and `_reference_point` from `src/pyArchimate/readers/_archireader_helpers.py`, into public functions `reference_point`, `round_offset`, `encode_bendpoint`, `decode_bendpoint` in `src/pyArchimate/helpers/diagram.py`. Make the reader and the writer import them. The behaviour must stay identical: T007 and the existing suites `tests/unit/readers`, `tests/integration/test_layout_round_trip.py` and `tests/integration/test_routing_corpus.py` all pass.
- [X] T012 [P] Implement `src/pyArchimate/bridge/type_names.py`: build the kebab-case ⇄ `ArchiType` maps from the `ArchiType` enum (PascalCase → kebab; relationships get the `-relationship` suffix). Passes T009.
- [X] T013 Implement `src/pyArchimate/bridge/protocol.py`:
  - frozen dataclasses `Settings`, `Bounds`, `Bendpoint`, `NodeDescription`, `ConnectionDescription`, `ViewDescription`, `BridgeRequest`, `NodeResult`, `ConnectionResult`, `ViewResult`, `BridgeResponse`, `BridgeError`, all as in data-model.md;
  - `BridgeRequest.from_dict()`, which raises a `BridgeRequestError(code, message, details)`;
  - `Settings.to_layout_config()` and `to_routing_config()`;
  - `to_dict()` methods;
  - error-code constants.

  Passes T008.
- [X] T014 [P] Add the golden fixtures `tests/fixtures/bridge/minimal_route.request.json` (2 elements, 1 connection), `nested_layout.request.json` (group > 2 elements, plus a note, a diagram reference and 2 connections; one `-1` size; `settings.default_size` 140×60) and a hand-written `error_protocol.response.json`. Passes T010.

**Checkpoint**: `poetry run pytest tests/unit/helpers tests/unit/bridge tests/contract tests/unit/readers tests/integration/test_layout_round_trip.py` is green.

---

## Phase 3: User Story 1 – Re-route the connections of the open view (Priority: P1) 🎯 MVP

**Goal**: selecting a view and running *pyArchimate Auto-Route* redraws its connections orthogonally. No node moves, and one undo restores the view.

**Independent Test**:
- Python side: `run_request` with `operation: "route"` on every view of the 018 corpus returns `nodes == []` and bendpoints identical to `auto_route` + `archiWriter`.
- Archi side: quickstart §6 steps 1–2.

### Tests for User Story 1 ⚠️ write first, must fail

- [X] T015 [P] [US1] Write `tests/helpers/bridge_request.py::to_request(view, operation, settings=None)`, which builds a protocol request from a pyArchimate `View` exactly as `lib/bridge.js` will:
  - parent-relative `bounds` via `rx`/`ry`;
  - kinds Element→element, Container→group, Label→note, Model→reference;
  - kebab type names;
  - relative bendpoints via `encode_bendpoint`;
  - parents before children.

  Add a self-test in `tests/unit/bridge/test_bridge_request_helper.py`: it round-trips `examples/ecommerce.archimate` views, and node and connection counts match.
- [X] T016 [P] [US1] Write `tests/unit/bridge/test_view_builder.py`:
  - `build_view(ViewDescription)` returns a `View` whose nodes have absolute `x, y` equal to the parent `x` + the relative `x`;
  - a `-1` width/height becomes `settings.default_size` (120×55 when the setting is absent);
  - each kind maps to the right `node_type`;
  - elements and relationships exist in the model with the right types;
  - a connection without `relationship_id`, or whose `source`/`target` is a connection id, is not added and is listed in `skipped_connections` with reasons `"no relationship"` / `"attached to a connection"`;
  - an unknown parent or type raises `InvalidViewError`.
- [X] T017 [P] [US1] Write `tests/unit/bridge/test_result_extractor.py`:
  - for `operation="route"`, `extract(view, original, "route")` returns `nodes == []`;
  - connection bendpoints equal what `archiWriter._write_connection` writes for the same view (parse the written XML);
  - a connection whose path did not change is omitted;
  - status is `unchanged` when nothing differs and `updated` otherwise;
  - `warnings` and `metrics` are copied from `LayoutResult`.
- [X] T018 [P] [US1] Write `tests/integration/test_bridge_parity.py::test_route_parity`. For each view from `routing_corpus.random_layered_views()` + `ecommerce_views()`:
  - (1) deep-copy the model;
  - (2) run `auto_route` directly on the copy;
  - (3) `run_request(to_request(original, "route"))`.

  Assert identical bendpoint offsets per connection id (SC-003), that no node is in the result (SC-002/FR-005), and that every route is orthogonal through the `validate_routing` helper. Also assert FR-007: the result's node and connection ids are a subset of the request's ids, and each result entry has only the keys `id` and `bounds` / `bendpoints`. Add the `--archi-saved`/`--original` pytest options in `tests/integration/conftest.py`. When both are given, compare the bendpoints of an Archi-saved file with direct `auto_route` on the original (quickstart §6.2). Otherwise skip that test.
- [X] T019 [US1] Add `test_route_idempotent` to `tests/integration/test_bridge_parity.py` (spec US1 scenario 3). For each corpus view: route through `run_request`, apply the returned bendpoints to the view (the same way `lib/bridge.js` does), build a new request from that view and route again. The second result must have `status == "unchanged"` and an empty `connections` list. If it fails because `auto_route` is not stable on its own output, record the measured drift and run `/speckit.clarify` on that scenario before T023 is closed.
- [X] T020 [P] [US1] Write `tests/integration/test_bridge_cli.py`:
  - `python -m pyArchimate.bridge version` exits 0 and prints JSON with `protocol == 1` and `operations`;
  - `run --in minimal_route.request.json` exits 0, stdout parses as JSON and validates against the schema, and stdout holds nothing but the JSON;
  - a non-JSON stdin exits 2 with `BAD_REQUEST`;
  - `protocol: 2` exits 2;
  - an unknown subcommand exits 64;
  - `--out FILE` writes the file and leaves stdout empty.

### Implementation for User Story 1

- [X] T021 [US1] Implement `src/pyArchimate/bridge/view_builder.py::build_view(desc) -> tuple[Model, View, list[SkippedConnection]]` (research R-6). Create the elements and relationships with `type_names.from_jarchi`. Add nodes parent-first through `View.add` / `Node.add`, using absolute coordinates. Preserve the original ids (`uuid=`) so the results map back. Passes T016.
- [X] T022 [US1] Implement `src/pyArchimate/bridge/result_extractor.py::extract(view, desc, operation, layout_result) -> ViewResult`. Bendpoints come from `helpers.diagram.encode_bendpoint` and `reference_point`; compare them with `desc` to drop unchanged connections. Return no node entries for `route`. Passes T017.
- [X] T023 [US1] Implement `src/pyArchimate/bridge/__init__.py::run_request(dict) -> dict`:
  - parse with `protocol.BridgeRequest.from_dict` (request errors become `status:"error"`);
  - per view: build, then `auto_route(view, settings.to_routing_config())`, then extract;
  - catch per-view exceptions as `LAYOUT_FAILED`;
  - empty view, or no routable connection, gives `skipped`;
  - capture `warnings.warn` output into the view warnings;
  - set `pyarchimate_version` with `importlib.metadata.version("pyArchimate")`;
  - never raise.

  Passes T018.
- [X] T024 [US1] Implement `src/pyArchimate/bridge/__main__.py` (argparse, the `run`/`version` subcommands, `--in`/`--out`, exit codes 0/2/3/64 per `contracts/cli.md`, logging to stderr only, stdout carries only the JSON). Register the console script `pyarchimate-bridge = "pyArchimate.bridge.__main__:main"` under `[project.scripts]` in `pyproject.toml`. Passes T020.
- [X] T025 [US1] Write `scripts/jarchi/pyarchimate-settings.js` with the variables of `contracts/jarchi-scripts.md` (`PYTHON`, `TIMEOUT_SECONDS`, `SPACING`, `LAYER_DIRECTION`, `ROUTING`, `KEEP_TEMP_FILES`, `ASK_BEFORE_RUN`) and their defaults, each with a one-line comment.
- [X] T026 [US1] Write `scripts/jarchi/lib/bridge.js`, keeping the pure helpers separate from the jArchi calls (plan Complexity Tracking):
  - `collectView(view)`: nodes parent-first, raw `.bounds`, `kind` from the jArchi type, element id and type, connection source, target, relationship and `relativeBendpoints`;
  - `checkWritable(views)`: read-only or locked detection as established in T001(g); such views are reported `failed` ("model is read-only") and never sent;
  - `readDefaultSize()`: Archi's default figure size through Java interop as established in T001(f), or `null` (the bridge default then applies); sent as `settings.default_size`;
  - `findPython()`: candidates from research R-7, as argument arrays (`["python3"]`, `["py", "-3"]`, `["python"]`), checked with `version` and protocol 1;
  - `runProcess(argv, inputText, timeoutSeconds)`: `ProcessBuilder` and temp files as established in T001;
  - `validateResponse(resp, viewsById)`: every id exists, ints only;
  - `applyRoutes(view, viewResult)`: `deleteAllBendpoints` then `addRelativeBendpoint` in order;
  - `report(results)`: console lines and an alert summary;
  - `runBridge(operation)`, which ties them together: selection limited to a single view for now (multi-view in US3), and nothing applied unless validation passes (FR-009).

  Use the messages of the contract's message table.
- [X] T027 [US1] Write `scripts/jarchi/pyArchimate Auto-Route.ajs` (header comment with name, purpose, requirements; `load(__DIR__ + "pyarchimate-settings.js")`; `load(__DIR__ + "lib/bridge.js")`; `runBridge("route")`).
- [X] T028 [US1] Manual acceptance in Archi, quickstart §6 steps 1, 2 and 4 (route-only failure paths), on `examples/ecommerce.archimate`. Record the results (date, Archi/jArchi versions, OS, pass/fail per step) in `specs/021-jarchi-layout-bridge/acceptance.md`.

**Checkpoint**: MVP. Auto-route works end to end; `pytest tests/unit/bridge tests/integration/test_bridge_parity.py tests/integration/test_bridge_cli.py` is green.

---

## Phase 4: User Story 2 – Lay out the whole open view (Priority: P2)

**Goal**: *pyArchimate Auto-Layout* places the nodes in layers without overlaps, keeps nested nodes inside their parents, routes the connections, and can be undone in one step.

**Independent Test**: `run_request` with `operation: "layout"` matches `apply_layout` + `archiWriter` on the corpus. In Archi, quickstart §6 step 3.

### Tests for User Story 2 ⚠️ write first

- [X] T029 [P] [US2] Extend `tests/unit/bridge/test_result_extractor.py`:
  - for `operation="layout"`, the node bounds are parent-relative ints with explicit width and height (no `-1`);
  - only changed nodes are listed;
  - parents come before children in `nodes`.
- [X] T030 [P] [US2] Add `test_layout_parity` to `tests/integration/test_bridge_parity.py`. On each corpus view plus the nested fixture `nested_layout.request.json`, the bridge result equals `apply_layout` on a copy (parent-relative bounds per node id, bendpoints per connection id), with:
  - 0 overlapping sibling pairs (SC-004), counting notes, groups and diagram references as nodes like any other (spec US2 scenario 3);
  - every child inside its parent;
  - notes, groups and references kept on the view (present in the result or unchanged);
  - FR-007: result ids are a subset of the request's ids, and entries carry only `id` and `bounds` / `bendpoints`.

### Implementation for User Story 2

- [X] T031 [US2] Add the `layout` operation to `src/pyArchimate/bridge/__init__.py::run_request`, calling `apply_layout(view, settings.to_layout_config())`. In `result_extractor.py`, emit node bounds using `Node.rx`/`ry`/`w`/`h`, parent-first and only for changed nodes. Passes T029 and T030.
- [X] T032 [US2] Add `applyBounds(view, viewResult)` to `scripts/jarchi/lib/bridge.js`: assign `.bounds` parent-first, before `applyRoutes`. Write `scripts/jarchi/pyArchimate Auto-Layout.ajs` (same shape as T027, `runBridge("layout")`).
- [X] T033 [US2] Manual acceptance, quickstart §6 steps 3 and 5, on `examples/ecommerce.archimate` and `tests/fixtures/myModel.archimate`. For step 5 (SC-005, end to end in Archi), time Auto-Route and Auto-Layout from script start to redrawn diagram on a 100-node view generated with the `routing_corpus` generator and written with `Model.write`, and on a 500-node view. Append the results (timings, machine, OS) to `specs/021-jarchi-layout-bridge/acceptance.md`.

  Done 2026-12-07 (macOS, M2 Max): step 3 passed; Auto-Route 3.1 s / 90 s, Auto-Layout 3 s / 36 s on 100 / 500 nodes. Only 500-node Auto-Route misses SC-005's 60 s (R-13).

**Checkpoint**: US1 and US2 both work on their own.

---

## Phase 5: User Story 3 – Process several views at once (Priority: P3)

**Goal**: selecting several views or a folder processes each view and reports updated/skipped/failed per view. One failing view does not block the others.

**Independent Test**: a request with 3 views (one empty, one with an invalid parent) returns `updated`, `skipped`, `failed` in request order. In Archi, select 3 views and see the summary.

- [X] T034 [P] [US3] Write `tests/unit/bridge/test_run_request_multi.py`:
  - three views (valid, empty, invalid parent) return statuses `updated|unchanged`, `skipped` (reason `"view is empty"`), `failed` (`INVALID_VIEW`), in request order;
  - the valid view's result is identical to a single-view request (no cross-view state);
  - duplicate view ids give `BAD_REQUEST`.
- [X] T035 [US3] Make `src/pyArchimate/bridge/__init__.py::run_request` isolate views: each gets its own `Model`, exceptions are caught per view, and duplicate view ids are rejected. Passes T034.
- [X] T036 [US3] Add `resolveViews(selection)` to `scripts/jarchi/lib/bridge.js` (research R-8 as confirmed in T001):
  - a view gives itself;
  - a diagram object gives `.view`;
  - a folder gives every `archimate-diagram-model` inside it;
  - `sketch-model` and `canvas-model` are reported as skipped;
  - views are de-duplicated by id;
  - no view gives the "Select a view…" alert.

  Send all the views in one request. Apply each `updated` view independently, so a view that fails validation is not applied while the others still are. Make `report()` print one line per view in the data-model *Run report* format.
- [X] T037 [US3] Manual acceptance: select 3 views (one empty) and a folder. Check the summary lines and that one Undo reverts all applied views. Append the results to `acceptance.md`.

---

## Phase 6: User Story 4 – Adjust the main settings before running (Priority: P3)

**Goal**: grid size (the space between nodes, research R-12) and layer direction (plus the routing options) can be set and are validated before anything changes. Defaults apply when nothing is set.

**Independent Test**: two runs with `GRID_SIZE` 80 and 120 give different node gaps. `GRID_SIZE = -1` is refused with a message, and the model is unchanged.

- [X] T038 [P] [US4] Add `test_settings_effect` to `tests/integration/test_bridge_parity.py`:
  - a layout with `grid_size: 120` gives a larger minimum sibling gap than `grid_size: 80` on the same corpus view (R-12: `spacing` is not read by `apply_layout`; sending it gives a warning);
  - `layer_direction: "horizontal"` matches direct `apply_layout(LayoutConfig(layer_direction="horizontal"))`;
  - `routing.reduce_crossings: false` matches direct `auto_route(RoutingConfig(reduce_crossings=False))`.
- [X] T039 [US4] Check that `Settings.to_layout_config()` and `to_routing_config()` in `src/pyArchimate/bridge/protocol.py` pass `grid_size`, `margin` and every routing key through, with no silent drop. Fix anything T038 exposes.
- [X] T040 [US4] Add `validateSettings()` to `scripts/jarchi/lib/bridge.js`:
  - checks types and ranges against the schema `settings` definition;
  - stops with an "Invalid setting" message before `findPython()`;
  - offers an optional `ASK_BEFORE_RUN` flow: `window.prompt` for grid size and direction, prefilled with the current values; Cancel exits with no change.
- [X] T041 [US4] Manual acceptance, quickstart §6 step 4 (`GRID_SIZE = -1`, a bad `PYTHON`, a tiny `TIMEOUT_SECONDS`) and every other spec edge case: no selection, empty view, read-only or locked model (as found in T001(g)), connection drawn from a note or attached to another connection. Each must leave the model unchanged (no new Undo entry) and name the cause (SC-006). Append the results to `acceptance.md`.

---

## Phase 7: Getting Started for Archi Users (FR-016)

**Goal**: an Archi user with no Python experience can go from nothing to a first Auto-Route and Auto-Layout in under 10 minutes, by following one step-by-step page built around a ready-made example model.

**Independent Test**: the example model and the page's commands are checked by `tests/integration/test_jarchi_getting_started.py`. A person who has never used pyArchimate follows the page in Archi and gets the shown results (T053 walk-through).

**Depends on**: US1 (T021–T028) and US2 (T029–T033). Example 2 needs the Auto-Layout script.

- [X] T042 [P] Write `tests/integration/test_jarchi_getting_started.py` first; it must fail until T043–T045 exist:
  - `examples/jarchi/getting-started.archimate` loads with `Model.read` and has exactly the two views "1 – Tidy my connections" and "2 – Arrange this mess";
  - running `examples/jarchi/make_getting_started_model.py` again reproduces the committed file byte for byte (deterministic ids, fixed seed);
  - view 1 through `run_request(to_request(view, "route"))` gives `updated`, an empty `nodes` list, no warning and valid orthogonal routes, where at least 3 straight lines passed through boxes before (orthogonal routes cross each other slightly more often than straight lines, 15 vs 12 on this view, so crossings are not the measure);
  - view 2 through `run_request(to_request(view, "layout"))` gives `updated` and 0 overlapping sibling pairs, with the group's children still inside it;
  - every `.. image::`, `.. literalinclude::` and `:download:` target in `docs/guides/jarchi-getting-started.rst` exists;
  - every shell command in the page's `code-block:: console` blocks that starts with `python -m pyArchimate.bridge` runs and exits 0.
- [X] T043 [P] Write `examples/jarchi/make_getting_started_model.py`, which writes `examples/jarchi/getting-started.archimate` (commit both). Use fixed ids, no randomness or a fixed seed, and element names an architect recognises (an online-shop example, consistent with `examples/ecommerce.archimate`). The model has two views:
  - "1 – Tidy my connections": about 12 elements on 3 layers (Business, Application, Technology) placed tidily by hand, one group with 2 nested elements, and about 15 relationships drawn as straight diagonal lines that cross each other and pass through boxes. This is the Auto-Route example: the placement is good, the connections are not.
  - "2 – Arrange this mess": the same kind of content with overlapping nodes piled near the top-left, plus a note and a group. This is the Auto-Layout example.
- [X] T044 Write `examples/jarchi/render_getting_started.py`, which renders 4 illustrations with pyArchimate's SVG export into `docs/_static/jarchi/`: `01-route-before.svg`, `02-route-after.svg` (via `auto_route`), `03-layout-before.svg` and `04-layout-after.svg` (via `apply_layout`). Add a fifth image, `05-layout-grid-120.svg`, for the settings section. Commit the SVGs. Use the direct calls rather than the bridge: the parity tests (T018, T030) guarantee the same result.
- [X] T045 Write `docs/guides/jarchi-getting-started.rst`, aimed at Archi users who are not Python users. Plain language, one action per numbered step, every OS difference in a three-way macOS / Windows / Linux block. Sections:
  1. **What you will get**: the before/after images from T044, side by side, with one sentence each.
  2. **Check what you have**: Archi ≥ 5.8 (*Help → About*); jArchi ≥ 1.12 (how to install it from the Archi plug-in page, with a link); Python 3.11–3.14 (`python3 --version` / `py --version`, with a link to python.org when it is missing).
  3. **Install pyArchimate**: one copy-paste block per OS that creates a private Python environment and installs pyArchimate, then the `python -m pyArchimate.bridge version` check with its expected output. Include how to print the interpreter path for step 4 (`python -c "import sys; print(sys.executable)"`).
  4. **Install the two scripts**: where to download `scripts/jarchi/` (release asset or repository); where Archi's scripts folder is (*Preferences → Scripting*); copying the folder; setting `PYTHON` in `pyarchimate-settings.js` (show the edited line for each OS); refreshing the Scripts Manager (screenshot).
  5. **Example 1 – tidy the connections of a view**: download the example model (`:download:` link to `examples/jarchi/getting-started.archimate`), open view 1, select it, double-click *pyArchimate Auto-Route*, read the console report (the real output, pasted), compare with the image, use *Edit → Undo* and *Redo* to compare before and after.
  6. **Example 2 – arrange a whole view**: the same steps for view 2 with *pyArchimate Auto-Layout*, pointing out that nested elements stayed in their group and the note was kept.
  7. **Make it yours**: run on your own views; process several views or a folder at once; change `GRID_SIZE` (80 → 120, with `05-layout-grid-120.svg`) and `LAYER_DIRECTION`; `ASK_BEFORE_RUN`.
  8. **If something goes wrong**: the three most common messages (Python not found, version too old, timeout) with their fix, then a link to the full guide `docs/guides/jarchi.rst` for the rest.

  Add `guides/jarchi-getting-started` to the *Basic Usage* toctree in `docs/index.rst`, right after `getting-started`. Add a short "Using Archi? Start here" note at the top of `docs/getting-started.rst` that links to it. Check that `make -C docs html` builds without new warnings.
- [X] T046 Capture the real screenshots in Archi while following the page with the example model, on macOS and Windows:
  - the Scripts Manager showing the two scripts;
  - the settings file open with `PYTHON` set;
  - the console report after Example 1;
  - the *Edit → Undo pyArchimate Auto-Route* menu entry.

  Save them as `docs/_static/jarchi/*.png` (PNG, under 300 KB each, no personal paths or user names visible). Replace the console output in the page with the real text, and reference the screenshots from T045. T042 must still pass.

  Done 2026-12-07 on macOS only (no Windows machine): `06-scripts-manager.png`, `07-settings-file.png` (the `PYTHON` path blurred), `08-route-console.png`, `09-route-summary.png`, cropped from full-screen captures and halved to 1x (35–180 KB each). The summary dialog's "Edit > Undo reverts the whole run" stands in for a capture of the Undo menu entry. The console image replaces the console text in Example 1.

---

## Phase 8: Polish & Cross-Cutting Concerns

- [X] T047 [P] Add `tests/performance/test_bridge_performance.py` (`pytestmark = pytest.mark.slow`). Run synthetic views built with the `routing_corpus` generator, through `run_request` plus a subprocess start of `python -m pyArchimate.bridge run`:
  - 100 nodes / 150 connections in under 10 s;
  - 500 nodes in under 60 s (SC-005).

  Done: 100 nodes route 3.3 s / layout 3.0 s; 500 nodes layout 38 s; 500 nodes route 97 s, checked against the scripts' 300 s timeout (SC-005 not met for that case, research R-13).
- [X] T048 [P] Write `docs/guides/jarchi.rst`, the user guide (FR-014): prerequisites, install, configuration, use, undo, troubleshooting, limits (skipped connections, sketch/canvas views, blocked UI, read-only models, default figure size when Archi's preference cannot be read). Base it on `quickstart.md` §1–5. Add `guides/jarchi` to the toctree in `docs/index.rst` and check that `make -C docs html` builds without new warnings.
- [X] T049 [P] Write `scripts/jarchi/README.md` (short install and usage, links to the getting-started page and the guide, and where to find the example model `examples/jarchi/getting-started.archimate`). Add a "Use from Archi (jArchi)" line to the root `README.md` that links to the getting-started page.
- [X] T050 [P] Add the API docs for `pyArchimate.bridge` (autodoc page `docs/api/bridge.rst`, or the existing api index pattern under `docs/api/`).
- [X] T051 Add a `CHANGELOG.md` entry under Unreleased: "feat(bridge): run auto-layout/auto-route from Archi via jArchi scripts (protocol 1)". Confirm that `docs/changelog.md` picks it up (memory: changelog current at every version).

  Done without editing `CHANGELOG.md`: commitizen regenerates it from the commit history at `cz bump` (`update_changelog_on_bump = true`), and `cz changelog --dry-run --incremental` already lists "**bridge**: add the jArchi layout bridge and Archi scripts" under Feat plus the two fixes. A hand-written Unreleased entry would be duplicated at the bump.
- [X] T052 Run the quality gates and fix every finding:
  - `poetry run ruff check --fix . && poetry run ruff format .`
  - `poetry run pyright src/pyArchimate/bridge`
  - `poetry run mypy src/pyArchimate/bridge`
  - `poetry run pytest` (full suite, including `-m slow` once)
  - the complexity pre-commit hook (feature 014) on the new modules

  Done 2026-12-06: ruff (incl. the max-complexity 15 gate), ruff format, vulture, pyright (0 errors; the feature's files have no warnings), mypy, layer boundaries, behave, unit (coverage 90.6 %), integration, and `-m slow` (66 passed; `test_off_switch_identical_to_baseline` fails only with the uncommitted edits to `examples/ecommerce.archimate`, and passes on the committed file). `ruff format .` also reformats Python blocks in Markdown files of other features; those changes were reverted, as the pre-commit hook formats staged Python files only.
- [X] T053 Fresh-install walk-through (SC-001): on a machine (or new OS user account) with Archi + jArchi and Python but no pyArchimate, follow only `docs/guides/jarchi-getting-started.rst` from install to the end of Example 2. Time it (target: under 10 minutes), note every point where the page was unclear or wrong, fix the page, and record the timing and the fixes in `acceptance.md`.

  2026-12-07: walk-through with the manual install steps done; the page was clear, no fix needed. The timing (SC-001) will be taken with the installer from the release download instead, together with T059, since that is now the main install path.

  Done 2026-12-07: 90 s from downloading the v2.5.0 macOS installer to installed scripts.
- [X] T054 Re-check the Constitution Check in `specs/021-jarchi-layout-bridge/plan.md` against the delivered code. Make sure `acceptance.md` covers SC-001 to SC-007 on at least macOS and Windows. Mark the spec Status "Implemented".

  Windows and Linux cannot be tested in Archi (no machine available, 2026-12-07): `acceptance.md` covers macOS only and says so.


---

## Phase 9: Installer for Archi users (FR-017, added 2026-12-07)

**Goal**: one command installs pyArchimate and the scripts, with default paths the user can
override.

- [X] T055 Write `scripts/jarchi/install.py` (stdlib only; runs on Python 3.9+ so it can refuse an old Python with a clear message). Steps: create or reuse the environment (default `~/.venvs/pyarchimate`), `pip install --upgrade "pyArchimate>=2.5"` (`--package` for a local folder or wheel), check `python -m pyArchimate.bridge version` for protocol 1; find the scripts folder (jArchi's `scriptsFolder` preference in Archi's data folder, else `~/Documents/Archi/scripts`); copy the scripts into `<scripts>/pyArchimate`; set `PYTHON` in `pyarchimate-settings.js`, keeping an existing settings file except that line. Ask before each default (`--yes` accepts all). Refuse a target that is a link.
- [X] T056 [P] Unit tests `tests/unit/bridge/test_jarchi_install.py`: default paths per OS, preference reading, settings rewrite (Windows escaping, other values kept), new install and update, link refused, failure and cancel paths, old Python.

  Done: 28 tests. Also run end to end into scratch folders with `--package` set to the repository: environment created, scripts copied, `PYTHON` set, bridge answers (8 s); a second run reuses the environment and reports "updated".
- [X] T057 [P] Make the installer the main install path in `docs/guides/jarchi-getting-started.rst` (manual steps kept under "Install by hand"), `docs/guides/jarchi.rst` (options table) and `scripts/jarchi/README.md`.
- [X] T058 Build the installer as a stand-alone program with PyInstaller and attach it to each release.
  - `install.py` also runs frozen: it reads the scripts from the bundle (`sys._MEIPASS`), and when it does not run in a Python 3.11–3.14 (the frozen build, or Apple's 3.9) it looks for one (`py -3.x`; `python3.x`, `python3`, the python.org and Homebrew paths) and asks before using it (`--base-python` overrides). The probe reports the base interpreter, never a virtual environment's. The frozen build waits for Enter before closing a double-clicked window.
  - `scripts/build_jarchi_installer.py` runs PyInstaller (`--onefile`, the jArchi files as data, `universal2` on macOS when the building Python is universal2) and packages `dist/pyArchimate-jArchi-installer-<os>-<arch>`: `.zip` on macOS (keeps the executable flag), `.tar.gz` on Linux, `.exe` on Windows.
  - `.github/workflows/release.yml`: job `jarchi-installer` builds on ubuntu, windows and macos-15-intel after the test gate, runs each build end to end (`--yes`, installs the checkout, checks the settings file), and uploads it; PyPI publishing now also waits for it; job `github-release` creates the GitHub release for the tag (or adds to it) with the three files.
  - Tests: `tests/unit/bridge/test_jarchi_install.py` (34) and `tests/unit/bridge/test_build_jarchi_installer.py` (asset names, bundled files, PyInstaller command, archives keep the executable flag).

  Done 2026-12-07: local macOS build (PyInstaller 6.22.3, Python 3.14 python.org): `pyArchimate-jArchi-installer-macos-universal2.zip`, 14.5 MB, universal binary. Unzipped and run end to end into scratch folders in 7 s, also with `PATH=/usr/bin:/bin` (found `/Library/Frameworks/.../python3.14`); `install.py` under Apple's Python 3.9 found 3.14 too. The Windows and Linux builds and the release jobs run for the first time at the next tag.
- [X] T059 Manual run on macOS with Archi: download the release `.zip` in a browser (so that it carries the quarantine flag), check the *Open Anyway* steps of the getting-started page, install into the real Archi scripts folder (move the existing `pyArchimate` link away first), refresh the Scripts Manager, run Example 1, and record the result in `acceptance.md`. Windows and Linux: not tested in Archi (no machine available); only the CI end-to-end run covers them.
---

## Dependencies & Execution Order

### Phase dependencies

- **Phase 1 Setup**:
  - T001 (spike) blocks T026, T032, T036 (the jArchi code) and possibly the scope of FR-004.
  - T002–T005 have no dependencies.
- **Phase 2 Foundational** (T006–T014): blocks every user-story phase. T006 (layout-input inventory) must finish before T013, because it may add protocol fields. T011 depends on T007; T012 on T009; T013 on T006, T008 and T012; T014 on T010 and T013.
- **US1** (T015–T028): after Phase 2. This is the MVP.
- **US2** (T029–T033): after US1's T021–T024 (it reuses the builder, extractor and CLI) and after T026 (`lib/bridge.js`).
- **US3** (T034–T037): after US1. It is independent of US2.
- **US4** (T038–T041): after US1. T038's layout assertions need US2 (T031).
- **Getting Started** (T042–T046): after US1 and US2. T042, T043 and T044 can start together. T045 needs T044's images. T046 needs T045 and working scripts (T027, T032).
- **Polish**: after the stories that are delivered. The fresh-install walk-through (T053) needs the Getting Started phase.

### Within each story

Tests first (they must fail) → builder/extractor → `run_request` → CLI → JavaScript → manual acceptance.

### Story graph

```text
Setup ─▶ Foundational ─▶ US1 (MVP) ─┬─▶ US2 ─┐
                                    ├─▶ US3 ─┼─▶ Polish
                                    └─▶ US4 ◀┘ (layout part of T038 needs US2)
```

## Parallel Examples

```text
# Phase 2 tests together:
T007 test_diagram_bendpoints.py | T008 test_protocol.py | T009 test_type_names.py | T010 test_bridge_schema.py

# US1 tests together (after Phase 2):
T015 bridge_request helper | T016 test_view_builder.py | T017 test_result_extractor.py | T018 test_bridge_parity.py (then T019 in the same file) | T020 test_bridge_cli.py

# After US1: US2 and US3 can run side by side (US2 owns result_extractor layout + Auto-Layout.ajs; US3 owns run_request isolation + resolveViews).
# Getting Started: T042 test | T043 example model | T044 renderer in parallel, then T045 page, then T046 screenshots.
# Polish: T047, T048, T049, T050 in parallel.
```

## Implementation Strategy

1. **MVP**: Setup → Foundational → US1. Ship auto-route alone (value: tidy connections without moving the user's placement), validate with the manual acceptance, and demo.
2. **Increment 2**: US2 (auto-layout).
3. **Increment 3**: US3 and US4 (bulk processing, tuning).
4. **Onboarding**: the Getting Started phase (example model, illustrated step-by-step page, screenshots).
5. **Release**: Polish and the version bump to 2.5.0 (new public `pyArchimate.bridge` API) through commitizen at release time, not in this branch.
