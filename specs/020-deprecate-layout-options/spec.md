# Feature Specification: Deprecate the Layout Algorithm and Routing Style Options

**Feature Branch**: `020-deprecate-layout-options`
**Created**: 2026-12-03
**Status**: Implemented (branch `020-deprecate-layout-options`, 2026-12-04; not yet merged)
**Input**: User description: "Deprecate LayoutConfig.algorithm and LayoutConfig.routing_style
instead of making apply_layout honour them (Option B); roll back the Option A specification."

## Context

The one-call layout operation (lay out a view, then route its connections) accepts two
options that have no effect:

- **algorithm** (default "force_directed", also "hierarchical"): since feature 013 the
  operation always uses the layer-ordered grid placement. The requested value is only
  validated and copied into the result, so a caller asking for "hierarchical" gets the grid
  layout while the result says "hierarchical".
- **routing_style** (default "orthogonal", also "mixed_45"): routing is always strictly
  orthogonal since feature 018. The value is only validated and echoed in the result's
  quality metrics.

A first version of this specification (Option A) proposed making the operation honour the
algorithm choice. It was dropped: the two alternative layouts are not ready to sit behind
the one-call operation. Measured on 2026-12-03 on `develop` at `11b5c4b` over 15 corpus views:

| Layout | Views laid out | Overlapping node pairs | Views failing route verification |
|---|---|---|---|
| hierarchical | 11 / 15 | 0 | 0 |
| force-directed | 11 / 15 | 127 | 2 |

Both fail on 4 of the 5 example views (items without an ArchiMate type such as notes and
groups), and force-directed leaves nodes overlapping. This feature therefore makes the
current behaviour explicit and announces the removal of the two options instead.

## Clarifications

### Session 2026-12-03

- Q: Honour the algorithm option or deprecate it? → A: Deprecate it, together with the
  routing style option (Option B). The Option A requirements are withdrawn.
- Q: What happens to the force-directed and hierarchical layouts themselves? → A: They stay
  available as standalone layouts that callers invoke directly; they are not deprecated and
  not changed by this feature.
- Q: When are the options removed? → A: In the next major release. This feature only
  warns; it changes no layout or routing output.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Callers who set the options are told they have no effect (Priority: P1)

A developer whose code sets the algorithm or routing style option runs it and is told,
through a standard deprecation warning, that the option is ignored, which release removes
it, and what to do instead.

**Why this priority**: Today the options fail silently; callers believe they get a
force-directed, hierarchical or 45° layout and do not. The warning is the core of the
feature.

**Independent Test**: Create a layout configuration with each option set and check that one
deprecation warning per option is emitted, naming the option, the removal release and the
replacement.

**Acceptance Scenarios**:

1. **Given** a configuration created with an algorithm value, **When** it is created,
   **Then** a deprecation warning states that the option is ignored, that the grid layout
   always runs, that the option will be removed in the next major release, and that the
   force-directed and hierarchical layouts can be called directly.
2. **Given** a configuration created with a routing style value, **When** it is created,
   **Then** a deprecation warning states that the option is ignored, that routing is always
   orthogonal, and that the option will be removed in the next major release.
3. **Given** a configuration that sets both options, **When** it is created, **Then** two
   warnings are emitted, one per option.
4. **Given** a caller who explicitly passes the current default value of an option,
   **When** the configuration is created, **Then** the warning is still emitted.
5. **Given** the warning, **When** it is reported, **Then** it points at the caller's line
   that created the configuration, not at library internals.

---

### User Story 2 - Callers who do not set the options see no change (Priority: P1)

A developer whose code never sets either option sees no warning and exactly the same
layout and routing as before.

**Why this priority**: Most callers use the defaults; deprecation must not add noise or
change their diagrams.

**Independent Test**: Lay out and route every corpus view with default settings, before and
after the change; compare positions, routes and emitted warnings.

**Acceptance Scenarios**:

1. **Given** a configuration created without either option, **When** it is created and
   used, **Then** no deprecation warning is emitted.
2. **Given** any view, **When** the one-call layout runs, with or without the deprecated
   options, **Then** node positions and connection routes are identical to those produced
   before this feature.
3. **Given** an invalid value for either option, **When** the configuration is created,
   **Then** it is rejected with the same error as before.

---

### User Story 3 - The result reports what actually ran (Priority: P2)

A developer reading the layout result sees the layout that actually ran, not the ignored
request.

**Why this priority**: The current result repeats the ignored value and so confirms the
caller's wrong belief.

**Independent Test**: Run the one-call layout with and without an algorithm value and read
the algorithm reported in the result.

**Acceptance Scenarios**:

1. **Given** any configuration, **When** the one-call layout runs, **Then** the result
   reports the grid layout as the algorithm used, whatever value was requested.
2. **Given** a configuration with a routing style value, **When** the one-call layout runs,
   **Then** the result's quality metrics still contain the routing style entry until the
   option is removed, and the release notes mark that entry as deprecated.

---

### User Story 4 - Documentation tells the truth (Priority: P2)

A developer reading the user guide, the API reference or the AI reference learns that the
two options are deprecated, what runs instead, and how to call the alternative layouts
directly.

**Why this priority**: Feature 010 requires deprecated APIs to carry a deprecation notice
with version and replacement.

**Independent Test**: Search the documentation for the two options and check every mention.

**Acceptance Scenarios**:

1. **Given** the API reference for the layout configuration, **When** it is read, **Then**
   both options carry a deprecation notice with the release that deprecates them, the
   removal release and the replacement.
2. **Given** the layout user guide, **When** it is read, **Then** its examples do not set
   either option, and it shows how to run the force-directed or hierarchical layout
   directly, with their known limitations.
3. **Given** the release notes for the release that ships this feature, **When** they are
   read, **Then** they list the deprecation and the change to the reported algorithm.
4. **Given** the project README, **When** its layout section is read, **Then** auto-layout and
   auto-route are presented as stable (no BETA label), its quick-start example runs as
   written, and it links to the current user guide rather than to older feature specs.

### Edge Cases

- A configuration is copied or rebuilt from another one (for example with modified
  fields): the warning is emitted only if the caller sets a deprecated option, not because
  the library copies an existing value.
- Code that reads the option values back keeps working until removal: a value the caller set
  reads back unchanged; an option that was not set reads back as "not set" (no value) instead
  of the old default, and the release notes say so.
- Callers that turn warnings into errors (strict test settings) get an error at the line
  that sets a deprecated option, which is the intended signal.
- The library's own code and tests set neither option, so the library itself emits no
  deprecation warning.
- The standalone force-directed and hierarchical layouts do not depend on either option
  and emit no warning when called directly.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Setting the algorithm option when creating a layout configuration MUST emit
  one deprecation warning, whatever the value, including the default value.
- **FR-002**: Setting the routing style option when creating a layout configuration MUST
  emit one deprecation warning, whatever the value, including the default value.
- **FR-003**: Each warning MUST name the option, state that it has no effect, name the
  removal release (the next major release) and give the replacement: nothing for routing
  style (routing is always orthogonal); for algorithm, the grid layout always runs and the
  alternative layouts can be called directly.
- **FR-004**: Each warning MUST be attributed to the caller's code that created the
  configuration.
- **FR-005**: Creating a configuration without either option MUST emit no deprecation
  warning.
- **FR-006**: Invalid values for either option MUST still be rejected with the existing
  error.
- **FR-007**: Layout and routing output MUST be identical to the current behaviour for every
  combination of options.
- **FR-008**: The one-call layout result MUST report the grid layout as the algorithm used.
- **FR-009**: The routing style entry in the result's quality metrics MUST be kept until
  removal.
- **FR-010**: The force-directed and hierarchical layouts MUST remain callable directly,
  unchanged and without deprecation warnings.
- **FR-011**: The library's own code, examples, documentation snippets and tests MUST NOT
  set either option, except tests that check the warning itself.
- **FR-012**: The API reference MUST mark both options with a deprecation notice giving the
  deprecating release, the removal release and the replacement.
- **FR-013**: The user guide and the AI reference MUST describe both options as deprecated
  and show how to call the alternative layouts directly, with their known limitations
  (failure on notes and groups; overlaps with force-directed).
- **FR-014**: The release notes MUST list the deprecation and the change to the reported
  algorithm.
- **FR-015**: The README MUST present auto-layout and auto-route as stable (remove the BETA
  label and status note), MUST describe layout and routing without implying that the
  algorithm option selects a layout, MUST contain a quick-start example that runs against
  the current API, and MUST link to the current user guide instead of the feature 011
  specification documents.

### Key Entities

- **Layout configuration**: the settings of the one-call layout; gains a deprecation status
  for its algorithm and routing style options.
- **Layout result**: success flag, counts, timing, warnings, quality metrics and the
  algorithm that ran (now always the grid layout for the one-call operation).
- **Deprecation warning**: the standard language-level warning emitted when a deprecated
  option is set; carries option name, removal release and replacement.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100 % of configurations that set a deprecated option produce exactly one
  warning per option set; 0 warnings for configurations that set neither.
- **SC-002**: 100 % of corpus views produce the same positions and routes before and after
  this feature, with and without the deprecated options.
- **SC-003**: The full test suite runs with 0 deprecation warnings raised by the library's
  own code and tests, apart from tests that assert the warning.
- **SC-004**: 0 mentions of either option in the documentation outside deprecation notices
  and the release notes.
- **SC-005**: A developer reading the warning alone can tell, without opening the
  documentation, what to change in their code.
- **SC-006**: The README quick-start example runs without error as written, and the README
  carries no BETA label for auto-layout or auto-route.

## Assumptions

- The project follows semantic versioning; the deprecation ships in the next minor release
  and the removal in the next major release (3.0.0).
- The legacy polyline helper that takes its own routing style argument is a separate,
  internal API and is out of scope.
- The low-level layout entry point that places nodes only keeps its current behaviour and
  its current reported algorithm.
- Fixing the defects of the force-directed and hierarchical layouts is out of scope; they
  are documented as known limitations.
