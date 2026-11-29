# Implementation Plan: Strict Orthogonal Routing Verification

**Branch**: `018-routing-orthogonal-verify` | **Date**: 2026-11-29 | **Spec**: [spec.md](./spec.md)
**Input**: Feature specification from `specs/018-routing-orthogonal-verify/spec.md`

## Summary

A deep verification of the tutorial outputs found that **3 of 20 connections are diagonal** in the SVG, `.archimate` and `.xml` files. They have no bendpoints and were drawn centre to centre, and the committed SVG also ends them at 96.5 % of the edge. Under Archi's native ChopboxAnchor, **18 of 20** have diagonal end stubs. The 17 routed connections otherwise satisfy the 5–95 % rule.

There are four root causes: A\* budget exhaustion caused by poor tie-breaking (RC-1), `_enforce_min_turn_segment` creating diagonals (RC-2, currently hidden by RC-1), a diagonal fallback when routing fails (RC-3), and off-centre anchors under Archi Chopbox semantics (RC-4). The test suite does not catch any of these because its tolerances are too permissive (RC-5).

The approach:
1. Fix the A\* tie-break.
2. Make min-turn enforcement shift whole segments.
3. Add an orthogonal fallback route.
4. Emit on-edge anchor bendpoints for Archi.
5. Ship a public `validate_routing` checker.
6. Make the tests strict.

## Technical Context

**Language/Version**: Python 3.12 (`>=3.11,<3.15`)
**Primary Dependencies**: lxml (XML/SVG parsing), stdlib `zipfile`, `heapq`; existing `pyArchimate.view.layout`
**Storage**: File I/O only (`.archimate` zip+XML, `.xml` exchange, `.svg`)
**Testing**: pytest (unit + integration); TDD order per constitution II
**Target Platform**: Cross-platform library
**Project Type**: Library
**Performance Goals**: ecommerce views (up to 58 nodes) have no hard limit yet. The corpus test records timings, and any view over 200 ms is listed for follow-up (constitution IV justification). `auto_route` on the 16-node / 20-connection tutorial ≤ 200 ms (currently 112 ms with 3 skips; lifting the budget alone gives 345 ms). `validate_routing` ≤ 20 ms for 20 connections.
**Constraints**: Node positions unchanged unless `allow_node_move` (SC-010 of feature 013); reading and writing must preserve the round-trip
**Scale/Scope**: Views of up to a few hundred nodes; tutorial fixture as the acceptance gate

## Constitution Check

| Principle | Status | Notes |
|---|---|---|
| I Code Quality | PASS | New `validation.py` module; functions < 30 lines; the 0.05/0.95/0.5/8 values become named constants |
| II Testing / TDD | PASS | Tests are written first. The strict tutorial assertions fail today (red), which drives the fixes |
| III UX Consistency | PASS | `validate_routing` follows the `auto_*` API style; errors are actionable |
| IV Performance | PASS (gated) | The tie-break fix must keep routing ≤ 200 ms; a benchmark test enforces it |
| V Security | PASS | Read-only file parsing with lxml defaults (no entity resolution), and `zipfile` reads only `model.xml` |
| VI State/Workflow | N/A | No stateful entities |
| VII Integrity | PASS | Fixes silent diagonal fallbacks; the invariant checks make deviations visible |
| VIII Interoperability | PASS | Now P1: on-edge anchor bendpoints make Archi render what the SVG shows; round-trip tests cover `.archimate` and `.xml` |
| IX Cross-platform | PASS | Pure Python |

Re-check after Phase 1: no violations. Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/018-routing-orthogonal-verify/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/validate_routing.md
└── tasks.md            # /speckit-tasks
```

### Source Code

```text
src/pyArchimate/view/layout/
├── __init__.py                     # export validate_routing; _route_one_connection uses fallback (RC-3);
│                                   #   emit on-edge anchors as first/last bendpoint (RC-4); strict_invariants hooks
├── core.py                         # RoutingConfig.strict_invariants; RoutingInvariantError
└── routing/
    ├── obstacle_map.py             # A* heap key (f, -g, ...) + area-based budget (RC-1)
    ├── segment_separation.py       # _enforce_min_turn_segment shifts whole segment / collapses jog (RC-2)
    ├── fallback.py                 # NEW _orthogonal_fallback (RC-3)
    └── validation.py               # NEW validate_routing + report dataclasses (R-5)
src/pyArchimate/writers/archiWriter.py   # deterministic rounding for bendpoint offsets (R-4)
scripts/validate_routing.py              # NEW CLI wrapper

tests/unit/layout/
├── test_routing_validation.py      # NEW: geometry helpers, chopbox/projection, SVG marker extension, errors
├── test_astar_tiebreak.py          # NEW: long cross-band path found within budget
├── test_min_turn_segment.py        # NEW: never introduces diagonals (property-style over random jogs)
└── test_orthogonal_fallback.py     # NEW
tests/integration/
├── test_tutorial_svg_requirements.py     # tighten: 0 skips / 0 diagonals / 0 corner violations
├── test_routing_corpus.py                # NEW: 50 random + 5 ecommerce views × {P-route, P-layout} × {projection, chopbox}
└── test_tutorial_routing_validation.py   # NEW: validate_routing on regenerated .svg/.archimate/.xml (+ chopbox)
examples/tutorial_*                       # regenerate + commit after fixes
```

**Structure Decision**: Single library project. The new code lives under `view/layout/routing/`, next to the existing routing modules.

## Phasing (input to /speckit-tasks)

1. **P1-a (tests first)**: `validation.py` and its unit tests. Port the scratch verifier, then add a strict integration test, which is expected to fail with the 3 skips and 2 RC-2 diagonals.
2. **P1-b RC-1**: A\* tie-break, with a test for the long path and the ≤ 200 ms benchmark.
3. **P1-c RC-2**: Fix `_enforce_min_turn_segment`, and add the `strict_invariants` assertions between stages.
4. **P1-d RC-3**: Orthogonal fallback, tested by forcing failure with a tiny budget.
5. **P1-e RC-4** (raised to P1 by the clarification): On-edge anchor bendpoints and writer rounding, plus a chopbox-mode integration test and a manual Archi check.
6. **P1-f Corpus** (FR-010): a seeded random layered-view generator (`tests/helpers/random_views.py`), plus an ecommerce fixture, run through both pipelines (P-route and P-layout) and both anchor models. Nested-group obstacle exclusion is covered here.
7. **P2**: CLI script and quickstart. Tighten the existing tolerances (RC-5).
8. Regenerate the `examples/` outputs and verify that every connection passes for every artifact and both anchor models. The edge range comes from the config: the tutorial uses [0.20, 0.80].

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| `auto_route` > 200 ms on 26/110 corpus runs (median 141 ms, p90 265 ms, max 770 ms; all slow runs have 26–50 connections; 20 of 26 are route-only on scattered positions). Tutorial: ~88 ms. | FR-001/FR-004 require routing every connection. Before feature 018 these views were "fast" only because A\* exhausted its budget and skipped most connections (264/264 skipped on random views with the default config). | Restoring the budget-limited search brings back skipped/diagonal connections. Making the call asynchronous does not fit the library's synchronous API. Follow-up: per-connection caching of the obstacle map, plus a coarser grid for views over 40 connections. |
| 500-node / 1000-connection unit benchmark: ~8 s with coverage (limit 15 s); it was ~1 s when nearly every connection was skipped. | Same as above: fallback routes now exist and are post-processed. | O(n²) passes were already replaced by spatial indexes (`SegmentGrid`, `RectGrid`, bucketed overlap detection). The remaining cost is A\* on a deliberately blocked mock grid. |
