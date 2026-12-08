.. _layout-feature:

=========================
View Auto-Layout
=========================

Overview
========

The View Auto-Layout feature arranges and routes ArchiMate views automatically. The main
entry points are:

- ``auto_layout(view, config)``: places nodes on a coarse grid in ArchiMate layer order
  (Business above Application above Technology); connections are not touched.
- ``auto_route(view, routing_config)``: recomputes every connection as an orthogonal,
  obstacle-avoiding route; nodes are not moved.
- ``apply_layout(view, config)``: convenience wrapper that runs ``auto_layout`` then
  ``auto_route`` with a default ``RoutingConfig``.

Two stand-alone algorithm classes, force-directed and hierarchical, are also available (see
`Algorithms`_); ``apply_layout`` does not use them.

Quickstart
==========

Basic usage:

.. code-block:: python

    from pyArchimate.view.layout import LayoutConfig, RoutingConfig, auto_layout, auto_route

    # Place nodes on a layer-ordered grid, then route the connections
    auto_layout(my_view, LayoutConfig(grid_size=160))
    result = auto_route(my_view, RoutingConfig())

    # Or both in one call (default RoutingConfig)
    from pyArchimate.view.layout import apply_layout
    result = apply_layout(my_view)

    if result.success:
        print(f"Laid out {result.elements_processed} elements in {result.layout_time_ms}ms")

Algorithms
==========

``apply_layout`` always runs the layer-ordered grid layout (``auto_layout``) followed by
``auto_route``, and reports ``algorithm_used="auto_layout"``. The force-directed and
hierarchical layouts are standalone classes in ``pyArchimate.view.layout.algorithms`` that you
call directly; they only place nodes, so route the connections afterwards:

.. code-block:: python

    from pyArchimate.view.layout import LayoutConfig, RoutingConfig, auto_route
    from pyArchimate.view.layout.algorithms import get_algorithm

    algo = get_algorithm("hierarchical")()          # or "force_directed"
    result = algo.apply(my_view, LayoutConfig(spacing=100))
    auto_route(my_view, RoutingConfig())

Known limitations of the standalone classes (measured on the routing corpus, feature 020):

- both return ``success=False`` on views containing items without an ArchiMate element type,
  such as notes and groups;
- the force-directed layout can leave nodes overlapping, and routing over overlapping nodes
  can fail ``validate_routing``;
- neither snaps to the grid nor routes connections.

Force-Directed Layout
---------------------

The force-directed layout uses a Spring-Embedder physics simulation:

- **Repulsive forces**: Nodes push each other away
- **Attractive forces**: Connected nodes pull toward each other
- **Damping**: Reduces oscillation and accelerates convergence
- **Early exit**: Stops iterations when all nodes move less than 0.01px

Configuration parameters:

- ``spacing``: Minimum space between elements (pixels)
- ``margin``: Margin around canvas edges
- ``layer_priority``: "mandatory" or "soft" for ArchiMate layer constraints

Performance: <5 seconds for 500 elements on modern hardware

Hierarchical Layout
-------------------

The hierarchical layout uses the Sugiyama layer-based algorithm:

- **Layer assignment**: Elements grouped by dependency depth
- **Crossing minimization**: Edge routing optimized to reduce crossing count
- **Node ordering**: Elements arranged within layers for visual clarity

Configuration parameters:

- ``spacing``: Vertical/horizontal gap between layers and elements
- ``margin``: Canvas margin
- ``layer_priority``: "mandatory" (enforce ArchiMate layers) or "soft" (use dependency levels)

Performance: <1 second for 500 elements

Auto-Format
===========

Elements can be automatically standardized:

.. code-block:: python

    from pyArchimate.view.layout import apply_format
    from pyArchimate.view.layout.core import LayoutConfig

    config = LayoutConfig(alignment="grid", grid_size=10)
    result = apply_format(my_view, config)

Features:

- **Standardized sizing**: All elements use ArchiMate standard dimensions (120×55 pixels)
- **Font normalization**: Segoe UI 9pt for all text
- **Grid alignment**: Optional snap-to-grid positioning
- **Element exclusion**: Specify elements to exclude from formatting

SVG Export
==========

Views can be exported to SVG with automatic symbol rendering:

.. code-block:: python

    svg_string = my_view.to_svg()
    my_view.to_svg(filepath="diagram.svg")

Features:

- **ArchiMate symbols**: Official symbol definitions for all element types
- **Standard colors**: ArchiMate-compliant color palette
- **Orthogonal routing**: Connections use horizontal/vertical segments
- **Relationship styling**: Official ArchiMate relationship rendering

Configuration Options
=====================

LayoutConfig parameters:

.. code-block:: python

    config = LayoutConfig(
        grid_size=80,                      # auto_layout cell size in pixels
        layer_direction="vertical",        # or "horizontal" (Business on the left)
        high_degree_threshold=5,           # nodes with >= 5 connections get their own sub-row
        crossing_ordering=True,            # order nodes inside each layer to cut crossings
        ordering_passes=8,                 # ordering sweeps, 1 to 50
        margin=20,                         # offset of the grid / canvas margin in pixels
        excluded_element_ids=[],           # Element IDs to exclude from repositioning
        spacing=50,                        # algorithm classes only: element spacing in pixels
        alignment="free",                  # apply_format: "grid" snaps to grid_size
        layer_priority="mandatory",        # algorithm classes: or "soft"
        node_size_constraints={},          # Optional min/max size constraints
    )

Crossing-aware ordering
-----------------------

``auto_layout`` keeps the ArchiMate layer bands, and inside each band it orders the nodes so
that connected nodes line up and fewer connections cross (``crossing_ordering=True``, the
default since 2.6.0). Each pass sweeps the bands top-down, then bottom-up on the next pass,
and sorts every band by the mean position of each node's neighbours; a band that wraps over
several rows is also tried row by row, the rows acting as sub-layers. The order with the
fewest crossings of the centre-to-centre lines (plus a small penalty for each line that runs
through another node) wins; the input order is always a candidate,
so on that count the result is never worse than the input. The output is deterministic.

On the routing test corpus (55 views, 1 595 connections) the ordering cuts the crossings
after routing by 47 % and the straight-line crossings by 56 %, with no routing rule broken.
A few views can still get worse after routing (2 of 55). Set ``crossing_ordering=False`` to
get the layout of 2.5 and earlier, position for position; ``ordering_passes`` (1 to 50,
default 8) trades layout time for fewer crossings.

.. code-block:: python

    auto_layout(view)                                          # ordering on
    auto_layout(view, LayoutConfig(crossing_ordering=False))   # input order, as before

Deprecated options
------------------

.. deprecated:: 2.4.0
   ``LayoutConfig.algorithm`` is ignored: ``apply_layout`` always runs the layer-ordered grid
   layout. Setting it, to any value, emits a ``DeprecationWarning``; it is removed in 3.0.0.
   To use the force-directed or hierarchical layout, call the class directly (see
   `Algorithms`_).

.. deprecated:: 2.4.0
   ``LayoutConfig.routing_style`` is ignored: routing is always orthogonal. Setting it emits a
   ``DeprecationWarning``; it is removed in 3.0.0. Remove the argument.

Both fields now default to ``None`` (not set); a value you set still reads back unchanged.

Connection routing is configured separately with ``RoutingConfig`` (``node_clearance``,
``min_segment_gap``, ``min_turn_segment``, ``corner_clearance_pct``, ``reduce_crossings``, ...)
passed to ``auto_route``.

Edge Cases
==========

The layout algorithms handle several edge cases gracefully:

- **Single element**: No layout needed, element remains at original position
- **No connections**: Elements distributed across canvas using repulsion
- **Circular dependencies**: Detected and resolved using topological analysis
- **Disconnected components**: Each component laid out independently
- **Identical element sizes**: Variance tracking ensures consistent spacing

Error Handling
==============

Layout operations return a LayoutResult object:

.. code-block:: python

    result = apply_layout(view, config)

    if result.success:
        print(f"Success: {result.elements_processed} elements laid out")
    else:
        print(f"Error: {result.error_message}")
        print(f"Quality metrics: {result.quality_metrics}")

Common error scenarios:

- Invalid algorithm name → ValueError raised
- Invalid spacing/margin values → ValueError raised
- Invalid configuration → ValueError raised
- There is no timeout: operations run to completion

Undo/Rollback
=============

Layout operations can be undone:

.. code-block:: python

    from pyArchimate.view.layout import undo_layout

    # Apply layout
    result = apply_layout(view, config)

    # Undo to restore previous positions
    undo_result = undo_layout(view)

    if undo_result.success:
        print("Layout undone, original positions restored")

Performance Targets
===================

Benchmark results on modern hardware (Intel i7, 16GB RAM):

- Force-directed 100 elements: <500ms
- Force-directed 300 elements: <2 seconds
- Force-directed 500 elements: <5 seconds
- Hierarchical 300 elements: <1 second
- Hierarchical 500 elements: <1 second

SVG export overhead: <5% additional time

Advanced Topics
===============

Custom Element Sizing
---------------------

Override standard sizing for specific elements:

.. code-block:: python

    # Per-element override
    element.width = 150
    element.height = 80

    # Or use size constraints in config
    config = LayoutConfig(
        node_size_constraints={
            "min_width": 100,
            "max_width": 200,
            "min_height": 50,
            "max_height": 150
        }
    )

Element Exclusion
-----------------

Exclude specific elements from repositioning:

.. code-block:: python

    config = LayoutConfig(excluded_element_ids=[elem1.id, elem2.id])
    result = apply_layout(view, config)
    # elem1 and elem2 remain at original positions

Routing Styles
--------------

``auto_route`` (and therefore ``apply_layout``) always produces orthogonal routes; see
`Verifying Routes`_. ``LayoutResult.quality_metrics["routing_style"]`` is always
``"orthogonal"``. The deprecated ``LayoutConfig.routing_style`` option has no effect (see
`Deprecated options`_).

Layer Constraints
-----------------

``auto_layout`` (and ``apply_layout``) always place nodes in layer bands, Business first, then
Application, then Technology (top to bottom, or left to right with
``layer_direction="horizontal"``).

The algorithm classes accept two modes through ``layer_priority``:

- ``mandatory``: Strictly enforce Business > Application > Technology > Motivation
- ``soft``: Prefer layer order but allow violations if needed for layout

.. code-block:: python

    from pyArchimate.view.layout.algorithms import get_algorithm

    config = LayoutConfig(layer_priority="soft")  # More flexible layout
    result = get_algorithm("force_directed")().apply(view, config)

Troubleshooting
===============

Layout appears too dense
------------------------

- ``auto_layout`` / ``apply_layout``: increase ``grid_size`` (default 80; nodes are placed on
  grid cells, so a larger cell leaves more room between them)
- Algorithm classes: increase ``spacing`` (default 50, try 75-100)

Elements are scattered too far
------------------------------

- ``auto_layout`` / ``apply_layout``: decrease ``grid_size``; ``margin`` only offsets the grid
  from the canvas origin
- Algorithm classes: increase ``margin`` (adds inward force near edges) or decrease ``spacing``

Layout takes too long
---------------------

- ``auto_route`` dominates on large views (about 17 s for 500 nodes / 1 000 connections);
  ``RoutingConfig(reduce_crossings=False)`` saves roughly a sixth of the routing time
- Force-directed (algorithm class) with 500+ elements may take 5-10 seconds; the hierarchical
  class is faster; a smaller ``spacing`` reduces force calculation iterations

Connections overlap too much
-----------------------------

- Increase ``LayoutConfig.grid_size`` (more room between nodes) and re-run ``auto_route``
- Keep ``RoutingConfig(reduce_crossings=True)`` (the default)
- Check if element exclusion is inadvertently skipping elements

Verifying Routes
================

``validate_routing`` checks that every connection is strictly orthogonal and attaches to
each node edge inside an allowed range of that edge's length. It accepts an in-memory view
or a saved ``.archimate``, ``.xml`` (Open Group exchange) or ``.svg`` file, and never
modifies its input.

.. code-block:: python

   from pyArchimate.view.layout import RoutingConfig, auto_route, validate_routing

   config = RoutingConfig(corner_clearance_pct=0.20)
   auto_route(view, config)

   report = validate_routing(view, config=config)              # SVG semantics
   archi = validate_routing("model.archimate", anchor_model="orthogonal", config=config)
   assert report.ok and archi.ok, report.format()

Rules:

- **Orthogonality**: every segment is horizontal or vertical (0.5 px tolerance).
- **No U-turns, loops or hairpins**: the drawn route, including the line ends computed by
  the anchor model, never doubles back on a line, never crosses itself, and never makes a
  narrow loop (two opposite legs closer than ``min_segment_gap``).
- **Edge range**: each endpoint lies on a source or target edge at a fraction in
  ``[p, 1 - p]`` with ``p = max(corner_clearance_pct, 0.05)``. Endpoints therefore never
  leave the 5 %–95 % band of an edge. Pass ``edge_range=(lo, hi)`` to override (clamped to
  ``[0.05, 0.95]``).
- **Anchor models**: model files store only bendpoints.
  - ``projection`` drops the adjacent bendpoint perpendicularly onto the facing edge, as the SVG exporter does.
  - ``orthogonal`` reproduces Archi's default ``OrthogonalAnchor``: a perpendicular projection when the bendpoint is outside the node within its span, and a corner or centre snap when it is on the left/top border or inside the node.
  - ``chopbox`` reproduces Archi with orthogonal anchors disabled.

  ``auto_route`` keeps its first and last bendpoints just outside each node, within the node's span, on whole pixels, so ``projection`` and ``orthogonal`` agree.

From the command line:

.. code-block:: bash

   poetry run python scripts/validate_routing.py model.archimate --anchor-model orthogonal
   # exit code 0 = all pass, 1 = violations, 2 = usage error

Crossing metrics
----------------

``report.crossings`` (or ``crossing_summary(target)``) counts the crossings of the drawn
routes: the total, the straight-line reference (crossings of the centre-to-centre lines), the
excess over it, double-crossing pairs and crossings near a shared node, each split into
avoidable and unavoidable (unavoidable when the loop formed by the two routes encloses another
node). The same summary reports the route shape: the number of bends, the total length and
the number of exact overlaps (segments of two connections on the same line). These numbers
are informational and never fail a connection.

.. code-block:: python

   from pyArchimate.view.layout import crossing_summary

   print(crossing_summary(view).format())
   # crossings: total=14 straight-line=1 excess=13 | double pairs=0 (avoidable 0) | near-edge=2 (avoidable 2)
   #  | bends=70 length=8880 overlaps=0

Routing guarantees and limits
-----------------------------

- Connections that A* cannot route are retried with node clearance relaxed to 0, and
  then sent around the outside of all nodes. The result is always orthogonal; each
  fallback is reported in ``LayoutResult.warnings``.
- ``RoutingConfig(strict_invariants=True)`` raises ``RoutingInvariantError`` naming the
  first post-processing stage that produced a diagonal segment.
- Groups and other containers are not obstacles: routes may cross a group's area.
- An obstacle that contains a connection's own end point (e.g. a note overlapping an
  element in a hand-drawn view) is passable for that connection only.
- Two routes that cross each other twice (typically nested U shapes) are untangled by
  exchanging the positions of a pair of their parallel segments, when that is collision-free
  and adds no crossing elsewhere.
- Crossing reduction (``RoutingConfig(reduce_crossings=True)``, the default):

  - the anchors on each node edge are ordered like the nodes at the other end, so a bundle
    leaving an edge does not cross itself;
  - after routing, edge fans that still cross are untangled (bend positions exchanged, corridor
    order reversed), avoidable double crossings are removed by swapping or shifting segments,
    and close parallel segments are moved apart;
  - every change is kept only if the route stays orthogonal and clear of nodes, keeps the
    ``min_segment_gap`` / ``min_turn_segment`` rules, grows by at most 10 % and one bend, and
    lowers the crossing count.

  ``reduce_crossings=False`` reproduces the earlier routes exactly.
- In dense layouts the 20 px gap between parallel routes takes precedence over the
  40 px minimum post-turn segment, and routing is not label-aware yet.

See Also
========

- :doc:`/architecture` - Detailed technical architecture
- :doc:`/modules` - API reference documentation

