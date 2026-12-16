# Feature Specification: Crossing-Aware Node Ordering in Auto-Layout

**Feature Branch**: `022-crossing-aware-ordering`
**Created**: 2026-12-08
**Status**: Implemented (2026-12-08)
**Input**: User description: "issue #229" — *feat(layout): reduce forced crossings with crossing-aware node ordering; routing near its ceiling*. Routing adds only 6–12 % crossings over the straight-line reference; most crossings are forced by where nodes are placed. Auto-layout groups nodes by ArchiMate layer but keeps their input order inside each layer. Order the nodes inside each layer so that connected nodes line up (option A of the issue), with a switch to turn it off. The go/no-go probe (issue comment, 2026-12-08) measured −22 % total crossings for layout + route with 8 passes, 0 feature-018 violations and no time cost.

## Definitions

- **Layer band**: the group of nodes of one ArchiMate layer (business, application, technology, …) that auto-layout places together, one band under the other (vertical direction) or side by side (horizontal direction).
- **Order within a band**: the sequence in which the nodes of one band are placed in its grid cells. Today it is the order in which the nodes come in.
- **Straight-line reference**, **excess crossings**, **double-crossing pair**, **near-edge crossing**: as defined in `specs/019-reduce-routing-crossings/spec.md`.
- **Acceptance corpus**: the feature-019 corpus — 50 seeded random layered views (seed 18), the 5 views of `examples/ecommerce.archimate` and the tutorial — under the **layout + route** pipeline, measured with `specs/019-reduce-routing-crossings/baseline_crossings.py` and the validator metric (`crossing_summary`). Route-only is not affected by this feature (node positions are not moved).

## Baseline (2026-12-08, develop @ `c080dc2`)

Layout + route, 50 random + 5 ecommerce views, 1 595 connections, routing settings `RoutingConfig(allow_node_move=False, reduce_crossings=True)`:

| Metric | develop | Probe, 8 passes |
|---|---|---|
| Total crossings | 4 960 | 3 845 (−22 %) |
| Straight-line reference | 4 436 | 3 366 (−24 %) |
| Excess crossings | 524 | 479 |
| Double-crossing pairs | 247 | 181 |
| Near-edge crossings | 76 | 80 |
| Feature-018 violations | 0 / 1 595 | 0 |
| Corpus routing time | 14.1 s | 12.7 s |

Probe per-view result: 34 views better, 13 equal, 8 worse (worst: random-03 112 → 131, random-35 32 → 41). Ecommerce view 0: 99 → 53, view 1: 61 → 51. Tutorial unchanged at 10 (straight-line reference 2). 3 passes give −14 %, 20 passes −24 % total but excess rises to 676.

## Clarifications

### Session 2026-12-08

- Q: How should views that get worse after routing be handled? → A: Accept them. The order is chosen on straight-line crossings only, with no extra routing pass; the corpus total is the gate, and the views that get worse are reported.
- Q: Are the route-quality metrics of issue #229 step 3 (bends, length, overlaps) in scope? → A: Yes, in feature 022: added to the crossing summary of the routing validation report and measured on the corpus.
- Q: (During implementation) The tutorial goes from 10 to 14 routed crossings with the ordering on, although its straight-line crossings drop from 2 to 1; routing every candidate order shows the input order routes to 10 and the best straight-line order to 14. Keep SC-006 (tutorial ≤ 10)? → A: No. Relax it, consistent with Q1: the tutorial is one of the views that get worse; its numbers are reported and it keeps 0 double-crossing pairs.
- Q: (During implementation) On the new tutorial layout (60 px grid) two facing anchor stubs (right edge of one node, left edge of its neighbour, same height) run 3 px along the same line: an exact overlap that the tutorial test `test_no_overlapping_parallel_segments` forbids. Fix the router, pin the test to the old layout, or opt the tutorial out? → A: Fix the router (FR-016).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Fewer crossings after auto-layout (Priority: P1)

A modeller runs auto-layout (then routing) on a view, from Python or through the jArchi bridge. Inside each ArchiMate layer, nodes that are connected to each other end up roughly above or beside each other, so far fewer connections have to cross. The layer structure (business on top, then application, then technology) is unchanged.

**Why this priority**: This is the whole gain identified in issue #229. Routing cannot remove crossings forced by node positions; only layout can.

**Independent Test**: Lay out and route a view with two layers where the input order makes every connection cross (A1, A2, A3 above B3, B2, B1, with Ai connected to Bi). After layout, the connections do not cross.

**Acceptance Scenarios**:

1. **Given** a two-layer view whose input order forces crossings that a different order within each layer avoids, **When** the view is laid out and routed with default settings, **Then** the straight-line reference and the routed crossings are both lower than with the input order, and each node stays in its own layer band.
2. **Given** the acceptance corpus, **When** every view is laid out and routed with default settings, **Then** total crossings are at least 15 % below the baseline (4 960 → at most 4 216).
3. **Given** a layer band wider than the maximum number of nodes per row (so it wraps onto several rows), **When** it is laid out, **Then** the order still reduces crossings: nodes keep their rank along the main axis of the band across the wrapped rows.
4. **Given** the horizontal layer direction, **When** a view is laid out, **Then** ordering applies along the band in the same way as in the vertical direction.

---

### User Story 2 - Switch it off and get today's layout (Priority: P1)

A modeller who relies on the current placement (for example, input order chosen on purpose, or a test that compares outputs) turns the ordering off in the layout settings and gets exactly the layout produced before this feature.

**Why this priority**: Reordering is a visible behaviour change. A switch keeps existing users and fixtures safe and lets the gain be measured.

**Independent Test**: Lay out each corpus view with the ordering off and compare node positions with the baseline: identical.

**Acceptance Scenarios**:

1. **Given** the ordering switched off, **When** any view is laid out, **Then** every node gets exactly the same position as before this feature.
2. **Given** default settings, **When** a view is laid out, **Then** the ordering is on.
3. **Given** an invalid number of ordering passes, **When** the layout settings are created, **Then** they are rejected with a clear error message.

---

### User Story 3 - Nothing achieved so far is lost (Priority: P1)

All feature-018 and feature-019 guarantees still hold after reordering: every connection routed, strictly orthogonal, endpoints in the configured edge range, Archi fidelity after save, no connection through a node, the same or better speed.

**Why this priority**: A crossing gain that brings back routing violations or slows layout down is a regression.

**Independent Test**: Run the full feature-018 acceptance suite and the 019 corpus measurement with the ordering on.

**Acceptance Scenarios**:

1. **Given** the acceptance corpus with the ordering on, **When** laid out, routed and validated in memory and after `.archimate`/`.xml` round-trip, **Then** there are zero feature-018 violations.
2. **Given** the tutorial and the 500-node / 1 000-connection benchmark, **When** laid out and routed, **Then** layout plus routing time stays within the existing budgets.
3. **Given** the same view and settings, **When** laid out twice, **Then** the positions are identical (deterministic).

---

### User Story 4 - Views that get worse are accepted and reported (Priority: P2)

In the probe, 8 of 55 views ended with more routed crossings than before, because an order is judged by straight-line crossings, not by crossings after routing. These views are accepted: no second routing pass is spent to protect them. The corpus measurement reports, view by view, which views got better, equal or worse.

**Why this priority**: The corpus total falls a lot at no time cost; routing each view twice would roughly double layout + route time for a small gain.

**Independent Test**: Run the corpus with the ordering on and off, compare routed crossings per view.

**Acceptance Scenarios**:

1. **Given** the acceptance corpus, **When** compared view by view with the ordering on and off, **Then** the per-view result (better, equal, worse) and the number of views that get worse are reported, and the corpus total meets SC-001.

---

### User Story 5 - Route quality is measurable beyond crossings (Priority: P3)

A developer improving layout or routing sees bend count, total connection length and remaining overlaps in the routing validation report, next to the crossing counts, so changes to how routes look can be measured. The metrics are informational: they never fail a connection that is otherwise valid.

**Why this priority**: Issue #229 lists it as a gap, but it does not reduce crossings by itself. It lets this feature, and later routing work (options B and C of the issue), show their effect on route shape.

**Independent Test**: Validate a view with known routes and check the reported bend count, total length and overlap count.

**Acceptance Scenarios**:

1. **Given** a routed view, **When** routing is validated, **Then** the report gives the total number of bends, the total connection length and the number of overlapping segment pairs.
2. **Given** a hand-built view with known routes (for example, one connection with 2 bends and 300 px of length, and two connections sharing 40 px of the same line), **When** it is validated, **Then** the reported values match exactly.
3. **Given** a `.archimate`, `.xml` or `.svg` file, **When** routing is validated from the file, **Then** the same metrics are reported as for the in-memory view.
4. **Given** the acceptance corpus, **When** it is measured with the ordering on and off, **Then** the three metrics are reported next to the crossing counts for both runs.

---

### Edge Cases

- A band with one node, or with no connection to other nodes, keeps its input order (nothing to gain).
- A view with no connections at all is laid out exactly as before.
- Connections between two nodes of the same band always count for crossings. They also pull a node's position: measured on the corpus (T019, 8 passes), counting them gives 2 888 total crossings against 3 211 without them. Connections to excluded nodes (not repositioned) are ignored.
- Self-connections and connections attached to another connection are ignored by the ordering.
- High-degree nodes keep their isolation gap (feature 011, RQ-06); the gap moves with the node.
- Oversized nodes (groups wider than a grid cell) keep their widened column or row (feature 018).
- When several orders give the same score, the earliest candidate wins (the input order first, then the passes in order), so results stay stable and deterministic.
- When no new order beats the input order, the input order is kept: the ordering never makes the straight-line reference worse.
- Nested child nodes inside a group are not reordered by this feature (auto-layout places top-level view nodes only).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Auto-layout MUST reorder the nodes inside each layer band so that each node is placed near the average position of the nodes it is connected to, over several alternating passes: a pass sweeps the bands top-down (the next one bottom-up) and reorders one band at a time from the positions left by the bands already reordered. Neighbours in the node's own band count too (see Edge Cases).
- **FR-002**: Among the orders produced by the passes and the input order, auto-layout MUST keep the one with the lowest score; ties go to the earliest order (the input order first). The score is the straight-line crossings between node centres plus 0.25 × the centre-to-centre lines that pass through another node (revised 2026-12-08, research R-11: crossings alone favoured dense placements routing could not realise; the winner may trade one straight-line crossing for fewer such lines).
- **FR-003**: Layer bands MUST stay in ArchiMate layer order; reordering only changes positions inside a band, never which band a node belongs to.
- **FR-004**: For a band that wraps onto several rows (columns in horizontal direction), the order MUST be laid out so that a node's rank follows the main axis of the band across the wrapped rows.
- **FR-005**: The ordering MUST work in both layer directions (vertical and horizontal).
- **FR-006**: The ordering MUST be on by default and MUST be switchable off in the layout settings. With it off, every node position MUST be identical to the layout before this feature (develop `c080dc2`) for the same view and settings.
- **FR-007**: The number of ordering passes MUST be a layout setting, default 8, an integer from 1 to 50; an invalid value MUST be rejected when the settings are created.
- **FR-008**: The ordering MUST be deterministic: the same view and settings always give the same positions.
- **FR-009**: All feature-018 requirements MUST remain satisfied on the acceptance corpus under layout + route (zero violations in memory and after round-trip), and the feature-019 crossing-reduction behaviour of routing is unchanged.
- **FR-010**: Existing layout guarantees MUST hold: only node x and y change (never width or height), excluded nodes are not moved, high-degree isolation and oversized-node tracks are kept.
- **FR-011**: The order MUST be chosen on straight-line crossings only, with no extra routing pass. Views that get worse after routing are accepted; the corpus measurement MUST report per view whether routed crossings got better, stayed equal or got worse.
- **FR-012**: Everything that uses auto-layout (`apply_layout`, the `layout` operation of the jArchi bridge) MUST get the ordering by default, with no separate code path. The jArchi bridge MUST accept the on/off switch as an optional layout setting (additive to protocol v1: requests without it behave as default).
- **FR-016**: When crossing reduction is on, routing MUST slide a route end along its node edge when the first run of that route lies on the same line as another route (exact collinear overlap), if a position inside the allowed edge range removes the overlap without adding a crossing or breaking any feature-018/019 rule. With crossing reduction off, routing output is unchanged (019 off-switch identity).
- **FR-013**: The routing validation report MUST give, per view, three route-shape metrics next to the crossing counts: the number of bends (direction changes along each route, collinear and duplicate points ignored, summed over connections), the total connection length (sum of segment lengths, in pixels) and the number of overlapping segment pairs (two segments of different connections on the same line that share a positive length). It MUST do so for views and for `.archimate`, `.xml` and `.svg` inputs, the same way crossing counts are reported today.
- **FR-014**: The route-shape metrics MUST be informational: they never fail a connection and never change routing output.
- **FR-015**: The corpus measurement MUST report the three route-shape metrics for the layout + route pipeline with the ordering on and off.

### Key Entities

- **Layout settings**: gain a switch for crossing-aware ordering (default on) and a number of passes (default 8).
- **Layer band**: the nodes of one ArchiMate layer and their order inside the band.
- **Order score**: the number of straight-line crossings between node centres for a candidate order of all bands.
- **Crossing summary** (routing validation report): gains three route-shape metrics — bend count, total connection length, overlapping segment pairs.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Total crossings on the 50 random + 5 ecommerce views, layout + route, drop from 4 960 to at most 4 216 (at least 15 % lower). **Measured**: ✅ 2 620 (−47 %).
- **SC-002**: The straight-line reference on the same corpus drops by at least 15 % (4 436 → at most 3 770). **Measured**: ✅ 1 926 (−57 %).
- **SC-003**: Zero feature-018 violations on the acceptance corpus, in memory and after `.archimate`/`.xml` round-trip. **Measured**: ✅ 0 / 1 595 in memory and after round-trip (018 corpus suite).
- **SC-004**: Corpus layout + route time is no worse than the baseline (14.1 s, with a 10 % tolerance for machine noise); the tutorial stays within its 200 ms routing budget; the 500-node / 1 000-connection benchmark stays within its existing budget. **Measured**: ✅ layout 0.17 s + route 10.3 s vs 14.4 s off; tutorial routing within 200 ms; 500/1 000 layout ≤ 1.7 s. (Its test limit was raised from 2 s to 3 s on 2026-12-16, the same as the routing benchmark: the same code measured 2.05–2.2 s on some GitHub ubuntu runners.)
- **SC-005**: With the ordering off, every corpus view and the tutorial get exactly the baseline node positions. **Measured**: ✅ 112 fingerprint cases identical.
- **SC-006**: The tutorial's straight-line reference is no higher than the baseline (2) and it keeps 0 double-crossing pairs; its routed crossings are reported (relaxed on 2026-12-08 from "at most 10", see Clarifications: 14 reached, straight-line 1). **Measured**: ✅ straight-line 1, 0 double pairs; routed 14 reported.
- **SC-007**: The corpus measurement reports, for every view, whether routed crossings got better, equal or worse, and the number of views that got worse. **Measured**: ✅ `measure_ordering.py --per-view`: 50 better, 3 equal, 2 worse.
- **SC-008**: Bend count, total length and overlapping segment pairs are reported for the corpus with the ordering on and off; their values on a hand-built reference view match the expected numbers exactly. **Measured**: ✅ off: bends 5 966, length 1 129 014, overlaps 133; on: 5 160, 888 736, 56; reference view exact.
- **SC-009**: Adding the route-shape metrics does not change any routed connection, and validating the whole corpus takes no more than 10 % longer than before. **Measured**: ✅ routes unchanged (metrics read-only); validation ratio 1.06–1.09.

## Assumptions

- The corpus, seed, routing settings and measurement script are those of feature 019; the baseline is frozen at develop commit `c080dc2`.
- Route-only (no layout) results are unaffected: this feature never moves nodes outside auto-layout.
- An order is judged on straight-line crossings between node centres; finding the global minimum number of crossings is not required.
- Losing the input order inside a band is acceptable when the ordering is on, since auto-layout already moves every node.
- Possible refinements (median instead of average, swapping neighbouring nodes) are implementation choices for the plan, kept only if they improve the corpus result.
- The jArchi bridge protocol stays at v1: the new optional setting is additive and older requests stay valid.
- Router changes (options B and C of issue #229) are out of scope.
- Overlapping segment pairs are counted on exact geometry (same line, positive shared length); near-parallel segments closer than the minimum gap are already covered by feature 013 and are not counted again.
- No gate is set on the route-shape metrics in this feature: they are recorded to set a baseline for later routing work.
