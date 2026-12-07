# Implementation Plan: Run pyArchimate Auto-Layout and Auto-Routing from Archi Scripts

**Branch**: `021-jarchi-layout-bridge` | **Date**: 2026-12-06 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `specs/021-jarchi-layout-bridge/spec.md`

## Summary

Archi users get two jArchi scripts, *pyArchimate Auto-Route* and *pyArchimate Auto-Layout*,
that run pyArchimate's existing `auto_route` and `apply_layout` on the selected views and
apply the result in place, as one undoable step.

Data flow:

1. The script collects each selected view as JSON: raw Archi parent-relative bounds and
   relative bendpoints.
2. It starts `python -m pyArchimate.bridge run` through `java.lang.ProcessBuilder`
   (GraalJS interop), passing the JSON through temp files.
3. The bridge rebuilds an in-memory pyArchimate view and calls the unchanged layout and
   routing functions.
4. The bridge returns Archi-ready values: parent-relative bounds and
   `{startX,startY,endX,endY}` bendpoints. These are computed with the same helpers as the
   `.archimate` writer, so results are identical by construction (FR-008).
5. The script validates the whole response before changing anything (FR-009).

No layout or routing behaviour changes.

## Technical Context

**Language/Version**:
- Python 3.12 (`>=3.11,<3.15`) for `pyArchimate.bridge`.
- JavaScript (ES2020, GraalJS in jArchi ≥ 1.12) for `scripts/jarchi/`.

**Primary Dependencies**:
- stdlib `json`, `argparse`, `dataclasses`.
- Existing `pyArchimate.view.layout` (`auto_route`, `apply_layout`, `LayoutConfig`,
  `RoutingConfig`), `pyArchimate.Model`/`View`/`Node`.
- No new third-party dependency. `jsonschema` is a **dev-only** dependency for contract
  tests; add it if it is not already present.

**Storage**: None. Temp files for request, response and stderr, owned by the script and
deleted after the run.

**Testing**:
- pytest unit tests: protocol, type-name mapping, view builder, result extraction.
- pytest integration tests: parity on the 018 corpus, CLI via subprocess, `slow` performance.
- Contract tests: golden request/response fixtures validated against
  `contracts/bridge-protocol.schema.json`.
- Manual acceptance in Archi (`quickstart.md` §6).

**Target Platform**: macOS, Windows, Linux desktops running Archi 5.8+ / jArchi 1.12+ with a
local Python.

**Project Type**: Library, plus a CLI entry point, plus companion jArchi scripts.

**Performance Goals**:
- A 100-node / 150-connection view in under 10 s end to end.
- 500 nodes in under 60 s (SC-005).
- Python start-up under 1 s.

**Constraints**:
- stdout carries the JSON only.
- No network.
- The bridge must never edit concepts, only geometry.
- The script must change nothing on any failure.
- jArchi UI thread is blocked during the run (bounded by `TIMEOUT_SECONDS`).

**Scale/Scope**:
- 1 new subpackage (~5 modules, ~600 LOC).
- 1 helper refactor (bendpoint and reference-point math shared by reader, writer and bridge).
- 4 script files.
- 1 docs page.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Assessment | Status |
|---|---|---|
| I. Code Quality / DRY | Bendpoint math is today duplicated in `archiWriter.py` and `_archireader_helpers.py`. The plan moves it to `helpers/diagram.py` and reuses it from the bridge instead of adding a third copy. Small modules, each with one job (protocol / builder / extractor / CLI). | ✅ |
| II. Testing / TDD | Tests first for every Python module. Parity tests on the 018 corpus compare the bridge with direct `auto_route`/`apply_layout`. The JavaScript is only partly testable in CI (see Complexity Tracking). | ⚠️ justified |
| III. UX Consistency | Error messages give the cause and the fix (contract `jarchi-scripts.md`). CLI subcommands follow `python -m pkg <verb>`. Exit codes are documented. | ✅ |
| IV. Performance (>200 ms async) | A run takes seconds and blocks Archi's UI. jArchi has no async primitive for scripts that modify the model. Mitigated by a console progress line and a timeout. | ⚠️ justified |
| V. Security | No shell: `ProcessBuilder` takes an argv list, so no string concatenation into a shell. Input JSON is schema-validated; unknown keys are rejected. No network. Temp files go in the user temp dir and are removed. The interpreter path is user-configured, never taken from the model. | ✅ |
| VI. State / Workflow | View result lifecycle (received → valid → computed → updated/unchanged/skipped/failed) is documented in `data-model.md`. The script applies only `updated` views, after full validation. | ✅ |
| VII. Integrity & Accuracy | Parity guarantee (FR-008). Route-only guarantee (FR-005) is asserted in tests. Each run is traceable through the console report and optional kept temp files. | ✅ |
| VIII. Durability & Interoperability | A versioned protocol (`protocol: 1`) with a mismatch error. No file-format change. Archi `.archimate` semantics (relative bounds, `-1` sizes, integer reference point) are preserved. | ✅ |
| IX. Cross-Platform | Python discovery covers `python3`, `py -3` and `python`. Paths go through `java.nio`. CI runs the Python side on ubuntu, macOS and Windows (existing matrix). Manual acceptance is done on at least macOS and Windows. | ✅ |

**Gate result**: PASS with two justified deviations (Complexity Tracking).
**Post-design re-check (after Phase 1)**: unchanged. The design adds no new dependency,
storage or service; the deviations remain as listed.

**Post-implementation re-check (2026-12-07, v2.5.0)**: still PASS, with two notes.

- V (Security): the installer (`scripts/jarchi/install.py`, FR-017) adds the only network
  access: `pip install pyArchimate>=2.5` from PyPI into its own virtual environment, run as
  an argv list (no shell). The bridge itself stays offline. The release installers are
  unsigned; the getting-started page explains the macOS and Windows warnings.
- IX (Cross-Platform): manual acceptance in Archi was done on macOS only (no Windows or
  Linux machine available), short of the planned "macOS and Windows". Mitigation: the
  Python side runs in CI on all three systems, and the release workflow builds and runs the
  installer end to end on ubuntu, windows and macOS before publishing.

## Project Structure

### Documentation (this feature)

```text
specs/021-jarchi-layout-bridge/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── bridge-protocol.schema.json
│   ├── cli.md
│   └── jarchi-scripts.md
├── checklists/requirements.md
└── tasks.md              # /speckit.tasks
```

### Source Code (repository root)

```text
src/pyArchimate/
├── helpers/diagram.py            # + reference_point(), round_offset(), decode_bendpoint(),
│                                 #   encode_bendpoint()  (moved from reader/writer, R-2)
├── readers/_archireader_helpers.py   # use helpers.diagram (no behaviour change)
├── writers/archiWriter.py            # use helpers.diagram (no behaviour change)
└── bridge/
    ├── __init__.py               # PROTOCOL_VERSION, run_request()
    ├── __main__.py               # argparse CLI: run | version; exit codes
    ├── protocol.py               # request/response dataclasses, validation, error codes
    ├── type_names.py             # jArchi kebab-case ⇄ ArchiType (business-actor ⇄ BusinessActor,
    │                             #   serving-relationship ⇄ Serving)
    ├── view_builder.py           # ViewDescription → in-memory Model + View (absolute coords)
    └── result_extractor.py       # View (after layout/route) → ViewResult (parent-relative
                                  #   bounds, relative bendpoints, unchanged detection)

scripts/jarchi/
├── pyArchimate Auto-Route.ajs
├── pyArchimate Auto-Layout.ajs
├── pyarchimate-settings.js
├── lib/bridge.js
└── README.md

docs/guides/jarchi.rst            # reference user guide (FR-014)
docs/guides/jarchi-getting-started.rst  # step-by-step tutorial for Archi users (FR-016)
docs/_static/jarchi/              # before/after SVGs (generated) + Archi screenshots (PNG)

examples/jarchi/
├── make_getting_started_model.py # writes getting-started.archimate (deterministic)
├── getting-started.archimate     # example model: "1 – Tidy my connections", "2 – Arrange this mess"
└── render_getting_started.py     # renders the before/after SVGs for the docs

tests/
├── unit/bridge/
│   ├── test_protocol.py          # validation, error codes, unknown settings
│   ├── test_type_names.py        # every ArchiType round-trips
│   ├── test_view_builder.py      # nesting, -1 sizes, kinds, invalid views
│   └── test_result_extractor.py  # relative bounds, offsets == archiWriter, route ⇒ no nodes
├── unit/helpers/test_diagram_bendpoints.py
├── contract/test_bridge_schema.py        # golden fixtures ⇄ JSON Schema
├── integration/
│   ├── test_bridge_parity.py     # 018 corpus + examples: bridge == direct (SC-002/003/004)
│   ├── test_bridge_cli.py        # subprocess: run/version, exit codes, stdout purity
│   ├── test_jarchi_getting_started.py  # example model, statuses, doc links and commands (FR-016)
│   └── test_bridge_performance.py  # @slow: 100 / 500-node synthetic views (SC-005)
├── helpers/bridge_request.py     # View → request dict (Python mirror of lib/bridge.js collect)
└── fixtures/bridge/              # golden request/response JSON
```

**Structure Decision**: single-project library layout. The bridge is a new subpackage
next to `view/`, because it is an integration adapter, not layout logic. The jArchi scripts
live under the existing top-level `scripts/` folder, which already holds non-package tooling,
and are not shipped in the wheel. The README in that folder and the docs page point users to
the repository or release assets for download.

## Phase Outline (for /speckit.tasks)

0. **Spike (blocking, manual in Archi)**: confirm the research VERIFY items R-1, R-3, R-4
   and R-8 with a throw-away `.ajs`:
   - ProcessBuilder interop;
   - parent-relative `.bounds`;
   - relative bendpoints round-trip;
   - single-step undo;
   - `.view` and folder traversal.

   Record the outcome in `research.md`. If undo is not one step, run `/speckit.clarify` on
   FR-004.
1. **Foundation**: move the bendpoint helpers to `helpers/diagram.py`. The existing
   reader/writer tests must stay green.
2. **US1 (P1) Route**: protocol, type names, view builder, extractor, CLI, `route`
   operation, parity tests; `lib/bridge.js` and the Auto-Route script; settings file.
3. **US2 (P2) Layout**: the `layout` operation (bounds extraction, parent-first ordering)
   and the Auto-Layout script.
4. **US3 (P3) Multi-view**: selection resolution for several views and folders, and the
   per-view report.
5. **US4 (P3) Settings**: validation on the script side, the optional `ASK_BEFORE_RUN`
   prompt, and `INVALID_SETTING`.
6. **Getting started for Archi users** (FR-016): example model generator, before/after
   SVGs, the step-by-step page, real screenshots, and a test that keeps the example and
   the page's commands working.
7. **Polish**:
   - `docs/jarchi.md`, the README link and CHANGELOG;
   - the console script in `pyproject.toml`;
   - a version bump to 2.5.0 (new public API);
   - manual acceptance (quickstart §6);
   - the performance test.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| II: the jArchi JavaScript (`lib/bridge.js`, `.ajs`) has no automated test in CI | The code runs only inside Archi + jArchi. CI has no Archi install. | Headless Archi in CI needs Archi + jArchi binaries (100+ MB, jArchi distributed separately). Deferred as a follow-up. Mitigation: all arithmetic is in tested Python (R-2), the JavaScript only collects and assigns, its pure helpers are written so they can be unit-tested under Node later, and the manual acceptance procedure is in `quickstart.md`. |
| IV: a run blocks Archi's UI for up to `TIMEOUT_SECONDS` | jArchi scripts run on the UI thread, and model changes must stay on the command stack for undo. | Running asynchronously from the script would lose the single undo step and risk concurrent edits. Mitigation: a console progress line, a configurable timeout, and a typical run in seconds (SC-005). |
