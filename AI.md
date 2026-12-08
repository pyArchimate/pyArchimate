# pyArchimate AI Reference

Machine-readable reference for the `pyArchimate` Python library. Intended for AI-assisted tooling,
documentation generation, and developer onboarding. No conversational language.

---

## Summary

A **Python-based engine for creating and manipulating enterprise architecture models using ArchiMate**,
enabling automation, integration, and "architecture-as-code" workflows.

It bridges the gap between **enterprise architecture modeling** and **modern software engineering
practices**, making architecture **scriptable, testable, and version-controlled**. Since v2.5.0 its
auto-layout and auto-routing also run from inside the Archi tool through two jArchi scripts.

---

## Overview

**pyArchimate** is a lightweight Python library for **programmatically creating, manipulating,
and persisting enterprise architecture models** using the **ArchiMate standard** (The Open Group).

It acts as an **"Architecture-as-Code" toolkit**, enabling developers and architects to build,
modify, and manage ArchiMate models using Python instead of GUI-based tools.

The library provides a **structured object model aligned with the ArchiMate metamodel**, allowing
users to represent architectural concepts (elements, relationships, views) and serialize them into
standard **ArchiMate XML files**.

- Current version: 2.6.0; requires Python 3.11+ (`>=3.11,<3.15`; Python 3.10 dropped in v2.0.0)
- License: GPL-3.0
- Elements span the full ArchiMate 3 layer stack: Strategy, Motivation, Business, Application,
  Technology, Physical, and Implementation
- No GUI: a file I/O and object model library designed for batch and scripting use
- Package structure:
  - `pyArchimate.model` — `Model` root container
  - `pyArchimate.element` / `pyArchimate.relationship` — `Element`, `Relationship`, type definitions and relationship validation
  - `pyArchimate.view` — `View`, `Node`, `Connection`, `Profile`, `Point`, `Position`
  - `pyArchimate.view.layout` — layout, routing, formatting and route validation
  - `pyArchimate.readers` / `pyArchimate.writers` — format adapters
  - `pyArchimate.viewpoint` / `pyArchimate.viewpoint_registry` — viewpoint definitions and registry
  - `pyArchimate.derivation` — derived-relationship computation
  - `pyArchimate.bridge` — JSON bridge used by the jArchi scripts
  - `pyArchimate.helpers` — diagram, property and logging helpers
  - `pyArchimate.enums`, `pyArchimate.exceptions`, `pyArchimate.constants` — support modules
  - `pyArchimate.pyArchimate` — compatibility shim re-exporting the public API

---

## Core Purpose

pyArchimate is intended to:

- Automate creation and maintenance of enterprise architecture models
- Enable integration of architecture modelling into **CI/CD pipelines or scripts**
- Provide a programmable alternative to tools like Archi
- Support **model transformation, validation, and generation workflows**
- Facilitate **Architecture-as-Code practices**
- Bring automatic layout and orthogonal routing to Archi users without writing Python (jArchi bridge)

---

## Conceptual Model (Metamodel Support)

Key ArchiMate concepts implemented as Python objects:

### Model

Root container for all architectural data. Holds elements, relationships, views, and profiles.
Represents the full enterprise architecture.

### View (Diagram)

Visual representation of part of the model. Contains nodes and connections.
Used to communicate architecture to stakeholders.

### Element

Core building blocks (e.g., Business Actor, Application Component).
Represent structural or behavioural concepts. Types are defined by the `ArchiType` enum.

### Relationship

Defines how elements interact (e.g., association, flow, assignment).

### Node

Visual instance of an element within a view.

### Connection

Visual representation of a relationship between nodes.

### Profile (Stereotype / Specialization)

An ArchiMate specialization or stereotype that extends a base element or relationship type.
Allows domain-specific customization of standard ArchiMate types with custom names and styling.

### Viewpoint

A standard ArchiMate perspective targeting a stakeholder group; 13 standard viewpoints are
defined in `pyArchimate.viewpoint_registry` and identified by canonical slugs.

---

## Key Features & Functionality

### File Handling & Persistence

- Read existing ArchiMate models from XML
- Write/export models to ArchiMate-compliant XML
- Round-trip editing (load → modify → save)
- `.archimate` files are ZIP archives; `Model.read()` detects them and extracts `model.xml` first
- `Model.write()` without `writer` picks the format from the extension: `.archimate` → Archi writer; other extensions → Open Group exchange writer; a `.svg` path writes the first view as SVG
- Do not reuse a `Model` instance for several `read()` calls; each load needs a fresh `Model()` to avoid merging data

### Model Creation & Management

- Create models from scratch programmatically
- Define architecture layers and structures
- Maintain centralised architecture repositories in code

### CRUD Operations on Architecture Artefacts

- Create, update, and delete elements, relationships, and views/diagrams
- Enables full lifecycle management of architecture components

### Diagram (View) Management

- Create and manage diagrams programmatically
- Add/remove nodes and connections
- Control layout structure (logical positioning; limited styling)
- `view.add_connection(rel)` auto-resolves source and target from nodes already in the view
- `view.adjust(ref, x, y, w, h)` moves/resizes an existing node; only given fields change
- `view.duplicate(name)` deep-copies a view (nodes, connections, styling) into the same model

### Metamodel Compliance

- Enforces ArchiMate structure and relationship rules
- Ensures models remain valid and interoperable

### Separation of Logical vs Visual Layers

- Logical layer: elements and relationships
- Visual layer: nodes and connections in views
- Allows reuse of elements across multiple diagrams

### Automation & Scripting

- Integrate with Python scripts for bulk model generation, migration, and refactoring
- Useful for DevOps pipelines and model synchronization with codebases

### Extensibility

- Python-native; easy to extend or wrap
- Composable with data pipelines, APIs, and other modelling or visualization tools
- Custom readers: a function `reader(model, root)` registered in `pyArchimate.constants.MODEL_READER_REGISTRY` (a list of `ReaderEntry(tag_key, loader)` tried in order; first entry whose `tag_key` appears in the lower-cased XML root tag wins; `loader` is a zero-argument callable returning the reader). Built-in tag keys: `opengroup`, `archimate`, `aml` (deprecated). Readers handle XML input only
- Custom writers: a callable `writer(model, file_path)` passed to `model.write(path, writer=callable)`, or registered with `pyArchimate.writers.register_writer(key, callable)` and used as `writer="key"`
- Custom validation rules via `checker_rules.yml` or programmatic checks

### Lightweight Design

- Minimal overhead; easy installation (`pip install pyArchimate`)
- Suitable for embedding in larger systems

### Cross-Tool Compatibility

- Outputs standard ArchiMate XML
- Compatible with Archi and other EA platforms supporting ArchiMate

### Properties & Metadata

- Attach arbitrary key/value metadata to elements, relationships, and views via `prop(key, value)`
- Access all properties with `props` (returns dict); remove with `remove_prop(key)`
- Free-text documentation via the `desc` attribute on elements and relationships
- `embed_props()` / `expand_props()` for round-tripping properties through tools that strip them (e.g. ARIS); `embed_props()` empties `props` after serialising them into `desc`

### Search & Filter

- `find_elements(name, elem_type)` — exact match by name and/or type
- `find_relationships(rel_type, elem, direction)` — directional relationship lookup (`direction="out"` etc.)
- `filter_elements(predicate)` / `filter_relationships(predicate)` / `filter_views(predicate)` — lambda filtering

### Validation

- `check_valid_relationship(rel_type, source_type, target_type)` — validate against ArchiMate rules; with `raise_flg=True` raises `ArchimateRelationshipError` on invalid combinations
- `get_default_rel_type(source_type, target_type)` — return preferred valid relationship type (e.g. `Realization` for ApplicationComponent → ApplicationService)
- `model.check_invalid_conn()` — return list of broken connection IDs in the model
- `model.check_invalid_relationships()` — return relationship UUIDs failing the metamodel
- `model.check_conflicting_composition_aggregation()` — flag element pairs with both a Composition and an Aggregation directly between them

**Scope**: the checks above validate that each *explicit* relationship already present in the
model is legal per the ArchiMate 3.2 relationship matrix (conformance). See **Derivation** below
for the separate, read-only capability that reasons about relationships *implied* across
intermediate elements.

### Derivation

Read-only computation of the ArchiMate 3.2 Appendix B.2 "certain" derivation rules (DR2, DR3,
DR5, DR7, DR8) across two-step, in-line relationship chains involving Composition, Aggregation,
Assignment, Realization (structural), Serving (dependency), and Triggering/Flow (dynamic). By
default, Access, Influence, Specialization, and Association are excluded and left to a human
reviewer. Note this is not a single uniform "weakest link" across all seven types: two structural
legs derive the weaker of the two (DR2), but Serving and the dynamic relationships combine via
separate, asymmetric rules (e.g. Triggering-then-structural derives Triggering per DR7, while
Flow-then-structural has no defined derivation at all). Nothing here writes to the model, an
element, a relationship, or a view. Chain discovery was generalized to N-hop chains in v2.2.0
(#173).

Passing `include_dependency=True` opts into one additional, best-effort rule from Appendix B.3
("potential" derivation, a lower-certainty tier than B.2): Influence-then-structural derives
Influence. Access and Association become eligible to participate in chains under this flag too,
but deliberately yield no derivation of their own (Access has direction/type variants and neither
Influence nor Association has a formal strength ordering, so no rule is invented for them).
Specialization remains fully out of scope either way. Default behavior (flag omitted or `False`)
is unchanged.

- `model.check_derivable_duplicates(include_dependency=False)` — scan the model for explicit
  relationships that duplicate what a two-step chain already implies; returns a list of
  `DuplicateFinding`, each citing the chain(s) that imply it
- `model.derive_relationship(source, target, include_dependency=False)` — compute the
  relationship(s) implied between two elements by any qualifying chain, without persisting the
  result; returns a list of `DerivedRelationship`, each rendering as `«derived» A -Type-> B` via
  `str()` so it can never be mistaken for a modeled relationship

### Idempotent Operations

- `get_or_create_element(elem_type, name, create_elem=False)` — safe for re-entrant scripts
- `get_or_create_relationship(rel_type, name, source, target, create_rel=False)` — same for relationships

### Model Merging

- `model.merge(file_path)` — combine a second model file into this one; deduplicates by UUID; only Archi and OpenGroup XML formats are accepted

### Element Visual Styling

- `element.set_fill_color(color)` / `element.get_fill_color()` — hex (`#RRGGBB`) or named color, or `None` for default; invalid format raises `ValueError`
- Supported named colors: red, green, blue, yellow, orange, purple, pink, brown, gray, white, black
- `element.set_line_color(color)` / `element.get_line_color()` — border colour
- `element.set_line_width(width)` / `element.get_line_width()` — border width in pixels (≥ 0); negative raises `ValueError`, non-numeric raises `TypeError`
- `element.set_transparency(alpha)` / `element.get_transparency()` — opacity `0.0` (transparent) to `1.0` (opaque); out of range raises `ValueError`
- `element.set_visual_style(fill_color, line_color, line_width, transparency)` — set all style properties at once
- `element.get_visual_style()` — dict with keys `fillColor`, `lineColor`, `lineWidth`, `transparency` (only set values)
- `element.reset_visual_style()` — revert all visual overrides to defaults
- All visual properties are preserved during XML export/import round-trips

### Node Styling

- `node.fill_color` / `node.line_color` — hex colour strings (`#RRGGBB`)
- `model.default_theme(theme)` — apply built-in ArchiMate or ARIS colour palette to all nodes

### Element Hierarchy

- `model.add_child(parent_uuid, child_uuid)` — create parent-child relationship between two elements; raises `KeyError` for unknown UUIDs, `ValueError` if the child already has a parent, a cycle would be created, or max depth is exceeded
- `model.remove_child(parent_uuid, child_uuid)` — orphan a child element (leaves it in the model); raises `ValueError` if not actually a child
- `model.get_parent(elem_uuid)` — return parent Element or `None` if root
- `model.get_children(elem_uuid)` — list of direct child Elements
- `model.get_ancestors(elem_uuid)` — list from the element itself up to the root `[elem, parent, grandparent, ..., root]`
- `model.get_descendants(elem_uuid)` — breadth-first list of all descendants (excludes the element itself)
- `model.get_siblings(elem_uuid)` — elements sharing the same parent (excludes the element itself)
- `model.get_root_elements()` — elements with no parent
- `model.get_leaf_elements()` — elements with no children
- `model.get_depth(elem_uuid)` — nesting depth (0 = root)
- `model.find_by_hierarchy_path(path)` — path query e.g. `'/Parent/Child'`; supports wildcard `'*'` at any level
- Cycle detection prevents invalid hierarchies; max depth configurable via `MAX_DEPTH` (`pyArchimate.constants`, default 5)
- Single parent per element (tree, not DAG)
- Performance: cycle detection < 1 ms; queries < 10 ms on 1000+ element models
- Hierarchy is preserved across XML export/import round-trips

### Profile Support (Stereotype / Specialization)

- `Profile(name, concept, uuid=None, model=None)` — define an ArchiMate specialization (e.g. "Custom Service")
- `model.add_profile(name, concept, uuid=None)` — create a `Profile` and register it on this model in one call (equivalent to `Profile(..., model=model)`)
- `model.get_profile(name)` — look up a registered profile by name; `None` if not found
- `model.profiles` — list of all `Profile` instances registered on this model
- `profile.name` — profile display name
- `profile.concept` — ArchiMate base type (e.g. `"ApplicationService"`)
- `profile.uuid` — unique identifier
- `profile.delete()` — remove profile and clear all element/relationship references
- `model.add(profile)` — create element with profile by passing Profile instance directly as `concept_type`; extracts UUID and ArchiType automatically
- Element/Relationship `profile_id` — UUID of assigned profile (or `None` if unassigned)
- Element/Relationship `profile_name` — human-readable profile name (or `None`)
- `apply_profile_styles(view, mapping)` — recursively apply fill/line/font colours to nodes based on element profile; mapping keys are profile names, values are hex strings or dicts with `fill_color`, `line_color`, `font_color` keys
- `profile.fill_color` — default fill color for elements carrying this stereotype (hex or named color, normalized to lower-case hex); `None` if unset
- `element.get_profile()` / `element.set_profile(name)` / `element.reset_profile()` — object-based profile accessors alongside the legacy `profile_id`/`profile_name` string properties; `set_profile` raises `ValueError` if no profile with that name exists for the element's concept type
- `node.get_effective_fill_color()` — resolves a node's rendered fill color: the node's own explicit color, else the element's own explicit color, else the element's assigned profile's `fill_color`, else `None` (caller/theme default applies)
- Stereotype `fill_color` round-trips through both `.archimate` and OpenGroup Exchange `.xml`; a profile with no color configured contributes nothing, so existing models render unchanged

### Annotation Connectors (Visual Notes & Labels)

- `view.add(None, x, y, w, h, node_type="Label", label="...")` — create a visual label/note node (no backing element)
- `view.connect_note(note, target, uuid=None)` — draw annotation-only connector from label to another node without requiring a backing Relationship; `note` and `target` may be Node, Element, or UUID
- `Connection.concept` — returns `None` for annotation-only connectors (e.g. note-to-element lines); returns Relationship otherwise
- `Connection.type` — returns `None` for annotation-only connectors; returns relationship type string otherwise
- `Connection.name` — returns `None` for annotation-only connectors; returns relationship name otherwise
- SVG export renders Label nodes as folded-corner sticky notes (yellow background with dog-ear corner) with left-aligned text

### Junction Type Semantics

- `element.set_junction_type(type_str)` — set junction semantics: `'and'`, `'or'`, or `'xor'` (case-insensitive); `None` clears
- `element.get_junction_type()` — return current junction type or `None`
- Types are validated on set (invalid raises `ValueError`) and preserved in round-trip exports

### Viewpoint Support

- `element.assign_viewpoint(viewpoint_id)` — assign a canonical ArchiMate 3.x viewpoint slug to an element
- `element.remove_viewpoint(viewpoint_id)` — remove a viewpoint assignment
- `element.viewpoints` — list of assigned viewpoint slugs
- `view.set_primary_viewpoint(viewpoint_id)` — set the primary viewpoint for a view
- `view.primary_viewpoint` — read the primary viewpoint slug
- `model.get_viewpoints()` — return all 13 standard ArchiMate 3.x `Viewpoint` objects (each with `id` (the slug), `name`, `description`)
- `model.get_elements_by_viewpoint(viewpoint_id)` — elements assigned to a viewpoint
- `model.get_views_by_viewpoint(viewpoint_id)` — views whose primary viewpoint matches
- `pyArchimate.viewpoint_registry.STANDARD_VIEWPOINTS` — list of the 13 `Viewpoint` objects; `get_viewpoint(slug)` returns one (or `None`); `validate_viewpoint_slug(slug)` raises `ValueError` listing the valid slugs
- `element.assign_viewpoint(slug)` / `element.remove_viewpoint(slug)` / `element.viewpoints` — element assignments (unknown slug → `ValueError` on assign)
- Standard viewpoint slugs: `stakeholder`, `capability`, `organization`, `actor`, `technology`, `physical`, `service`, `implementation`, `migration`, `strategy`, `business`, `application`, `infrastructure`
- Viewpoints record membership only: no check of which element types a viewpoint allows
- All viewpoint slugs are validated against the standard registry

### Nested Nodes & Layout

- `node.add(elem, x, y, w, h)` — add a child node inside a parent (containment/grouping)
- `node.resize()` — auto-expand parent to fit children
- `node.distribute_connections()` — spread connection endpoints evenly along node edges

### Connection Routing

- `conn.l_shape()` / `conn.s_shape()` — route as L or S shape with auto-placed bendpoints
- `conn.add_bendpoint(Point)` / `conn.remove_all_bendpoints()` — manual waypoint control (`Point` from `pyArchimate.view`)

### View Auto-Layout

- `auto_layout(view, config)` — reposition all nodes in ArchiMate layer order on a coarse grid; does **not** modify connections; returns `LayoutResult`
- `auto_route(view, config)` — recompute all connection paths as obstacle-avoiding orthogonal polylines using A* on a grid obstacle map, with post-routing crossing reduction; does **not** modify node positions; returns `LayoutResult` (includes `node_moves` if `allow_node_move=True`)
- `apply_layout(view, config)` — convenience wrapper: calls `auto_layout` then `auto_route` with a default `RoutingConfig`; returns combined `LayoutResult` with `algorithm_used="auto_layout"`
- `apply_format(view, config)` — standardize element sizes (120×55), fonts (Segoe UI 9pt), and optional grid alignment (`alignment="grid"` snaps to `grid_size`) without repositioning; supports element exclusion; returns `LayoutResult`
- `undo_layout(view)` — revert the last layout/format operation (stub; full transaction rollback planned); returns `LayoutResult`
- Import from `pyArchimate.view.layout`
- Layer direction: `"vertical"` (Business top, Application middle, Technology bottom) or `"horizontal"` (layers stacked left-to-right)
- `auto_route` uses multi-pass conflict resolution; escalating crossing penalties re-route connections that pass through node bounding boxes or cross each other twice
- Connection routing: obstacle map inflates each node by `node_clearance` (default 25 px), then an A* search (Manhattan distance plus unavoidable turns, ties broken on larger cost) finds an orthogonal path with few turns
- Routing fallback chain: A* → A* with node clearance relaxed to 0 → route around the outside of all nodes; result always orthogonal; each fallback reported in `LayoutResult.warnings`
- Groups and other containers are not obstacles (routes may cross a group's area); an obstacle containing a connection's own end point is passable for that connection only
- `auto_route` keeps first and last bendpoints just outside each node, within the node's span, on whole pixels, so `projection` and `orthogonal` anchor models agree
- Standalone algorithm classes (not used by `apply_layout`): `get_algorithm("force_directed")` / `get_algorithm("hierarchical")` from `pyArchimate.view.layout.algorithms`; call `.apply(view, LayoutConfig(...))`, then `auto_route` (they place nodes only, no grid snapping, no routing). Force-directed: spring-embedder with repulsion, attraction, damping, early exit below 0.01 px movement. Hierarchical: Sugiyama layer assignment, crossing minimization, node ordering. Both accept `layer_priority` `"mandatory"` / `"soft"`
- Invalid algorithm name, spacing/margin or configuration values raise `ValueError`; operations have no timeout
- Performance: `auto_route` < 200 ms for a 16-node view; about 17 s for 500 nodes / 1 000 connections (`reduce_crossings=False` saves roughly a sixth); hierarchical class < 1 s and force-directed class < 5 s for 500 elements

### Archi Integration (jArchi Bridge)

- Archi users run pyArchimate's layout and routing from inside Archi through two jArchi scripts (`scripts/jarchi/`): **pyArchimate Auto-Route** (re-route connections, nodes never move) and **pyArchimate Auto-Layout** (re-position nodes by layer, then route)
- Requirements: Archi 5.8+, jArchi scripting plug-in 1.12+, Python 3.11–3.14 with pyArchimate ≥ 2.5.0 in a dedicated virtual environment; macOS, Windows or Linux
- Works on the selected views: views in the model tree, a folder (every view in it and its sub-folders), the background of an open view, or boxes/connections in an open view (their view); each view processed once; sketch and canvas views skipped
- Script flow: selected views written to a temporary JSON file → `<python> -m pyArchimate.bridge run` → views rebuilt as if read from `.archimate` → `auto_route` / `apply_layout` → only changed geometry returned → applied as one change
- The whole run is **one Undo step** (*Undo pyArchimate Auto-Route* / *Undo pyArchimate Auto-Layout*); the model is left unchanged on any error, with a message naming the cause
- Results are identical to calling `auto_route` / `apply_layout` directly on the same view; names, documentation, properties, colours, fonts and model content are never changed; nothing is added, deleted or renamed
- Auto-Layout: elements inside a group or nested in another element stay inside it at their place; groups, notes and references get their own row below the layers
- Per-view report statuses: `updated` (with node/connection counts), `unchanged`, `skipped` (e.g. empty view, or no connection for Auto-Route), `failed` (other views unaffected); `note:` lines are informational
- Settings in `pyarchimate-settings.js` (read at each run; invalid values stop the run, nothing changed):
  - `PYTHON` (default `""`; empty = search `python3`, `py -3`, `python`; Windows paths need doubled backslashes)
  - `TIMEOUT_SECONDS` (default 300)
  - `GRID_SIZE` (default 80, range 10–1000)
  - `LAYER_DIRECTION` (`"vertical"` default, or `"horizontal"`)
  - `ROUTING` (default `{}`; allowed keys `node_clearance`, `min_segment_gap`, `min_turn_segment`, `reduce_crossings`, `crossing_penalty`; ignored by Auto-Layout)
  - `KEEP_TEMP_FILES` (default `false`; keeps request/response files for bug reports)
  - `ASK_BEFORE_RUN` (default `false`; Auto-Layout asks for grid size and direction)
- Installer: stand-alone executables for macOS (universal2), Windows (`…-windows-x86_64.exe`) and Linux (`…-linux-x86_64.tar.gz`) attached to each GitHub release (since v2.5.0), built with PyInstaller (`scripts/build_jarchi_installer.py`) and unsigned; or `scripts/jarchi/install.py` run with any Python 3. Creates or reuses a virtual environment (default `~/.venvs/pyarchimate`), installs `pyArchimate>=2.5`, checks `python -m pyArchimate.bridge version` answers protocol 1, copies the scripts into the `pyArchimate` sub-folder of Archi's scripts folder (read from jArchi preferences, else `~/Documents/Archi/scripts`) and sets `PYTHON`; needs Python 3.11–3.14; re-running upgrades and keeps existing settings; refuses to write into a `pyArchimate` folder that is a link
- Installer options: `--yes`, `--venv DIR`, `--python PATH`, `--base-python PATH`, `--scripts-dir DIR`, `--package SPEC`
- Bridge command (JSON over standard input/output, protocol version 1): `python -m pyArchimate.bridge run|version` or the `pyarchimate-bridge` entry point; `version` prints `pyarchimate_version`, `protocol`, `operations` (`["route", "layout"]`); log messages go to standard error; exit codes 0 (ok; single views may still be `failed`), 2 (request error: `BAD_REQUEST`, `PROTOCOL_MISMATCH`, `INVALID_SETTING`), 3 (internal error), 64 (usage)
- Python API: `from pyArchimate.bridge import run_request, PROTOCOL_VERSION`; `run_request(data)` takes a request dict (`protocol`, `operation` = `"route"` or `"layout"`, `settings`, `views`) and returns a response dict with one result per view (`updated`, `unchanged`, `skipped` or `failed`)
- Geometry returned in Archi coordinates: node bounds relative to their parent, Archi relative bendpoints (`startX`, ...); type names are jArchi's (`business-actor`, `serving-relationship`); node kinds `element`, `group`, `note`, `reference`
- Protocol types in `pyArchimate.bridge.protocol`: `BridgeRequest`, `Settings`, `ViewDescription`, `NodeDescription`, `ConnectionDescription`, `Bounds`, `Bendpoint`, `BridgeResponse`, `ViewResult`, `BridgeRequestError`; JSON schema at `specs/021-jarchi-layout-bridge/contracts/bridge-protocol.schema.json`
- No network access in the bridge; the interpreter path comes from the user's settings, never from the model
- Guides: `docs/guides/jarchi-getting-started.rst` (install + two worked examples on `examples/jarchi/getting-started.archimate`), `docs/guides/jarchi.rst` (reference), `docs/api/bridge.rst` (bridge API)

### SVG Export

- `view.to_svg(filepath=None, show_stereotypes=False)` — render a view to a self-contained SVG string; optionally write to file
- `show_stereotypes` (bool, default False) — if True, render each element's profile name as a «stereotype» label (in smaller italic font) above the element name
- Renders full ArchiMate-compliant element symbols (30+ element types) with layer-specific icons (Business, Application, Technology, Motivation, Strategy, Physical, Implementation layers)
- Applies ArchiMate colour palette by element layer; respects per-node `fill_color` overrides
- Relationship-specific line styles and arrowhead markers: filled/hollow triangles, diamonds (Composition/Aggregation), open arrows (Access), dashed lines (Influence, Realization)
- Preserves stored bendpoints from the model; connection endpoints clipped orthogonally at element boundaries
- Renders relationship type labels on connections; Influence relationships include strength annotation
- Supports special element types: Or/And Junctions (circle), Grouping (dashed L-border with tab label), Group (solid grey)
- Renders Label nodes as folded-corner sticky notes (yellow background with dog-ear corner) instead of generic boxes; text appears left-aligned
- Containment relationships (Composition/Aggregation where target is a visual child) suppressed as redundant with container boundaries
- No external tools required; suitable for CI pipelines and automated reporting

---

## Typical Use Cases

### Architecture-as-Code

Define enterprise architecture in Python, version-control with Git, and automate updates.

### Model Generation

Generate diagrams from infrastructure definitions, cloud configurations,
or microservice architecture inventories.

### Model Transformation

Convert or refactor existing models; apply bulk updates across large architectures.

### DevOps Integration

Embed architecture validation in pipelines; ensure architecture consistency with deployments.

### Analysis & Reporting

Extract relationships and dependencies; build custom analytics or reports on architecture data.

### Diagram Tidying in Archi

Re-route connections or re-arrange whole views of a model open in Archi through the jArchi
scripts, with one Undo step per run.

---

## Strengths

- Programmatic control over architecture models
- Strong alignment with ArchiMate standard
- Lightweight and easy to integrate
- Enables automation — a major gap in traditional EA tools
- Layout and routing usable from Python and from inside Archi with identical results

---

## Limitations (Important Context)

- No built-in graphical editor (code-first only)
- Layout automation available but no GUI-based constraint editor; algorithmic layout via `auto_layout()` (layer-ordered grid) and `auto_route()` (A* obstacle-avoiding orthogonal routing), or the combined `apply_layout()` convenience function
- Routing is not label-aware; in dense layouts the 20 px gap between parallel routes takes precedence over the 40 px minimum post-turn segment
- Standalone force-directed and hierarchical classes return `success=False` on views containing items without an ArchiMate element type (notes, groups); the force-directed layout can leave nodes overlapping, and routing over overlapping nodes can fail `validate_routing`; neither snaps to the grid nor routes connections
- Requires understanding of ArchiMate concepts
- SVG export available via `view.to_svg()`; full interactive editing still requires external tools (e.g., Archi)
- Archi integration (jArchi bridge) tested by hand in Archi on macOS only; the scripts block Archi's window while they run (a 500-box view can take about 100 s)
- jArchi bridge: connections drawn from a note or a group, and connections attached to another connection, are left as drawn; read-only models are only detected when the change is refused (reported `failed`); boxes stored with Archi's default size (`-1`) are treated as 120 × 55
- Not fully conformant to the complete ArchiMate 3.x specification (see Non-Conformances below; major gaps closed in v1.3.0)

---

## API Reference

### Writers (enum)

| Value | Format |
|---|---|
| `Writers.archi` | Archi tool `.archimate` XML (default) |
| `Writers.archimate` | OpenGroup ArchiMate Exchange XML |
| `Writers.csv` | CSV spreadsheet |

### Readers (enum)

| Value | Format |
|---|---|
| `Readers.archi` | Archi native `.archimate` XML (default) |
| `Readers.archimate` | OpenGroup ArchiMate Exchange XML |
| `Readers.aris` | **Deprecated since 1.4.0** — ARIS AML format; will be removed in a future version |

### Model (API)

| Method / Property | Description |
|---|---|
| `Model(name)` | Create a new empty model |
| `add(concept_type, name)` | Add element or view; `concept_type` may be string or Profile instance (which auto-extracts type & UUID); returns created object |
| `add_relationship(rel_type, source, target)` | Add typed relationship between two elements |
| `check_invalid_relationships()` | Re-validate all relationships against ArchiMate metamodel; returns list of relationship UUIDs that fail validation |
| `check_conflicting_composition_aggregation()` | Flag element pairs with both a Composition and an Aggregation relationship directly between them, in either direction (mutually exclusive per the ArchiMate 3.x spec); returns list of `(composition_id, aggregation_id)` tuples |
| `check_derivable_duplicates(include_dependency=False)` | Read-only scan for explicit relationships that duplicate a two-step chain-implied relationship (ArchiMate 3.2 Appendix B.2 derivation rules; see "Derivation" above); returns list of `DuplicateFinding` |
| `derive_relationship(source, target, include_dependency=False)` | Read-only query for the relationship(s) implied between two elements by a qualifying chain, without persisting; returns list of `DerivedRelationship` |
| `read(file_path)` | Load model from file (auto-detects format, including ZIP `.archimate` archives) |
| `write(file_path, writer)` | Persist model; `writer` selects output format (`Writers` value, callable `writer(model, file_path)`, or key registered with `register_writer`); omitted → chosen from extension |
| `merge(file_path)` | Merge a second model file in; deduplicates by UUID |
| `find_elements(name, elem_type)` | Find elements by name and/or type string |
| `find_relationships(rel_type, elem, direction)` | Find relationships for an element |
| `filter_elements(predicate)` | Filter elements with a lambda predicate |
| `filter_relationships(predicate)` | Filter relationships with a lambda predicate |
| `filter_views(predicate)` | Filter views with a lambda predicate |
| `get_or_create_element(elem_type, name, create_elem)` | Idempotent element lookup or creation |
| `get_or_create_relationship(rel_type, name, src, tgt, create_rel)` | Idempotent relationship lookup or creation |
| `add_profile(name, concept, uuid)` | Create and register a `Profile` on this model; returns the new `Profile` |
| `get_profile(name)` | Look up a registered profile by name; `None` if not found |
| `profiles` | List of all `Profile` instances registered on this model |
| `add_child(parent_uuid, child_uuid)` | Create parent-child relationship between two elements |
| `remove_child(parent_uuid, child_uuid)` | Orphan a child (keeps it in the model) |
| `get_parent(elem_uuid)` | Parent element or `None` if root |
| `get_children(elem_uuid)` | Direct child elements |
| `get_ancestors(elem_uuid)` | Element itself and all ancestors up to root |
| `get_descendants(elem_uuid)` | All descendants in breadth-first order |
| `get_siblings(elem_uuid)` | Elements sharing the same parent |
| `get_root_elements()` | Elements with no parent |
| `get_leaf_elements()` | Elements with no children |
| `get_depth(elem_uuid)` | Nesting depth (0 = root) |
| `find_by_hierarchy_path(path)` | Path query e.g. `'/A/B'`; supports `'*'` wildcard |
| `get_viewpoints()` | All 13 standard ArchiMate 3.x Viewpoint objects |
| `get_elements_by_viewpoint(viewpoint_id)` | Elements assigned to a viewpoint slug |
| `get_views_by_viewpoint(viewpoint_id)` | Views whose primary viewpoint matches slug |
| `check_invalid_conn()` | Return list of connection IDs with broken references |
| `check_invalid_nodes()` | Return list of node IDs referencing unknown elements |
| `embed_props(remove_props)` | Serialise all properties into `desc` fields as JSON |
| `expand_props(clean_doc)` | Restore properties from embedded JSON in `desc` fields |
| `default_theme(theme)` | Apply colour theme (`"archi"` or `"aris"`) to all nodes |
| `elems_dict` | Elements keyed by UUID |
| `elements` | All elements in the model |
| `relationships` | All relationships in the model |
| `views` | All views in the model |

### Element (API)

| Method / Property | Description |
|---|---|
| `name` | Element name (read/write) |
| `type` | ArchiMate type string (read/write) |
| `desc` | Free-text documentation string |
| `uuid` | Unique identifier |
| `parent_uuid` | Parent element UUID or `None` if root |
| `viewpoints` | List of assigned canonical viewpoint slugs |
| `prop(key, value)` | Get (`value=None`) or set a metadata property |
| `props` | All properties as a `dict` |
| `remove_prop(key)` | Delete a property by key |
| `remove_folder()` | Remove this element's folder assignment |
| `assign_viewpoint(viewpoint_id)` | Assign a canonical ArchiMate 3.x viewpoint slug |
| `remove_viewpoint(viewpoint_id)` | Remove a viewpoint assignment |
| `set_fill_color(color)` | Fill colour: hex `#RRGGBB`, named color, or `None` |
| `get_fill_color()` | Current fill colour or `None` |
| `set_line_color(color)` | Border colour: hex `#RRGGBB`, named color, or `None` |
| `get_line_color()` | Current border colour or `None` |
| `set_line_width(width)` | Border width in pixels (≥ 0) or `None` for default |
| `get_line_width()` | Current border width or `None` |
| `set_transparency(alpha)` | Opacity `0.0`–`1.0` or `None` for default |
| `get_transparency()` | Current opacity or `None` |
| `set_visual_style(...)` | Set fill_color, line_color, line_width, transparency at once |
| `get_visual_style()` | Dict of all set visual style properties (`fillColor`, `lineColor`, `lineWidth`, `transparency`) |
| `reset_visual_style()` | Revert all visual overrides to defaults |
| `set_profile(profile_name)` | Assign an existing model profile matching this element's concept type; `ValueError` otherwise |
| `get_profile()` | Assigned `Profile` or `None` |
| `reset_profile()` | Clear the stereotype assignment |
| `set_junction_type(type_str)` | Junction semantics: `'and'`, `'or'`, `'xor'`, or `None` |
| `get_junction_type()` | Current junction type or `None` |

### Profile (API)

| Method / Property | Description |
|---|---|
| `Profile(name, concept, uuid=None, model=None)` | Create a new profile (stereotype/specialization); `concept` is ArchiMate type string (e.g. `"ApplicationService"`); `name` is display name |
| `name` | Profile display name (read/write) |
| `concept` | ArchiMate base type as string (read-only) |
| `uuid` | Unique identifier (read-only) |
| `fill_color` | Default fill colour for elements with this stereotype (normalized lower-case hex) or `None` |
| `delete()` | Remove profile and clear all element/relationship references |

### Relationship (API)

| Method / Property | Description |
|---|---|
| `type` | Relationship type string (read/write) |
| `source` | Source element |
| `target` | Target element |
| `desc` | Free-text documentation string |
| `uuid` | Unique identifier |
| `prop(key, value)` | Get or set a metadata property |
| `props` | All properties as a `dict` |
| `remove_prop(key)` | Delete a property by key |
| `access_type` | For Access relationships: `"Read"`, `"Write"`, `"ReadWrite"` |
| `influence_strength` | For Influence: `0–10`, `"+"`, `"++"`, `"-"`, `"--"` |
| `is_directed` | For Association: `True` if directed |

### View (API)

| Method / Property | Description |
|---|---|
| `add(elem, x, y, w, h)` | Add a node for an element at given coordinates; `node_type` can be `"Element"`, `"Label"` (annotation/note, `elem=None`, text via `label`), or `"Container"` |
| `add_connection(rel, source, target)` | Add a connection for a relationship between nodes; source/target auto-resolved from relationship if omitted |
| `adjust(ref, x, y, w, h)` | Move and/or resize a Node already in this view; `ref` may be Node, Element, or element UUID; only fields passed (non-None) are changed |
| `connect_note(note, target, uuid)` | Draw annotation-only connector line from a label/note to another node without requiring a backing Relationship; `note` and `target` may be Node, Element, or element UUID |
| `get_or_create_node(elem, elem_type, ...)` | Return existing node or create one if requested |
| `get_or_create_connection(rel, source, target, ...)` | Return existing connection or create one if requested |
| `set_primary_viewpoint(viewpoint_id)` | Set canonical ArchiMate 3.x viewpoint slug for this view |
| `primary_viewpoint` | Current primary viewpoint slug or `None` |
| `duplicate(name)` | Deep-copy this view into the same model; `name` defaults to `"<original> (copy)"` if omitted; returns new `View` |
| `delete()` | Remove this view and all its nodes and connections |
| `to_svg(filepath, show_stereotypes)` | Export view to SVG string; optionally write to file if `filepath` given; `show_stereotypes=True` renders profile names as «stereotype» labels |
| `prop(key, value)` | Get or set a view-level property |
| `remove_prop(key)` | Delete a property by key |
| `remove_folder()` | Remove this view's folder assignment |
| `nodes` | All nodes in the view |
| `conns` | All connections in the view |
| `name` | View name |

### Node (API)

| Method / Property | Description |
|---|---|
| `add(elem, x, y, w, h)` | Add a child node nested inside this node |
| `nodes` | Child nodes |
| `resize(max_in_row, ...)` | Auto-expand to fit children |
| `distribute_connections()` | Spread connection endpoints evenly along edges |
| `move(new_parent)` | Reparent node to a different Node or View within the same diagram |
| `delete(recurse, delete_from_model)` | Delete node and its connections; optionally cascade to children or remove backing element |
| `out_conns(rel_type)` | Outgoing connections, optionally filtered by type |
| `in_conns(rel_type)` | Incoming connections, optionally filtered by type |
| `fill_color` | Fill colour as `#RRGGBB` |
| `line_color` | Border colour as `#RRGGBB` |
| `get_effective_fill_color()` | Resolved fill colour: node → element → profile `fill_color` → `None` |
| `x`, `y`, `w`, `h` | Position and dimensions |
| `concept` | Underlying element or relationship |

### Connection (API)

| Method / Property | Description |
|---|---|
| `l_shape()` | Route as L-shape with one auto bendpoint |
| `s_shape()` | Route as S-shape with two auto bendpoints |
| `add_bendpoint(Point)` | Append a waypoint to the connection path |
| `set_bendpoint(bp, index)` | Replace waypoint at index |
| `remove_all_bendpoints()` | Clear all waypoints |
| `get_all_bendpoints()` | Return list of all waypoints |
| `get_bendpoint(index)` | Return waypoint at index |
| `concept` | Referenced Relationship object, or `None` for annotation-only connector (e.g. note-to-element line) |
| `type` | ArchiMate relationship type string, or `None` for annotation-only connector |
| `name` | Relationship name, or `None` for annotation-only connector |
| `line_color` | Connection colour as `#RRGGBB` |
| `source` | Source node |
| `target` | Target node |

### Module-level Functions

| Function | Description |
|---|---|
| `check_valid_relationship(rel_type, src_type, tgt_type, raise_flg)` | Validate rel type against ArchiMate rules; returns False on invalid input instead of raising KeyError; raises `ArchimateRelationshipError` when `raise_flg=True` |
| `get_default_rel_type(source_type, target_type)` | Return preferred valid relationship type |
| `parse_bool(value)` | Parse XML boolean string per W3C xsd:boolean (`"true"`, `"1"` → `True`; everything else → `False`) |
| `log_set_level(level)` | Set logging verbosity (standard `logging` levels) |
| `log_to_file(path)` | Redirect log output to a file |
| `log_to_stderr()` | Redirect log output to stderr |

### Exceptions (`pyArchimate.exceptions`)

| Name | Description |
|---|---|
| `ArchimateError` | Base class of all pyArchimate exceptions; `except ArchimateError` catches the whole family |
| `ArchimateRelationshipError` | Raised for invalid relationship type combinations (e.g. `check_valid_relationship(..., raise_flg=True)`); importable from the top-level package |

### Viewpoints (`pyArchimate.viewpoint`, `pyArchimate.viewpoint_registry`)

| Name | Description |
|---|---|
| `STANDARD_VIEWPOINTS` | List of the 13 standard `Viewpoint` objects |
| `Viewpoint.id` / `Viewpoint.name` / `Viewpoint.description` | Canonical slug, display name, purpose |
| `get_viewpoint(slug)` | The `Viewpoint` for a slug, or `None` |
| `validate_viewpoint_slug(slug)` | Raise `ValueError` (listing valid slugs) for an unknown slug |

### Derivation (`pyArchimate.derivation`)

| Name | Description |
|---|---|
| `DerivedRelationship` | Transient result of `model.derive_relationship(...)`; `source`, `target`, `type`, `chain`, `is_derived=True`; never registered in any model dict. Also importable from the top-level `pyArchimate` package. |
| `DuplicateFinding` | Result of `model.check_derivable_duplicates()`; pairs an existing `relationship` with the `implying_chains` that duplicate it. Also importable from the top-level `pyArchimate` package. |
| `RelationshipChain` | Two existing relationships (`leg1`, `leg2`) sharing a common intermediate element. Only available via `pyArchimate.derivation` — not re-exported at the top level. |
| `derive_between(model, source, target, include_dependency=False)` | Module-level function backing `model.derive_relationship(...)`. Also importable from the top-level `pyArchimate` package. |
| `find_duplicate_relationships(model, include_dependency=False)` | Module-level function backing `model.check_derivable_duplicates()`. Also importable from the top-level `pyArchimate` package. |

### Diagram Helper Functions (`pyArchimate.helpers`)

| Function | Description |
|---|---|
| `apply_profile_styles(view, mapping)` | Recursively apply fill/line/font colours to all nodes (including nested) based on element profile name; `mapping` keys are profile names, values are hex colour strings or dicts with `fill_color`, `line_color`, `font_color` keys |
| `get_or_create_node(owner, ...)` | Delegate node creation to Model/View helper methods |
| `get_or_create_connection(owner, ...)` | Delegate connection creation to View helper methods |

### Extension Registries

| Name | Description |
|---|---|
| `pyArchimate.constants.MODEL_READER_REGISTRY` | Ordered list of `ReaderEntry` objects; first `tag_key` found in the lower-cased root tag selects the reader |
| `pyArchimate.constants.ReaderEntry(tag_key, loader)` | Reader registration; `loader` is a zero-argument callable returning `reader(model, root)` |
| `pyArchimate.writers.register_writer(key, writer)` | Register a callable `writer(model, file_path)` under a name usable as `model.write(path, writer=key)` |

### Layout Functions (`pyArchimate.view.layout`)

| Function | Description |
|---|---|
| `auto_layout(view, config)` | Reposition all nodes in layer order on a coarse grid; does not touch connections; accepts `LayoutConfig`; returns `LayoutResult` |
| `auto_route(view, config)` | Recompute all connection paths as obstacle-avoiding orthogonal polylines; does not move nodes; accepts `RoutingConfig`; returns `LayoutResult` |
| `apply_layout(view, config)` | Convenience wrapper: runs `auto_layout` then `auto_route` (default `RoutingConfig`); accepts `LayoutConfig`; returns combined `LayoutResult` |
| `apply_format(view, config)` | Standardize element sizes/fonts without repositioning; returns `LayoutResult` |
| `undo_layout(view)` | Revert the last layout/format operation (stub; transaction rollback planned); returns `LayoutResult` |
| `algorithms.get_algorithm(name)` | Return the standalone layout class (`"force_directed"` or `"hierarchical"`); instantiate and call `.apply(view, config)` |

### LayoutConfig (dataclass)

All fields are optional; defaults shown below.

| Field | Default | Description |
|---|---|---|
| `algorithm` | `None` | **Deprecated since 2.4.0, ignored, removed in 3.0.0.** Setting it, to any value, emits a `DeprecationWarning`; a set value reads back unchanged; `apply_layout` always runs `auto_layout` + `auto_route`. Call `ForceDirectedLayout` / `HierarchicalLayout` from `view.layout.algorithms` directly instead |
| `spacing` | `50.0` | Minimum pixels between elements (algorithm classes only) |
| `margin` | `20.0` | Pixels around canvas edges; for `auto_layout`, offset of the grid from the canvas origin |
| `alignment` | `"free"` | `"free"` or `"grid"` (snap to grid; used by `apply_format`) |
| `grid_size` | `80.0` | Coarse grid cell size in pixels for grid snapping; nodes larger than one cell widen their column/row to whole multiples of the cell; used by `auto_layout` for node placement (larger value = more room between nodes) |
| `routing_style` | `None` | **Deprecated since 2.4.0, ignored, removed in 3.0.0.** Setting it emits a `DeprecationWarning`; routing is always orthogonal (`quality_metrics["routing_style"]` is always `"orthogonal"`) |
| `layer_priority` | `"mandatory"` | `"mandatory"` (enforce ArchiMate layers) or `"soft"`; used by the algorithm classes (`auto_layout` always uses layer bands) |
| `layer_direction` | `"vertical"` | `"vertical"` (Business top → Technology bottom) or `"horizontal"` (Business left → Technology right) |
| `high_degree_threshold` | `5` | Nodes with ≥ this many connections get their own sub-row (isolation padding) to reduce routing bottlenecks |
| `crossing_ordering` | `True` | `auto_layout` orders nodes inside each layer band by neighbour barycenter (alternating sweeps; a band wrapping over several rows is also ranked row by row) and keeps the order with the lowest score (straight-line crossings + 0.25 × lines through another node's cell), input order included (never worse on that score; deterministic). `False` = pre-2.6 layout, position for position. Must be a bool (`ValueError`) |
| `ordering_passes` | `8` | Ordering sweeps, integer 1–50 (`ValueError` otherwise); ignored when `crossing_ordering=False` |
| `excluded_element_ids` | `[]` | Element IDs excluded from repositioning |
| `node_size_constraints` | `{}` | Dict with `min_width`, `max_width`, `min_height`, `max_height` |

### RoutingConfig (dataclass)

All fields are optional; used by `auto_route`. Defaults shown below.

| Field | Default | Description |
|---|---|---|
| `node_clearance` | `25` | Avoidance zone inflated around each node side (px) |
| `min_segment_gap` | `20.0` | Minimum separation between collinear segments of different connections (px) |
| `min_turn_segment` | `40` | Minimum segment length after each L-turn (px) |
| `corner_clearance_pct` | `0.10` | Fraction of edge length reserved at each corner (0 < pct ≤ 0.50) |
| `corner_clearance_min` | `4.0` | Absolute floor for corner clearance (px) |
| `crossing_penalty` | `3.0` | A* cost added for entering a cell an earlier route already uses |
| `max_routing_passes` | `3` | Maximum re-routing passes for conflict resolution |
| `allow_node_move` | `False` | Last-resort: shift a blocking node ≤ `max_node_displacement` cells to open a corridor |
| `max_node_displacement` | `1` | Max cells a node may be shifted per move |
| `strict_invariants` | `False` | When `True`, `auto_route` asserts every waypoint list stays strictly orthogonal after each post-processing stage and raises `RoutingInvariantError` on violation |
| `reduce_crossings` | `True` | Crossing reduction (feature 019): order each edge's anchors like the far nodes, then after routing untangle edge fans and avoidable double crossings and touch up spacing. Every change is vetted by one guard (orthogonal, node clearance, `min_segment_gap`, `min_turn_segment`, ≤ +10 % length and ≤ +1 bend, fewer crossings). `False` reproduces the pre-019 routes exactly and saves roughly a sixth of routing time |

### RoutingInvariantError

Raised by `auto_route` when `RoutingConfig.strict_invariants=True` and a post-processing stage breaks orthogonality. Subclass of `RuntimeError`; carries `.stage` (the offending stage name) and `.detail` (human-readable description). Importable from `pyArchimate.view.layout`.

### validate_routing (`pyArchimate.view.layout`)

Read-only check that every connection in a target is strictly orthogonal and attaches inside the allowed edge-clearance range; never mutates input.

| Signature | `validate_routing(target, *, view_name=None, anchor_model="projection", config=None, edge_range=None, ortho_tol=0.5, edge_tol=..., marker_len=...) -> RoutingReport` |
|---|---|
| `target` | An in-memory `View`, or a path to an `.archimate`, `.xml` (Open Group exchange) or `.svg` file |
| `view_name` | Restrict model files to the view with this name (default: all views) |
| `anchor_model` | `"projection"` (SVG semantics, default), `"orthogonal"` (Archi's default `OrthogonalAnchor` rendering), or `"chopbox"` (Archi with orthogonal anchors disabled) |
| `config` | `RoutingConfig` whose `corner_clearance_pct` defines the edge range (`p = max(corner_clearance_pct, 0.05)`, endpoints in `[p, 1 - p]`) |
| `edge_range` | Explicit `(lo, hi)` override, clamped to `[0.05, 0.95]` |

Rules checked: orthogonality (0.5 px tolerance); no U-turns, self-crossings or narrow loops (two opposite legs closer than `min_segment_gap`), including line ends computed by the anchor model; endpoints within the edge range.

Returns a `RoutingReport` (`.passed`, `.failed`, `.ok`, `.connections: tuple[ConnectionReport, ...]`, `.crossings: CrossingSummary | None`, `.format()` for a human-readable summary). Each `ConnectionReport` carries `.ok`, `.start`/`.end` (`EdgeHit`: `node_name`, `edge`, `fraction`), and `.violations: tuple[Violation, ...]` (`kind`, `segment_index`, `role`, `detail`).

A CLI wrapper is available at `scripts/validate_routing.py` (`--anchor-model` option; exit codes: `0` pass, `1` violations found, `2` usage error).

### crossing_summary (`pyArchimate.view.layout`)

`crossing_summary(target, *, view_name=None, anchor_model="projection", config=None) -> CrossingSummary` — same inputs as `validate_routing`; returns its `crossings` field. Informational only: crossings never fail a validation. `.format()` prints a one-line summary.

| `CrossingSummary` field | Meaning |
|---|---|
| `total` | Distinct perpendicular crossing points between pairs of drawn routes |
| `straight_line_reference` | Crossings of the centre-to-centre lines of the same connections (what any routing must roughly pay) |
| `excess` | `total - straight_line_reference` |
| `double_pairs` / `double_pairs_avoidable` | Route pairs crossing each other twice or more; avoidable when the loop between two consecutive crossings encloses no node other than the routes' own end nodes |
| `near_edge` / `near_edge_avoidable` | Crossings between two routes sharing an end node, near that node; avoidable when the loop back to the node encloses no other node |
| `records` | One `CrossingRecord` (`conn_a`, `conn_b`, `points`, `kind`, `avoidable`) per double pair or near-edge crossing |
| `bends` / `length` / `overlaps` | Route shape (feature 022, defaults `0` / `0.0` / `0`, after `records` so positional construction still works): direction changes, total Manhattan length, exact collinear overlaps between different routes |

### LayoutResult (dataclass)

| Field | Type | Description |
|---|---|---|
| `success` | `bool` | `True` if layout completed without error |
| `view_id` | `str` | UUID of the laid-out view |
| `algorithm_used` | `str` | `"auto_layout"` (from `auto_layout` and `apply_layout`), `"auto_route"`, `"format"`, `"undo"`, or the registry name for the standalone algorithm classes (`"force_directed"`, `"hierarchical"`) |
| `elements_processed` | `int` | Number of nodes repositioned or formatted |
| `connections_processed` | `int` | Number of connections routed |
| `layout_time_ms` | `float` | Wall-clock time for the operation |
| `quality_metrics` | `dict` | Algorithm-specific metrics (crossing count, variance, `routing_style`, etc.) |
| `error_message` | `str \| None` | Error description if `success=False` |
| `warnings` | `list[str]` | Non-fatal warnings (e.g. connections skipped due to no valid path, routing fallbacks) |
| `node_moves` | `list[NodeMove]` | Records of nodes shifted by routing-driven node-move fallback (when `allow_node_move=True`) |

### Bridge (`pyArchimate.bridge`)

| Name | Description |
|---|---|
| `run_request(data)` | Run a protocol-1 request dict (`protocol`, `operation` = `"route"`/`"layout"`, `settings`, `views`); returns a response dict with `views[i]["status"]` (`updated`, `unchanged`, `skipped`, `failed`) and changed `nodes`/`connections` geometry |
| `PROTOCOL_VERSION` | Current bridge protocol version (`1`) |
| `pyArchimate.bridge.protocol` | `BridgeRequest`, `Settings`, `ViewDescription`, `NodeDescription`, `ConnectionDescription`, `Bounds`, `Bendpoint`, `BridgeResponse`, `ViewResult`, `BridgeRequestError` |
| `python -m pyArchimate.bridge version` / `run` | CLI (also `pyarchimate-bridge`); `run` reads one request on stdin, writes one response on stdout; exit codes 0, 2, 3, 64 |

---

## Non-Conformances

Known deviations from the ArchiMate 3.x standard and Archi tool compatibility gaps.

### ArchiMate 3.x Conformance Gaps

| Gap | Status | Impact |
|-----|--------|--------|
| Viewpoints not first-class; stored as generic `View` | Partially resolved (v1.3.0) — canonical viewpoint slugs supported via `set_primary_viewpoint` and `assign_viewpoint`; full viewpoint content rule enforcement not yet implemented | Viewpoint-constrained element validation not enforced |

### Archi Import/Export Compatibility Gaps

| Gap | Status | Impact |
|-----|--------|--------|
| Model version hard-coded to `4.9.0` on export | Open | Source document version not preserved |
| Folder taxonomy rebuilt on export | Open | Exact folder structure not round-tripped |
| Only four node kinds recognised; unknown kinds dropped | Open | Non-standard nodes silently lost on import |

### Resolved (since v1.3.0)

| Gap | Fixed in | Details |
|-----|----------|---------|
| `BusinessInteraction` not in `checker_rules.yml` | v1.3.0 | Now enabled; `BusinessInteraction` elements can be created and imported |
| Reader reads `modifier`; writer emits `influenceStrength` | v1.3.0 | Reader normalises both field names; round-trip fidelity restored |
| Relationship docs parsed with `e.text` instead of `doc.text` | v1.3.0 | `_archireader_helpers.py` now extracts documentation correctly |
| `bool("false")` always `True` for `nameVisible` | v1.3.1 | Replaced with `parse_bool()` (W3C xsd:boolean semantics) |
| Bendpoint coordinates written as floats in OpenGroup XML | v1.9.0 | Archi requires integer coordinates; bendpoints round-tripped as integers (regression from v1.8.x re-fixed) |
| Connection endpoints not clipped at element boundary in SVG | v1.9.0 | Orthogonal clip applied at source/target boundary including when bendpoints present; basic case first fixed in v1.8.0 |
| `auto_route` could leave diagonal/looping/U-turn/overlapping routes in edge cases | v2.3.0 | Fallback chain (A* → A* with zero clearance → outer-corridor) plus post-processing (hairpin collapse, double-crossing untangling, terminal-run separation) now guarantees orthogonal, in-range edge attachment across view, SVG, and `.archimate`/`.xml` round-trips; verifiable via the new `validate_routing` API and `RoutingConfig.strict_invariants` |
