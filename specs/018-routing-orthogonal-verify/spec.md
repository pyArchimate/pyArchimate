# Feature Specification: Strict Orthogonal Routing Verification

**Feature Branch**: `018-routing-orthogonal-verify`
**Created**: 2026-11-29
**Status**: Implemented (shipped in v2.3.0)
**Input**: "Using `examples/tutorial_auto_layout_routing.py`, deeply verify in both `examples/tutorial_result.archimate` and `examples/tutorial_03_after_routing.svg` that all connections are orthogonal and start/end in the 5%–95% of the length of any edge of any elements they are connected to."

## Baseline Findings (2026-11-29, verifier run on committed + freshly regenerated outputs)

| Artifact | Interpretation | Pass (before) | Pass (after, 2026-11-29) | Fail (before) |
|---|---|---|---|---|
| `tutorial_03_after_routing.svg` | rendered polylines | 17/20 | 20/20 | 3 diagonal (Fulfilment→Order Manager, Invoice Service→Billing Engine, Order DB→DB Server); committed SVG also has their ends at 96.5–96.7 % of the edge |
| `tutorial_result.archimate` / `.xml` | perpendicular-projection anchors (what the router intends) | 17/20 | 20/20 / 20/20 | same 3, which have 0 bendpoints, so they are drawn as straight centre-to-centre lines |
| `tutorial_result.archimate` / `.xml` | Archi native ChopboxAnchor (anchor aims at the node centre) | 2/20 | 20/20 / 20/20 | 18 connections have a diagonal first or last stub, because spread anchors are not aligned with the node centre |
| Acceptance corpus (FR-010) | 55 views × 2 pipelines × 2 anchor models, in memory + `.archimate`/`.xml` round-trip | – | 110/110 cases | default config previously skipped every connection on random views (RC-6) |

Root causes:

1. **RC-1 — A\* budget exhaustion**: `ObstacleMap.find_corridor` stops after `max(1000, 36 × manhattan)` visited states. Long connections that cross a band have many equal-cost paths, and A\* sorts ties by smaller `g`, so it searches most of the bounding rectangle and runs out of budget. Anchors are *not* blocked. When the budget is lifted, all 20 route (345 ms against 112 ms).
2. **RC-2 — Post-processing breaks orthogonality**: with RC-1 lifted, 2 connections pick up a diagonal interior segment (`(730,610)->(1200,590)`, `(1232,560)->(1230,990)`). A separation step moves one end of a segment without moving the other.
3. **RC-3 — Silent fallback**: on a skip, `_route_one_connection` keeps the existing waypoints (none here), so the output contains a diagonal. This is reported only as a warning.
4. **RC-4 — Archi anchor semantics**: the `.archimate` format stores only bendpoints, and Archi computes endpoints with a ChopboxAnchor aimed at the node centre. Off-centre spread anchors therefore render as slightly diagonal stubs in Archi, even though the SVG shows them orthogonal.
5. **RC-5 — Permissive tests**: `tests/integration/test_tutorial_svg_requirements.py` allows ≤ 9 skipped connections, ≤ 6 diagonals per skip and ≤ 4 corner violations per skip, so these defects pass CI.

## Clarifications

### Session 2026-11-29

- Q: Should `.archimate` orthogonality be judged under Archi's native ChopboxAnchor rendering? → A: Yes. It is a hard gate: 20/20 under both the projection and the chopbox anchor models, and Archi fidelity is raised to P1.
- Correction (T038 manual check, 2026-11-29): Archi does NOT use ChopboxAnchor by default. Its default is `OrthogonalAnchor` (preference `orthogonalAnchor`, default true), which projects the first/last bendpoint perpendicularly when it lies outside the node within its span. A bendpoint on the left/top border counts as *inside* and snaps the line end to a corner or the centre; that is the defect seen in Archi. The hard gate is therefore `anchor_model=\"orthogonal\"` (a port of Archi's code). `chopbox` is report-only, for users who disable orthogonal anchors.
- Q: What should `auto_route` do when a connection is truly unroutable? → A: Use an orthogonal fallback route through the outer corridor (outside the union bounding box of all nodes) and record a warning. `LayoutResult.success` stays True and no exception is raised.
- Q: Where does the edge-fraction range come from? → A: From the routing config: `p = max(corner_clearance_pct, 0.05)` and the range is `[p, 1 − p]`, ends included. It can never be wider than 5 %–95 %.
- Q: What must pass the checks besides the tutorial? → A: The tutorial, plus 50 seeded random layered views, plus every view of `examples/ecommerce.archimate`. All must pass with zero violations.
- Q: For the ecommerce and random views, re-arrange the nodes first or keep the current positions? → A: Test both pipelines: (1) `auto_route` alone on the current positions, and (2) `auto_layout` followed by `auto_route`. Both must pass, with `allow_node_move=False`.

## User Scenarios & Testing

### User Story 1 — Every routed connection is strictly orthogonal (P1)

A modeller runs `auto_route` and gets only horizontal and vertical segments in the SVG and in the saved model.

**Acceptance**:
1. **Given** the tutorial model, **When** `auto_route` runs with the tutorial config, **Then** 0 connections are skipped and 0 segments are diagonal (tolerance 0.5 px) in SVG, `.archimate` and `.xml`.
2. **Given** a connection that truly cannot be routed, **When** `auto_route` runs, **Then** it falls back to a deterministic orthogonal route (Z/L/U-shape around the bounding hull) instead of keeping a diagonal, and records a warning.

### User Story 2 — Endpoints sit within the configured edge range (P1)

**Acceptance**:
1. **Given** any routed connection, **When** its first and last points are projected onto the source and target nodes, **Then** each lies on one edge at a fractional position inside the configured edge range of FR-003 (never wider than [0.05, 0.95]) of that edge's length.
2. The arrow-marker offset applied in SVG is accounted for (the line end is extended by the marker length before the check).

### User Story 3 — Reusable verifier (P2)

A developer calls `validate_routing(view)` (or the CLI script) on any view, `.archimate`, `.xml` or `.svg` and gets a per-connection report.

### User Story 4 — Archi-faithful rendering (P1)

Opening `tutorial_result.archimate` in Archi shows orthogonal stubs. Every routed connection emits its exact on-edge anchor point as its first and last bendpoint (research R-4).

**Acceptance**:
1. **Given** the regenerated `tutorial_result.archimate`, **When** it is validated with `anchor_model="orthogonal"`, **Then** 20/20 connections have no diagonal segment and every endpoint is inside the configured edge range (tutorial: [0.20, 0.80]).
2. **Given** the same file opened in Archi, **When** the view is inspected, **Then** every stub is horizontal or vertical and each arrowhead points into its target edge (manual check).

### Edge Cases

- Connection with zero bendpoints between aligned nodes: valid only if centre-to-centre is axis-aligned and the crossing point is inside the configured edge range.
- Nested nodes: use absolute bounds (sum of parent offsets).
- Self-connections and node-to-connection (junction / relationship-on-relationship) targets are out of scope for the edge-range rule and are reported as `skipped`.
- Nested nodes (the ecommerce view "Checkout Journey — Layered Overview" has 4 groups containing 22 nested nodes): an ancestor group MUST NOT count as an obstacle for connections that start or end at its descendants. Endpoints are checked against the child's absolute bounds.
- **Known limitations (decided 2026-11-29, option B)**: in dense layouts the feature-013 quality rules can conflict with each other.
  - SC-008 (a 20 px gap between parallel routes) outranks SC-012 (post-turn segments of at least 40 px). A short post-turn segment is acceptable only when forward extension would move the target anchor and every backward shift (+0, +20 or +40 px) crosses a node or comes within 20 px of another route. The tutorial test verifies this independently and allows at most 2 such segments.
  - Routing is not label-aware, so one segment crossing another connection's label is accepted in the tutorial fixture.
  - Neither exception relaxes FR-001 to FR-004: every route stays orthogonal and every endpoint stays inside the edge range.
- Half-pixel drift: `.archimate` stores integer offsets relative to centres at `.5`, while `.xml` rounds absolute coordinates.

## Requirements

- **FR-001**: `auto_route` MUST route 100 % of the tutorial connections (no budget skips).
- **FR-002**: Every segment of every routed connection MUST be axis-aligned (|dx| ≤ 0.5 or |dy| ≤ 0.5) after all post-processing.
- **FR-003**: First and last points MUST lie on an edge of the source and target node at a fraction in `[p, 1 − p]`, ends included, where `p = max(RoutingConfig.corner_clearance_pct, 0.05)`. Example: the tutorial's `corner_clearance_pct=0.20` gives [0.20, 0.80], and the default 0.10 gives [0.10, 0.90]. A config with `pct < 0.05` still gives [0.05, 0.95].
- **FR-004**: An unroutable connection MUST NOT be emitted with diagonal segments. It uses an orthogonal fallback through the outer corridor (outside the union bounding box of all nodes plus `min_segment_gap`). The fallback endpoints satisfy FR-003, a warning ending in `"; orthogonal fallback applied"` is recorded, `LayoutResult.success` stays True, and no exception is raised.
- **FR-005**: A public `validate_routing` API MUST report orthogonality and edge-fraction violations per connection.
- **FR-006**: The validator MUST handle a `View`, `.archimate`, `.xml` and `.svg`.
- **FR-007**: The tutorial integration tests MUST assert zero violations (remove the tolerance allowances).
- **FR-008**: `auto_route` on the tutorial MUST stay ≤ 200 ms (constitution IV).
- **FR-009**: Routed connections written to `.archimate` and `.xml` MUST render orthogonal under Archi's default `OrthogonalAnchor`. The first and last bendpoints lie strictly outside the source/target node, within its x- or y-span (never on a border, never diagonal), on whole pixels. `.archimate` offsets are measured from Archi's integer reference point `(x + w // 2, y + h // 2)`.
- **FR-010**: The acceptance corpus MUST be (a) the tutorial, (b) 50 random layered views from a fixed seed (8–40 nodes, about 1.3 connections per node, nodes from the Business, Application and Technology layers), and (c) all 5 views of `examples/ecommerce.archimate` (16–58 nodes, 11–32 connections). Every connection in every view MUST satisfy FR-001 to FR-004 and FR-009 under **both** pipelines: (P-route) `auto_route` alone on the existing positions, and (P-layout) `auto_layout` followed by `auto_route`. Both run with `allow_node_move=False`, so node positions are unchanged by routing. In P-route the random views use the generator's scattered positions, which are guaranteed not to overlap and keep at least `2 × min_segment_gap` between nodes.

## Success Criteria

- **SC-001**: The verifier reports 20/20 pass for SVG, for `.archimate` under both projection and orthogonal (Archi default), and for `.xml` under both projection and orthogonal, on the regenerated tutorial outputs.
- **SC-001a**: Re-checked baseline on 2026-11-29: the 17 routed connections already sit within [0.20, 0.80]. Only the 3 unrouted ones fail, at 4.2–96.7 %.
- **SC-002**: 0 `skipped connection` warnings for the tutorial.
- **SC-002a**: 0 violations across the 50 random views and the 5 ecommerce views, under both pipelines (P-route and P-layout) and both anchor models (projection and orthogonal): 55 views × 2 pipelines × 2 models = 220 view checks.
- **SC-003**: `auto_route` wall time on the tutorial is ≤ 200 ms locally.
- **SC-004**: The regenerated `examples/tutorial_*` artifacts are committed and pass the verifier.
