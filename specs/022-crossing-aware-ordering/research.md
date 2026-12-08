# Research: Crossing-Aware Node Ordering in Auto-Layout (022)

Inputs: spec.md (clarified 2026-12-08), issue #229 and its probe comment, the probe script
(`probe_229.py`, monkeypatched `assign_grid_cells`), the 019 measurement script
`specs/019-reduce-routing-crossings/baseline_crossings.py`.

## R-01 Where the ordering runs

- **Decision**: In `assign_grid_cells` (`src/pyArchimate/view/layout/layout_engine.py`), through two
  new optional parameters `edges` and `passes`. The ordering logic itself lives in a new module
  `src/pyArchimate/view/layout/ordering.py`. `auto_layout` builds the edge list from `view.conns`
  (same `_source`/`_target` reading it already does for node degrees) and passes
  `passes=config.ordering_passes if config.crossing_ordering else 0`.
- **Rationale**: `assign_grid_cells` is the single place that turns bands into cells; with
  `passes=0` (the default of the function) it runs exactly today's code path, which gives the
  off-switch identity (FR-006) for free. A separate module keeps `layout_engine.py` small and lets
  the ordering be unit-tested without a view.
- **Alternatives**: Reorder `active_nodes` in `auto_layout` before the call — rejected: wrapped
  bands need the fill-order transform (R-04) that depends on `max_cols` and the placement loop.
  Reuse `HierarchicalLayout._minimize_crossings` — rejected: single pass, its own layering, not
  wired to the grid bands.

## R-02 Ordering method

- **Decision**: Barycenter sweeps, as in the probe. Each pass reorders every band by the mean
  main-axis cell coordinate (x in vertical direction, y in horizontal) of the node's neighbours
  in the current placement; ties and nodes without placed neighbours keep their own coordinate,
  then their index (stable). After each pass the whole placement is re-run and scored (R-03). The
  best-scoring placement wins; the input order is candidate 0 and wins ties (FR-002). Default
  8 passes (probe: 3 → −14 %, 8 → −22 %, 20 → −24 % total but excess 676).
- **Neighbour set**: all neighbours in any band, including the same band (the probe did so and
  measured the −22 %). The spec edge case "same-band connections do not pull" is met in effect:
  a same-band neighbour pulls toward its own current position, which the score then judges. To
  keep the spec and code aligned, the implementation excludes same-band neighbours from the
  barycenter only if the corpus result is at least as good; otherwise the spec edge case is
  amended. Decided during implementation (task T0xx), measured with the 022 script.
- **Early stop**: stop when a pass yields the same order as the previous one (converged); saves
  time on small views and does not change the result.
- **Refinements** (median instead of mean, adjacent-swap pass): optional experiments, kept only if
  the corpus total improves and time stays within budget. Not required by any gate.
- **Alternatives**: Sugiyama with dummy nodes for long edges — rejected: layout has no layers per
  edge length, bands are fixed by ArchiMate type; cost in days with unclear gain on top of the probe.

## R-03 Order score and its cost

- **Decision**: Score = straight-line crossings between node-centre cells, pairs sharing a node
  ignored — the same definition as the 019 straight-line reference. Reuse
  `routing.crossings._proper_intersection` (and the `straight_line_reference` semantics) instead
  of the probe's own `orient` code (DRY).
- **Cost measured** (2026-12-08): one score of 1 000 edges on a 500-node grid with
  `straight_line_reference` = 0.21 s. With 1 + 8 evaluations ≈ 1.9 s, against the existing
  "auto_layout of 500 nodes < 2 s" budget (its test has no connections today). Too close.
- **Decision (cost)**: score with a sweep over the band-stacking axis: sort segments by their
  min coordinate on that axis, compare only pairs whose ranges overlap on both axes, and abort a
  candidate's count as soon as it exceeds the best score so far (branch and bound — it only ever
  skips losing candidates, so the result is identical). Gate: 500 nodes / 1 000 connections
  `auto_layout` < 2 s (new test next to `test_500_nodes_completes_under_2s`).
- **Fallback if the gate is still missed**: cap the work by edge count (fewer passes above a
  documented threshold). Recorded in the plan's Complexity Tracking if used.
- **Alternatives**: Score only edges touching reordered bands — rejected: every pass reorders all
  bands. Score on routed crossings — rejected by clarification Q1 (no routing pass).

## R-04 Wrapped bands (more nodes than `max_cols`)

- **Decision**: Column-major fill transform from the probe (`_fill_order`): for a band of `k > m`
  nodes (`m = max_cols`), rank `i` is put at row `i % rows`, column `i // rows`, then read back
  row-major for placement. Rank therefore follows the main axis across wrapped rows (FR-004). The
  same transform works for horizontal direction, where placement is column-major with
  `max_rows = max_cols` (symmetry checked by hand: rank `i` lands on row `i // rows`).
- **High-degree padding** (feature 011, RQ-06) can shift a node by one cell; the transform is a
  heuristic, the score decides.

## R-05 Settings and validation

- **Decision**: `LayoutConfig.crossing_ordering: bool = True`, `LayoutConfig.ordering_passes: int = 8`,
  validated in `__post_init__`: `crossing_ordering` must be a bool; `ordering_passes` an int (not
  bool) in `[1, 50]`, error message names the field and the range (constitution III).
- **Naming**: `crossing_ordering` rather than `reduce_crossings` so the bridge's top-level layout
  setting is not confused with `settings.routing.reduce_crossings`.
- **Alternatives**: a single `ordering_passes` with 0 = off — rejected: a boolean switch is clearer
  and mirrors `RoutingConfig.reduce_crossings`.

## R-06 jArchi bridge

- **Decision**: Accept `crossing_ordering` (boolean) as an optional top-level layout setting in
  `Settings` (`bridge/protocol.py`): add to `_LAYOUT_SETTINGS` handling with a boolean check (the
  current check accepts only numbers and `layer_direction`), pass it in `to_layout_config`.
  Update `specs/021-jarchi-layout-bridge/contracts/bridge-protocol.schema.json` (additive
  property) and its contract test. Protocol version stays 1. jArchi: new
  `var CROSSING_ORDERING = true;` in `pyarchimate-settings.js`, sent by the Auto-Layout script.
  `ordering_passes` is not exposed (advanced, YAGNI).

## R-07 Route-shape metrics (clarification Q2)

- **Decision**: Add `bends: int = 0`, `length: float = 0.0`, `overlaps: int = 0` to
  `CrossingSummary` **after** `records`, with defaults, so positional construction
  (`EMPTY_SUMMARY = CrossingSummary(0, …, ())`) keeps working. `format()` appends
  `| bends=… length=… overlaps=…`; `_sum_summaries` sums them.
- **Computation**: new module `routing/route_metrics.py` with `route_shape(routes) -> (bends,
  length, overlaps)`. Bends and length reuse the definitions of `crossing_guard.route_bends` /
  `route_length` (moved into `route_metrics` and re-exported from `crossing_guard`, so the 019
  imports keep working). Overlaps = `len(segment_separation.detect_collinear_overlaps(points))`,
  the same "exact collinear overlaps" count quoted in the 019 plan (316 → ~155).
- **Wiring**: `validation._crossings` fills the three fields per view with `dataclasses.replace`
  on the `classify_crossings` result. Computing them in `crossings.py` is not possible:
  `segment_separation` imports `crossings` (circular import).
- **Length unit**: Manhattan length of the resolved points; equals Euclidean for orthogonal routes.
  SVG inputs with diagonal segments are already reported as violations; their length is still
  Manhattan (documented).
- **Cost**: bucketed overlap detection and linear bends/length; SC-009 (validation ≤ +10 %) checked
  on the corpus by the 022 script.

## R-08 Measurement and existing tests

- **Decision**: New `specs/022-crossing-aware-ordering/measure_ordering.py`, reusing
  `baseline_crossings.corpus_cases` / `measure_case` / `measure_tutorial` via importlib (as the
  probe did). Runs layout + route with the ordering on and off, prints totals for every
  `CrossingSummary` field incl. the 3 new metrics, feature-018 violations, routing time, and per
  view better / equal / worse (FR-011, FR-015, SC-007, SC-008).
- **Existing tests pinned to today's layout**: `tests/integration/test_crossing_reduction.py`
  (019 off-switch fingerprint under layout + route, frozen at `78bc9c1`) and
  `scripts/routing_fingerprint.py` call `auto_layout(view, LayoutConfig())`. They test routing,
  so they pass `LayoutConfig(crossing_ordering=False)` to keep comparing like with like. Their
  thresholds against the 019 baseline still hold with ordering on, which a new 022 integration
  test checks separately.
- **New gate tests** (`tests/integration/test_crossing_ordering.py`): SC-001 (total ≤ 4 216),
  SC-002 (straight-line ≤ 3 770), SC-003 (0 violations incl. round-trip, reusing
  `routing_corpus.py`), SC-005 (off = baseline positions: a node-position fingerprint frozen
  from develop `c080dc2` in `tests/integration/data/layout_baseline_022.json`), SC-006 (tutorial
  ≤ 10). Time gates (SC-004) are `@pytest.mark.slow`.

## R-09 Documentation

- `docs/features/layout.rst` (new settings, behaviour, metrics), `docs/guides/jarchi.rst` and
  `docs/api/bridge.rst` (new setting), `scripts/jarchi/README.md`, `AI.md` and `README.md` where
  `LayoutConfig` is listed, CHANGELOG via commitizen. `pr-preflight` refreshes wiki/diagrams.
