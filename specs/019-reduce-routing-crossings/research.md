# Research: Reduce Connection Crossings in Auto-Routing (019)

All numbers come from probes run on 2026-12-03 against develop `78bc9c1`, using the feature-018 acceptance corpus (`tests/integration/routing_corpus.py`). Each probe runs the whole corpus in about 25–35 s.

## R-1 — Most crossings are forced by node positions

**Finding**: drawn as straight lines between node centres, the same views already cross 5 023 times (route-only) and 4 470 times (layout + route), against 6 158 and 5 552 once routed. The 5 ecommerce views: 139 / 202 straight-line against 271 / 298 routed. Tutorial: 2 against 14.

**Decision**: gate on *excess crossings* (routed − straight-line reference). SC-001 was redefined with the user on 2026-12-03. Baseline excess: 1 135 / 1 082, so the targets are ≤ 567 / ≤ 541. *Re-measured on the committed ecommerce fixture (T004): 1 077 / 1 072, so ≤ 538 / ≤ 536.*

**Rationale**: with nodes fixed on random graphs, total crossings cannot fall far below the straight-line reference. The excess is the part that routing controls.

**Alternatives rejected**: a 50 % cut in the total (infeasible without moving nodes); separate gates for the random and ecommerce views (the user chose the excess gate).

## R-2 — Anchor ordering on an edge fan (pre-routing)

**Finding**: `_precompute_spread_anchors` (`view/layout/__init__.py:725`) places the members of a `(node, edge)` group in connection-list order. A probe that sorts members by the far node's centre along the edge axis (`cy` for left/right edges, `cx` for top/bottom) cut near-edge crossings from 111 to 48 (route-only) and from 129 to 90 (layout + route). Total crossings fell 4–6 % and double-crossing pairs barely changed. Runtime did not change.

**Decision**: add a deterministic order key computed per member:
1. the far point is the far node centre;
2. the primary key is the far point's coordinate along the edge axis;
3. ties are broken by the perpendicular distance (nearest first, so the bundle nests), then by connection uuid.

This applies on both the source and the target side. It is computed once and reused by `_route_pass`, `_reroute_defective` and the node-move fallback, which all call `_precompute_spread_anchors`.

**Rationale**: cheap, deterministic, and it covers the common case. It cannot see the route's actual first turn, which A* decides later. That remaining part is handled by R-3.

**Alternatives rejected**: angle-around-node ordering (same order for single-edge fans, more code); barycenter ordering over several iterations (Sugiyama-style; needs routes that A* has not produced yet).

## R-3 — Post-routing edge-fan untangling (the user's "swap first bend points" idea)

**Finding**: after routing, a fan of k routes leaving one edge has two coordinate sets:
- k anchor positions along the edge;
- k first-turn coordinates, i.e. where each route's perpendicular stub ends and the route turns.

A route turning toward one side crosses every sibling that sits further toward that side and turns later. Both crossings within the fan and twists in the corridor come from a bad pairing between these two sets.

**Decision**: add a new stage, `untangle_edge_fans`, after the generalized double-crossing resolution and before `_finalize_route`. For each `(node, edge)` fan with k ≥ 2 terminal runs:
1. Classify each route by its turn direction after the stub: toward the low end of the edge (−), straight on (0) or toward the high end (+).
2. Target order along the edge: − group first, then 0, then +. Within the − group, the route that turns first sits at the low end. Within the + group, the route that turns first sits at the high end. Both groups are nested, so no two routes cross inside the fan.
3. Keep both sets of values and permute them: give anchor positions to routes in target order, and give first-turn coordinates so that the nesting holds. For the next parallel segments in the shared corridor, swap their normal coordinates the same way, which reverses their order (the user's example).
4. Rebuild only the terminal part of each route (anchor → stub → first turn → next corner), then check it with the R-5 guard. A fan's permutation is applied all at once or not at all.

**Rationale**: the anchor and turn coordinates are only permuted, so the edge range (018 FR-003) and the corridor spacing are kept by construction. The work is local, so it is fast.

**Alternatives rejected**: re-routing the whole fan with A* (slow, nondeterministic interaction with other routes); moving anchors only (leaves crossings in the corridor).

## R-4 — Generalized double-crossing resolution

**Finding**: `resolve_double_crossings` (`routing/segment_separation.py:946`) only swaps one pair of interior parallel segments that overlap in range and are ≤ 80 px apart (`_MAX_SWAP_DISTANCE`). It misses three cases:
- the two crossings lie on different, non-parallel segment pairs;
- the parallel segments are farther apart;
- the fix needs a swap that touches a terminal segment.

There are 439 / 352 double-crossing pairs in the baseline.

**Decision**: three steps, tried in order for each tangled pair, each checked by the R-5 guard:
1. **Swap**: keep the existing swap but drop the distance cap. The swap is accepted when the moved segment stays clear of nodes and the gap rule; the guard enforces that, not a fixed distance.
2. **Multi-segment swap**: exchange the normal coordinates of a run of consecutive parallel segments (up to 3) between the two routes, for crossings that sit on different segments.
3. **Targeted re-route**: re-route one connection of the pair with A*, with only the partner's cells marked at a high penalty. The cheaper result that passes the guard wins. Ties go to the connection with the higher index, for determinism.

The avoidability rule (R-6) decides which pairs to try. Pairs whose loop encloses a node are skipped and reported as unavoidable.

**Rationale**: steps 1–2 reuse code that already works. Step 3 covers the topologically different cases.

**Alternatives rejected**: exchanging sub-paths between the two crossings (the routes would then touch at the corner points and need a separate nudge stage; too fragile); raising the A* crossing penalty everywhere (the probe at 10 and 30 made things worse; see R-7).

**Outcome (implementation, 2026-12-03)**: steps 1–2 are implemented as a post-finalize stage
(`routing/double_crossings.py`). Step 3 (targeted re-route) was tried and dropped: the 10 px A*
grid cannot keep the new path a full gap from its neighbours, so most re-routed paths failed
the guard (gap, length, post-turn) or still crossed the partner twice; gain 1 pair per pipeline
for +4 s of corpus routing time.

## R-5 — Acceptance guard (one function for every crossing-reduction change)

**Decision**: one `CrossingGuard` checks every candidate change (R-3, R-4) against a reference snapshot. The snapshot holds the routes as they are when crossing reduction starts. A candidate is accepted only if:
- every segment is orthogonal (`_has_diagonal`), with no U-turn, no self-crossing, no hairpin (`_route_is_clean`, `_hairpin_at`);
- no node contact except the route's own end nodes (`RectGrid` / `_segment_touches_rect`);
- no parallel segment closer than `min_segment_gap` to another route (`_too_close_to_others` / `_seg_pair_close`), and no new post-turn segment shorter than `min_turn_segment` (FR-009a);
- endpoints stay in the edge range: true by construction for R-3; checked for R-4 step 3;
- length ≤ 1.10 × the snapshot length and bends ≤ snapshot bends + 1 (FR-007);
- net crossings strictly decrease, counted locally through `SegmentGrid`.

**Rationale**: a single choke point makes the "keep what 018 achieved" requirement (FR-009) enforceable and testable.

## R-6 — Avoidability rule and crossing metrics

**Decision**: a new module `routing/crossings.py`, written as pure functions:
- `crossing_points` (moved here from `segment_separation._crossing_points`, which keeps a shim for compatibility);
- `straight_line_reference(boxes, pairs)`;
- `classify_crossings(routes, ends, boxes) -> CrossingSummary`.

Enclosed-loop test:
1. For two consecutive crossings X and Y of a pair, build the closed orthogonal polygon A[X→Y] + B[Y→X].
2. For a near-edge crossing, build the polygon A[anchor→X] + B[X→anchor] + the edge piece between the two anchors.
3. A node counts as enclosed when its centre or any corner is inside the polygon (even-odd rule), or any polygon edge strictly crosses the node's interior.
4. The two routes' own end nodes are excluded.

`validate_routing` adds the summary to `RoutingReport` (FR-008). It works for every input: View, `.archimate`, `.xml`, `.svg`.

## R-7 — Why the A* crossing penalty is ineffective

**Finding**: `ObstacleMap._expand_neighbour` adds `crossing_penalty × res` for every routed cell entered. It does not tell a perpendicular crossing apart from running alongside, and it only applies in the conflict re-route passes (node crossings and double crossings). A penalty of 10 or 30 produced more double-crossing pairs (469 / 501).

**Decision**: leave the global A* cost unchanged, which also keeps the router fast and identical when the feature is off. Use the penalty only in R-4 step 3, with a map that marks just the partner route.

## R-8 — Feature switch and identical-output guarantee

**Decision**: add `RoutingConfig.reduce_crossings: bool = True`. When False, the R-2 order key is skipped (connection-list order, as today) and the R-3 stage and the R-4 extensions are skipped. `resolve_double_crossings` then runs with its 018 behaviour: 80 px cap, single swap.

**Verification**: before any code changes, record a fingerprint of the corpus routes from `78bc9c1`: a SHA-256 of the rounded bend points per (case, pipeline). Store it in `tests/integration/data/routing_baseline_019.json`. A test asserts that `reduce_crossings=False` reproduces it exactly (SC-009).

## R-9 — Performance

**Finding**: the baseline corpus takes about 34 s with validation, and the tutorial routes in under 200 ms (018 SC-003).

**Decision**: budget per stage: R-3 is O(Σ k log k) per fan. R-4 is limited by the existing untangle budget, `max(200, 4 × routes)`, and step 3 uses at most one targeted A* per pair with `budget_scale=1`. The timing check runs in the corpus test as in 018 (corpus +25 % maximum, tutorial ≤ 200 ms).
