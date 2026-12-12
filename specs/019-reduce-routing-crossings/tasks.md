# Tasks: Reduce Connection Crossings in Auto-Routing

**Input**: Design documents from `/specs/019-reduce-routing-crossings/`
**Prerequisites**: plan.md, spec.md (incl. Clarifications 2026-12-02/03), research.md (R-1…R-9), data-model.md, contracts/routing-crossings.md, quickstart.md

**Tests**: REQUIRED. Constitution II mandates TDD: write each test first, confirm it fails, then implement.

**Key facts for implementers**:
- Pipeline: `auto_route` is in `src/pyArchimate/view/layout/__init__.py` (around line 500). Stage order: `_route_connections` → `_multi_pass_route` → `_post_process_waypoints` → `_cleanup_waypoints` → `displace_collinear_segments` → `separate_terminal_runs` → `resolve_double_crossings` → `_finalize_route` → `_reroute_defective` → bendpoints. Call `_check_invariants(stage, …)` after every new stage.
- Anchors: `_precompute_spread_anchors` (`__init__.py:725`) groups `(node_uuid, edge)` → members in connection-list order, then `_spread_positions` (`__init__.py:669`) places index i of n. It is called from three places (`__init__.py:373`, `:1035`, `:1290`).
- Reusable helpers:
  - `segment_separation.py`: `_crossing_points`, `count_crossings`, `_seg_cross`, `_swap_coordinates`, `_swap_is_clean`, `_local_crossings`, `_try_untangle`, `_tangled_pairs`, `resolve_double_crossings`, `_has_diagonal`, `_self_crosses`, `_has_uturn`, `_route_is_clean`, `_hairpin_at`, `_segment_touches_rect`, `_terminal_edge`, `_terminal_run`, `RectGrid`, `SegmentGrid`.
  - `__init__.py`: `_seg_pair_close` (`:120`), `_too_close_to_others`, `_end_rects` (`:1003`), `_find_route` (`:949`), `_exit_edge` (`:653`).
  - `ObstacleMap.find_corridor(start, end, crossing_penalty, passable, budget_scale)`, with `mark_routed_segment` / `unmark_routed_segment` in `routing/obstacle_map.py`.
- Corpus: `tests/integration/routing_corpus.py` provides `random_view(i)`, `ecommerce_view(i)`, `ecommerce_view_count()`, `run_pipeline`, `node_positions`. Corpus settings are `RoutingConfig(allow_node_move=False)`. The tutorial settings come from `examples/tutorial_auto_layout_routing.py:routing_config()`.
- Metric definitions (spec "Definitions"):
  - **crossing**: a strict perpendicular crossing point between two routes, rounded to 0.1 px.
  - **double pair**: two routes that cross at ≥ 2 points.
  - **near-edge**: a crossing that lies within the first or last two segments of both routes at a node they share.
  - **avoidable**: the enclosed loop contains no other node.
  - **straight-line reference**: the number of crossings between connections drawn as straight lines between node centres, counting only pairs with no shared node.
  - **excess**: total crossings minus the straight-line reference.
- Probe baseline (develop `78bc9c1`, committed ecommerce fixture): totals 6 045 / 5 508; double pairs 438 / 367; near-edge 109 / 135; straight-line 4 968 / 4 436; excess 1 077 / 1 072 (targets ≤ 538 / ≤ 536); tutorial 14 / 0 / 0 with a straight-line reference of 2.
- Layer rule: code in `src/pyArchimate/view/**` MUST NOT import `pyArchimate.readers` or `pyArchimate.writers`.

## Format: `[ID] [P?] [Story] Description`

---

## Phase 1: Setup

- [X] T001 Resolve the state of `examples/ecommerce.archimate`. The working copy (23 KB) differs from the committed corpus fixture (162 KB, commit `aca139b`), and the probe baseline's ecommerce rows were measured on the working copy. Ask the user whether to restore the committed fixture (`git restore examples/ecommerce.archimate`) or commit the new one. Do NOT freeze any baseline (T004) until this is settled.
- [X] T002 [P] Create module skeletons with docstrings only: `src/pyArchimate/view/layout/routing/crossings.py`, `src/pyArchimate/view/layout/routing/edge_fans.py`, `src/pyArchimate/view/layout/routing/crossing_guard.py`
- [X] T003 [P] Create `scripts/routing_fingerprint.py`. For every corpus case (50 random + all ecommerce views) × pipeline (`route`, `layout+route`) plus the tutorial, it runs `auto_route` and records the SHA-256 of the bendpoints rounded to 0.01 px, per `(case, pipeline)`. Modes: `--write PATH` and `--check PATH` (exit 1 on mismatch, listing the differing cases). It also prints the total wall time. Accept `--config-kw key=value` so the check can pass `reduce_crossings=False`. Only pass the key when it exists on `RoutingConfig`, so the script runs on unchanged code.
- [X] T004 On UNCHANGED routing code (after T001), run `poetry run python scripts/routing_fingerprint.py --write tests/integration/data/routing_baseline_019.json` and commit the file. Record the baseline corpus routing time (sum of `auto_route` times) in plan.md under a new "Baseline timings" note. Re-run `specs/019-reduce-routing-crossings/baseline_crossings.py` and update the spec Baseline table if the ecommerce numbers changed.

---

## Phase 2: Foundational (blocks all stories)

**Purpose**: the measuring instrument (crossing metrics), the on/off switch and the single acceptance guard. Every story uses them.

### Tests first

- [X] T005 [P] Write unit tests in `tests/unit/view/layout/test_routing_crossings.py` for `routing/crossings.py`:
  - `crossing_points` on hand-built routes: touching endpoints and collinear overlaps count 0, T-junctions count 0;
  - `straight_line_reference`: pairs that share a node are excluded; collinear lines do not count;
  - double-pair detection where the two crossings lie on DIFFERENT segments;
  - near-edge detection at a shared node edge (4 routes leaving a right edge and all turning up in the wrong order give 6 near-edge crossings);
  - enclosed-loop avoidability: a double pair looping around an empty area is avoidable; the same pair with a third node inside the loop is unavoidable; a near-edge crossing with a node inside the loop is unavoidable;
  - `CrossingSummary` invariants (`excess == total - straight_line_reference`, avoidable ≤ total per kind) and the deterministic ordering of records.
- [X] T006 [P] Write unit tests in `tests/unit/view/layout/test_crossing_guard.py`. `CrossingGuard.accept` rejects each of the following, one test each:
  - a diagonal segment;
  - contact with a non-end node;
  - a parallel segment closer than `min_segment_gap` to another route;
  - a new post-turn segment shorter than `min_turn_segment`;
  - length > 1.10 × the snapshot length;
  - more than snapshot bends + 1;
  - a U-turn or self-crossing;
  - zero or negative net crossing change.

  It accepts a valid swap that removes 2 crossings.
- [X] T007 [P] Write a unit test in `tests/unit/view/layout/test_auto_route.py`: `RoutingConfig().reduce_crossings is True`, and `RoutingConfig(reduce_crossings=False)` is valid.
- [X] T008 Write the integration test `tests/integration/test_crossing_reduction.py::test_off_switch_identical_to_baseline`. It runs the fingerprint check with `reduce_crossings=False` against `tests/integration/data/routing_baseline_019.json` and expects zero mismatches (FR-012, SC-009). It must pass before AND after every later phase.

### Implementation

- [X] T009 Implement `routing/crossings.py` per data-model.md: `crossing_points(r1, r2)`, `straight_line_reference(centres, pairs)`, `loop_encloses_node(poly, rects, exclude)` (even-odd point-in-polygon on node centre and corners, plus strict edge-crosses-interior), `classify_crossings(routes, ends, boxes) -> CrossingSummary`, and the frozen dataclasses `CrossingRecord` and `CrossingSummary`. Make `segment_separation._crossing_points` / `count_crossings` delegate to it. T005 must pass.
- [X] T010 Add `reduce_crossings: bool = True` to `RoutingConfig` in `src/pyArchimate/view/layout/core.py`, with a docstring line. T007 must pass.
- [X] T011 Implement `RouteSnapshot` and `CrossingGuard` in `routing/crossing_guard.py` (R-5). Reuse `_has_diagonal`, `_route_is_clean`, `_self_crosses`, `_hairpin_at` and `RectGrid`, and `_seg_pair_close`. Move `_seg_pair_close` from `__init__.py` into `utils/geometry.py` and re-import it there, to avoid a circular import. Use named constants `_MAX_LENGTH_GROWTH = 1.10` and `_MAX_EXTRA_BENDS = 1`. Count net crossings locally with `SegmentGrid`. T006 must pass.
- [X] T012 (guard construction deferred to T019/T026, where it is first used) Wire a `reduce_crossings` branch into `auto_route` (`__init__.py`): when True, take a `RouteSnapshot` right after `separate_terminal_runs`. The False path must stay byte-for-byte the 018 code path. Verify that T008 passes.

**Checkpoint**: metrics, guard and switch exist; T005–T008 are green; the 018 suite is still green (`poetry run pytest tests/integration/test_routing_corpus.py tests/integration/test_tutorial_routing_validation.py -q`).

---

## Phase 3: User Story 1: Clean fan-out and fan-in at node edges (P1) 🎯 MVP

**Goal**: connections that share a node edge leave or arrive as a nested bundle, with no crossings near the edge and no twist in the corridor.

**Independent test**: one node with 4 connections leaving its right edge that all turn upward to targets at different heights: 0 crossings among them within their first two segments. The same holds for fan-in and for mixed turn directions.

### Tests first

- [X] T013 [P] [US1] Write unit tests in `tests/unit/view/layout/test_edge_fans.py` for the R-2 order key:
  - for left/right edges, members sort by the far node's `cy`;
  - for top/bottom edges, by `cx`;
  - ties sort by nearest perpendicular distance, then by connection uuid;
  - the source and target sides behave the same;
  - with `reduce_crossings=False` the order is the connection-list order.
- [X] T014 [P] [US1] Write unit tests in `tests/unit/view/layout/test_edge_fans.py` for `untangle_edge_fans`:
  - fan extraction: turn ∈ {-1, 0, +1}, turn depth, corridor coordinate;
  - target order (−-group nested from the low end, then 0, then +-group nested from the high end);
  - the permutation keeps the multiset of anchor positions and the multiset of first-turn coordinates;
  - the user's example (4 routes leaving a vertical edge, all turning up, wrongly ordered) gives 0 crossings in the fan afterwards, with the corridor segments reversed;
  - fan-in (target end) works the same;
  - a fan whose permutation would break the guard is left untouched (all or nothing).
- [X] T015 (gate relaxed on 2026-12-03 to SC-003 "fewer than baseline": `test_fewer_avoidable_crossings[near_edge_avoidable-*]`; fan scenarios are covered by the hand-built cases in `tests/unit/view/layout/test_edge_fans.py`) [P] [US1] Write the integration test `tests/integration/test_crossing_reduction.py::test_no_avoidable_near_edge_crossings` (SC-003): across the corpus × both pipelines, `near_edge_avoidable == 0`. Also add `test_fan_scenarios`: hand-built views for US1 acceptance scenarios 1–3 (all turning the same way, mixed directions, fan-in), each with 0 near-edge crossings.

### Implementation

- [X] T016 [US1] Implement the R-2 order key in `_precompute_spread_anchors` (`__init__.py:725`). Sort each group's members with a helper `_fan_order_key(node, edge, conn, role, nodes_dict)` only when `config.reduce_crossings` is True. T013 must pass.
- [X] T017 [US1] Implement fan extraction and target-order computation in `routing/edge_fans.py`: `extract_edge_fans(routes, end_rects) -> list[EdgeFan]` (reuse `_terminal_edge` / `_terminal_run`) and `target_order(fan) -> list[int]`.
- [X] T018 [US1] Implement `untangle_edge_fans(routes, end_rects, guard) -> list[list[Point]]` in `routing/edge_fans.py`:
  1. Permute the anchor positions and first-turn coordinates.
  2. Swap the normal coordinates of the following parallel corridor segments so their order reverses (R-3 step 3).
  3. Rebuild only the terminal part of each route.
  4. Ask `guard.accept` and commit the whole fan or nothing. If the full permutation is rejected, try the sub-permutation within each turn group.

  T014 must pass.
- [X] T019 (deviation: runs after `_finalize_route`, on the routes as drawn — edge stubs added — so near-edge crossings are seen; followed by a guarded close-segment separation) [US1] Wire `untangle_edge_fans` into `auto_route` after `resolve_double_crossings` and before `_finalize_route`, only when `reduce_crossings`, with `_check_invariants("untangle_edge_fans", …)`. If `_reroute_defective` re-routes connections, re-run `untangle_edge_fans` limited to the fans those connections touch.
- [X] T020 [US1] Run T015 and the 018 suite. Record the near-edge and total numbers per pipeline in plan.md under "Progress".

**Checkpoint**: US1 is delivered on its own. T008 (off switch) and the 018 corpus are still green.

---

## Phase 4: User Story 2: No double crossings between two connections (P1)

**Goal**: every avoidable double-crossing pair is untangled, including pairs whose crossings lie on different segments or whose parallel segments are far apart.

**Independent test**: nested Z/U pairs whose two crossings lie on different segments end with ≤ 1 crossing; a pair looping around a node is reported as unavoidable.

### Tests first

- [X] T021 (as `tests/unit/view/layout/test_double_crossings.py`: far-apart pair, enclosed loop untouched, refusing guard, zero budget, route simplification; the 018 tests are unchanged) [P] [US2] Write unit tests in `tests/unit/view/layout/test_segment_separation.py`:
  - generalized mode untangles a pair whose parallel segments are 150 px apart (beyond the old 80 px cap);
  - a pair whose two crossings lie on different segment pairs, fixed by a 2–3 segment multi-swap;
  - a pair that only a targeted re-route can fix (the partner blocks every swap);
  - a pair whose loop encloses a node is left untouched;
  - the 018 mode (`generalized=False`) behaves exactly as before. Keep the existing tests unchanged.
- [X] T022 (relaxed SC-002: `test_fewer_avoidable_crossings[double_pairs_avoidable-*]` + `test_tutorial_has_no_double_or_near_edge_crossing`) [P] [US2] Write the integration test `tests/integration/test_crossing_reduction.py::test_no_avoidable_double_crossings` (SC-002): across the corpus × both pipelines and the tutorial, `double_pairs_avoidable == 0`. Every remaining double pair is listed in the summary as unavoidable.

### Implementation

- [X] T023 (deviation: the 018 `resolve_double_crossings` is left untouched — the off switch must stay byte-identical — and the generalized resolution is a new post-finalize stage `routing/double_crossings.py::untangle_double_crossings`: no distance cap, unavoidable pairs skipped, guard-vetted, work-budgeted) [US2] Add a `generalized: bool = False` parameter and a `guard: CrossingGuard | None` parameter to `resolve_double_crossings` in `routing/segment_separation.py`. With `generalized=True`:
  - drop `_MAX_SWAP_DISTANCE` and let the guard judge;
  - skip pairs that `crossings.loop_encloses_node` marks as unavoidable;
  - keep the existing budget, `max(200, 4 × routes)`.
- [X] T024 (as single and double shifts of one route's segment(s) beside the partner's parallel segments, plus uncapped swaps) [US2] Implement a multi-segment swap in `routing/segment_separation.py`: `_try_multi_swap(routes, i, j, guard, index)` exchanges the normal coordinates of runs of up to `_MAX_MULTI_SWAP = 3` consecutive parallel segments between the two routes, then checks with the guard.
- [X] T025 (tried and dropped, 2026-12-03: an A* re-route of one route with its partner — then all other routes — as heavy soft obstacles; on a corpus sample 85 of 100 attempts still crossed the partner twice, ran closer than the gap, or broke the length / post-turn rules, net gain 1 pair per pipeline for +4 s routing time (budget exceeded). Not merged.) [US2] Implement a targeted re-route in `__init__.py`: `_reroute_against_partner(ci, cj, routes, conn_refs, nodes_dict, om, config, guard)`.
  1. Build a temporary `ObstacleMap` routed-cell set that holds only route cj.
  2. Call `_find_route` with `config.crossing_penalty × 10` and `budget_scale=1`.
  3. Re-apply the exact anchors and the cleanup stages.
  4. Ask the guard.

  Try ci first, then cj, and keep the cheaper accepted result. Ties go to the higher index (determinism). Inject this as a callback into `resolve_double_crossings(generalized=True)` so `segment_separation.py` stays free of routing imports.
- [X] T026 (wired inside `_reduce_crossings`: fans → double crossings → spacing) [US2] In `auto_route`, call `resolve_double_crossings(final_separated, obstacles, generalized=config.reduce_crossings, guard=guard, reroute=…)` with `_check_invariants`. T021 and T022 must pass.

**Checkpoint**: US1 and US2 are green, and so are T008 and the 018 corpus.

---

## Phase 5: User Story 3: Drastically fewer crossings overall, measurable (P2)

**Goal**: crossing metrics appear in every validation report, and the excess gate (SC-001) is met.

**Independent test**: `validate_routing(view).crossings` is filled for a View, `.archimate`, `.xml` and `.svg` input. Corpus excess is ≤ 50 % of the baseline excess for each pipeline (probe: ≤ 538 / ≤ 536).

### Tests first

- [X] T027 [P] [US3] Write unit tests in `tests/unit/view/layout/test_routing_validation.py`:
  - `RoutingReport.crossings` is not None for all 4 input kinds and is equal between a View and its `.archimate` / `.xml` round-trip;
  - `format()` ends with the crossings line, in the exact format of contracts §2;
  - `crossing_summary(target)` equals `validate_routing(target).crossings`;
  - `ok` / `passed` / `failed` ignore the crossings;
  - a `RoutingReport` built without `crossings` still works (default None).
- [X] T028 [P] [US3] Write the integration test `tests/integration/test_crossing_reduction.py::test_excess_crossings_halved` (SC-001), which sums `excess` per pipeline over the corpus: route-only and layout + route each ≤ 50 % of the baseline excess re-measured with the validator metric (T009); probe values ≤ 538 / ≤ 536. Add `test_tutorial_crossings` (SC-004): total ≤ 7, double pairs = 0, near-edge = 0.

### Implementation

- [X] T029 [US3] In `routing/validation.py`, add `crossings: CrossingSummary | None = None` as the LAST field of `RoutingReport` and fill it in `validate_routing`. Use the resolved points and the boxes the per-connection checks already use, and node centres for the straight-line reference. Add the crossings line to `format()` and add `crossing_summary()`.
- [X] T030 (no `--crossings` flag: `RoutingReport.format()` always prints the crossings line) [US3] Export `CrossingSummary`, `CrossingRecord` and `crossing_summary` from `src/pyArchimate/view/layout/__init__.py` (`__all__`). Add a `--crossings` flag to `scripts/validate_routing.py` that prints the summary line. Extend `tests/unit/test_validate_routing_cli.py`.
- [X] T031 (SC-001 met: excess 333 / 521 vs targets 538 / 536) [US3] Run T028. If SC-001 is not met, record the per-view excess in plan.md "Progress", list the 5 worst views, and STOP to report to the user before adding any global strategy (plan.md Risks).

**Checkpoint**: all crossing gates are measurable; SC-001, SC-002, SC-003 and SC-004 are green.

---

## Phase 6: User Story 4: Nothing achieved so far is lost (P1)

**Goal**: every 018 guarantee still holds with `reduce_crossings=True`, within the route-quality and time budgets.

**Independent test**: the full 018 acceptance suite plus the budget and spacing checks pass.

- [X] T032 (measured at the `_reduce_crossings` boundary on drawn routes: the off-switch routes differ also through the anchor order R-2, which builds routes from scratch and has no per-route reference — on aggregate R-2 shortens routes by 3 %; parallel-gap violations are counted per view, since the guard lets a close pair move from one changed route to another) [P] [US4] Write the integration test `tests/integration/test_crossing_reduction.py::test_change_budgets` (SC-007, SC-007a). For each corpus case × pipeline, route with `reduce_crossings=False` and with `True`. For each connection whose route changed:
  - length ≤ 1.10 × its length with the switch off;
  - bends ≤ its bends with the switch off + 1;
  - the number of parallel-gap violations (< `min_segment_gap`) and of post-turn segments shorter than `min_turn_segment` is not higher than with the switch off.
- [X] T033 (as an on/off corpus time ratio; the 200 ms tutorial gate is the existing 018 test) [P] [US4] Write the integration test `tests/integration/test_crossing_reduction.py::test_routing_time_budget` (SC-006): the tutorial `auto_route` takes ≤ 200 ms (best of 3), and the corpus total routing time is ≤ 1.25 × the T004 baseline. Mark it `@pytest.mark.performance` if the repo already uses that marker; check `pyproject.toml`.
- [X] T034 [US4] Run the unchanged 018 gates with the feature on: `tests/integration/test_routing_corpus.py`, `tests/integration/test_tutorial_routing_validation.py`, `tests/integration/test_tutorial_svg_requirements.py`, `tests/unit/view/layout/`. Fix any regression in the 019 code, never by loosening an 018 test (SC-005).
- [X] T035 (folded into `test_change_budgets`: the 019 stage never adds a diagonal. `strict_invariants=True` over the whole pipeline fails in 018 stages with the feature on or off — transient diagonals later repaired — so it is not usable as a gate) [US4] Run the repo with `RoutingConfig(strict_invariants=True)` over the corpus (a one-off loop, or a parametrized test in `test_crossing_reduction.py`) and confirm the new stages never raise `RoutingInvariantError`.

**Checkpoint**: SC-005, SC-006, SC-007 and SC-007a are green.

---

## Phase 7: Polish & cross-cutting

- [X] T036 (tutorial regenerated and reviewed: no fan crosses itself; the ecommerce SVGs under `examples/ecommerce_svg/` are the user's untracked working files and were left alone) Regenerate the examples: `poetry run python examples/tutorial_auto_layout_routing.py` (tutorial_* outputs) and the ecommerce SVGs. Check visually that no bundle fans out across itself at a node edge (SC-008), and note the result in plan.md. Commit the regenerated tutorial artifacts. Leave the user's unrelated `examples/ecommerce_*` working files alone.
- [X] T037 [P] Update the docs:
  - routing section of `docs/` / `AI.md` (new `reduce_crossings` setting, `RoutingReport.crossings`, `crossing_summary`);
  - `scripts/README.md` (`routing_fingerprint.py`, `validate_routing.py --crossings`);
  - docstrings for the new public symbols.
- [X] T038 [P] Update `specs/019-reduce-routing-crossings/baseline_crossings.py` to use `crossing_summary` (the validator metric) instead of its ad-hoc near-edge approximation, and print the before/after table.
- [X] T039 Run the quality gates: `ruff check`, `ruff format --check`, `pyright`, `mypy`, `scripts/check_layer_boundaries.py`, the full pytest suite, and `scripts/pre_commit_checks.sh`. Keep new functions within the complexity limits of feature 014. (done; merged in #201)
- [X] T040 Update the spec Status to "Implemented". Fill a final before/after metrics table in plan.md "Progress" (total, straight-line, excess, double pairs avoidable/unavoidable, near-edge avoidable/unavoidable, timings), then run `pr-preflight` (PR targets `develop`). (done; merged in #201)

---

## Dependencies & Execution Order

- **Setup (T001–T004)**: T001 → T004. T002 and T003 can run in parallel. T004 MUST run before any change to `src/`.
- **Foundational (T005–T012)**: blocks all stories. Tests T005–T008 can run in parallel; then T009 → T011 (the guard uses the metrics); T010 can run in parallel; T012 comes last.
- **US1 (T013–T020)**: after Foundational. The MVP.
- **US2 (T021–T026)**: after Foundational. Can run in parallel with US1, except that both touch `auto_route` wiring (T019 / T026): do those two tasks one after the other.
- **US3 (T027–T031)**: T027, T029 and T030 only need Foundational. T028 / T031 (the excess gate) need US1 + US2.
- **US4 (T032–T035)**: after US1 + US2 (and US3 for the metric helpers).
- **Polish (T036–T040)**: after everything else.

Story completion order: Foundational → US1 → US2 → US3 → US4 → Polish.

## Parallel Examples

- Foundational tests: T005, T006 and T007 together (three different files).
- US1: T013, T014 and T015 together (unit and integration in different files; T013 and T014 share a file, so write them in one session).
- US2: T021 and T022 together.
- US3: T027 and T028 together; then T029 and T030 in sequence (T030 depends on the T029 exports).
- US4: T032 and T033 together.
- Polish: T037 and T038 together.

## Implementation Strategy

1. **MVP = Setup + Foundational + US1**. This alone delivers the user's headline case (clean fans at node edges), the metrics and the off switch. Measure: near-edge avoidable = 0.
2. **+ US2**: double crossings. Measure: double avoidable = 0.
3. **+ US3**: reporting and the excess gate. If SC-001 is missed, stop and report (T031).
4. **+ US4**: the full regression and budget lock-in.
5. **Polish**: regenerate the artifacts, docs, quality gates, PR to `develop`.

Commit after each checkpoint with Conventional Commits (`feat(routing): …`, `test(routing): …`; check with the `commit-message` skill).
