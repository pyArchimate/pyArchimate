# Feature Specification: Strict Orthogonal Routing Verification

**Feature Branch**: `018-routing-orthogonal-verify`
**Created**: 2026-11-29
**Status**: Draft
**Input**: "Using `examples/tutorial_auto_layout_routing.py`, deeply verify in both `examples/tutorial_result.archimate` and `examples/tutorial_03_after_routing.svg` that all connections are orthogonal and start/end in the 5%–95% of the length of any edge of any elements they are connected to."

## Baseline Findings (2026-11-29, verifier run on committed + freshly regenerated outputs)

| Artifact | Interpretation | Pass | Fail |
|---|---|---|---|
| `tutorial_03_after_routing.svg` | rendered polylines | 17/20 | 3 diagonal (Fulfilment→Order Manager, Invoice Service→Billing Engine, Order DB→DB Server); committed SVG also has their ends at 96.5–96.7 % of the edge |
| `tutorial_result.archimate` / `.xml` | perpendicular-projection anchors (what the router intends) | 17/20 | same 3, which have 0 bendpoints, so they are drawn as straight centre-to-centre lines |
| `tutorial_result.archimate` | Archi native ChopboxAnchor (anchor aims at the node centre) | 2/20 | 18 connections have a diagonal first or last stub, because spread anchors are not aligned with the node centre |

Root causes:

1. **RC-1 — A\* budget exhaustion**: `ObstacleMap.find_corridor` stops after `max(1000, 36 × manhattan)` visited states. Long connections that cross a band have many equal-cost paths, and A\* sorts ties by smaller `g`, so it searches most of the bounding rectangle and runs out of budget. Anchors are *not* blocked. When the budget is lifted, all 20 route (345 ms against 112 ms).
2. **RC-2 — Post-processing breaks orthogonality**: with RC-1 lifted, 2 connections pick up a diagonal interior segment (`(730,610)->(1200,590)`, `(1232,560)->(1230,990)`). A separation step moves one end of a segment without moving the other.
3. **RC-3 — Silent fallback**: on a skip, `_route_one_connection` keeps the existing waypoints (none here), so the output contains a diagonal. This is reported only as a warning.
4. **RC-4 — Archi anchor semantics**: the `.archimate` format stores only bendpoints, and Archi computes endpoints with a ChopboxAnchor aimed at the node centre. Off-centre spread anchors therefore render as slightly diagonal stubs in Archi, even though the SVG shows them orthogonal.
5. **RC-5 — Permissive tests**: `tests/integration/test_tutorial_svg_requirements.py` allows ≤ 9 skipped connections, ≤ 6 diagonals per skip and ≤ 4 corner violations per skip, so these defects pass CI.

## User Scenarios & Testing

### User Story 1 — Every routed connection is strictly orthogonal (P1)

A modeller runs `auto_route` and gets only horizontal and vertical segments in the SVG and in the saved model.

**Acceptance**:
1. **Given** the tutorial model, **When** `auto_route` runs with the tutorial config, **Then** 0 connections are skipped and 0 segments are diagonal (tolerance 0.5 px) in SVG, `.archimate` and `.xml`.
2. **Given** a connection that truly cannot be routed, **When** `auto_route` runs, **Then** it falls back to a deterministic orthogonal route (Z/L/U-shape around the bounding hull) instead of keeping a diagonal, and records a warning.

### User Story 2 — Endpoints sit within 5 %–95 % of the attached edge (P1)

**Acceptance**:
1. **Given** any routed connection, **When** its first and last points are projected onto the source and target nodes, **Then** each lies on one edge at a fractional position in [0.05, 0.95] of that edge's length.
2. The arrow-marker offset applied in SVG is accounted for (the line end is extended by the marker length before the check).

### User Story 3 — Reusable verifier (P2)

A developer calls `validate_routing(view)` (or the CLI script) on any view, `.archimate`, `.xml` or `.svg` and gets a per-connection report.

### User Story 4 — Archi-faithful rendering (P3)

Opening `tutorial_result.archimate` in Archi shows orthogonal stubs. This needs either centre-aligned stubs or an extra bendpoint, as decided in research R-4.

### Edge Cases

- Connection with zero bendpoints between aligned nodes: valid only if centre-to-centre is axis-aligned and the crossing point is in 5–95 %.
- Nested nodes: use absolute bounds (sum of parent offsets).
- Self-connections and node-to-connection (junction / relationship-on-relationship) targets are out of scope for the 5–95 % rule and are reported as `skipped`.
- Half-pixel drift: `.archimate` stores integer offsets relative to centres at `.5`, while `.xml` rounds absolute coordinates.

## Requirements

- **FR-001**: `auto_route` MUST route 100 % of the tutorial connections (no budget skips).
- **FR-002**: Every segment of every routed connection MUST be axis-aligned (|dx| ≤ 0.5 or |dy| ≤ 0.5) after all post-processing.
- **FR-003**: First and last points MUST lie on an edge of the source and target node at a fraction in [0.05, 0.95].
- **FR-004**: An unroutable connection MUST NOT be emitted with diagonal segments. It uses an orthogonal fallback and records a warning.
- **FR-005**: A public `validate_routing` API MUST report orthogonality and edge-fraction violations per connection.
- **FR-006**: The validator MUST handle a `View`, `.archimate`, `.xml` and `.svg`.
- **FR-007**: The tutorial integration tests MUST assert zero violations (remove the tolerance allowances).
- **FR-008**: `auto_route` on the tutorial MUST stay ≤ 200 ms (constitution IV).

## Success Criteria

- **SC-001**: The verifier reports 20/20 pass for SVG, `.archimate` (projection) and `.xml` on the regenerated tutorial outputs.
- **SC-002**: 0 `skipped connection` warnings for the tutorial.
- **SC-003**: `auto_route` wall time on the tutorial is ≤ 200 ms locally.
- **SC-004**: The regenerated `examples/tutorial_*` artifacts are committed and pass the verifier.
