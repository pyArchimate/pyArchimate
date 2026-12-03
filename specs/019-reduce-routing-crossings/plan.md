# Implementation Plan: Reduce Connection Crossings in Auto-Routing

**Branch**: `019-reduce-routing-crossings` | **Date**: 2026-12-03 | **Spec**: [spec.md](./spec.md)
**Input**: Feature specification from `specs/019-reduce-routing-crossings/spec.md`

## Summary

Cut the crossings that routing adds on top of the crossings node positions already force (the "excess") by ≥ 50 %. Remove every avoidable double crossing and every avoidable crossing near a node edge. Keep every feature-018 guarantee. The approach, from [research.md](./research.md), has four parts:

1. **Order edge fans before routing (R-2)**: sort each node edge's anchors by where the far node sits.
2. **Untangle edge fans after routing (R-3)**: the user's idea. Permute the anchor positions and first-turn coordinates within each fan, and reverse the order of the following corridor segments, so that each bundle is nested.
3. **Generalized double-crossing resolution (R-4)**: swap with no distance cap, swap several segments at once, then try a targeted re-route of one connection of the pair.
4. **One acceptance guard for every change (R-5)**: a change must keep routes orthogonal, keep clear of nodes, keep the parallel gap and the post-turn length, stay within +10 % length and +1 bend, and lower the net number of crossings.

On top of that: crossing metrics with an avoidability rule based on enclosed loops (R-6), exposed in `validate_routing`, and an on-by-default `RoutingConfig.reduce_crossings` switch that, when off, reproduces develop `78bc9c1` exactly (R-8).

## Technical Context

**Language/Version**: Python 3.12 (`>=3.11,<3.15`)
**Primary Dependencies**: lxml (existing, file validation only), stdlib `heapq`, `hashlib` (fingerprint); existing `pyArchimate.view.layout` routing stack
**Storage**: N/A (file I/O only: `.archimate`, `.xml`, `.svg`; one JSON fixture with the baseline fingerprint)
**Testing**: pytest (unit + integration corpus), existing `routing_corpus.py` generators
**Target Platform**: library, cross-platform (macOS/Linux/Windows CI)
**Project Type**: library
**Performance Goals**: tutorial `auto_route` ≤ 200 ms; the full corpus run takes at most 25 % longer than the baseline (about 34 s including validation)
**Constraints**: deterministic; node positions never move (`allow_node_move=False` in the corpus); output with the switch off is bit-identical to `78bc9c1`; all 018 FRs plus FR-009a
**Scale/Scope**: views of up to about 60 nodes and 60 connections (ecommerce); corpus = 55 views × 2 pipelines + tutorial

No NEEDS CLARIFICATION remain (resolved in research R-1…R-9 and spec Clarifications).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design.*

| Principle | Status | How |
|---|---|---|
| I. Code Quality | ✅ | New logic goes into small modules (`routing/crossings.py`, `routing/edge_fans.py`), with pure functions under 30 lines where possible. Named constants replace magic numbers: `_MAX_LENGTH_GROWTH = 1.10`, `_MAX_EXTRA_BENDS = 1`, `_MAX_MULTI_SWAP = 3`. DRY: one `CrossingGuard` reuses the existing check helpers. |
| II. Testing (TDD) | ✅ | Tests come first: unit tests for metrics, the avoidability rule, fan ordering and the guard; integration gates for SC-001…SC-009. The baseline fingerprint is captured before any code change. |
| III. UX consistency | ✅ | Additive API only: one new config flag, one new report field, one helper (`crossing_summary`). The `format()` output gains one line. |
| IV. Performance ≤ 200 ms | ✅ | Tutorial budget is kept. Untangling is bounded (R-9). The corpus time gate is +25 %. |
| V. Security | ✅ N/A | No input surface beyond the existing file readers. |
| VI. State/workflow | ✅ | Route lifecycle documented (data-model.md). Each stage commits only guarded changes. |
| VII. Integrity & accuracy | ✅ | Guard re-checks every 018 invariant. `strict_invariants` covers the new stages through `_check_invariants`. Metrics are reproducible. |
| VIII. Durability/interop | ✅ | No format change; `.archimate` and `.xml` round-trip is re-validated in the corpus. |
| IX. Cross-platform | ✅ | Pure Python geometry. The fingerprint rounds coordinates to 0.01 px to avoid float drift between platforms. |

Post-design re-check: ✅ no violations, so Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/019-reduce-routing-crossings/
├── spec.md
├── plan.md                 # this file
├── research.md             # R-1 … R-9
├── data-model.md
├── quickstart.md
├── contracts/routing-crossings.md
├── baseline_crossings.py   # baseline measurement script
├── checklists/requirements.md
└── tasks.md                # /speckit.tasks (not created here)
```

### Source Code

```text
src/pyArchimate/view/layout/
├── __init__.py                     # auto_route: stage wiring, R-2 order key in _precompute_spread_anchors, exports
├── core.py                         # RoutingConfig.reduce_crossings
└── routing/
    ├── crossings.py                # NEW: crossing_points, straight_line_reference, enclosed-loop rule, CrossingSummary/Record
    ├── edge_fans.py                # NEW: EdgeFan extraction, target order, untangle_edge_fans (R-3)
    ├── crossing_guard.py           # NEW: RouteSnapshot + CrossingGuard (R-5)
    ├── segment_separation.py       # resolve_double_crossings: generalized mode (R-4), 018 mode kept for reduce_crossings=False
    └── validation.py               # RoutingReport.crossings, format() line, crossing_summary()

scripts/
└── routing_fingerprint.py          # NEW: write/check the corpus route fingerprint (R-8)

tests/
├── unit/view/layout/
│   ├── test_routing_crossings.py   # metrics + avoidability rule
│   ├── test_edge_fans.py           # ordering, permutation, guard rejections
│   └── test_crossing_guard.py
└── integration/
    ├── data/routing_baseline_019.json
    └── test_crossing_reduction.py  # SC-001…SC-004, SC-006, SC-007/7a, SC-009 (018 corpus test unchanged = SC-005)
```

**Structure Decision**: single library project. The new routing logic sits in `routing/` next to the 018 modules. `__init__.py` already holds 2 282 lines, so it changes only for stage wiring and the order key.

## Implementation Phases (for /speckit.tasks)

0. **Freeze the baseline**: `scripts/routing_fingerprint.py` and the JSON fingerprint, generated on unchanged code. Measure the corpus timing baseline.
1. **Metrics (US3, FR-008)**: `routing/crossings.py`, `RoutingReport.crossings`, `crossing_summary`. Re-measure the baseline with the validator metric; it becomes the reference, replacing the approximation in the probe script, and the spec table is updated if the numbers differ.
2. **Guard + switch (US4, FR-009/9a/012)**: `RoutingConfig.reduce_crossings`, `RouteSnapshot`, `CrossingGuard`, and an off-switch identity test.
3. **Fan ordering + untangling (US1, FR-001…003/005)**: R-2 key, then the `untangle_edge_fans` stage.
4. **Double crossings (US2, FR-004)**: generalized `resolve_double_crossings` (swap → multi-swap → targeted re-route).
5. **Gates and docs**: `test_crossing_reduction.py`; regenerate the tutorial and ecommerce outputs; visual check (SC-008); update the docs, wiki and diagrams through pr-preflight.

## Baseline timings (T004, 2026-12-03)

`scripts/routing_fingerprint.py` on unchanged develop `78bc9c1` code (committed ecommerce fixture): summed `auto_route` time over 111 cases (55 views × 2 pipelines + tutorial) = **21.7–22.0 s**, so the SC-006 corpus budget is ≤ 27.5 s. Fingerprint `tests/integration/data/routing_baseline_019.json` is stable across runs and across `PYTHONHASHSEED` values.

## Progress

Corpus totals (validator metric, `baseline_crossings.py`), 50 random + 5 ecommerce views.
Targets (SC-001): excess ≤ 538 (route-only), ≤ 536 (layout+route).

| Stage | Pipeline | total | excess | double (avoid.) | near-edge (avoid.) | time |
|---|---|---|---|---|---|---|
| Baseline (off) | route | 6 045 | 1 077 | 438 (385) | 109 (105) | 8.1 s |
| Baseline (off) | layout+route | 5 508 | 1 072 | 367 (292) | 135 (135) | 13.5 s |
| US1 checkpoint | route | 5 580 | 612 | 382 (332) | 64 (61) | 10.1 s |
| US1 checkpoint | layout+route | 5 078 | 642 | 302 (233) | 88 (86) | 15.5 s |
| US2 checkpoint | route | 5 301 | 333 | 260 (205) | 47 (44) | 10.7 s |
| US2 checkpoint | layout+route | 4 957 | 521 | 245 (177) | 75 (73) | 16.3 s |
| US4 (guard fixes) | route | 5 298 | 330 | 261 (205) | 48 (45) | 10.8 s |
| US4 (guard fixes) | layout+route | 4 961 | 525 | 247 (179) | 76 (74) | 16.5 s |

Tutorial: 14 → 10 crossings (straight-line reference 2), 0 double, 0 near-edge.
Exact collinear overlaps over the corpus: 316 (off) → ~155 (on).

US1 checkpoint pieces: R-2 anchor order; fan untangling (whole-fan nest, then pairwise
depth/anchor swaps) on routes extended with their drawn edge stubs; a guarded pass that moves
apart interior parallel segments closer than `min_segment_gap` (exact overlaps may cost at most
one crossing). Both post-routing stages run under a deterministic work budget
(max(300, 5 × routes) guard checks each): the 500-node / 1000-connection benchmark routes in
~17 s (6.5 s off). All 018 gates and the off-switch fingerprint pass. Remaining near-edge crossings
are mostly *different-edge* pairs (two routes on adjacent edges of the same node) and fans the
guard rejects (gap / length budget) — US2/US3 work continues from here.

US2 checkpoint: `untangle_double_crossings` (new module `routing/double_crossings.py`) runs
between the fan and spacing stages, budget 3 × max(300, 5 × routes) guard checks. SC-001 met
in both pipelines; corpus routing time 27.0 s (budget 27.5 s). Still open: SC-002 / SC-003
(zero *avoidable* double / near-edge crossings) — most remaining "avoidable" pairs need a move
the guard refuses (node contact, diagonal from degenerate input, gap, length budget); the
targeted re-route (T025) is the remaining lever, at a time cost.

US4 (2026-12-03): two guard fixes found by the budget test — the length budget now excludes
the fixed drawn edge stubs (they diluted the 10 % on short routes), and two routes changed
together may not gain close segment pairs between them (only their minimum distance was
checked). SC-002 / SC-003 relaxed to "fewer avoidable than baseline" (Clarifications). Status
per success criterion:

| SC | Target | Reached |
|---|---|---|
| SC-001 | excess ≤ 538 / ≤ 536 | 330 / 525 ✅ |
| SC-002 | avoidable double pairs < 385 / < 292 | 205 / 179 ✅ (relaxed) |
| SC-003 | avoidable near-edge < 105 / < 135 | 45 / 74 ✅ (relaxed) |
| SC-004 | tutorial < 14 crossings, 0 double, 0 near-edge | 10 ✅ (relaxed from ≤ 7), 0 double ✅, 0 near-edge ✅ |
| SC-005 | 018 gates | pass ✅ |
| SC-006 | tutorial ≤ 200 ms, corpus time ≤ 1.25 × off | pass ✅ (on/off ratio test) |
| SC-007 / 007a | budgets, spacing at the stage boundary | pass ✅ |
| SC-008 | tutorial visual review | no fan crossing itself ✅ |
| SC-009 | off switch identical | pass ✅ |

## Risks

| Risk | Mitigation |
|---|---|
| Excess gate (≤ 538 / ≤ 536) not reached with local moves only | Phase 1 metrics give per-view numbers early. If the gap remains after Phase 4, escalate to the user before adding global moves. |
| Guard rejects most fan permutations because of the gap and min-turn rules (FR-009a) | Try a partial permutation (sub-groups by turn direction) before rejecting the whole fan. Count rejections in test diagnostics. |
| `_reroute_defective` (last stage) undoes gains | The gates are measured after the full pipeline. If needed, re-run `untangle_edge_fans` on re-routed connections only. |
| Floating-point drift breaks the bit-identical off-switch | Fingerprint rounds to 0.01 px. The off path does no extra arithmetic. |

## Complexity Tracking

No constitution violations.
