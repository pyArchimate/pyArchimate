# Feature Specification: Layout Algorithm Selection with Grid Default

**Feature Branch**: `020-layout-algorithm-dispatch`
**Created**: 2026-12-03
**Status**: Draft — specification only; implementation decision deferred by the maintainer
**Input**: User description: "Make apply_layout honour LayoutConfig.algorithm with grid default"

## Context

The one-call layout operation (lay out a view, then route its connections) accepts a layout
algorithm choice, but the choice is ignored. Since feature 013 the operation always uses the
layer-ordered grid placement followed by orthogonal routing, and only *reports* the requested
algorithm in its result. Two alternative layouts — force-directed and hierarchical — exist in
the library and are unit-tested, but no public one-call path reaches them. The default choice
is currently named "force-directed", although grid placement is what actually runs.

### Baseline (measured 2026-12-03 on `develop` at `11b5c4b`)

Running the two existing alternative layouts directly, then the router and the routing
verifier, on 15 corpus views (the 5 `examples/ecommerce.archimate` views and the first 10
seeded random layered views):

| Layout | Views laid out | Views with overlapping nodes | Overlapping node pairs | Views failing route verification |
|---|---|---|---|---|
| hierarchical | 11 / 15 | 0 | 0 | 0 |
| force-directed | 11 / 15 | 3 | 127 | 2 |

- Both layouts fail on 4 of the 5 ecommerce views: they stop on view items that carry no
  ArchiMate element type (notes, groups and similar), and the view keeps its old positions.
- Force-directed leaves nodes overlapping; routing over overlapping nodes produces
  verification failures (a bendpoint inside a node, a U-turn).

## Clarifications

### Session 2026-12-03

- Q: What should the default be? → A: A new "grid" choice, identical to today's behaviour, so
  callers who do not choose an algorithm see no change.
- Q: What about callers that already ask for force-directed or hierarchical? → A: They get
  the layout they asked for. This is a behaviour change and must be announced in the release
  notes.
- Q: Is the routing-style option in scope? → A: No. It stays a legacy option with no effect on
  routing.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Existing callers see no change (Priority: P1)

A modeller who calls the one-call layout operation without choosing an algorithm keeps
getting exactly the diagrams they get today: grid placement in ArchiMate layer order,
followed by the verified orthogonal routing.

**Why this priority**: The grid layout is the only layout the routing guarantees of
features 018 and 019 were proven on. Changing it silently would change every existing user's
diagrams.

**Independent Test**: Lay out and route every corpus view with no algorithm chosen, before
and after the change, and compare node positions and connection routes.

**Acceptance Scenarios**:

1. **Given** any view, **When** the one-call layout runs with default settings, **Then** node
   positions and connection routes are identical to those produced before this feature.
2. **Given** a configuration created with default values, **When** its algorithm choice is
   read, **Then** it reports "grid".
3. **Given** a caller who explicitly chooses "grid", **When** the layout runs, **Then** the
   result is identical to the default case.

---

### User Story 2 - Choose a hierarchical layout (Priority: P2)

A modeller with a dependency-shaped view (chains of services, processes, components) chooses
the hierarchical layout and gets nodes arranged in dependency levels, still respecting
ArchiMate layer order, with connections routed to the same quality as the grid layout.

**Why this priority**: The hierarchical layout already behaves well on the corpus (no
overlaps, no routing failures when it runs). It is the most valuable option to expose.

**Independent Test**: Run the one-call layout with the hierarchical choice on the corpus and
check positions, layer order and route verification.

**Acceptance Scenarios**:

1. **Given** a view, **When** the one-call layout runs with the hierarchical choice, **Then**
   the nodes are placed by the hierarchical layout (positions differ from the grid layout on
   at least one corpus view), and the result reports "hierarchical".
2. **Given** the result, **When** node boxes are compared, **Then** no two nodes overlap.
3. **Given** the result in mandatory layer mode, **When** layers are compared, **Then** every
   Business node lies above (or left of) every Application node, which lies above (or left
   of) every Technology node.
4. **Given** the routed result, **When** the routing verifier runs, **Then** every connection
   passes (orthogonal, ends inside the allowed edge range, Archi-faithful line ends).

---

### User Story 3 - Choose a force-directed layout (Priority: P3)

A modeller with a loosely connected view chooses the force-directed layout and gets an
organic arrangement without overlapping nodes, with connections routed to the same quality.

**Why this priority**: Useful for general graphs, but the existing layout currently leaves
overlaps on 3 of 11 views, so it needs more work before it can be offered.

**Independent Test**: As User Story 2, with the force-directed choice.

**Acceptance Scenarios**:

1. **Given** a view, **When** the one-call layout runs with the force-directed choice,
   **Then** the result reports "force_directed" and no two nodes overlap.
2. **Given** the routed result, **When** the routing verifier runs, **Then** every connection
   passes.
3. **Given** the same view and settings run twice, **When** positions are compared, **Then**
   they are identical (deterministic output).

---

### User Story 4 - Views with notes and groups (Priority: P2)

A modeller lays out a real hand-drawn view that contains notes, groups or other items
without an ArchiMate element type, with either alternative layout, and the operation
completes instead of failing.

**Why this priority**: Both alternative layouts fail on 4 of the 5 example views today; the
options are unusable on real models until this works.

**Independent Test**: Run each alternative layout on every ecommerce view.

**Acceptance Scenarios**:

1. **Given** a view containing notes or groups, **When** an alternative layout runs, **Then**
   it succeeds; typeless items are positioned without overlapping other nodes.
2. **Given** a container that holds nested nodes, **When** the layout runs, **Then** the
   nested nodes stay inside their container.

### Edge Cases

- An unknown algorithm name is rejected with a clear error when the configuration is created
  (as today).
- An empty view, or a view with a single node, succeeds with nothing moved.
- Excluded elements keep their positions under every algorithm, and other nodes do not
  overlap them.
- Node sizes are never changed by any algorithm.
- A layout failure is reported in the result (success false, with a message) and leaves the
  view unchanged; it never raises.
- Undo restores the positions from before the layout, whichever algorithm ran.
- Layer order in "soft" mode may be broken by the alternative layouts; only "mandatory" mode
  is guaranteed.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The configuration MUST offer three layout choices: "grid", "hierarchical" and
  "force_directed". "grid" MUST be the default.
- **FR-002**: With "grid" (default or explicit), the one-call layout MUST produce node
  positions and connection routes identical to the current behaviour.
- **FR-003**: With "hierarchical" or "force_directed", the one-call layout MUST position nodes
  with that layout, then route connections with the same router and default routing settings
  used for the grid layout.
- **FR-004**: The result MUST report the algorithm that actually ran.
- **FR-005**: Every algorithm MUST leave no two top-level nodes overlapping, MUST NOT change
  node sizes, and MUST keep nested nodes inside their containers.
- **FR-006**: In mandatory layer mode every algorithm MUST keep ArchiMate layer order
  (Business before Application before Technology, in the configured direction).
- **FR-007**: Every algorithm MUST handle view items without an ArchiMate element type
  (notes, groups, references) without failing.
- **FR-008**: Every algorithm MUST be deterministic: the same view and settings give the same
  positions.
- **FR-009**: Excluded elements MUST keep their positions under every algorithm.
- **FR-010**: After any algorithm, the routed view MUST pass the routing verifier on every
  connection of the acceptance corpus.
- **FR-011**: A layout failure MUST be reported in the result and MUST leave the view
  unchanged.
- **FR-012**: Undo MUST restore the pre-layout state whichever algorithm ran.
- **FR-013**: The release notes MUST state that callers who explicitly asked for
  "force_directed" or "hierarchical" now get that layout instead of the grid layout.
- **FR-014**: The user guide, the API reference and the AI reference MUST describe the three
  choices and the new default.

### Key Entities

- **Layout choice**: the algorithm requested in the layout configuration; one of "grid"
  (default), "hierarchical", "force_directed".
- **Layout result**: success flag, counts, timing, warnings, and the algorithm that ran.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100 % of corpus views laid out with default settings produce the same positions
  and routes as before this feature.
- **SC-002**: The hierarchical and force-directed layouts each succeed on 100 % of corpus
  views (baseline: 11 of 15).
- **SC-003**: 0 overlapping node pairs after either alternative layout on the corpus
  (baseline: 127 pairs for force-directed).
- **SC-004**: 0 route-verification failures after either alternative layout followed by
  routing on the corpus (baseline: 2 views for force-directed).
- **SC-005**: 100 % of nodes respect layer order in mandatory mode on the corpus, for every
  algorithm.
- **SC-006**: A layout plus routing of a corpus view takes no more than 1.5× the time of the
  grid layout plus routing on the same view.

## Assumptions

- The acceptance corpus is the one defined by feature 018 (tutorial, 50 seeded random layered
  views, all ecommerce views); the baseline above uses a 15-view subset.
- Routing is unchanged by this feature; only node placement differs between choices.
- The existing hierarchical and force-directed layouts are the starting point; they may be
  fixed or adjusted to meet the requirements, but no new algorithm is added.
- The routing-style option stays out of scope.
- The low-level layout entry point that places nodes only (without routing) keeps its current
  grid behaviour; algorithm selection applies to the one-call operation.
- Whether to implement this feature is not yet decided; the spec records the target behaviour
  and the measured gaps so that the decision can be made later.
