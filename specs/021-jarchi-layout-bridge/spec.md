# Feature Specification: Run pyArchimate Auto-Layout and Auto-Routing from Archi Scripts

**Feature Branch**: `021-jarchi-layout-bridge`
**Created**: 2026-12-06
**Status**: Implemented (v2.5.0, 2026-12-07; manual acceptance in Archi on macOS only)
**Input**: User description: "I want as a user of Archi tool be able to use the auto-layout and
auto-routing functions of pyArchimate from a .ajs script"

## Context

Archi, the open-source ArchiMate modelling tool, has no automatic diagram layout and no
automatic connection routing. Its scripting plugin (jArchi) runs `.ajs` scripts inside the tool
against the open model. pyArchimate already provides both functions for a view:

- **Auto-layout**: places the nodes of a view on a layer-ordered grid, then routes its
  connections (features 011, 013, 020).
- **Auto-routing**: keeps every node where it is and recomputes only the connection paths as
  strictly orthogonal routes with fewer crossings (features 018, 019).

Today an Archi user can reach these functions only by saving the model, running Python code
outside Archi on the saved file and reopening the result, which discards the editor state and
undo history. This feature lets the user run either function on the diagram they are looking
at, from inside Archi, through ready-made scripts.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Re-route the connections of the open view (Priority: P1)

An architect has arranged the nodes of a view by hand, but the connections cross each other
and pass through boxes. With the view selected, they run the "auto-route" script from Archi's
script manager. The connections are redrawn as clean orthogonal paths; no node moves. If they
dislike the result, one undo restores the previous connection paths.

**Why this priority**: Routing preserves the architect's own placement, so it is the
lowest-risk and most frequently wanted operation. It alone proves the whole round trip
(Archi → pyArchimate → Archi) and already delivers value.

**Independent Test**: Open a sample model in Archi, select a view with crossing connections,
run the auto-route script, and check that every node keeps its position and size, that every
connection is drawn with only horizontal and vertical segments, and that one undo restores the
original drawing.

**Acceptance Scenarios**:

1. **Given** an open model and a selected view with at least two connections, **When** the
   user runs the auto-route script, **Then** each connection of the view is redrawn with
   orthogonal segments and no node changes position or size.
2. **Given** the auto-route script has just run on a view, **When** the user issues a single
   undo, **Then** the view is exactly as it was before the script ran.
3. **Given** the view's connections already follow the routes pyArchimate would produce,
   **When** the user runs the auto-route script again, **Then** the drawing does not change.

---

### User Story 2 - Lay out the whole open view (Priority: P2)

An architect has a view that was generated, imported or filled quickly, with nodes piled on
top of each other. They run the "auto-layout" script. Nodes are placed in a readable
layered arrangement (by ArchiMate layer), nested elements stay inside their parents, and the
connections are routed. One undo restores the previous arrangement.

**Why this priority**: Layout is the bigger visual gain but moves every node, so it is the
second step once routing works. It reuses the same round trip as Story 1.

**Independent Test**: Open a view whose nodes overlap, run the auto-layout script, and check
that no two sibling nodes overlap, that every child node is still inside its parent, that all
connections are orthogonal and that one undo restores the original view.

**Acceptance Scenarios**:

1. **Given** a selected view whose nodes overlap, **When** the user runs the auto-layout
   script, **Then** no two sibling nodes overlap and all connections are routed.
2. **Given** a view with nested elements (an element drawn inside another element or a
   group), **When** the user runs the auto-layout script, **Then** every nested node stays
   inside the same parent it had before.
3. **Given** a view containing notes, groups and diagram references, **When** the user runs
   the auto-layout script, **Then** these items are kept on the view and placed without
   overlapping other nodes.

---

### User Story 3 - Process several views at once (Priority: P3)

An architect selects several views in the model tree (or a folder of views) and runs either
script. Each selected view is processed in turn, and a summary lists which views were
updated and which failed.

**Why this priority**: Useful for bulk clean-up of imported models, but each view can
already be processed one at a time with Stories 1 and 2.

**Independent Test**: Select three views (one of them empty), run the auto-layout script, and
check that the two non-empty views are updated, the empty one is reported as skipped, and the
summary names all three.

**Acceptance Scenarios**:

1. **Given** several selected views, **When** the user runs a script, **Then** each view is
   processed and a summary reports, per view, whether it was updated, unchanged, skipped or
   failed.
2. **Given** one of the selected views fails to process, **When** the script finishes,
   **Then** the other views are still updated and the failed view is unchanged.

---

### User Story 4 - Adjust the main settings before running (Priority: P3)

An architect wants more space between nodes, or a different orientation of the layers. Before
running, they set a small number of options (the layout grid size, which sets the space between
nodes, and the layer direction) at the
top of the script or in a prompt, and the result reflects them. Without any change, sensible
defaults apply.

**Why this priority**: Defaults cover most needs; tuning is a convenience.

**Independent Test**: Run the auto-layout script twice on the same view with two different
grid sizes and check that node gaps differ accordingly.

**Acceptance Scenarios**:

1. **Given** the user has not changed any option, **When** a script runs, **Then** the
   default pyArchimate settings are used.
2. **Given** the user sets an option to an invalid value, **When** the script runs, **Then**
   the script stops before changing the model and names the invalid option.

---

### Edge Cases

- No view selected or open: the script tells the user to select a view and changes nothing.
- Empty view, or a view with no connections (for auto-route): reported as skipped, no change.
- pyArchimate (or the program that runs it) is not installed or cannot be found: the script
  stops with a message stating what is missing and how to install or configure it; the model
  is unchanged.
- pyArchimate is installed but in a version that does not support this feature: the script
  reports the version found and the minimum required.
- The layout or routing computation fails or takes longer than the time limit: the view is
  left unchanged and the error is shown to the user.
- Connections attached to other connections (connection-to-connection), or connections drawn
  from a node to itself: kept on the view; routed if supported, otherwise left as they were
  and reported.
- The model has unsaved changes: the scripts work on the model as currently open in Archi,
  including unsaved changes, and never require the user to save first.
- Very large view (several hundred nodes): the script reports progress or at least that it is
  running, and finishes within the time limit given in the success criteria.
- Locked or read-only model (e.g. under a collaboration plugin): Archi's scripting interface
  gives no way to detect this beforehand, so the script reports the error Archi raises when a
  change is refused, names the view, and tells the user that one Undo reverts anything
  already applied.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The project MUST provide two ready-to-use Archi scripts, one for auto-layout and
  one for auto-routing, that a user can copy into their Archi scripts folder and run from the
  scripts manager.
- **FR-002**: The scripts MUST act on the view currently selected or open in Archi; if several
  views are selected, they MUST act on each of them (Story 3).
- **FR-003**: The scripts MUST apply the result to the model open in Archi, without the user
  having to save, close or reopen the model.
- **FR-004**: All changes made by one script run MUST be undoable as one step in Archi.
- **FR-005**: The auto-route script MUST NOT change the position, size or nesting of any node.
- **FR-006**: The auto-layout script MUST keep every node on the view, keep every nested node
  inside its original parent, and keep every connection on the view.
- **FR-007**: Neither script MUST add, delete or modify model elements, relationships,
  properties or documentation; only node bounds and connection paths of the processed views
  may change.
- **FR-008**: The layout and routing results produced through the scripts MUST be the same as
  those produced by pyArchimate's own auto-layout and auto-routing on the same view with the
  same settings.
- **FR-009**: When the computation fails for any reason, the processed view MUST be left
  exactly as it was and the user MUST see a message that states the cause.
- **FR-010**: pyArchimate MUST offer a stable entry point that the scripts call: it takes a
  description of one view (nodes with their bounds and nesting, connections with their
  endpoints) and the chosen settings, and returns the new node bounds and connection paths.
  This entry point MUST be documented and versioned so that scripts and library can detect an
  incompatible pairing.
- **FR-011**: The scripts MUST let the user set where pyArchimate is installed (or the
  command that runs it) in one clearly marked place, and MUST detect when it is missing.
- **FR-012**: The scripts MUST expose at least the layout grid size (which sets the space
  between nodes; pyArchimate's layout ignores its `spacing` option, research R-12) and the layer direction as
  user-adjustable settings with documented defaults (Story 4), and MUST reject invalid values
  before changing the model.
- **FR-013**: After each run the scripts MUST report, per processed view, whether it was
  updated, unchanged (the result equals the current drawing), skipped (and why) or failed
  (and why).
- **FR-014**: The project documentation MUST include an installation and usage guide for the
  scripts: prerequisites, installation steps, configuration, how to run, how to undo, and
  troubleshooting for the edge cases above.
- **FR-015**: The scripts and the entry point MUST work on the operating systems the project
  supports (macOS, Windows, Linux).
- **FR-016**: The project documentation MUST include a getting-started page written for Archi
  users with no Python experience. It walks step by step from an empty machine to a first
  auto-route and a first auto-layout, using a downloadable example model whose views show a
  typical "before" (crossing connections; overlapping nodes) with the matching "after"
  illustrations, and covers macOS, Windows and Linux.
- **FR-017**: The project MUST provide an installer that, in one command, creates a Python
  environment with pyArchimate, copies the scripts into Archi's scripts folder and sets the
  pyArchimate location in the scripts' settings. It MUST propose default locations (the
  environment in the user's home folder; the scripts folder set in Archi, else jArchi's
  default) and let the user override each of them before anything is written. Running it
  again MUST upgrade pyArchimate and the scripts and keep the user's settings. Each release
  MUST attach the installer as a stand-alone program for macOS, Windows and Linux, so that
  users do not need the repository; it still needs a Python 3.11 to 3.14 on the machine,
  which it finds and proposes. (Added 2026-12-07 at the user's request.)

### Key Entities

- **View description**: the information sent from Archi to pyArchimate for one view: view
  identifier, nodes (identifier, kind — element, group, note, diagram reference —, ArchiMate
  type where applicable, bounds, parent), connections (identifier, source, target, current
  path). Contains no model content beyond what layout and routing need.
- **Layout settings**: operation (layout or route), grid size, layer direction, and any
  other option pyArchimate's layout and routing already accept.
- **Layout result**: per node, its new bounds; per connection, its new path; plus status
  (success or failure with cause), warnings and the pyArchimate version that produced it.
- **Run report**: per view, the outcome (updated, skipped, failed) and the reason, shown to
  the user at the end of a script run.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A user who already has Archi with its scripting plugin and a working Python can
  install the scripts and run both examples of the getting-started page in under 10 minutes by
  following that page alone.
- **SC-002**: On every view of the project's reference corpus, running the auto-route script
  in Archi leaves 100% of node bounds unchanged and produces 100% orthogonal connections.
- **SC-003**: On every view of the reference corpus, the node bounds and connection paths
  produced through the scripts are identical to those produced by pyArchimate directly on the
  same view (FR-008).
- **SC-004**: On every view of the reference corpus, running auto-layout leaves 0 overlapping
  sibling nodes and 0 nested nodes outside their parent.
- **SC-005**: A view of up to 100 nodes and 150 connections is processed, from script start to
  updated diagram, in under 10 seconds on a typical laptop; a view of up to 500 nodes in under
  60 seconds.
  *Status (2026-12-06)*: met at 100 nodes (about 3 s) and for 500-node Auto-Layout (about 39 s);
  not met for 500-node Auto-Route on scattered views (about 99 s, almost all in pyArchimate's
  `auto_route`; research R-13). Routing speed is left to a separate feature.
  *Measured in Archi (2026-12-07, Apple M2 Max)*: 100 nodes about 3 s for both scripts;
  500 nodes 36 s for Auto-Layout and 90 s for Auto-Route (`acceptance.md` T033).
- **SC-006**: In 100% of the failure cases listed under Edge Cases, the model is left unchanged
  and the user sees a message naming the cause.
- **SC-007**: One undo after any successful script run restores the view exactly to its
  previous state in 100% of reference-corpus runs.

## Assumptions

- Users have Archi with the jArchi scripting plugin installed, and a local Python installation
  in which they can install pyArchimate. Running pyArchimate without a local Python (for
  example a bundled executable or a remote service) is out of scope for this feature.
- The jArchi plugin can start an external program and exchange data with it, and changes made
  by a script are undoable in Archi. Both are to be confirmed during planning against the
  jArchi version in current use; if either does not hold, the plan must state the fallback.
- The layout and routing behaviour itself is not changed by this feature; it exposes the
  existing functions (as of features 018–020) to Archi users. Any quality issue found in the
  results is handled in a separate feature.
- Scripts process diagrams only; other diagram types Archi supports (sketch and canvas views)
  are out of scope and reported as skipped.
- Archi's visual properties of nodes and connections (colours, fonts, line widths, label
  positions) are left as they are; only bounds and paths change.
- Objects drawn at Archi's default size use the default figure size from the user's Archi
  preferences when the script can read it, and 120 × 55 (Archi's factory default) otherwise;
  the guide documents this limit.
- The scripts are distributed with the pyArchimate source and documentation; publishing them
  to a third-party script catalogue is out of scope.
- The reference corpus is the set of views already used by the routing verification features
  (018, 019).
