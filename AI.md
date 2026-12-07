# pyArchimate AI Reference

Machine-readable reference for the `pyArchimate` Python library. Intended for AI-assisted tooling,
documentation generation, and developer onboarding. No conversational language.

---

## Summary

A **Python-based engine for creating and manipulating enterprise architecture models using ArchiMate**,
enabling automation, integration, and "architecture-as-code" workflows.

It bridges the gap between **enterprise architecture modeling** and **modern software engineering
practices**, making architecture **scriptable, testable, and version-controlled**.

---

## Overview

**pyArchimate** is a lightweight Python library for **programmatically creating, manipulating,
and persisting enterprise architecture models** using the **ArchiMate standard** (The Open Group).

It acts as an **"Architecture-as-Code" toolkit**, enabling developers and architects to build,
modify, and manage ArchiMate models using Python instead of GUI-based tools.

The library provides a **structured object model aligned with the ArchiMate metamodel**, allowing
users to represent architectural concepts (elements, relationships, views) and serialize them into
standard **ArchiMate XML files**.

---

## Core Purpose

pyArchimate is intended to:

- Automate creation and maintenance of enterprise architecture models
- Enable integration of architecture modelling into **CI/CD pipelines or scripts**
- Provide a programmable alternative to tools like Archi
- Support **model transformation, validation, and generation workflows**
- Facilitate **Architecture-as-Code practices**

---

## Conceptual Model (Metamodel Support)

Key ArchiMate concepts implemented as Python objects:

### Model

Root container for all architectural data. Holds elements, relationships, and views.
Represents the full enterprise architecture.

### View (Diagram)

Visual representation of part of the model. Contains nodes and connections.
Used to communicate architecture to stakeholders.

### Element

Core building blocks (e.g., Business Actor, Application Component).
Represent structural or behavioural concepts.

### Relationship

Defines how elements interact (e.g., association, flow, assignment).

### Node

Visual instance of an element within a view.

### Connection

Visual representation of a relationship between nodes.

### Profile (Stereotype / Specialization)

An ArchiMate specialization or stereotype that extends a base element or relationship type.
Allows domain-specific customization of standard ArchiMate types with custom names and styling.

---

## Key Features & Functionality

### File Handling & Persistence

- Read existing ArchiMate models from XML
- Write/export models to ArchiMate-compliant XML
- Round-trip editing (load → modify → save)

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
- `embed_props()` / `expand_props()` for round-tripping properties through tools that strip them

### Search & Filter

- `find_elements(name, elem_type)` — exact match by name and/or type
- `find_relationships(rel_type, elem, direction)` — directional relationship lookup
- `filter_elements(predicate)` / `filter_relationships(predicate)` / `filter_views(predicate)` — lambda filtering

### Validation

- `check_valid_relationship(rel_type, source_type, target_type)` — validate against ArchiMate rules
- `get_default_rel_type(source_type, target_type)` — return preferred valid relationship type
- `model.check_invalid_conn()` — return list of broken connection IDs in the model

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
element, a relationship, or a view.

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

- `model.merge(file_path)` — combine a second model file into this one; deduplicates by UUID

### Element Visual Styling

- `element.set_fill_color(color)` / `element.get_fill_color()` — hex (`#RRGGBB`) or named color, or `None` for default
- `element.set_line_color(color)` / `element.get_line_color()` — border colour
- `element.set_line_width(width)` / `element.get_line_width()` — border width in pixels (≥ 0)
- `element.set_transparency(alpha)` / `element.get_transparency()` — opacity `0.0` (transparent) to `1.0` (opaque)
- `element.set_visual_style(fill_color, line_color, line_width, transparency)` — set all style properties at once
- `element.reset_visual_style()` — revert all visual overrides to defaults
- All visual properties are preserved during XML export/import round-trips

### Node Styling

- `node.fill_color` / `node.line_color` — hex colour strings (`#RRGGBB`)
- `model.default_theme(theme)` — apply built-in ArchiMate or ARIS colour palette to all nodes

### Element Hierarchy

- `model.add_child(parent_uuid, child_uuid)` — create parent-child relationship between two elements
- `model.remove_child(parent_uuid, child_uuid)` — orphan a child element (leaves it in the model)
- `model.get_parent(elem_uuid)` — return parent Element or `None` if root
- `model.get_children(elem_uuid)` — list of direct child Elements
- `model.get_ancestors(elem_uuid)` — list of ancestors `[parent, grandparent, ..., root]`
- `model.get_descendants(elem_uuid)` — breadth-first list of all descendants
- `model.get_siblings(elem_uuid)` — elements sharing the same parent
- `model.get_root_elements()` — elements with no parent
- `model.get_leaf_elements()` — elements with no children
- `model.get_depth(elem_uuid)` — nesting depth (0 = root)
- `model.find_by_hierarchy_path(path)` — path query e.g. `'/Parent/Child'`; supports wildcard `'*'` at any level
- Cycle detection prevents invalid hierarchies; max depth configurable via `MAX_DEPTH`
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
- `element.get_profile()` / `element.set_profile(name)` / `element.reset_profile()` — object-based profile accessors alongside the legacy `profile_id`/`profile_name` string properties
- `node.get_effective_fill_color()` — resolves a node's rendered fill color: the node's own explicit color, else the element's own explicit color, else the element's assigned profile's `fill_color`, else `None` (caller/theme default applies)
- Stereotype `fill_color` round-trips through both `.archimate` and OpenGroup Exchange `.xml`; a profile with no color configured contributes nothing, so existing models render unchanged

### Annotation Connectors (Visual Notes & Labels)

- `view.add(node_type="Label", ...)` — create a visual label/note node (no backing element)
- `view.connect_note(note, target, uuid=None)` — draw annotation-only connector from label to another node without requiring a backing Relationship; `note` and `target` may be Node, Element, or UUID
- `Connection.concept` — returns `None` for annotation-only connectors (e.g. note-to-element lines); returns Relationship otherwise
- `Connection.type` — returns `None` for annotation-only connectors; returns relationship type string otherwise
- `Connection.name` — returns `None` for annotation-only connectors; returns relationship name otherwise
- SVG export renders Label nodes as folded-corner sticky notes (yellow background with dog-ear corner) with left-aligned text

### Junction Type Semantics

- `element.set_junction_type(type_str)` — set junction semantics: `'and'`, `'or'`, or `'xor'`
- `element.get_junction_type()` — return current junction type or `None`
- Types are validated on set and preserved in round-trip exports

### Viewpoint Support

- `element.assign_viewpoint(viewpoint_id)` — assign a canonical ArchiMate 3.x viewpoint slug to an element
- `element.remove_viewpoint(viewpoint_id)` — remove a viewpoint assignment
- `element.viewpoints` — list of assigned viewpoint slugs
- `view.set_primary_viewpoint(viewpoint_id)` — set the primary viewpoint for a view
- `view.primary_viewpoint` — read the primary viewpoint slug
- `model.get_viewpoints()` — return all 13 standard ArchiMate 3.x `Viewpoint` objects
- `model.get_elements_by_viewpoint(viewpoint_id)` — elements assigned to a viewpoint
- `model.get_views_by_viewpoint(viewpoint_id)` — views whose primary viewpoint matches
- All viewpoint slugs are validated against the standard registry

### Nested Nodes & Layout

- `node.add(elem, x, y, w, h)` — add a child node inside a parent (containment/grouping)
- `node.resize()` — auto-expand parent to fit children
- `node.distribute_connections()` — spread connection endpoints evenly along node edges

### Connection Routing

- `conn.l_shape()` / `conn.s_shape()` — route as L or S shape with auto-placed bendpoints
- `conn.add_bendpoint(Point)` / `conn.remove_all_bendpoints()` — manual waypoint control

### View Auto-Layout

- `auto_layout(view, config)` — reposition all nodes in ArchiMate layer order on a coarse grid; does **not** modify connections; returns `LayoutResult`
- `auto_route(view, config)` — recompute all connection paths as obstacle-avoiding orthogonal polylines using A* on a grid obstacle map, with post-routing crossing reduction; does **not** modify node positions; returns `LayoutResult` (includes `node_moves` if `allow_node_move=True`)
- `apply_layout(view, config)` — convenience wrapper: calls `auto_layout` then `auto_route`; returns combined `LayoutResult`
- `apply_format(view, config)` — standardize element sizes (120×55), fonts (Segoe UI 9pt), and optional grid alignment without repositioning; returns `LayoutResult`
- `undo_layout(view)` — revert the last layout/format operation (stub; full transaction rollback planned); returns `LayoutResult`
- Import from `pyArchimate.view.layout`
- Layer direction: `"vertical"` (Business top, Application middle, Technology bottom) or `"horizontal"` (layers stacked left-to-right)
- `auto_route` uses multi-pass conflict resolution; escalating crossing penalties re-route connections that pass through node bounding boxes or cross each other twice
- Connection routing: obstacle map inflates each node by `node_clearance` (default 25 px), then an A* search (Manhattan distance plus unavoidable turns, ties broken on larger cost) finds an orthogonal path with few turns

### Archi Integration (jArchi Bridge)

- Archi users run pyArchimate's layout and routing from inside Archi through two jArchi scripts (`scripts/jarchi/`): **pyArchimate Auto-Route** (re-route connections, nodes never move) and **pyArchimate Auto-Layout** (re-position nodes, then route)
- Works on the selected views (or on every view in a selected folder); the whole run is **one Undo step**; the model is left unchanged on any error, with a message naming the cause
- Results are identical to calling `auto_route` / `apply_layout` directly on the same view
- Settings in `pyarchimate-settings.js`: `PYTHON` (interpreter path; empty = search `python3`, `py -3`, `python`), `TIMEOUT_SECONDS` (default 300), `GRID_SIZE`, `LAYER_DIRECTION`, `ROUTING`, `KEEP_TEMP_FILES`, `ASK_BEFORE_RUN`
- Installer: stand-alone executables for macOS (universal2), Windows and Linux attached to each GitHub release (since v2.5.0), or `scripts/jarchi/install.py`; creates a virtual environment, installs `pyArchimate>=2.5`, copies the scripts into Archi's scripts folder and sets `PYTHON`; needs Python 3.11–3.14
- Bridge command (JSON over files, protocol version 1): `python -m pyArchimate.bridge run|version` or the `pyarchimate-bridge` entry point; exit codes 0 (ok), 2 (request error), 3 (internal error), 64 (usage)
- Python API: `from pyArchimate.bridge import run_request, PROTOCOL_VERSION`; `run_request(data)` takes a request dict (`protocol`, `operation` = `"route"` or `"layout"`, `settings`, `views`) and returns a response dict with one result per view (`updated`, `unchanged`, `skipped` or `failed`)
- No network access in the bridge; the interpreter path comes from the user's settings, never from the model
- Guides: `docs/guides/jarchi-getting-started.rst` (install + two worked examples), `docs/guides/jarchi.rst` (reference)

### SVG Export

- `view.to_svg(filepath=None, show_stereotypes=False)` — render a view to a self-contained SVG string; optionally write to file
- `show_stereotypes` (bool, default False) — if True, render each element's profile name as a «stereotype» label (in smaller italic font) above the element name
- Renders full ArchiMate-compliant element symbols with layer-specific icons (Business, Application, Technology, Motivation, Strategy, Physical, Implementation layers)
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

---

## Strengths

- Programmatic control over architecture models
- Strong alignment with ArchiMate standard
- Lightweight and easy to integrate
- Enables automation — a major gap in traditional EA tools

---

## Limitations (Important Context)

- No built-in graphical editor (code-first only)
- Layout automation available but no GUI-based constraint editor; algorithmic layout via `auto_layout()` (layer-ordered grid) and `auto_route()` (A* obstacle-avoiding orthogonal routing), or the combined `apply_layout()` convenience function
- Requires understanding of ArchiMate concepts
- SVG export available via `view.to_svg()`; full interactive editing still requires external tools (e.g., Archi)
- Archi integration (jArchi bridge) tested by hand in Archi on macOS only; the scripts block Archi's window while they run (500-node Auto-Route takes about 90 s)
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
| `Readers.aris` | **Deprecated** — ARIS AML format; will be removed in a future version |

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
| `read(file_path)` | Load model from file (auto-detects format) |
| `write(file_path, writer)` | Persist model; `writer` selects output format |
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
| `get_ancestors(elem_uuid)` | All ancestors from parent to root |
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
| `get_visual_style()` | Dict of all set visual style properties |
| `reset_visual_style()` | Revert all visual overrides to defaults |
| `set_junction_type(type_str)` | Junction semantics: `'and'`, `'or'`, `'xor'`, or `None` |
| `get_junction_type()` | Current junction type or `None` |

### Profile (API)

| Method / Property | Description |
|---|---|
| `Profile(name, concept, uuid=None, model=None)` | Create a new profile (stereotype/specialization); `concept` is ArchiMate type string (e.g. `"ApplicationService"`); `name` is display name |
| `name` | Profile display name (read/write) |
| `concept` | ArchiMate base type as string (read-only) |
| `uuid` | Unique identifier (read-only) |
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
| `add(elem, x, y, w, h)` | Add a node for an element at given coordinates; `node_type` can be `"Element"`, `"Label"` (annotation/note), or `"Container"` |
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
| `check_valid_relationship(rel_type, src_type, tgt_type, raise_flg)` | Validate rel type against ArchiMate rules; returns False on invalid input instead of raising KeyError |
| `get_default_rel_type(source_type, target_type)` | Return preferred valid relationship type |
| `parse_bool(value)` | Parse XML boolean string per W3C xsd:boolean (`"true"`, `"1"` → `True`; everything else → `False`) |
| `log_set_level(level)` | Set logging verbosity (standard `logging` levels) |
| `log_to_file(path)` | Redirect log output to a file |
| `log_to_stderr()` | Redirect log output to stderr |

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

### Layout Functions (`pyArchimate.view.layout`)

| Function | Description |
|---|---|
| `auto_layout(view, config)` | Reposition all nodes in layer order on a coarse grid; does not touch connections; accepts `LayoutConfig`; returns `LayoutResult` |
| `auto_route(view, config)` | Recompute all connection paths as obstacle-avoiding orthogonal polylines; does not move nodes; accepts `RoutingConfig`; returns `LayoutResult` |
| `apply_layout(view, config)` | Convenience wrapper: runs `auto_layout` then `auto_route`; accepts `LayoutConfig`; returns combined `LayoutResult` |
| `apply_format(view, config)` | Standardize element sizes/fonts without repositioning; returns `LayoutResult` |
| `undo_layout(view)` | Revert the last layout/format operation (stub; transaction rollback planned); returns `LayoutResult` |

### LayoutConfig (dataclass)

All fields are optional; defaults shown below.

| Field | Default | Description |
|---|---|---|
| `algorithm` | `None` | **Deprecated since 2.4.0, ignored, removed in 3.0.0.** Setting it (to `"force_directed"` or `"hierarchical"`) emits a `DeprecationWarning`; `apply_layout` always runs `auto_layout` + `auto_route`. Call `ForceDirectedLayout` / `HierarchicalLayout` from `view.layout.algorithms` directly instead |
| `spacing` | `50.0` | Minimum pixels between elements |
| `margin` | `20.0` | Pixels around canvas edges |
| `alignment` | `"free"` | `"free"` or `"grid"` (snap to grid) |
| `grid_size` | `80.0` | Coarse grid cell size in pixels for grid snapping; nodes larger than one cell widen their column/row to whole multiples of the cell; used by `auto_layout` for node placement |
| `routing_style` | `None` | **Deprecated since 2.4.0, ignored, removed in 3.0.0.** Setting it emits a `DeprecationWarning`; routing is always orthogonal |
| `layer_priority` | `"mandatory"` | `"mandatory"` (enforce ArchiMate layers) or `"soft"` |
| `layer_direction` | `"vertical"` | `"vertical"` (Business top → Technology bottom) or `"horizontal"` (Business left → Technology right) |
| `high_degree_threshold` | `5` | Nodes with ≥ this many connections get 1-cell isolation padding to reduce routing bottlenecks |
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
| `reduce_crossings` | `True` | Crossing reduction (feature 019): order each edge's anchors like the far nodes, then after routing untangle edge fans and avoidable double crossings and touch up spacing. Every change is vetted by one guard (orthogonal, node clearance, `min_segment_gap`, `min_turn_segment`, ≤ +10 % length and ≤ +1 bend, fewer crossings). `False` reproduces the pre-019 routes exactly |

### RoutingInvariantError

Raised by `auto_route` when `RoutingConfig.strict_invariants=True` and a post-processing stage breaks orthogonality. Subclass of `RuntimeError`; carries `.stage` (the offending stage name) and `.detail` (human-readable description). Importable from `pyArchimate.view.layout`.

### validate_routing (`pyArchimate.view.layout`)

Read-only check that every connection in a target is strictly orthogonal and attaches inside the allowed edge-clearance range; never mutates input.

| Signature | `validate_routing(target, *, view_name=None, anchor_model="projection", config=None, edge_range=None, ortho_tol=0.5, edge_tol=..., marker_len=...) -> RoutingReport` |
|---|---|
| `target` | An in-memory `View`, or a path to an `.archimate`, `.xml` (Open Group exchange) or `.svg` file |
| `view_name` | Restrict model files to the view with this name (default: all views) |
| `anchor_model` | `"projection"` (SVG semantics, default), `"orthogonal"` (Archi's default rendering), or `"chopbox"` (Archi with orthogonal anchors disabled) |
| `config` | `RoutingConfig` whose `corner_clearance_pct` defines the edge range |
| `edge_range` | Explicit `(lo, hi)` override, clamped to `[0.05, 0.95]` |

Returns a `RoutingReport` (`.passed`, `.failed`, `.ok`, `.connections: tuple[ConnectionReport, ...]`, `.crossings: CrossingSummary | None`, `.format()` for a human-readable summary). Each `ConnectionReport` carries `.ok`, `.start`/`.end` (`EdgeHit`: `node_name`, `edge`, `fraction`), and `.violations: tuple[Violation, ...]` (`kind`, `segment_index`, `role`, `detail`).

A CLI wrapper is available at `scripts/validate_routing.py` (exit codes: `0` pass, `1` violations found, `2` error).

### crossing_summary (`pyArchimate.view.layout`)

`crossing_summary(target, *, view_name=None, anchor_model="projection", config=None) -> CrossingSummary` — same inputs as `validate_routing`; returns its `crossings` field. Informational only: crossings never fail a validation.

| `CrossingSummary` field | Meaning |
|---|---|
| `total` | Distinct perpendicular crossing points between pairs of drawn routes |
| `straight_line_reference` | Crossings of the centre-to-centre lines of the same connections (what any routing must roughly pay) |
| `excess` | `total - straight_line_reference` |
| `double_pairs` / `double_pairs_avoidable` | Route pairs crossing each other twice or more; avoidable when the loop between two consecutive crossings encloses no node other than the routes' own end nodes |
| `near_edge` / `near_edge_avoidable` | Crossings between two routes sharing an end node, near that node; avoidable when the loop back to the node encloses no other node |
| `records` | One `CrossingRecord` (`conn_a`, `conn_b`, `points`, `kind`, `avoidable`) per double pair or near-edge crossing |

### LayoutResult (dataclass)

| Field | Type | Description |
|---|---|---|
| `success` | `bool` | `True` if layout completed without error |
| `view_id` | `str` | UUID of the laid-out view |
| `algorithm_used` | `str` | `"auto_layout"` (from `auto_layout` and `apply_layout`), `"auto_route"`, `"format"`, `"undo"`, or the registry name for the standalone algorithm classes (`"force_directed"`, `"hierarchical"`) |
| `elements_processed` | `int` | Number of nodes repositioned or formatted |
| `connections_processed` | `int` | Number of connections routed |
| `layout_time_ms` | `float` | Wall-clock time for the operation |
| `quality_metrics` | `dict` | Algorithm-specific metrics (crossing count, variance, etc.) |
| `error_message` | `str \| None` | Error description if `success=False` |
| `warnings` | `list[str]` | Non-fatal warnings (e.g. connections skipped due to no valid path) |
| `node_moves` | `list[NodeMove]` | Records of nodes shifted by routing-driven node-move fallback (when `allow_node_move=True`) |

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
