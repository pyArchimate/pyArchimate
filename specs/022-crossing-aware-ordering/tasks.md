---
description: "Task list for feature 022 — crossing-aware node ordering in auto-layout"
---

# Tasks: Crossing-Aware Node Ordering in Auto-Layout

**Input**: Design documents from `specs/022-crossing-aware-ordering/`
**Prerequisites**: plan.md, spec.md (clarified 2026-12-08), research.md (R-01…R-09), data-model.md, contracts/, quickstart.md

**Tests**: Required. Constitution II mandates TDD: write each test task first, run it, see it fail, then implement.

**Organization**: Tasks are grouped by user story (spec.md). US1, US2 and US3 are P1, US4 is P2 and US5 is P3. US2 (the off switch) comes before US1, because every later comparison needs the "off = today" identity.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1…US5 from spec.md
- Paths are relative to the repository root. Tests import `src.pyArchimate…`, as the existing layout tests do.

---

## Phase 1: Setup

**Purpose**: Freeze today's layout and make the corpus measurable before any code changes.

- [X] T001 Freeze the baseline layout positions. Add `scripts/layout_fingerprint.py`, modelled on `scripts/routing_fingerprint.py` (`--write PATH` / `--check PATH`, `--config-kw key=value`). For every corpus case of `scripts/routing_fingerprint.py::_cases()` and the tutorial (`examples/tutorial_auto_layout_routing.py`, `build_messy_model()` then `run_auto_layout(view)`), in both `layer_direction="vertical"` and `"horizontal"`, it runs `auto_layout(view, LayoutConfig(**kw))` and hashes `(x, y)` of every node in `view.nodes` order. Run it on the current branch head, which has no feature code yet (same layout code as develop `c080dc2`), and write `tests/integration/data/layout_baseline_022.json`.
- [X] T002 [P] Create `specs/022-crossing-aware-ordering/measure_ordering.py`. Load `specs/019-reduce-routing-crossings/baseline_crossings.py` with importlib, as `probe_229.py` did. Run the layout + route pipeline on `corpus_cases()` with `RoutingConfig(allow_node_move=False, reduce_crossings=True)`, once with ordering off and once with it on. Pass the ordering setting through the `LayoutConfig` given to `auto_layout`: patch `bc.measure_case` or add a `layout_config` parameter locally, and do not edit the 019 script. Print for each run: totals of every `CrossingSummary` field, `validate_routing` violations (failed / total connections), routing time, tutorial summary. With `--per-view`, also print one line per view (on and off totals) and a better / equal / worse tally. Until US2 lands, the "on" run must be skipped or must report that the setting does not exist yet.
- [X] T003 Run `poetry run python specs/022-crossing-aware-ordering/measure_ordering.py` on the unchanged code. The off totals must equal the spec baseline table: total 4 960, straight-line 4 436, excess 524, double pairs 247, near-edge 76, 0 / 1 595 violations. Record the run, including wall time, in a new `## Progress` section of `specs/022-crossing-aware-ordering/plan.md`.

---

## Phase 2: Foundational (blocks every story)

**Purpose**: Settings and the engine hook that every story depends on.

### Tests first

- [X] T004 [P] Write config tests in `tests/unit/view/layout/test_auto_layout.py` (new class `TestOrderingConfig`), each against the error message in `contracts/layout-config.md`:
  - The defaults are `crossing_ordering is True` and `ordering_passes == 8`.
  - `ordering_passes` of 0, 51, `True` or `2.5` raises `ValueError` with the message "ordering_passes must be an integer from 1 to 50".
  - `crossing_ordering="yes"` raises `ValueError` with the message "crossing_ordering must be True or False".
- [X] T005 [P] Write engine tests in `tests/unit/view/layout/test_layout_engine_ordering.py`:
  - `assign_grid_cells(nodes, "vertical")` and `assign_grid_cells(nodes, "vertical", edges=[...], passes=0)` return identical dicts.
  - Same for `"horizontal"`.
  - Same with high-degree nodes.

### Implementation

- [X] T006 Add `crossing_ordering: bool = True` and `ordering_passes: int = 8` to `LayoutConfig` in `src/pyArchimate/view/layout/core.py`. Use the named constants `DEFAULT_ORDERING_PASSES = 8` and `MAX_ORDERING_PASSES = 50`, add a `_validate_ordering()` called from `__post_init__`, and document both fields in the class docstring. T004 should now pass.
- [X] T007 Add the keyword parameters `edges: Sequence[tuple[str, str]] | None = None` and `passes: int = 0` to `assign_grid_cells` in `src/pyArchimate/view/layout/layout_engine.py`. When `passes == 0` or there are no edges, the existing code path runs unchanged. Extract the band grouping and the placement loop into `_group_bands(nodes)` and `_place_bands(order, ...)` so the ordering module can call placement repeatedly. T005 should now pass, and so should the existing `tests/unit/view/layout/test_auto_layout.py`.

**Checkpoint**: Settings exist and nothing has changed in behaviour yet. Run `scripts/layout_fingerprint.py --check tests/integration/data/layout_baseline_022.json`: it must pass.

---

## Phase 3: User Story 2 — Switch it off and get today's layout (P1)

**Goal**: The ordering can be turned off, and with it off the output is bit for bit today's (FR-006, SC-005).

**Independent test**: The layout fingerprint check passes with `crossing_ordering=False` for every corpus view, the tutorial, and both directions.

### Tests first

- [X] T008 [P] [US2] Add `tests/integration/test_crossing_ordering.py::test_off_switch_identical_to_baseline`. It runs the fingerprint of `scripts/layout_fingerprint.py` with `crossing_ordering=False` and compares it with `tests/integration/data/layout_baseline_022.json`.
- [X] T009 [P] [US2] Add a unit test in `tests/unit/view/layout/test_auto_layout.py` that passes `LayoutConfig(crossing_ordering=False)` and patches `assign_grid_cells`, and asserts that `auto_layout` calls it with `passes=0`.

### Implementation

- [X] T010 [US2] In `auto_layout` in `src/pyArchimate/view/layout/__init__.py`, build `edges` from `view.conns`:
  - Read `str(_source)` and `str(_target)`, and keep a connection only when both ends are active node ids and they differ.
  - Reuse the existing degree loop: one pass collects both degrees and edges.
  - Pass `edges=edges` and `passes=config.ordering_passes if config.crossing_ordering else 0`.
- [X] T011 [US2] Pin the 019 routing tests to today's layout, because they test routing and not layout:
  - In `scripts/routing_fingerprint.py::fingerprint`, use `LayoutConfig(crossing_ordering=False)`.
  - In `scripts/routing_fingerprint.py::_tutorial`, lay the tutorial out with ordering off, by calling `auto_layout(view, LayoutConfig(crossing_ordering=False))` or by passing the config through `tut.run_auto_layout` if that function accepts one. Check the signature in `examples/tutorial_auto_layout_routing.py`.
  - Apply the same change wherever `tests/integration/test_crossing_reduction.py` calls `auto_layout(view, LayoutConfig())` (around line 109).
  - Run `tests/integration/test_crossing_reduction.py` and the routing fingerprint `--check`. Both must still pass once US1 lands.

**Checkpoint**: The switch works and the 019 tests are isolated from layout changes.

---

## Phase 4: User Story 1 — Fewer crossings after auto-layout (P1) 🎯 MVP

**Goal**: Barycenter ordering inside each band, keeping the best-scoring order (FR-001 to FR-005, FR-008, SC-001, SC-002).

**Independent test**: A two-layer view where the input order crosses every connection (A1, A2, A3 above B3, B2, B1, with Ai connected to Bi) is laid out with no straight-line crossings, and the corpus total is ≤ 4 216.

### Tests first

- [X] T012 [P] [US1] Write `tests/unit/view/layout/test_ordering.py`, covering:
  - (a) The two-layer reversed case above gives score 0, and each node stays in its band (row band for vertical).
  - (b) The same case in horizontal direction.
  - (c) Wrapped band: 12 application nodes with `max_cols=8` under 12 business nodes in the reversed order. The score is strictly lower than the input order and rank follows x across the two rows (R-04).
  - (d) Never worse: for 20 seeded random graphs (seed 22), `score(result) <= score(input order)`.
  - (e) Determinism: same input gives the same cells twice, and shuffling `edges` gives the same cells.
  - (f) No edges, a single node, or a band without neighbours keeps the input order exactly.
  - (g) Self-loops and edges to unknown ids are ignored.
  - (h) A high-degree node keeps its isolation gap (`col+1` free in its row).
  - (i) Ties: a symmetric graph where input and reversed order score equal keeps the input order.
- [X] T013 [US1] Write tests for the score function `count_crossings(cells, edges, best=None)` in `tests/unit/view/layout/test_ordering.py`:
  - It equals `routing.crossings.straight_line_reference` (cell centres) on 20 seeded random graphs.
  - With `best=k`, it returns a value `> k` as soon as the count passes `k`, and the exact value otherwise.
  - Pairs sharing a node are not counted.
- [X] T014 [P] [US1] Write an integration test in `tests/unit/view/layout/test_auto_layout.py`: an `auto_layout` mock view with the reversed two-layer case and default config gives fewer straight-line crossings than `LayoutConfig(crossing_ordering=False)`, and `w`/`h` are unchanged. Then route both results with `auto_route(view, RoutingConfig(allow_node_move=False))` and assert that `crossing_summary(view).total` is lower with ordering on (spec US1 acceptance 1).

### Implementation

- [X] T015 [US1] Create `src/pyArchimate/view/layout/ordering.py` with `count_crossings(cells, edges, best=None) -> int`:
  - Cell centres are `(col + 0.5, row + 0.5)`.
  - Reuse `routing.crossings._proper_intersection`; do not copy the probe's `orient`.
  - Sweep on the band-stacking axis: sort segments by min coordinate on that axis and compare only pairs whose ranges overlap on both axes.
  - Abort with the running count as soon as `count > best`.
  - Make T013 pass.
- [X] T016 [US1] In `src/pyArchimate/view/layout/ordering.py`, add `wrap_order(ranked, max_cols)`. This is the column-major fill transform of R-04 (probe `_fill_order`) with a docstring that explains the horizontal symmetry.
- [X] T017 [US1] In `src/pyArchimate/view/layout/ordering.py`, add `order_bands(bands, edges, layer_direction, place, passes) -> dict[str, tuple[int, int]]`. `place` is the placement callable from T007. Each function stays under about 30 lines (constitution I).
  - Candidate 0 is the input order.
  - Each pass sorts each band by the mean main-axis coordinate of the node's neighbours. The key is `(barycenter or own coordinate, own coordinate, input index)`.
  - Apply `wrap_order`, re-place, and score with `best` = the best score so far.
  - Keep the strictly better result; ties keep the earlier candidate.
  - Stop early when the order equals the previous pass.
- [X] T018 [US1] Call `order_bands` from `assign_grid_cells` in `src/pyArchimate/view/layout/layout_engine.py` when `passes > 0` and there are edges. T012 and T014 should now pass.
- [X] T019 [US1] Decide the same-band neighbour rule (R-02). Run `measure_ordering.py` twice: neighbours from all bands (the probe's rule) and neighbours from other bands only. Keep the variant with the lower corpus total. Record the chosen rule in the spec edge case on same-band connections (`specs/022-crossing-aware-ordering/spec.md`) and in the research R-02 "Neighbour set" entry, and both runs in the plan Progress section.
- [X] T020 [US1] Add the corpus gates to `tests/integration/test_crossing_ordering.py`, run on layout + route with default config over the 50 random and 5 ecommerce views via `tests/integration/routing_corpus.py`:
  - `test_total_crossings_at_least_15pct_lower` (SC-001): total ≤ 4 216.
  - `test_straight_line_reference_at_least_15pct_lower` (SC-002): straight-line ≤ 3 770.
- [X] T021 [US1] Performance: add `test_500_nodes_1000_connections_layout_under_2s` to `TestPerformance` in `tests/unit/view/layout/test_auto_layout.py`, marked `@pytest.mark.slow`. Build the view as `_build_500_node_1000_conn_view` does in `test_auto_route.py`, but give the nodes four layer types so there are several bands, and pause coverage as that file does. If the test fails after the T015 pruning, add the R-03 fallback: fewer passes above a documented edge-count threshold, a named constant in `ordering.py`. Record it in the plan's Complexity Tracking.

**Checkpoint**: US1 is done. The MVP gain is in place, and the off switch from US2 still matches the baseline.

---

## Phase 5: User Story 3 — Nothing achieved so far is lost (P1)

**Goal**: The guarantees of features 018 and 019, plus the time budgets, still hold with ordering on (FR-009, FR-010, SC-003, SC-004, SC-006).

**Independent test**: The full 018 corpus suite and the new gates pass with default settings.

- [X] T022 [P] [US3] Add `test_zero_feature_018_violations_with_ordering` (SC-003) to `tests/integration/test_crossing_ordering.py`. Validate every corpus view after layout + route with ordering on, in memory and after `.archimate` and `.xml` round-trip, with both anchor models. Reuse the helpers of `tests/integration/test_routing_corpus.py`.
- [X] T023 [US3] Add `test_tutorial_not_worse` (SC-006) to `tests/integration/test_crossing_ordering.py`: after the tutorial layout + route with default settings, total crossings ≤ 10. Add `test_tutorial_routing_time_with_ordering` (SC-004), marked `@pytest.mark.slow`: with the ordering on, tutorial `auto_route` takes ≤ 200 ms (best of 3 trials, coverage paused as in `test_auto_route.py`). It replaces the coverage that T011 removes by pinning the 019 tutorial check to ordering off.
- [X] T024 [US3] Add `test_layout_keeps_sizes_and_excluded_nodes` (FR-010) to `tests/integration/test_crossing_ordering.py`. On ecommerce view 0 with ordering on and two `excluded_element_ids`: every node keeps its `w` and `h`, excluded nodes keep their `x` and `y`, and oversized nodes do not overlap (reuse the 018 overlap check). Also lay out the nested fixture used by `tests/integration/test_bridge_parity.py::test_layout_nested_fixture_keeps_everything_and_has_no_overlap` with ordering on and off, and assert that the relative positions of child nodes inside each group are the same in both runs.
- [X] T025 [US3] Add `test_corpus_layout_route_time` (SC-004) to `tests/integration/test_crossing_ordering.py`, marked `@pytest.mark.slow`. Corpus layout + route time with ordering on must be ≤ 1.10 × the same run with ordering off, both measured in the same test process.
- [X] T026 [US3] Run the full suite: `poetry run pytest -q`, then `poetry run pytest -m slow -q`. Fix any test that pinned today's layout implicitly, for example `tests/integration/test_bridge_parity.py::test_layout_parity` or BDD layout steps under `tests/features/`. For each one, decide whether it should pin `crossing_ordering=False` (the test is about something else) or update its expectation (the test is about layout), and note the decision in the commit message.

**Checkpoint**: No regression, and the P1 scope is complete.

---

## Phase 6: User Story 4 — Views that get worse are accepted and reported (P2)

**Goal**: The per-view outcome is visible (FR-011, SC-007).

**Independent test**: `measure_ordering.py --per-view` prints a better / equal / worse line per view and the tally.

- [X] T027 [US4] Complete the per-view report in `specs/022-crossing-aware-ordering/measure_ordering.py`:
  - For each view: name, total off, total on, delta and verdict.
  - At the end: counts of better, equal and worse views, and the worst three regressions.
- [X] T028 [US4] Add `test_per_view_report_counts` to `tests/integration/test_crossing_ordering.py`. Load the script with importlib, run its per-view function on 3 corpus views, and check that better + equal + worse = 3 and that each verdict matches the sign of the delta.
- [X] T029 [US4] Run the full corpus with `--per-view` and record the totals and the better / equal / worse tally in the plan Progress section. For comparison, the probe had 34 better, 13 equal and 8 worse.

---

## Phase 7: User Story 5 — Route quality is measurable beyond crossings (P3)

**Goal**: Bends, length and overlaps appear in `CrossingSummary` for views and for `.archimate`, `.xml` and `.svg` files (FR-013 to FR-015, SC-008, SC-009).

**Independent test**: The hand-built reference view in `contracts/crossing-summary.md` gives `bends=2`, `length=340`, `overlaps=1`.

### Tests first

- [X] T030 [P] [US5] Write `tests/unit/view/layout/test_route_metrics.py`, covering:
  - `route_shape` on the reference routes of `contracts/crossing-summary.md` returns `(2, 340.0, 1)`.
  - Zero-length segments are ignored in bends.
  - Collinear points that do not change direction are not bends.
  - Two segments that only touch at an end are not an overlap.
  - Segments in different views are never paired: call per view.
- [X] T031 [P] [US5] Add tests to `tests/unit/view/layout/test_routing_crossings.py`:
  - `CrossingSummary(0, 0, 0, 0, 0, 0, 0, ())` still constructs, with `bends == 0`, `length == 0.0` and `overlaps == 0`.
  - `format()` ends with `| bends=B length=L overlaps=O`, with length rounded to whole px.
  - `_sum_summaries` in `validation.py` sums the three fields across two views.
- [X] T032 [P] [US5] Add tests to `tests/unit/view/layout/test_routing_validation.py`:
  - `validate_routing(view).crossings` carries bends, length and overlaps equal to `route_shape` of the resolved points.
  - The same view saved to `.archimate`, `.xml` and `.svg` (use the existing save helpers of this file) reports the same three values (FR-013).
  - Metrics never change `ok`, `passed` or `failed` (FR-014).

### Implementation

- [X] T033 [US5] Create `src/pyArchimate/view/layout/routing/route_metrics.py`. Move `route_length` and `route_bends` from `crossing_guard.py` into it unchanged, and add `route_shape(routes: Sequence[Sequence[Point]]) -> tuple[int, float, int]`, where overlaps are `len(detect_collinear_overlaps([list(r) for r in routes]))`. In `src/pyArchimate/view/layout/routing/crossing_guard.py`, re-export the two moved functions with `from .route_metrics import route_bends, route_length` so existing imports keep working; `tests/integration/test_crossing_reduction.py` imports them from there. T030 should now pass.
- [X] T034 [US5] Append `bends: int = 0`, `length: float = 0.0` and `overlaps: int = 0` after `records` in `CrossingSummary` in `src/pyArchimate/view/layout/routing/crossings.py`, and extend `format()`. `EMPTY_SUMMARY` stays as it is.
- [X] T035 [US5] In `src/pyArchimate/view/layout/routing/validation.py`:
  - In `_crossings`, fill the three fields per view with `dataclasses.replace(classify_crossings(...), bends=…, length=…, overlaps=…)`, from the resolved `rep.points` of that view.
  - In `_sum_summaries`, sum the three fields.
  - Update the `crossing_summary` docstring.
  - T031 and T032 should now pass.
- [X] T036 [US5] Extend `specs/022-crossing-aware-ordering/measure_ordering.py` to print bends, length and overlaps for the on and off runs (FR-015). Also time `validate_routing` over the corpus with the metrics, against a run with `route_metrics.route_shape` patched to return zeros, and print the ratio (SC-009: ≤ 1.10). Record the values in the plan Progress section. Add the gate as a test: `test_validation_time_with_metrics` in `tests/integration/test_crossing_ordering.py`, marked `@pytest.mark.slow`, compares `validate_routing` time on the routed corpus with real and zero-patched `route_shape` (same process, best of 3) and asserts a ratio ≤ 1.10.

**Checkpoint**: All five stories are done.

---

## Phase 8: jArchi bridge (FR-012)

**Purpose**: The off switch reaches Archi users. This applies to US2 through the bridge.

- [X] T037 [P] [US2] Write tests in `tests/unit/bridge/test_protocol.py`:
  - `Settings.from_dict({"crossing_ordering": False}).to_layout_config().crossing_ordering is False`.
  - Absent gives `True`.
  - `"no"` and `1` raise `BridgeRequestError` with code `INVALID_SETTING`, message "Invalid setting crossing_ordering: must be true or false", and detail `{"setting": "crossing_ordering"}`.
- [X] T038 [P] [US2] Write a test in `tests/contract/test_bridge_schema.py`: a request with `"settings": {"crossing_ordering": false}` validates against the schema, and one with `"crossing_ordering": "no"` does not.
- [X] T039 [US2] In `src/pyArchimate/bridge/protocol.py`:
  - Add the field `crossing_ordering: bool = True` to `Settings`.
  - Accept the key in `_parse_one`, with a boolean check in `_check_layout_setting` or a dedicated branch.
  - Pass the setting in `to_layout_config`.
  - The protocol version is unchanged.
  - T037 should now pass.
- [X] T040 [US2] Add `"crossing_ordering": {"type": "boolean"}` to `settings.properties` in `specs/021-jarchi-layout-bridge/contracts/bridge-protocol.schema.json`. T038 should now pass.
- [X] T041 [P] [US2] In jArchi:
  - Add `var CROSSING_ORDERING = true;`, with the comment from `contracts/bridge-settings.md`, to `scripts/jarchi/pyarchimate-settings.js`.
  - In `scripts/jarchi/lib/bridge.js`, read it with a default of `true` next to `GRID_SIZE` (around line 397), validate that it is a boolean next to the existing checks (around line 32), and send it as `settings.crossing_ordering` in the layout request (around line 63).
  - Document it in `scripts/jarchi/README.md`.
- [X] T042 [US2] If a test covers the jArchi installer or the settings template (for example `tests/unit/bridge/test_jarchi_install.py` or `tests/unit/bridge/test_build_jarchi_installer.py`), make sure the new setting line survives install and upgrade, and add an assertion.

---

## Phase 8b: Router fix for facing stubs (added during implementation, FR-016)

- [X] T051 [US3] Add `separate_overlapping_ends` in `src/pyArchimate/view/layout/routing/overlapping_ends.py`, called last in `_reduce_crossings` (`src/pyArchimate/view/layout/__init__.py`), with tests in `tests/unit/view/layout/test_overlapping_ends.py` (research R-10).
- [X] T052 [US3] Validate the tutorial with its own `min_segment_gap=10` in `tests/integration/test_tutorial_routing_validation.py` (research R-10).

## Phase 9: Polish & cross-cutting

- [X] T043 [P] Document the new settings, the behaviour, the "views may get worse; total falls" note and the route-shape metrics in `docs/features/layout.rst`.
- [X] T044 [P] Document `crossing_ordering` in `docs/guides/jarchi.rst` and `docs/api/bridge.rst`.
- [X] T045 [P] Update `AI.md` and `README.md` wherever `LayoutConfig` fields or `crossing_summary` output are listed.
- [X] T046 Regenerate the tutorial outputs and images referenced by `docs/tutorial/tutorial.md` if the tutorial layout changed, then check the crossing count quoted there.
- [X] T047 (skipped: not needed, see plan Progress) Optional refinements (R-02): try a median instead of a mean, and an adjacent-swap pass after the sweeps. Keep either only if `measure_ordering.py` shows a lower corpus total and T021 still passes. Record the outcome in the plan Progress section.
- [X] T048 Run the quality gates: `poetry run ruff check .`, `poetry run ruff format --check .`, `poetry run pyright`, `poetry run mypy src`, the full `poetry run pytest` and `poetry run pytest -m slow`, and behave. Check coverage of the new modules: `poetry run pytest tests/unit/view/layout tests/integration/test_crossing_ordering.py --cov=src/pyArchimate/view/layout` then `poetry run coverage report -m --include='*/layout/ordering.py,*/routing/route_metrics.py' --fail-under=100` (constitution II; develop PRs get no CI coverage check). Run `vulture` through pre-commit; `route_bends` and `route_length` are re-exports, so whitelist them if needed.
- [X] T049 Close the spec: tick every SC in `spec.md` with the measured numbers, set **Status** to Implemented, add a post-implementation Constitution re-check to `plan.md`, and comment the final numbers on issue #229. (done; merged in #233)
- [X] T050 Run `pr-preflight` (docs, wiki and diagrams refresh, gates, draft PR to `develop`, CI watch). (done; merged in #233)

---

## Dependencies & Execution Order

- **Setup (T001–T003)** → **Foundational (T004–T007)** → everything else.
- **US2 (T008–T011)** comes before US1, because T011 protects the 019 tests before ordering changes the default layout.
- **US1 (T012–T021)** depends on T007 and T010.
- **US3 (T022–T026)** depends on US1.
- **US4 (T027–T029)** depends on US1 and T002.
- **US5 (T030–T036)** depends only on Foundational. It touches routing validation, not layout, so it can run in parallel with US1 and US3. T036 also needs T002.
- **Bridge (T037–T042)** depends on T006 and can run in parallel with US1, US3 and US5.
- **Polish (T043–T050)** comes after all of the above. T049 needs T029 and T036.

## Parallel Examples

```text
# After Foundational:
T008 (off-switch integration test) ‖ T009 (auto_layout passes=0 unit test)
T012 then T013 (same new file) ‖ T014 (auto_layout test) ‖ T030 (route metrics tests) ‖ T037 (bridge tests) ‖ T038 (schema test)

# After US1:
T022 (test_crossing_ordering.py) ‖ T030-T032 (route metrics, if not done yet)
T043 ‖ T044 ‖ T045 (docs)
```

## Implementation Strategy

1. **MVP = Setup + Foundational + US2 + US1** (T001–T021). The −15 % gate is reached, the off switch has been verified, and the 019 tests are isolated.
2. Add **US3** (T022–T026) before anything is merged. P1 is incomplete without the guarantees from features 018 and 019.
3. Add **US4** (report) and the **bridge** setting. These are small and user-visible.
4. Add **US5** (metrics). It is independent and could ship in a follow-up PR if the first PR gets too big, but it is in scope for 022 by clarification Q2.
5. Finish with **Polish**, one PR to `develop` via `pr-preflight`.
