# Feature Specification: Reduce Connection Crossings in Auto-Routing

**Feature Branch**: `019-reduce-routing-crossings`
**Created**: 2026-12-02
**Status**: Implemented
**Input**: User description: "I want to decrease drastically the number of crossing connections in the auto-routing algorithm, while keeping what is actually achieved so far. There are still some double-crossings between two connections, especially when the double crossing occurs on different segments of the connections. Crossing connections at the vicinity of the starting/ending edge of a node is to be optimized. Typically, as an example, on a vertical edge of a node, several connections start or end going in the same absolute direction, then the upper connection immediately crosses all other connections. This can be most of the time avoided by swapping the first bending point coordinates between all connections and by reversing the order of the next horizontal segments in a corridor."

## Definitions

- **Crossing**: a distinct point where a segment of one connection strictly crosses a perpendicular segment of another connection (touching ends, shared anchors and overlaps do not count).
- **Double-crossing pair**: two connections that cross each other at two or more distinct points, whichever segments of each connection those points lie on.
- **Near-edge (fan) crossing**: a crossing between two connections that leave or reach the same node, located within the first two segments (or last two segments) of both connections at that shared node.
- **Avoidable crossing** (rule-based, decided 2026-12-03): judged only from the drawn geometry, never by searching for an alternative route.
  - *Double-crossing pair*: take two consecutive crossing points X and Y of the pair. The part of each connection between X and Y forms a closed loop. If no node (other than the two connections' own end nodes) lies inside or on that loop, the two crossings are avoidable: the connections could be swapped there to cross at most once. If a node lies inside, the pair passes on different sides of it and the crossings are unavoidable.
  - *Near-edge crossing* at shared node N: the closed loop runs from connection A's anchor on N to the crossing point, back along connection B to B's anchor on N, then along N's edge. If no other node lies inside or on that loop, the crossing is avoidable (reordering the anchors on N removes it). Otherwise it is unavoidable.
  - Any crossing that is neither near-edge nor part of a double-crossing pair is counted in the total only and is not classified.
- **Straight-line reference**: the number of crossings obtained if every connection were drawn as a straight line between the centres of its two nodes, ignoring pairs that share a node. It measures how tangled the graph already is because of where its nodes sit, before any routing.
- **Excess crossings**: total routed crossings minus the straight-line reference of the same view and node positions (summed per pipeline over the corpus). It measures crossings that routing adds.
- **Acceptance corpus**: the feature-018 corpus — the tutorial view, 50 seeded random layered views (seed 18) and all 5 views of `examples/ecommerce.archimate` — under both pipelines: route-only on existing positions, and layout then route. Node positions never move.

## Baseline (2026-12-02, develop @ `78bc9c1`)

Measured with the 018 default routing settings (nodes fixed), projection anchor model:

| Corpus slice | Pipeline | Connections | Crossings | Double-crossing pairs | Near-edge crossings |
|---|---|---|---|---|---|
| 50 random + 5 ecommerce views | route-only | 1 595 | 6 045 | 438 | 109 |
| 50 random + 5 ecommerce views | layout + route | 1 595 | 5 508 | 367 | 135 |
| Tutorial | layout + route (tutorial settings) | 20 | 14 | 0 | 0 |

Straight-line reference (same views and positions): 4 968 (route-only) and 4 436 (layout + route) on the 55 views; 84 / 168 on the 5 ecommerce views alone; 2 on the tutorial. Baseline **excess crossings**: 1 077 (route-only), 1 072 (layout + route), 12 (tutorial).

*Correction (2026-12-03, T001/T004)*: the first measurement used a locally modified `examples/ecommerce.archimate`. The numbers above use the committed corpus fixture (commit `aca139b`). The feasibility probes and the clarification below still quote the first measurement (6 158 / 5 552 totals, 5 023 / 4 470 straight-line); their conclusions are unchanged. Re-measured with the validator metric (`crossing_summary`, T009): identical totals. Of the double-crossing pairs, 385 (route-only) and 292 (layout + route) are avoidable; of the near-edge crossings, 105 and 135.

Feasibility probes (2026-12-03): ordering anchors on each edge by the position of the far node cuts near-edge crossings from 111 to 48 (route-only) and 129 to 90 (layout + route), but total crossings by only 4–6 %. Raising the routing crossing penalty from 3 to 10 or 30 changes nothing or makes things worse. Most crossings are therefore forced by node positions, not created by routing.

Ecommerce detail (route-only / layout + route): view 0 — 60/110 crossings (6/7 double pairs); view 1 — 72/76 (3/12 double pairs); view 2 — 5/13 (0/3); view 3 — 21/27 (0/2); view 4 — 0/28.

Observed causes:

1. **Fan crossings at node edges**: anchors sharing an edge are spread evenly in an order that ignores where each connection goes next. When several connections leave a vertical edge and all turn the same way, the outermost one turns across all its siblings.
2. **Inconsistent corridor order**: after the first bend, the parallel segments that share a corridor are not ordered to match the anchor order, so the bundle twists.
3. **Double crossings on different segments**: the current untangling step only exchanges one pair of nearby parallel interior segments; it misses pairs whose two crossings lie on different segments, or whose parallel segments are far apart.

## Clarifications

### Session 2026-12-02

- Q: What crossing-reduction target is a hard gate? → A: Crossings at least 50 % lower than the baseline on the acceptance corpus (per pipeline; refined on 2026-12-03 to apply to excess crossings), zero avoidable double-crossing pairs, and zero avoidable near-edge crossings (the last two relaxed on 2026-12-03 to "fewer than the baseline").
- Q: Which route-quality trade-offs are acceptable to remove a crossing? → A: A changed connection may become at most 10 % longer and gain at most one bend. Every feature-018 guarantee stays a hard gate.

### Session 2026-12-03

- Q: How is "avoidable" decided for the zero-avoidable gates? → A: Rule-based, from geometry only: a double-crossing pair or near-edge crossing is avoidable unless the loop it forms encloses another node (see Definitions). No search-based checker.
- Q: Do the feature-013 spacing rules hold when crossings are removed? → A: Yes, as a hard limit. A crossing-removal change is rejected if it brings parallel segments of different connections closer than the configured minimum gap (default 20 px) or creates a post-turn segment shorter than the configured minimum (default 40 px). The existing feature-018 exceptions stay unchanged.
- Q: SC-001 (≥50 % fewer total crossings) is infeasible: the straight-line reference already has 5 023 / 4 470 crossings against 6 158 / 5 552 routed. How should it be redefined? → A: Gate on excess crossings (routed minus straight-line reference): at least 50 % fewer per pipeline. Total crossings are still reported.
- Q: Is crossing reduction always on or a setting? → A: On by default, with a routing setting to turn it off; when off, routes are identical to the pre-feature behaviour.
- Q: SC-002 / SC-003 (zero avoidable double-crossing pairs / near-edge crossings) are not reachable within the routing-time and route-quality limits: the remaining "avoidable" cases need moves that touch a node, break the spacing rules or exceed the length budget, and a targeted re-route gained 1 pair for +4 s. Keep them as hard gates? → A: No. Relax both to "fewer avoidable cases than the baseline", with the reached numbers recorded; every remaining case stays reported (avoidable or unavoidable).
- Q: SC-004 (tutorial at most 7 crossings) is missed: 10 reached (baseline 14, straight-line reference 2). Keep it? → A: No. Relax to "fewer than the baseline", still with 0 double-crossing pairs and 0 near-edge crossings.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Clean fan-out and fan-in at node edges (Priority: P1)

A modeller auto-routes a view in which several connections leave (or reach) the same edge of a node. The connections come out of the edge as a neat parallel bundle: the one that turns first is the one nearest to its turn direction, so no connection cuts across its siblings right next to the node.

**Why this priority**: This is the most visible defect. Crossings stacked right at a node edge make it hard to tell which connection belongs to which element, and they are almost always avoidable by ordering.

**Independent Test**: Route a view with one node whose right edge has four connections that all turn upward to targets at different heights, and check that none of the four cross each other near that node.

**Acceptance Scenarios**:

1. **Given** a node with several connections leaving its vertical edge and all turning in the same direction, **When** the view is auto-routed, **Then** no two of those connections cross within their first two segments, and their following parallel segments keep the reverse (nested) order in the shared corridor.
2. **Given** a node edge with connections turning in both directions, **When** the view is auto-routed, **Then** the upward-turning connections are grouped toward the upper end of the edge (left end for horizontal edges), the downward-turning ones toward the lower end (right end), and straight-through connections in between, and none of them cross near the node.
3. **Given** the same situation on the arriving (target) side of connections, **When** the view is auto-routed, **Then** the same no-crossing rule holds for fan-in.

---

### User Story 2 - No double crossings between two connections (Priority: P1)

A modeller never sees two connections that cross each other twice when a single crossing (or none) is possible, including when the two crossings lie on different segments of the connections.

**Why this priority**: A double crossing is always visual noise: following either line requires backtracking over the other. It is the defect the user calls out first.

**Independent Test**: Route a view with two connections forming nested Z or U shapes whose crossings fall on different segments, and check they cross at most once.

**Acceptance Scenarios**:

1. **Given** two routed connections that cross at two points on different segments, **When** the view is auto-routed, **Then** they cross at most once, unless the double crossing is unavoidable.
2. **Given** a double-crossing pair whose parallel segments are far apart, **When** the view is auto-routed, **Then** the pair is still untangled if a resolution exists within the cost allowance.
3. **Given** a double crossing that cannot be removed, **When** the routing is validated, **Then** the report lists the pair as unavoidable.

---

### User Story 3 - Drastically fewer crossings overall, measurable (Priority: P2)

A modeller or developer routes any view and gets far fewer crossings than before. The routing validation report shows crossing counts so the improvement can be checked on any view or saved file.

**Why this priority**: Fan and double crossings are the main targets; the overall count confirms the improvement is real and lets regressions be caught.

**Independent Test**: Run the acceptance corpus and compare excess crossings per pipeline with the baseline.

**Acceptance Scenarios**:

1. **Given** the acceptance corpus, **When** every view is routed under each pipeline, **Then** excess crossings (routed minus straight-line reference) are at least 50 % below the baseline excess for that pipeline.
2. **Given** any view, `.archimate`, `.xml` or `.svg` file, **When** routing is validated, **Then** the report gives total crossings, double-crossing pairs and near-edge crossings, each split into avoidable and unavoidable.

---

### User Story 4 - Nothing achieved so far is lost (Priority: P1)

Everything feature 018 guarantees still holds after crossing reduction: all connections routed, strictly orthogonal, endpoints in the configured edge range, faithful rendering in Archi, no connection through a node, and the same speed.

**Why this priority**: The user explicitly asks to keep what is achieved. A crossing improvement that brings back diagonals or skipped connections is a regression.

**Independent Test**: Run the full feature-018 acceptance suite (220 view checks plus tutorial checks) after the change.

**Acceptance Scenarios**:

1. **Given** the acceptance corpus, **When** routed under both pipelines and validated under both anchor models, in memory and after `.archimate`/`.xml` round-trip, **Then** there are zero violations.
2. **Given** the tutorial, **When** routed, **Then** routing time stays within the existing budget and all 20 connections pass validation.

---

### Edge Cases

- A single crossing forced by node positions (e.g. A→D and B→C with A, B, C, D on a line in that order) is neither near-edge nor double: it counts in the total only. A double crossing whose loop encloses a node is unavoidable and reported, never counted against the zero-avoidable gates.
- An edge with a single connection has no fan; nothing changes for it.
- Connections on the same edge turning in opposite directions, or going straight through, are ordered by turn direction first, then by how far they go before turning.
- Several connections between the same two nodes keep a consistent bundle order end to end (no twist between the source and target edges).
- Nested nodes inside groups: reordering only applies among anchors on the same edge of the same node; groups still do not block their own children's connections.
- Connections that use the outer-corridor fallback still count toward crossings and are ordered like other connections in the outer corridor.
- When reordering anchors on one node would create a crossing at the other end, the order with the fewest total crossings wins.
- Self-connections and connections attached to another connection are out of scope (as in feature 018).
- Determinism: the same view and settings always give the same routes.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Anchors sharing a node edge MUST be ordered along that edge by where each connection turns next and how far it travels before turning, so that connections turning the same way are nested and do not cross within their first two segments.
- **FR-002**: Parallel segments that follow an ordered fan in a shared corridor MUST keep an order consistent with the anchor order (reversed when the bundle turns), so the bundle does not twist.
- **FR-003**: Rules FR-001 and FR-002 MUST apply equally to fan-out (connection start) and fan-in (connection end), on all four edges of a node.
- **FR-004**: The routing MUST try to remove every avoidable double-crossing pair, whichever segments of the two connections the crossings lie on and however far apart their parallel segments are, and MUST remove it when a change within the FR-007 budget and the spacing rules exists among the local moves it tries (segment swap, single or double segment shift).
- **FR-005**: The routing MUST try to remove every avoidable near-edge crossing (anchor order, fan untangling), within the FR-007 budget and the spacing rules.
- **FR-006**: Over the acceptance corpus, excess crossings (total routed crossings minus the straight-line reference) MUST be at least 50 % lower than the baseline excess, measured separately for each pipeline.
- **FR-007**: A connection changed to remove crossings MUST NOT become more than 10 % longer than its pre-change route and MUST NOT gain more than one bend. A change MUST NOT add a crossing elsewhere that outweighs those it removes (net crossings strictly decrease).
- **FR-008**: The routing validation report MUST include per view: total crossings, the straight-line reference, double-crossing pairs and near-edge crossings, each split into avoidable and unavoidable by the enclosed-loop rule of the Definitions, for views, `.archimate`, `.xml` and `.svg` inputs. These counts are informational; they do not fail a connection that is otherwise valid.
- **FR-009**: All feature-018 requirements (FR-001 to FR-010 of `specs/018-routing-orthogonal-verify/spec.md`) MUST remain satisfied: no skipped connections, strictly orthogonal segments, endpoints within the configured edge range, Archi OrthogonalAnchor fidelity in saved files, outer-corridor fallback instead of diagonals, and zero violations on the acceptance corpus under both pipelines and both anchor models. No connection may pass through a node it does not attach to.
- **FR-009a**: A change made to remove crossings MUST NOT bring parallel segments of different connections closer than the configured minimum gap (default 20 px), and MUST NOT create a segment shorter than the configured minimum post-turn length (default 40 px). Such a change is rejected even if it would remove a crossing. Short post-turn segments allowed by feature 018 (at most 2 on the tutorial) remain allowed, but crossing reduction may not add new ones.
- **FR-010**: Routing MUST remain deterministic: the same input view and settings produce identical routes.
- **FR-011**: Tutorial routing time MUST stay within the existing 200 ms budget, and corpus-wide routing time MUST NOT grow by more than 25 % over the baseline run.
- **FR-012**: Crossing reduction MUST be enabled by default and MUST be switchable off through the routing settings. With it off, routing output MUST be identical to the baseline (develop `78bc9c1`) for the same view and settings.

### Key Entities

- **Edge fan**: the group of connection ends attached to one edge of one node, with their order along the edge, the turn direction of each and the distance each travels before turning.
- **Corridor bundle**: the set of parallel segments from several connections that run side by side between two rows or columns of nodes, with their order across the corridor.
- **Crossing record**: a pair of connections, the crossing points between them, and whether each crossing is near-edge, part of a double-crossing pair, and avoidable or unavoidable.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Excess crossings on the 50 random + 5 ecommerce views drop from 1 077 to at most 538 (route-only) and from 1 072 to at most 536 (layout then route), i.e. at least 50 % below the baseline excess measured with the validator metric (T009).
- **SC-002**: Fewer avoidable double-crossing pairs on the acceptance corpus than the baseline (baseline: 385 of 438 pairs avoidable route-only, 292 of 367 layout then route; relaxed from "zero" on 2026-12-03, see Clarifications); every remaining pair is reported, as avoidable or unavoidable.
- **SC-003**: Fewer avoidable near-edge crossings on the acceptance corpus than the baseline (baseline: 105 of 109 avoidable route-only, 135 of 135 layout then route; relaxed from "zero" on 2026-12-03); every remaining one is reported, as avoidable or unavoidable.
- **SC-004**: The tutorial has fewer crossings than the baseline (14, straight-line reference 2; relaxed on 2026-12-03 from "at most 7", reached 10) and still 0 double-crossing pairs and 0 near-edge crossings.
- **SC-005**: Zero feature-018 violations: 220 corpus view checks plus the round-trip and tutorial checks all pass.
- **SC-006**: Tutorial routing stays at or under 200 ms; total corpus routing time grows by no more than 25 %.
- **SC-007**: No changed connection exceeds +10 % length or +1 bend relative to its route before crossing reduction.
- **SC-007a**: Crossing reduction adds zero parallel-gap violations and zero short post-turn segments compared with the routes before crossing reduction, on the whole acceptance corpus.
- **SC-008**: A visual review of the regenerated tutorial and ecommerce outputs shows no connection bundle that fans out across itself at a node edge.
- **SC-009**: With crossing reduction switched off, every acceptance-corpus view routes to exactly the baseline routes (identical bend points).

## Assumptions

- The acceptance corpus, seed, pipelines and default routing settings are those of feature 018; the baseline is frozen at develop commit `78bc9c1`.
- Node positions are never moved by routing (`allow_node_move=False` in the corpus); crossing reduction acts only on anchors, bend points and segment order.
- "Avoidable" follows the rule-based enclosed-loop definition; the checker never searches for alternative routes. Finding the global minimum number of crossings is not required.
- Routing is still not label-aware; crossings with labels are out of scope.
- Crossings are counted on the routes as drawn (projection anchor model); the Archi rendering must give the same count because the first and last bend points are fixed by feature 018.
- The existing routing validation tooling is extended rather than replaced.
