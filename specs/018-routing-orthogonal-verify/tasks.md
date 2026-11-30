# Tasks: Strict Orthogonal Routing Verification

**Input**: Design documents from `/specs/018-routing-orthogonal-verify/`
**Prerequisites**: plan.md, spec.md (incl. Clarifications 2026-11-29), research.md, data-model.md, contracts/validate_routing.md, quickstart.md


**Progress (2026-11-29)**: 49/49 planned tasks done (T038 passed on the re-check in Archi), plus the unplanned fixes in the Implementation Logs.

**Tests**: REQUIRED. Constitution II mandates TDD: write each test first, confirm it fails, then implement.

**Reference implementation**: `/private/tmp/claude-501/-Users-xavier-PycharmProjects-pyArchimate/c9254d14-d0cc-4fad-ae28-9a922ff86ea2/scratchpad/verify_routing.py` is the scratch verifier that produced the baseline. Port its logic (it may have been cleared; the spec and research describe it fully).

**Key facts for implementers**:
- `Node.x`, `Node.y`, `cx` and `cy` are ABSOLUTE canvas coordinates; `rx` is relative to the parent.
- `.archimate` bendpoints are offsets: `abs = source_centre + (startX, startY) = target_centre + (endX, endY)`. `<bounds>` of nested `<child>` elements are relative to the parent.
- `.xml` exchange: `<views>//<node x y w h elementRef>` and `<connection source target>` hold `<bendpoint x y>` in absolute coordinates.
- SVG: `<g class="node"><rect …>` is the node box and `<text>` its name. `<polyline points>` is a connection; when `marker-end` or `marker-start` is set, that line end is shortened by 8 px (`svg_export.py` `_offset_points_for_markers`).
- Layer rule (`scripts/check_layer_boundaries.py`): code in `src/pyArchimate/view/**` MUST NOT import `pyArchimate.readers` or `pyArchimate.writers`. Parse files with `lxml` and `zipfile` directly.
- Edge range: `p = max(config.corner_clearance_pct, 0.05)`, range `[p, 1-p]`, ends included. Tutorial: [0.20, 0.80].
- Baseline: 3/20 tutorial connections are skipped by A\* budget exhaustion (RC-1). `_enforce_min_turn_segment` creates diagonals (RC-2). 18/20 fail under chopbox (RC-4).

## Format: `[ID] [P?] [Story] Description`

---

## Phase 1: Setup

- [X] T001 Ensure `examples/ecommerce.archimate` is committed on this branch (it is currently staged but uncommitted); the acceptance corpus in FR-010 depends on it
- [X] T002 Create the empty module `src/pyArchimate/view/layout/routing/validation.py` with a module docstring and constants `MIN_EDGE_FRACTION = 0.05`, `ORTHO_TOL = 0.5`, `EDGE_TOL = 1.0` and `SVG_MARKER_LEN = 8.0`
- [X] T003 [P] Create the empty module `src/pyArchimate/view/layout/routing/fallback.py` with a module docstring

---

## Phase 2: Foundational (blocks all stories)

**Purpose**: the validator is the measuring instrument for every story's acceptance test, so it must exist first.

### Tests first

- [X] T004 [P] Write unit tests for the geometry helpers in `tests/unit/view/layout/test_routing_validation.py`:
  - `edge_hit(box, point, tol)` returns `(edge, fraction)` for each of the 4 edges, and returns None for interior or far points.
  - `chopbox_anchor(box, toward)` matches Archi ChopboxAnchor; the centre→(173,67.5) case for box (40,40,120,55) gives (160,67.5).
  - `projection_anchor(box, neighbour)` returns None when the neighbour is diagonal to the box.
  - `diagonal_segments(points, tol)`.
  - `edge_range(config)` returns [0.20,0.80] for pct=0.20, [0.10,0.90] for the default, and [0.05,0.95] for pct=0.01.
- [X] T005 [P] Write unit tests for the report dataclasses in `tests/unit/view/layout/test_routing_validation.py`:
  - `EdgeHit`, `Violation`, `ConnectionReport.ok`, `RoutingReport.passed/failed/ok/format()`.
  - The dataclasses are frozen.
- [X] T006 [P] Write unit tests for `validate_routing(view)` on in-memory views in `tests/unit/view/layout/test_routing_validation.py`:
  - An orthogonal L-route passes.
  - A 0-bendpoint diagonal reports `diagonal`.
  - An endpoint at 4 % reports `edge_fraction`.
  - A bendpoint inside the source reports `bendpoint_inside_node`.
  - A nested child uses absolute bounds.
  - A junction or connection target skips the edge_fraction check.
  - Both `anchor_model` values are covered.
  - `ValueError` is raised for an edge_range with lo >= hi.
  - The input view is not mutated.
- [X] T007 [P] Write unit tests for the file loaders in `tests/unit/view/layout/test_routing_validation.py`:
  - Build a small model, write it to `tmp_path` as `.archimate`, `.xml` and `.svg` via `model.write()` and `view.to_svg()`, then run `validate_routing(path)`. The result must match `validate_routing(view)` connection by connection.
  - A start/end-relative mismatch in `.archimate` reports `inconsistent_bendpoint`.
  - The SVG marker extension works.
  - `.png` raises `ValueError` with the exact contract message.

### Implementation

- [X] T008 Implement the geometry helpers (`edge_hit`, `chopbox_anchor`, `projection_anchor`, `diagonal_segments`, `edge_range`) in `src/pyArchimate/view/layout/routing/validation.py`, reusing `Point` and `Rectangle` from `..utils.geometry`; each function ≤ 30 lines (makes T004 pass)
- [X] T009 Implement the frozen dataclasses `EdgeHit`, `Violation`, `ConnectionReport` and `RoutingReport` (with `format()` producing the per-connection FAIL list) in `src/pyArchimate/view/layout/routing/validation.py`, as specified in data-model.md (makes T005 pass)
- [X] T010 Implement `validate_routing(target: View, …)` for in-memory views in `src/pyArchimate/view/layout/routing/validation.py`:
  - Collect nodes recursively via `nodes_dict`.
  - Use `conn.bendpoints` and the source/target nodes.
  - Apply both anchor models.
  - Clamp an explicit `edge_range` to [0.05, 0.95].
  - Makes T006 pass.
- [X] T011 Implement the loaders `_load_archimate(path)` (zipfile → `model.xml`; relative `<bounds>` accumulated through `<child>` nesting; bendpoints from offsets), `_load_exchange(path)` and `_load_svg(path)` in `src/pyArchimate/view/layout/routing/validation.py`. They return a neutral `(boxes, connections)` structure, and `validate_routing` dispatches on the file extension. Use lxml with `resolve_entities=False` (constitution V). Makes T007 pass.
- [X] T012 Export `validate_routing` and `RoutingReport` from `src/pyArchimate/view/layout/__init__.py`, adding both to `__all__`
- [X] T013 Add `strict_invariants: bool = False` to `RoutingConfig` in `src/pyArchimate/view/layout/core.py`, and add `class RoutingInvariantError(RuntimeError)` with a `stage` attribute; cover both with tests in `tests/unit/view/layout/test_routing_config.py`
- [X] T014 Create the seeded corpus generator `tests/integration/routing_corpus.py`:
  - `random_layered_views(seed=18, count=50)` yields `(model, view)` with 8–40 nodes drawn from the Business, Application and Technology types used in `examples/tutorial_auto_layout_routing.py`.
  - About 1.3 connections per node, using valid relationship types.
  - Scattered positions that do not overlap, with gaps of at least `2 × min_segment_gap`.
  - `ecommerce_views()` loads all 5 views of `examples/ecommerce.archimate`.
  - `run_pipeline(view, kind: Literal["route","layout+route"], config)`.
- [X] T015 Write the failing (red) acceptance test `tests/integration/test_tutorial_routing_validation.py`. It regenerates the tutorial into `tmp_path`: copy `main()`'s steps from `examples/tutorial_auto_layout_routing.py` and use the same `RoutingConfig`. Then:
  - Assert `validate_routing` gives 0 failures for the `.svg`, and for the `.archimate` and `.xml` under both anchor models, with `config=` set to the tutorial config.
  - Assert 0 `skipped connection` warnings.
  - Confirm it currently FAILS with 3 skipped connections.

**Checkpoint**: the validator is complete and the red acceptance test documents the baseline.

---

## Phase 3: User Story 1 — Every routed connection strictly orthogonal (P1) 🎯 MVP

**Goal**: 0 skipped connections and 0 diagonal segments after all post-processing (FR-001, FR-002, FR-004).
**Independent test**: `pytest tests/integration/test_tutorial_routing_validation.py -k "projection or svg"` passes and `auto_route` returns no warnings.

### Tests first

- [X] T016 [P] [US1] Write a test in `tests/unit/view/layout/test_obstacle_map.py`. It builds an `ObstacleMap` from the tutorial's post-layout node rectangles (`node_clearance=0`) and asserts that `find_corridor(Point(1227,83), Point(413,532), 3.0)` returns a path without the zero-penalty fallback. It also asserts that the number of visited states is ≤ 4 × manhattan-cells; expose `last_visited` on `ObstacleMap` for this.
- [X] T017 [P] [US1] Write a test in `tests/unit/view/layout/test_min_turn_segment.py` with the 7 regression jogs recorded in research R-2, for example `[(413,68),(413,80),(410,80),(410,83),(747,83)]` and `[(1227,563),(1227,560),(1230,560),(1230,990),(413,990),(413,1012)]`. Assert that `_enforce_min_turn_segment(wps, 40)` output has no diagonal segments. Add a seeded randomized test over 500 random orthogonal polylines asserting the same.
- [X] T018 [P] [US1] Write tests in `tests/unit/view/layout/test_orthogonal_fallback.py` for `orthogonal_fallback(src_anchor, src_edge, tgt_anchor, tgt_edge, hull: Rectangle, gap)`. Cover all 16 edge-pair combinations and same-node-side cases. The result must be orthogonal, start and end exactly at the anchors, have every interior point outside `hull` inflated by `gap`, and contain no zero-length segments.
- [X] T019 [P] [US1] Write a test in `tests/unit/view/layout/test_auto_route.py`. It forces failure by monkeypatching `ObstacleMap.find_corridor` to return None, then asserts:
  - Each connection gets the fallback route, which is orthogonal.
  - Each warning ends with `"; orthogonal fallback applied"`.
  - `result.success is True`.
  - Node positions are unchanged.
- [X] T020 [P] [US1] Write a test in `tests/unit/view/layout/test_auto_route.py` that runs `auto_route` with `RoutingConfig(strict_invariants=True)` on a view where a stub stage is monkeypatched to inject a diagonal. It asserts that `RoutingInvariantError` is raised with `stage` equal to that function's name.

### Implementation

- [X] T021 [US1] Fix the A\* tie-break in `src/pyArchimate/view/layout/routing/obstacle_map.py`:
  - Push `(f, -g, cell, dir)` in `_expand_neighbour` (line ~226) and `_init_search`.
  - Pop and negate in `find_corridor`; keep the stale check `g > dist[state]` using the positive g.
  - Record `self.last_visited`.
  - Run T016 and existing `tests/unit/view/layout/test_obstacle_map*.py`. If paths are still truncated, switch the budget to `max(1000, w_cells*h_cells*3)` over the start/end bounding box plus a 10-cell margin.
- [X] T022 [US1] Fix `_maybe_extend_post_turn` / `_enforce_min_turn_segment` in `src/pyArchimate/view/layout/routing/segment_separation.py` (lines ~238–280):
  - When extending a post-turn segment, shift BOTH endpoints of the following perpendicular segment by the same delta, so the whole segment moves.
  - If the shift would move the last point (target anchor) or land inside a node, collapse the jog instead: drop the two jog points when their neighbours become collinear.
  - Makes T017 pass; keep existing `test_min_turn_segment.py` green.
- [X] T023 [US1] Implement `orthogonal_fallback(...)` in `src/pyArchimate/view/layout/routing/fallback.py`:
  - Exit perpendicular from the source edge by `gap`.
  - Travel to the outer corridor of `hull` (the union bbox of all nodes, inflated by `gap`).
  - Go around to the side facing the target edge, then enter perpendicular.
  - Merge collinear points.
  - Makes T018 pass.
- [X] T024 [US1] Use the fallback in `_route_one_connection` and `_reroute_one` in `src/pyArchimate/view/layout/__init__.py` (lines ~740–835):
  - When `find_corridor` returns None, compute `hull` from `nodes_dict` and call `orthogonal_fallback` with the spread anchors and `_exit_edge` results.
  - Append `"; orthogonal fallback applied"` to the warning.
  - Mark the routed segments.
  - Makes T019 pass.
- [X] T025 [US1] Add `_check_invariants(stage_name, wps_list, config)` in `src/pyArchimate/view/layout/__init__.py`. When `config.strict_invariants` is set, it calls `validation.diagonal_segments` and raises `RoutingInvariantError(stage)`. Call it after `_route_connections`, after `_multi_pass_route`, after `_post_process_waypoints`, after each of the 7 post-processing steps in the loop at lines ~523–532, and after `displace_collinear_segments`. Makes T020 pass.
- [X] T026 [US1] Tighten `tests/integration/test_tutorial_svg_requirements.py`:
  - `test_auto_route_no_warnings`: assert `len(skipped_conn_ids) == 0`.
  - `test_no_diagonal_segments`: assert `diagonals == []`.
  - `test_endpoints_not_in_corner_zones`: assert `violations == []`.
  - Update the docstrings that justify the old allowances.
- [X] T027 [US1] Run `poetry run pytest tests/unit/view/layout tests/integration/test_tutorial_svg_requirements.py tests/integration/test_tutorial_routing_validation.py -k "not chopbox" -q`. Assert that `auto_route` on the tutorial is ≤ 200 ms over a median of 5 runs, adding a timing test to `tests/integration/test_tutorial_routing_validation.py` (FR-008).

**Checkpoint**: US1 is done. The tutorial routes 20/20 orthogonal under projection semantics.

---

## Phase 4: User Story 2 — Endpoints within the configured edge range (P1)

**Goal**: first and last points lie on an edge at a fraction in `[p, 1-p]` with `p = max(corner_clearance_pct, 0.05)` (FR-003).
**Independent test**: a parametrized unit test over `corner_clearance_pct ∈ {0.01, 0.10, 0.20, 0.45}` passes, and the tutorial passes with [0.20, 0.80].

- [X] T028 [P] [US2] Write tests in `tests/unit/view/layout/test_orthogonal_routing.py` for `_spread_positions(node, edge, count, index, config)`:
  - For count 1–12, every edge, and `corner_clearance_pct ∈ {0.01, 0.10, 0.20, 0.45}`, the anchor's fraction along the edge is in `[p, 1-p]`, using the `edge_range` helper from T008.
  - With `pct=0.01` the floor 0.05 applies even when `corner_clearance_min` is small.
- [X] T029 [P] [US2] *(covered by `test_orthogonal_fallback.py` exact-endpoint asserts; the ValueError was dropped because anchors come from `_spread_positions`, which T028 range-checks)* Write a test in `tests/unit/view/layout/test_orthogonal_fallback.py` asserting that fallback routes keep the given anchors, which T028 guarantees are in range. When `orthogonal_fallback` is fed an anchor outside the range, it raises `ValueError`.
- [X] T030 [US2] Update `_spread_positions` in `src/pyArchimate/view/layout/__init__.py` (line ~581):
  - Effective corner clearance = `max(compute_corner_clearance(len, pct, min_px), MIN_EDGE_FRACTION * len)`, importing `MIN_EDGE_FRACTION` from `.routing.validation`.
  - Clamp the final coordinate to `[p*len, (1-p)*len]` from the edge start, using the effective clearance as `p`.
  - Makes T028 pass.
- [X] T031 [US2] Verify `_apply_exact_anchors` and `_fix_endpoint_stubs` in `src/pyArchimate/view/layout/__init__.py` never move the first or last point. Add assertions in `tests/unit/view/layout/test_auto_route.py`: after `auto_route`, `wps[0]` and `wps[-1]` equal the precomputed spread anchors, moved out by 13 px perpendicular to the edge as `_out` in `_spread_positions` does.
- [X] T032 [US2] *(done early, in `test_tutorial_routing_validation.py::test_edge_range_from_config`)* Add parametrized cases to `tests/integration/test_tutorial_routing_validation.py` that run `validate_routing(..., config=RoutingConfig(corner_clearance_pct=pct))` for the tutorial config (0.20) and the default (0.10). Assert 0 `edge_fraction` violations.

**Checkpoint**: US2 is done. The range is derived from the config and floored at 5 %.

---

## Phase 5: User Story 4 — Archi-faithful rendering (P1)

**Goal**: `.archimate` and `.xml` render orthogonal under Archi's default OrthogonalAnchor (FR-009, research R-4 revised).
**Independent test**: `pytest tests/integration/test_tutorial_routing_validation.py -k orthogonal` passes.

- [X] T033 [P] [US4] Write a test in `tests/unit/view/layout/test_auto_route.py`: after `auto_route`, every routed connection's first bendpoint lies exactly on its source node's border at the spread-anchor position, and its last bendpoint lies on its target node's border. Use `validation.edge_hit` with tol 0.5. `validate_routing(view, anchor_model="chopbox")` must report 0 diagonals.
- [X] T034 [P] [US4] Write a test in `tests/unit/writers/` (match the existing naming, e.g. `test_archi_writer_bendpoints.py`). For a node with centre (100,67.5) and a bendpoint (160,52), `startX` and `startY` written by `archiWriter` must reconstruct to a point within 0.5 px of the border (x = 160). Also check that the `.xml` writer emits the absolute on-border point.
- [X] T035 [US4] In `src/pyArchimate/view/layout/__init__.py`, after `final_separated` (line ~538), prepend the on-edge anchor `(anchor projected back onto the node border)` and append the on-edge target anchor to each connection's waypoints. Skip a point when it duplicates the existing first or last point. Then call `_merge_collinear_adjacent`. Makes T033 pass and keeps US1 and US2 tests green.
- [X] T036 [US4] Fix rounding in `src/pyArchimate/writers/archiWriter.py` (lines ~227–235). Snap each bendpoint to an integer pixel before computing offsets. Round the offset with `math.floor(v + 0.5)` instead of banker's `round()`, and for points on a node's border round away from the node interior. Check the `.xml` writer (`src/pyArchimate/writers/archimateWriter.py`) for the same issue. Makes T034 pass.
- [X] T037 [US4] Run `poetry run pytest tests/integration/test_tutorial_routing_validation.py -q`. All anchor-model cases must pass, plus the round-trip suites `tests/integration/test_layout_round_trip.py tests/integration/test_archimate_roundtrip.py`.
- [X] T038 [US4] Manual check: regenerate `examples/tutorial_result.archimate`, open it in Archi, and confirm every stub is horizontal or vertical and every arrowhead points into its target edge. Record the result, with a screenshot path if one is available, in `specs/018-routing-orthogonal-verify/quickstart.md` under a new "Manual verification log" heading.

**Checkpoint**: US4 is done. The tutorial passes 20/20 in every file and both anchor models.

---

## Phase 6: Acceptance corpus (FR-010, cross-story gate)

**Goal**: 220 view checks with 0 violations (SC-002a).

- [X] T039 Write `tests/integration/test_routing_corpus.py`, parametrized over `routing_corpus.random_layered_views()` + `ecommerce_views()` × pipeline `{"route", "layout+route"}` × `anchor_model {"projection", "chopbox"}`. For each case:
  - Run the pipeline with `RoutingConfig(allow_node_move=False)`, using the defaults otherwise.
  - Assert that `validate_routing(view, anchor_model=…)` reports `ok`.
  - Assert that node positions are unchanged by `auto_route`.
  - Round-trip the view through `.archimate` and `.xml` in `tmp_path`, re-validate, and assert `ok`.
  - Use ids like `random-07-route-chopbox`.
- [X] T040 Add nested-group handling to `auto_route` in `src/pyArchimate/view/layout/__init__.py` (obstacle building at line ~489) and `src/pyArchimate/view/layout/routing/obstacle_map.py`. When routing a connection, temporarily unblock the inflated cells of every ancestor group of its source and target, then re-block them afterwards. Add a unit test in `tests/unit/view/layout/test_obstacle_map.py` with a group containing two children connected to each other and one child connected to an outside node. Required for the ecommerce view "Checkout Journey — Layered Overview".
- [X] T041 Run `poetry run pytest tests/integration/test_routing_corpus.py -q` and fix any remaining failures. For each fix, add a minimal regression unit test next to the module changed. Record per-view `auto_route` timings in the test output (`-s` print or `record_property`). Any view over 200 ms is listed in `specs/018-routing-orthogonal-verify/plan.md` under Complexity Tracking with a justification (constitution IV).

**Checkpoint**: the corpus is green and the feature is functionally complete.

---

## Phase 7: User Story 3 — Reusable verifier CLI and docs (P2)

**Goal**: developers can validate any file from the command line (FR-005, FR-006, contract CLI).
**Independent test**: `poetry run python scripts/validate_routing.py examples/tutorial_result.archimate` exits 0 after the fixes, and exits 1 on a deliberately broken file.

- [X] T042 [P] [US3] Write `tests/unit/test_validate_routing_cli.py`, invoking `scripts/validate_routing.py` through `subprocess` with `sys.executable`. Check the exit code is 0 on a good fixture, 1 on a fixture with a diagonal, and 2 on a missing file or bad `--range`. Check that `--anchor-model chopbox` and `--corner-clearance-pct 0.20` are honoured.
- [X] T043 [US3] Implement `scripts/validate_routing.py` with `argparse`:
  - Positional `files+`; options `--anchor-model`, `--corner-clearance-pct`, `--range LO HI` and `--view NAME`.
  - Print `RoutingReport.format()` for each file.
  - Exit with the codes from the contract.
  - Makes T042 pass.
- [X] T044 [P] [US3] Document `validate_routing` in the Sphinx API docs: add it to the existing layout page under `docs/`, found with `grep -rl "auto_route" docs`. Also add a "Verifying routes" section to the tutorial docstring in `examples/tutorial_auto_layout_routing.py`.
- [X] T045 [US3] Add a `validate_routing` step to `examples/tutorial_auto_layout_routing.py` after Step 4. Print the report summary for the view and for the saved `.archimate`, `.xml` and `.svg`, and exit non-zero if any report fails. Also remove the stray `connections a` on line 5 of the docstring.

---

## Phase 8: Polish & cross-cutting

- [X] T046 Regenerate the tutorial outputs: `poetry run python examples/tutorial_auto_layout_routing.py`. Confirm the four `scripts/validate_routing.py` commands in `specs/018-routing-orthogonal-verify/quickstart.md` exit 0, then commit the regenerated `examples/tutorial_*` files (SC-004)
- [X] T047 [P] Run the quality gates: `scripts/pre_commit_checks.sh` (ruff, pyright, mypy, layer boundaries) and `scripts/pre_push_checks.sh`; fix any findings
- [X] T048 [P] Update `specs/018-routing-orthogonal-verify/research.md` with the final A\* choice and measured timings (tie-break only, or tie-break plus area budget), and update the "Baseline Findings" table in `spec.md` with an "After" column
- [X] T049 Update the `<!-- SPECKIT START -->` pointer in `CLAUDE.md` to `specs/018-routing-orthogonal-verify/plan.md`

---

## Dependencies & Execution Order

```text
Phase 1 Setup ──► Phase 2 Foundational (validator, corpus generator, red test)
                      │
                      ├──► US1 (P1, MVP) ──┬──► US2 (P1) ──┐
                      │                   └──► US4 (P1) ──┼──► Phase 6 Corpus ──► Phase 8 Polish
                      └──► US3 (P2, needs only Phase 2) ──┘
```

- US1 before US2 and US4: both build on routes that stay orthogonal (T022 and T024 change the same waypoint pipeline).
- US2 and US4 can run in parallel. They touch different functions (`_spread_positions` versus the post-`final_separated` block and `archiWriter.py`), but both edit `layout/__init__.py`, so merge carefully.
- US3 depends only on Phase 2 and can run in parallel with US1.
- Phase 6 needs US1, US2 and US4 complete.
- Within a story: tests first (red), then implementation (green), then the checkpoint run.

## Parallel Examples

- **Phase 2**: T004, T005, T006 and T007 are test tasks that touch the same file but separate test classes, so they can be split if each author owns a class. T003 can run alongside T002.
- **US1**: T016, T017, T018, T019 and T020 can all be written in parallel (different test files or test functions). Then T021, T022 and T023 can run in parallel (different modules), followed by T024 and T025, which edit `layout/__init__.py` in sequence.
- **US2 ∥ US4**: T028 and T029 alongside T033 and T034.
- **US3**: T042 and T044 in parallel, then T043.

## Implementation Strategy

1. **MVP = Phase 1 + 2 + US1**: the tutorial routes 20/20 orthogonal, unroutable cases fall back orthogonally, and the tests are strict. This fixes the defects that are visible today.
2. **Add US2 and US4**: the edge-range guarantee and Archi fidelity, which complete the tutorial gate under every file format and anchor model.
3. **Phase 6 corpus**: protects against overfitting to the tutorial, including nested groups.
4. **US3 and Polish**: CLI, docs, regenerated examples.

---

## Implementation Log (2026-11-29, session 1)

Unplanned findings and fixes made while executing US1 (recorded so later tasks build on them):

- [X] T021a A\* heuristic now includes the minimum remaining turn cost (`_heuristic`/`_min_turns` in `src/pyArchimate/view/layout/routing/obstacle_map.py`). The tie-break alone did not help: every 0- or 1-turn state in the start/goal rectangle had f below the goal's, so A\* still flooded it (4537 → ≤ 4× manhattan visited states). The tutorial now routes 20/20 with no skips in ~85 ms.
- [X] T022a `_repair_orthogonality` in `segment_separation.py` is a last-resort stage that removes diagonals without moving endpoints. It is wired at the end of `_cleanup_waypoints` and after the final displacement. Cause: `_remove_waypoints_inside_nodes` (tiny-reversal removal) created diagonals.
- [X] T022b `displace_collinear_segments` no longer displaces terminal segments, unless `can_move_endpoint` approves (default: never). It also tries the opposite sign when a shift would enter a node (`obstacles=`), and skips the shift if both enter one. Cause: it pushed segments through nodes and moved anchors off their edge (seen as off-edge and 16.7 % endpoints).
- [X] T025a The `auto_route` post-processing loop was refactored into `_cleanup_waypoints` with named stages; `RoutingInvariantError` is re-raised past the generic `except`.
- [X] T041a **RC-6 (new root cause)**: spread anchors were placed a fixed 13 px out, inside the inflated `node_clearance` zone (default 25 px), so with the default `RoutingConfig` every connection was skipped (264/264 on random views). The offset is now `node_clearance + resolution + 3`, which is still 13 px at clearance 0 on a 10 px grid.
- Legacy tests updated because they asserted diagonal-producing behaviour: `test_min_turn_segment.py` (3 tests) and `test_segment_separation.py` (3 tests now use interior segments).
- Tried and reverted: forcing A\* port directions (perpendicular entry/exit). It produced more collinear overlaps (3 → 6) and a node crossing.

**Status after session 1** (default `RoutingConfig`, projection model):

| Scope | Result |
|---|---|
| Tutorial (tutorial config) `.svg` / `.archimate` / `.xml` | 20/20, 20/20, 20/20 |
| Tutorial `.archimate` / `.xml` chopbox | 2/20 (US4 not started) |
| Random 50 × layout+route | 50/50 views |
| Random 50 × route-only | 10/50 views; all 167 failing connections are skipped connections (T023/T024 fallback) |
| Ecommerce 5 × route-only | 5/5 views |
| Ecommerce 5 × layout+route | 0/5; 155 skips, 2 bendpoints inside nodes (nesting, T040) |
| `tests/integration/test_tutorial_svg_requirements.py` | 3 legacy quality failures, now that the 3 formerly skipped connections are routed: label crossing, collinear overlap < 20 px, post-turn < 40 px |
| `auto_route` > 200 ms | 42 corpus runs (max ~410 ms), because routing now succeeds instead of giving up |

## Implementation Log (2026-11-29, session 2)

- [X] T024a The fallback chain is in `_find_route`. (1) A\* on the normal map. (2) A\* on a clearance-0 twin (`ObstacleMap.relaxed_map`, which shares the routed-segment set), with anchors pulled back to `resolution + 3` px from their edge. (3) `orthogonal_fallback` through the outer corridor. Cause: 57 of 60 corpus failures were anchors inside a neighbour's clearance zone, so a clearance-0 retry rescues most of them with a node-avoiding route. Warnings: geometric → `"…skipped connection …; orthogonal fallback applied"`; relaxed → `"…routed with node clearance relaxed to 0"`.
- [X] T024b Multi-pass skips connections that already needed the geometric fallback (`ObstacleMap.unroutable`); re-running A\* on them only cost time.
- [X] T041b Performance, needed because fallback routes now have segments where skipped connections had none (500-node test: 96 s → 9.5 s; ~10 s with coverage, limit 15 s). Changes:
  - `detect_collinear_overlaps` buckets segments by axis and coordinate.
  - `_revert_new_close_pairs` and `_detect_double_crossings` use the `SegmentGrid` spatial index.
  - Displacement obstacle checks use `RectGrid`.
  - A\* returns at once when the goal cell is blocked.
- [X] T022c `_enforce_min_turn_segment` can lengthen backwards (`_shift_back`) when the target anchor blocks forward extension. It tries shifts of +0, +20 and +40 px, and skips any shift that hits a node or runs within `min_segment_gap` of another route (`_too_close_to_others`).
- T026 is done: all `num_skipped` allowances were removed from `test_tutorial_svg_requirements.py`.

**Status after session 2** (default `RoutingConfig`, projection model):

| Scope | Result |
|---|---|
| Tutorial `.svg` / `.archimate` / `.xml` | 20/20 each; 0 skips; `auto_route` ~88 ms |
| Tutorial `.archimate` / `.xml` chopbox | 2/20 (strict xfail until US4) |
| Random 50 × route-only and 50 × layout+route | 100/100 views |
| Ecommerce 5 × route-only | 5/5 views |
| Ecommerce 5 × layout+route | 4/5; 3 bendpoints inside nodes in the nested view (T040) |
| Unit tests | 1574 pass |
| Integration tests | 246 pass, 2 legacy failures (below) |

Open legacy failures in `test_tutorial_svg_requirements.py`, both genuine trade-offs in the dense tutorial:

1. `test_zero_segments_through_labels`: one segment (conn16) crosses another connection's label box.
2. `test_post_turn_segments_enforced_to_min_length`: two segments are 7 px and 31.5 px long against a 40 px minimum. Lengthening either one would put it within 2 px of another route, breaking the 20 px gap rule (SC-008), so the gap rule wins.
- Option B applied: `test_tutorial_svg_requirements.py` tolerates at most 2 short post-turn segments, each verified as unavoidable by `_lengthening_blocked`, and 1 known label crossing. Documented in spec Edge Cases and research R-7. Integration: 248 passed.

## Implementation Log (2026-11-29, session 3)

- Option B (see session 2) applied; US2 done (T028–T031): the corner zone is floored at 5 % of the edge in `_spread_positions`.
- US4 done (T033–T037): `_with_border_points` starts and ends every route on the anchor's border projection, and `archiWriter._round_offset` rounds .5 offsets away from the node centre. Chopbox checks pass, so their strict xfails were removed.
- [X] T035a `_snap_route_to_pixels`: final routes are made exactly orthogonal and snapped to whole pixels. A 0.5 px in-memory tilt was turning into a 1 px diagonal in `.archimate`.
- [X] T035b `_snap_near_orthogonal_segments` no longer moves the target anchor; it snaps the interior point instead.
- [X] T040 / T040a Containers (nodes with children) are no longer obstacles (`_is_container`, `_obstacle_nodes`). `apply_node_positions` widens a grid column or row, in whole grid cells, for nodes larger than one cell; overlapping groups had made the nested ecommerce view unroutable.
- T039 `tests/integration/test_routing_corpus.py`: 55 views × 2 pipelines, each validated under projection and chopbox, in memory and after the `.archimate` and `.xml` round-trips. 110/110 pass.
- T041: timings recorded in plan.md Complexity Tracking.
- T038 (manual check in Archi) still needs a person.
- US3 done (T042–T045): `scripts/validate_routing.py` (exit codes 0/1/2), a "Verifying Routes" section in `docs/features/layout.rst`, and tutorial Step 6, which verifies the view, `.svg`, `.archimate` and `.xml` under both anchor models.
- Polish done (T046–T049): the examples were regenerated and pass 20/20 in every check; `pre_commit_checks.sh` and `pre_push_checks.sh` pass.

## Implementation Log (2026-11-29, session 4): T038 failed and was fixed

- **T038 result (manual check in Archi)**: most starting points and some ending points were drawn to the node centre instead of an edge.
- **Cause (Archi source, research R-4 revised)**: Archi's default anchor is `OrthogonalAnchor`, not `ChopboxAnchor`. Our session-3 border bendpoints on left/top borders count as *inside* the figure (draw2d half-open boxes), so Archi snapped those line ends to a corner or the centre. `validate_routing(anchor_model="chopbox")` had passed them because it modelled the wrong anchor.
- [X] T035c Removed `_with_border_points`. `_finalize_route` keeps the outside stub point as the first/last bendpoint, snapped to whole pixels and with collinear points merged.
- [X] T036a Added `Node.archi_reference_point = (x + w // 2, y + h // 2)`. `archiWriter` and `_archireader_helpers._resolve_bp_coords` measure offsets from it, so integer routes round-trip exactly.
- [X] T008a Added `orthogonal_anchor` (a port of Archi `OrthogonalAnchor`), `archi_center`, and `anchor_model="orthogonal"` in `validate_routing`, the CLI and the tutorial Step 6. The `.archimate` loader reconstructs bendpoints from the integer centre.
- Gates switched from chopbox to orthogonal: corpus, tutorial acceptance test, tutorial Step 6. Unit tests now reproduce the T038 defect (`TestOrthogonalAnchor::test_border_bendpoint_route_fails_orthogonal_model`).
- Results: tutorial `.archimate`/`.xml` orthogonal 20/20 (chopbox 2/20, report-only); corpus 110/110; all suites green.
- **T038 is open again**: re-check `examples/tutorial_result.archimate` in Archi with default preferences.

## Implementation Log (2026-11-29, session 5): overlapping parallel segments

- **Finding after T038**: vertical segments of several connections overlapped in Archi.
- **Measured** (exact collinear overlaps):
  - Tutorial: 7 at grid 60 and 7 at grid 240.
  - (a) Middle segments: the final displacement landed a segment exactly on a third route it did not consider.
  - (b) First/last segments: routes reaching their anchor by running *along* the node edge shared the stub column; terminal segments were never displaced.
- [X] T022d `displace_collinear_segments` → `_choose_shift`:
  - Tries ±offset, then one and two extra gaps.
  - Rejects candidates that hit nodes.
  - Takes the first with at least `min_gap` clearance from other routes' parallel segments (`_parallel_clearance`, `SegmentGrid` index); otherwise the best improvement.
- [X] T022e `separate_terminal_runs`:
  - Groups along-edge first/last runs on the same line.
  - Keeps one run in place and pushes the others k × gap outward, adding a perpendicular stub to the fixed anchor.
  - Never reverses the feeding segment, never crosses nodes, and prefers clearance ≥ gap (else the best non-zero clearance).
  - The keeper is chosen to maximise successful pushes.
- SC-012 test: a pushed run plus its stub counts as the terminal attachment (`_is_pushed_stub`).
- Result:
  - Tutorial: 0 exact overlaps at grid 60, 120 and 240; `test_no_overlapping_parallel_segments` added.
  - Corpus: views with overlaps went from 63/110 to 49/110 (112 pairs); these are the cramped scattered random layouts (40 px node gaps, default clearance). Still open.
  - 500-node benchmark: ~10.4 s with coverage (limit 15 s).

## Implementation Log (2026-11-29, session 6): U-turn at a line end in Archi

- **Finding**: the line end at App Server on Order Manager → App Server doubled back in Archi, but not in the SVG. The route ended `(167,412) → (173,412)`, moving *away* from the node to the anchor; Archi's OrthogonalAnchor then drew `(173,412) → (160,412)` back to the edge.
- [X] T008b `validate_routing` reports a `uturn` violation (`uturn_points`) on the drawn route, line ends included. This gates the tutorial, the corpus and the CLI, and it exposed 21 more end U-turns in the corpus.
- [X] T035d `_finalize_route(wps, src_rect, tgt_rect)` → `_drop_backtracking_end`. When the last or first segment moves outward along the edge normal and the point before it already faces the edge:
  - first choice: slide the run before it onto the anchor's line and drop the stub, which keeps a full stub (the SVG arrow marker needs about 8 px);
  - otherwise: drop the stub.

  A candidate is used only if the route, including the line end Archi draws, has no U-turn and no diagonal.
- [X] T022f `_choose_shift` rejects candidates that touch a node border (closed box, `_segment_touches_rect`) or that create a U-turn (`_creates_backtrack`). One of these had pushed a segment past its anchor onto the target's border.
- Result: Archi draws `(220,248) → (207,248) → (207,372) → (173,372) → (173,412) → (160,412)`; all 2173 tests pass, the corpus has 0 U-turns, the tutorial still has 0 overlaps, and the 500-node benchmark takes ~10.4 s.

## Implementation Log (2026-11-29, session 7): default grid 80 and double crossings

- [X] Default `LayoutConfig.grid_size` changed from 240 to **80** (user request). Nodes larger than one cell widen their column or row, so 120×55 nodes sit on a 160 px pitch without overlap. The tutorial keeps its explicit `grid_size=60`.
- **Finding**: two connections could cross each other twice, e.g. App Server→Cache Service and DB Server→Database Service formed nested U shapes.
- [X] T022g `resolve_double_crossings` (segment_separation.py), wired after `separate_terminal_runs`:
  - For each pair of routes crossing ≥ 2 times (`_tangled_pairs`, spatial index), it tries exchanging the normal coordinates of two parallel, range-overlapping interior segments (`_swap_coordinates`, at most 80 px apart).
  - A swap is accepted if it lowers the pair's crossings, adds no crossings with other routes (scored only on the 3 changed segments, `_local_crossings`), and touches no node, creates no U-turn and no zero-length segment.
  - The best swap is the one with the fewest crossings, then the smallest move.
  - Work is bounded to max(200, 4 × routes) attempts.
- Result:
  - Tutorial: 0 double crossings at grid 60, 80 and 240 (was 7/4/5); `test_no_pair_of_connections_crosses_twice` added.
  - Corpus: 1318 → 801 double-crossing pairs. The rest need non-swap moves or involve terminal segments.
  - 500-node benchmark: ~11.6 s with coverage (limit 15 s).

## Implementation Log (2026-11-29, session 8): loops and huge detours in route-only runs

- **Finding** (route-only on `examples/ecommerce.archimate`):
  - 12 routes took huge U-turns around the diagram, 3–19× the direct length. Each was the outer-corridor fallback.
  - 1 route crossed itself (Kubernetes Cluster→Message Broker).
- **Root causes**:
  - View-title Labels (380×85) overlap elements, so anchors were inside an obstacle and A* could never start or finish.
  - Tiny A*/exact-anchor jogs (4–8 px) were grown by min-turn extension into hooks, then pushed or swapped into self-crossings.
  - The validator checked neither loops nor hairpins.
- [X] T008c `validate_routing`: new violations `self_crossing` (`self_crossing_points`) and `hairpin` (`hairpin_points`), checked on the drawn route.
- [X] T024c Trapped end points: `ObstacleMap.find_corridor(passable=…, budget_scale=…)`. `_trap_cells` makes an obstacle that physically contains a connection's own anchor passable for that connection only (user decision). The last A* attempt before the geometric fallback gets a 4× budget.
- [X] T022h `_collapse_hairpins` removes narrow hairpins with four candidate fixes:
  1. slide the outer corner;
  2. the mirror of 1;
  3. move the feeding segment onto the middle line;
  4. the mirror of 3.

  A fix is used only if the route stays orthogonal, has no U-turn or self-crossing, and crosses no obstacle the original didn't cross. It runs in cleanup before min-turn, and in `_finalize_route`, including hairpins formed with the drawn line ends (`_collapse_drawn_hairpins`; ends move only along their normal, by at most `min_gap`).
- [X] T022i Every move is guarded: no self-crossing and no diagonal. This covers min-turn forward and backward shifts, displacement, terminal pushes, swaps and backtrack fixes.
- [X] T035e `_finalize_route` adopts each clean-up candidate only if the drawn route's defects (`_drawn_defects`: diagonals, U-turns, self-crossings, hairpins) improve, or stay at 0.
- [X] T041c Safety net `_reroute_defective`: a connection whose drawn route still has defects is re-routed alone through a minimal pipeline, and the better result is kept.
- Performance: a shared `RectGrid` for trap and hairpin checks; the 500-node benchmark takes ~9.6 s with coverage.
- Result on ecommerce route-only:

  | | Before | After |
  |---|---|---|
  | Geometric fallbacks | 12 | 0 |
  | Self-crossings | 1 | 0 |
  | Worst length/direct | 18.6 | 1.71 |
  | `validate_routing` (both models) | – | 134/134 |

  Corpus 110/110 with the new checks, plus `test_ecommerce_route_only_no_detours`.

---

## Phase 9: Convergence

- [X] T050 Re-benchmark `tests/unit/view/layout/test_auto_route.py::TestRoutingPerformance::test_500_nodes_1000_connections_under_3s` (currently 15.28-16.12s without coverage, 61.74s with coverage, against its own 15s limit and the ~9.6-11.6s-with-coverage baseline recorded in plan.md Complexity Tracking across sessions 6-8), determine whether this is a genuine routing-pipeline regression or an environment/hardware difference from where the limit was calibrated, and either fix the regression or re-justify the limit and update plan.md's Complexity Tracking table with current numbers per FR-008 / Constitution IV (partial)
- [X] T051 Rewrite `tests/unit/view/layout/test_routing_validation.py::TestFileLoaders::test_svg_detects_diagonal` to feed a genuinely diagonal SVG polyline directly (e.g. a hand-written fixture or direct XML construction), since `view.to_svg()` now always orthogonalizes per this feature's own FR-002 guarantee and can no longer produce the diagonal input the test relies on, leaving the SVG-diagonal-detection path in `_load_svg`/`diagonal_segments` unverified per FR-005 / FR-006 (partial)
