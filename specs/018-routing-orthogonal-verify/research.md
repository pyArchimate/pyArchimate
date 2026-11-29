# Research: Strict Orthogonal Routing Verification (018)

The evidence comes from a scratch verifier and instrumented runs of `examples/tutorial_auto_layout_routing.py` on 2026-11-29. The scratch verifier becomes the basis of `validate_routing`, described in [contracts/validate_routing.md](./contracts/validate_routing.md).

## R-1 — Why 3 connections are skipped (RC-1)

- **Evidence**: The anchors of the failing connections are on free cells (`is_blocked` returns False for all 6 points). Raising the budget from `36×`/`20×` to `1000×` manhattan routes 20/20, but takes 345 ms against 112 ms.
- **Cause**: `obstacle_map.py:226` pushes `(f, g, cell, dir)`. Ties on `f` pop the smaller `g` first, so A\* behaves like BFS inside the Manhattan rectangle: about 81×45 cells × 3 direction states, roughly 11k states, which is more than the budget of about 4.5k (`obstacle_map.py:276-278`).
- **Decision**: Break ties on **larger g**: use the heap key `(f, -g, …)` and keep `g` in the entry for the stale check. If benchmarks still exceed the budget, size the budget from the **bounding-box area** (`w_cells × h_cells × 3 + margin`) instead of Manhattan length.
- **Rationale**: This is the standard A\* tie-break for grids. It explores close to O(path length) on open corridors and keeps the 200 ms target (constitution IV).
- **Alternatives rejected**: A larger budget alone (it measured 345 ms, which violates IV). JPS / visibility graph (too large a rewrite for this scope).

## R-2 — Diagonals introduced after routing (RC-2)

- **Evidence**: Stage tracing shows 0 diagonals before and after `_multi_pass_route` and after `_post_process_waypoints`. `_enforce_min_turn_segment` (`segment_separation.py:252`) then adds 7 diagonals by moving a single point. Example: `(410,80)` becomes `(373,80)` while the next point `(410,83)` stays. `_snap_near_orthogonal_segments` repairs 5 of them, and 2 survive in the final output.
- **Decision**: When `_enforce_min_turn_segment` lengthens a short segment, it MUST move both ends of the adjacent perpendicular segment together, so the shift is applied to the whole segment. If shifting would push a segment into a node or onto the anchor stub, collapse the short jog instead: remove the two points and merge the neighbours when they become collinear.
- **Guard**: Add a debug-time `assert_orthogonal(wps)` invariant after each post-processing stage, enabled in tests through `RoutingConfig(strict_invariants=True)`.

## R-3 — Fallback for truly unroutable connections (RC-3)

- **Decision**: Replace "keep existing waypoints" with `_orthogonal_fallback(src_anchor, tgt_anchor, src_edge, tgt_edge, hull)`. It builds a Z/L/U route through the outer corridor, outside the union bounding box of all nodes plus `min_segment_gap`. This route is always orthogonal and always inside the configured edge range `[p, 1-p]`. The warning is kept.
- **Rationale**: FR-004 means an orthogonality guarantee has to hold even when routing fails.

## R-4 — Archi rendering of off-centre anchors (RC-4)

- **Fact**: Archi `.archimate` stores only bendpoints. Endpoints come from the connection anchor. Archi's default anchor (GEF `ChopboxAnchor`) aims the line at the node centre, so a stub that leaves at y = 52 from a node centred at y = 67.5 renders slightly diagonal. Verifier result: 2/20 orthogonal under Chopbox semantics.
- **Decision**: For each routed connection, emit the exact on-edge anchor point as the first and last bendpoint. A Chopbox ray from the centre through a point on the border intersects the border at that same point, so Archi draws a zero-length chop segment followed by an orthogonal stub.
- **Risk / verify**: The arrowhead direction must come from the last non-zero segment. This needs a manual check in Archi (task in the P3 story). The `.xml` exchange format behaves the same way in consuming tools.
- **Rounding**: `archiWriter.py:231` uses `round(bp.x - conn_source.cx)` with `.5` centres, and Python's banker's rounding gives ±0.5 px drift. Snap anchors to integer pixels before writing, so `bp - c` is an exact `.5`, and round away from the node interior.
- **Alternative rejected**: Forcing every stub through the edge centre. It removes endpoint spreading (FR-017 of feature 013) and causes overlaps.

## R-5 — Verification semantics

- **Decision**: `validate_routing` checks two anchor models.
  - `projection` (default): the endpoint is the perpendicular drop of the adjacent bendpoint onto the facing edge. This matches the SVG exporter and the intent of `auto_route`.
  - `chopbox`: models Archi rendering.
- SVG check: the polyline end is extended by the marker length (8 px, from `svg_export.py` `_offset_points_for_markers`) before matching it to an edge. Tolerance is 0.5 px for orthogonality and 1 px for on-edge matching. The fraction range is `[p, 1-p]` with `p = max(corner_clearance_pct, 0.05)` (clarification 2026-11-29).
- Matching an endpoint to a node in SVG uses the nearest edge. In model files it uses the connection's `source` and `target`.

## R-6 — Test strictness (RC-5)

- **Decision**: Remove the allowances in `tests/integration/test_tutorial_svg_requirements.py`: `<= 9` skipped, `num_skipped*6` diagonals, `num_skipped*4` corner violations. Replace them with `== 0` assertions and add `validate_routing` assertions on the `.archimate`, `.xml` and `.svg` round-trip outputs.

## R-7: Conflicting feature-013 quality rules (added 2026-11-29)

- **Decision**: SC-008 (minimum gap) wins over SC-012 (minimum post-turn length). The router first tries forward extension, then backward shifts of +0, +20 and +40 px, and skips any shift that crosses a node or crowds another route. Label crossings are not routed around yet.
- **Evidence**: in the tutorial, the two remaining short segments (7 px and 31.5 px) could only be lengthened by running 2 px from another route.
- **Alternatives rejected**: label-aware A\* costs (deferred: larger scope than feature 018); relaxing SC-008 (it would bring back the overlaps feature 013 removed).

## R-8: Final outcome (added 2026-11-29)

- **A\***: tie-break on larger g **plus** an admissible turn term in the heuristic (`_heuristic` / `_min_turns`). The tie-break alone gave no gain (4537 visited states), because the unmodelled turn penalty kept every 0- or 1-turn state below the goal's f. An area-based budget was not needed. Blocked goal cells now fail at once.
- **Fallback chain**: A\* → A\* with clearance 0 (anchors pulled back to one cell plus 3 px from their edge) → outer-corridor route. On the corpus the relaxed retry rescues nearly all blocked anchors; the geometric route is used only on hand-drawn layouts (12 connections in the ecommerce route-only runs).
- **Timings**:
  - Tutorial `auto_route`: ~88 ms.
  - Corpus (110 runs): median 141 ms, p90 265 ms, max 770 ms.
  - 500-node / 1000-connection benchmark: ~9.5 s.
  - See plan.md Complexity Tracking.
- **Lossless round-trip**: final routes are snapped to exactly orthogonal whole pixels, and `archiWriter` rounds .5 offsets away from the node centre.

## R-4 (revised after T038, 2026-11-29): Archi's real anchor

- **Finding**: In Archi, most line starts and some line ends were drawn to the node centre or a corner.
- **Archi source**: `AbstractConnectedEditPart.getSourceConnectionAnchor` returns `new OrthogonalAnchor(...)` when `IPreferenceConstants.USE_ORTHOGONAL_ANCHOR` ("orthogonalAnchor") is set, and `PreferenceInitializer` sets it `true` by default. `OrthogonalAnchor` uses draw2d half-open boxes (`x <= rx < right`):
  - a reference outside the node and within its span → perpendicular projection;
  - a diagonal reference → corner;
  - a reference on the left/top border or inside the node → edge/corner snap.
- **Bendpoint offsets**: they are draw2d `RelativeBendpoint` offsets from `getReferencePoint()` = `Rectangle.getCenter()` = `x + w/2` with **integer** division.
- **Decision (supersedes the border-point decision)**:
  - Keep the anchor stub point (`node_clearance + resolution + 3` px outside the edge, within its span) as the first/last bendpoint, snapped to whole pixels.
  - The writer and reader measure offsets from the integer centre (`Node.archi_reference_point`), so whole-pixel routes round-trip exactly.
  - The gate is `anchor_model="orthogonal"`. `chopbox` remains available but is not gated: chopbox and orthogonal anchors cannot both render off-centre stubs straight.
