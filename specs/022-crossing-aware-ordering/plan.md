# Implementation Plan: Crossing-Aware Node Ordering in Auto-Layout

**Branch**: `022-crossing-aware-ordering` | **Date**: 2026-12-08 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `specs/022-crossing-aware-ordering/spec.md` (issue #229)

## Summary

Auto-layout places nodes by ArchiMate layer but keeps their input order inside each layer, so
crossings forced by node positions stay, and routing cannot remove them (routing is already
within 6–12 % of the straight-line reference). This feature reorders the nodes inside each layer
band with barycenter passes (default 8) and keeps the order with the fewest straight-line
crossings, the input order included (research R-01 to R-04). The go/no-go probe measured −22 %
total crossings for layout + route on the 019 corpus, 0 feature-018 violations, no time cost.

A `LayoutConfig` switch (`crossing_ordering`, default on) and pass count (`ordering_passes`) are
added; with the switch off, layout is bit-for-bit today's (R-05). The jArchi bridge accepts the
switch as an optional setting (R-06). The routing validation report gains three route-shape
metrics — bends, length, overlaps (R-07). A 022 measurement script reports the corpus with the
ordering on and off, per view (R-08).

## Technical Context

**Language/Version**: Python 3.12 (`>=3.11,<3.15`); JavaScript (GraalJS, jArchi ≥ 1.12) for one
setting in `scripts/jarchi/`.
**Primary Dependencies**: none new. Stdlib only (`itertools`, `math`, `dataclasses`); existing
`pyArchimate.view.layout` (layout engine, routing crossings, segment separation, validation) and
`pyArchimate.bridge`.
**Storage**: N/A — no file format change. One new JSON test fixture (layout position fingerprint
at `c080dc2`).
**Testing**: pytest (unit, integration corpus, contract schema, `slow` timing tests), behave not
needed (no new user-facing CLI flow; the bridge contract test covers the setting).
**Target Platform**: any platform the library supports (CI: ubuntu, windows, macos-15-intel).
**Project Type**: library (+ bridge CLI + jArchi scripts).
**Performance Goals**: 500 nodes / 1 000 connections `auto_layout` < 2 s (new test; scoring cost
measured at 0.21 s per evaluation unpruned, R-03); corpus layout + route ≤ 14.1 s × 1.10;
tutorial routing ≤ 200 ms; corpus validation with the new metrics ≤ +10 % (SC-009).
**Constraints**: deterministic output; off switch = identical positions; 0 feature-018 violations;
019 routing behaviour unchanged; `CrossingSummary` positional construction stays valid; no
circular import (`segment_separation` → `crossings`, R-07).
**Scale/Scope**: ~150 lines new ordering module, ~60 lines metrics, small edits in
`layout_engine.py`, `__init__.py` (`auto_layout`), `core.py`, `crossings.py`, `validation.py`,
`crossing_guard.py`, `bridge/protocol.py`, 2 jArchi files, schema, docs.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Assessment | Status |
|---|---|---|
| I. Code Quality / DRY | Ordering in its own module; reuses `_proper_intersection` for the score, `route_bends`/`route_length` (moved to `route_metrics.py`, re-exported) and `detect_collinear_overlaps` for the metrics. Functions kept short; constants named (`DEFAULT_ORDERING_PASSES`, `MAX_ORDERING_PASSES`). | ✅ |
| II. Testing / TDD | Tests first: ordering unit tests (two-layer crossing case, wrap, horizontal, determinism, never-worse, off = identical), metric tests on the reference view of `contracts/crossing-summary.md`, config validation, bridge setting + schema, corpus gates (SC-001…SC-006), timing tests. | ✅ |
| III. UX Consistency | Settings follow `LayoutConfig` / `RoutingConfig` patterns (bool switch + int knob, `ValueError` naming field and range). Bridge error uses the existing `INVALID_SETTING` format. jArchi setting documented like the others. | ✅ |
| IV. Performance (>200 ms) | Layout of large views can exceed 200 ms; it already does today and runs synchronously by design (library call / bridge subprocess). Budgets are explicit and tested (500/1 000 < 2 s). Pruned, bounded scoring (R-03). | ✅ (existing, unchanged) |
| V. Security | No new input surface beyond one boolean, validated in Python and in the jArchi lib. No I/O, no network. | ✅ |
| VI. State / Workflow | Ordering lifecycle (input candidate → passes → converge → best) documented in `data-model.md`; pure function of its inputs. | ✅ |
| VII. Integrity & Accuracy | Never worse than input order on the score; deterministic; off switch identity tested against a frozen fingerprint; metrics informational and checked against a hand-computed reference. | ✅ |
| VIII. Durability & Interoperability | No format change. Bridge protocol stays v1 with an additive optional key; old requests unchanged. `CrossingSummary` additions are backward compatible. | ✅ |
| IX. Cross-Platform | Pure Python, deterministic (no hash/dict-order or float-platform dependence in tie-breaks: integer cell coordinates, id tie-break). CI matrix unchanged. | ✅ |

**Gate result**: PASS, no deviation.
**Post-design re-check (after Phase 1)**: PASS, unchanged. One watch item: if the 500/1 000
layout budget is missed after pruning, the pass cap by edge count (R-03 fallback) is added and
recorded in Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/022-crossing-aware-ordering/
├── spec.md
├── plan.md                  # this file
├── research.md              # R-01 … R-09
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── layout-config.md
│   ├── crossing-summary.md
│   └── bridge-settings.md
├── measure_ordering.py      # corpus measurement, on vs off (created in implementation)
├── checklists/requirements.md
└── tasks.md                 # /speckit-tasks
```

### Source Code (repository root)

```text
src/pyArchimate/view/layout/
├── core.py                  # LayoutConfig: crossing_ordering, ordering_passes + validation
├── __init__.py              # auto_layout: build edges, pass ordering settings
├── layout_engine.py         # assign_grid_cells(..., edges=None, passes=0)
├── ordering.py              # NEW: barycenter passes, wrap transform, pruned score
└── routing/
    ├── crossings.py         # CrossingSummary: bends, length, overlaps (+ format)
    ├── route_metrics.py     # NEW: route_bends, route_length, route_shape
    ├── crossing_guard.py    # re-export route_bends / route_length
    └── validation.py        # _crossings fills route-shape metrics; _sum_summaries sums them
src/pyArchimate/bridge/protocol.py          # Settings.crossing_ordering
scripts/jarchi/pyarchimate-settings.js      # CROSSING_ORDERING
scripts/jarchi/lib/*.js                     # validate + send crossing_ordering
scripts/jarchi/README.md
scripts/routing_fingerprint.py              # layout with crossing_ordering=False (019 baseline)
specs/021-jarchi-layout-bridge/contracts/bridge-protocol.schema.json

tests/
├── unit/view/layout/test_ordering.py              # NEW
├── unit/view/layout/test_route_metrics.py         # NEW
├── unit/view/layout/test_auto_layout.py           # config validation, 500/1 000 timing
├── unit/bridge/…                                  # crossing_ordering setting
├── contract/test_bridge_schema.py                 # schema property
├── integration/test_crossing_ordering.py          # NEW: SC-001…SC-006 corpus gates
├── integration/test_crossing_reduction.py         # pin crossing_ordering=False
└── integration/data/layout_baseline_022.json      # NEW: positions fingerprint @ c080dc2

docs/features/layout.rst, docs/guides/jarchi.rst, docs/api/bridge.rst, AI.md, README.md
```

**Structure Decision**: single-project library layout, as in features 011–021. Ordering is a new
module beside `layout_engine.py`; metrics a new module beside `crossing_guard.py`.

## Phase Outline (for /speckit-tasks)

1. **Setup / baseline**: freeze the layout position fingerprint at `c080dc2` (all corpus views +
   tutorial, both directions) into `layout_baseline_022.json`; add `measure_ordering.py` and
   record the off-run numbers (must equal the spec baseline table).
2. **US2 first (switch, P1)**: `LayoutConfig` fields + validation; `assign_grid_cells` new
   parameters defaulting to today; off = fingerprint test. Pin 019 tests and
   `routing_fingerprint.py` to `crossing_ordering=False`.
3. **US1 (ordering, P1)**: `ordering.py` — tests first (two-layer, wrap, horizontal, never worse,
   determinism, no edges, single node, excluded nodes, high-degree, oversized); implement mean
   barycenter + wrap + best-of; wire in `auto_layout`. Decide same-band neighbours (R-02) on the
   corpus. Pruned/bounded score; 500/1 000 timing test.
4. **US3 (no regression, P1)**: corpus gate tests (0 violations incl. round-trip, tutorial ≤ 10,
   corpus time); full suite.
5. **US4 (worse views reported, P2)**: per-view on/off report in `measure_ordering.py`; record
   numbers in this plan's Progress section.
6. **US5 (metrics, P3)**: `route_metrics.py`, `CrossingSummary` fields, validation wiring,
   reference-view tests, file-input tests, SC-009 timing.
7. **Bridge + jArchi**: setting, schema, contract test, jArchi setting/validation, README.
8. **Polish**: optional refinements (median, adjacent swap) only if measured better; docs,
   AI.md/README, CLAUDE.md context; quality gates; `pr-preflight`.

## Progress

- **T001** (2026-12-08): `scripts/layout_fingerprint.py` added; baseline positions frozen in
  `tests/integration/data/layout_baseline_022.json` (55 corpus views + tutorial × 2 directions
  = 112 cases), reproducible across processes. `examples/tutorial_auto_layout_routing.py`
  `run_auto_layout(view, **overrides)` now takes extra `LayoutConfig` fields.
- **T003** (2026-12-08, ordering off = today's code): layout + route total 4 960, straight-line
  4 436, excess 524, double pairs 247 (179 avoidable), near-edge 76 (74 avoidable), 0 / 1 595
  violations, route time 13.9 s, wall 14.3 s; tutorial 10 (straight-line 2). Matches the spec
  baseline table.

- **US2, US1** (2026-12-08): off switch identical to the T001 fingerprint (112 cases); 019
  routing fingerprint (`reduce_crossings=False`) still 0 mismatches.
- **T019** (2026-12-08): sweeps replace the probe's simultaneous passes (see research R-02).
  8 passes: all-band neighbours total 2 888 / straight-line 2 211; other-band only 3 211 /
  2 251. 3 passes 3 294, 20 passes 2 742. Kept: all bands, 8 passes.
- **T021**: 500 nodes / 1 000 connections `auto_layout` 0.57 s (vertical), 0.48 s
  (horizontal): no pass cap needed.
- **Tutorial** (clarified 2026-12-08): 10 → 14 routed, straight-line 2 → 1; SC-006 relaxed.
  Router fix R-10 for the facing-stub overlap it exposed.
- **T029 / T036** (2026-12-08, final code): ordering off — total 4 959, straight-line 4 436,
  excess 523, bends 5 966, length 1 129 014, overlaps 133, 0 violations, route 14.8 s;
  ordering on — total **2 888 (−42 %)**, straight-line **2 211 (−50 %)**, excess 677, double
  pairs 162, near-edge 65, bends 5 294, length 916 267, overlaps 69, 0 / 1 595 violations,
  layout 0.07 s, route 11.0 s. Per view: 48 better, 5 equal, 2 worse (random-12 +4,
  random-48 +2). Tutorial 14 (straight-line 1, 0 double pairs). Validation with metrics vs
  stubbed: ratio 1.06–1.075 (best of 5) after fusing the bends/length loop (1.07–1.10 before).

- **R-11** (2026-12-08, after ecommerce review): wrapped bands also ranked row by row (two more
  chains) and an obstruction term in the score. Corpus on: total **2 617 (−47 %)**,
  straight-line **1 930 (−56 %)**, excess 687, double pairs 153, near-edge 66, bends 5 160,
  length 888 736, overlaps 56, 0 / 1 595 violations, layout 0.17 s, route 10.3 s; per view
  50 better, 3 equal, 2 worse (random-12 +4, random-48 +2); tutorial 14; validation ratio
  1.086; 500 / 1 000 layout 1.63-1.66 s. Full suite 3 210 passed.
- **Wrap detection** (2026-12-08, review follow-up): wrapped bands detected from the placed rows;
  corpus 2 620 / straight-line 1 926, 50 / 3 / 2, layout 500 / 1 000 1.65 s.
- **T047** (optional): not attempted; the 8-pass mean barycenter meets every SC with margin.

**Post-implementation Constitution re-check (2026-12-08)**: PASS. New modules
`ordering.py`, `route_metrics.py`, `overlapping_ends.py` at 100 % coverage; ruff, pyright
(0 errors) and mypy clean; full suite 3 177 passed; off switch and 019 fingerprints
identical; one addition beyond the plan (FR-016 router stage, research R-10), recorded in
the spec clarifications.

## Complexity Tracking

No constitution deviation.
