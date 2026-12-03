.. _layout-feature:

=========================
View Auto-Layout
=========================

Overview
========

The View Auto-Layout feature provides automatic graph layout algorithms for ArchiMate views, enabling diagram generation with minimal manual positioning. Two complementary algorithms are available:

- **Force-Directed Layout**: Physics-based simulation using spring-embedder algorithm for organic, aesthetically pleasing layouts
- **Hierarchical Layout**: Layer-based Sugiyama algorithm for structured, dependency-aware layouts

Quickstart
==========

Basic usage:

.. code-block:: python

    from pyArchimate.view.layout import apply_layout
    from pyArchimate.view.layout.core import LayoutConfig

    # Apply force-directed layout
    config = LayoutConfig(algorithm="force_directed", spacing=50)
    result = apply_layout(my_view, config)

    # Apply hierarchical layout
    config = LayoutConfig(algorithm="hierarchical", spacing=100)
    result = apply_layout(my_view, config)

    if result.success:
        print(f"Laid out {result.elements_processed} elements in {result.layout_time_ms}ms")

Algorithms
==========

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
        algorithm="force_directed",        # or "hierarchical"
        spacing=50,                        # Element spacing in pixels
        margin=20,                         # Canvas margin in pixels
        alignment="free",                  # or "grid" for grid snapping
        grid_size=10,                      # Grid cell size when alignment="grid"
        excluded_element_ids=[],           # Element IDs to exclude from repositioning
        routing_style="orthogonal",        # or "mixed_45" for diagonal segments
        layer_priority="mandatory",        # or "soft" for layer constraints
        node_size_constraints={}           # Optional min/max size constraints
    )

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
- Layout timeout → operation completes with partial results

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

Two routing styles for connections:

- ``orthogonal``: Horizontal/vertical segments only (default, clean appearance)
- ``mixed_45``: Horizontal/vertical with optional ±45° angles (more direct paths)

.. code-block:: python

    config = LayoutConfig(routing_style="mixed_45")
    result = apply_layout(view, config)

Layer Constraints
-----------------

Two modes for enforcing ArchiMate layer hierarchy:

- ``mandatory``: Strictly enforce Business > Application > Technology > Motivation
- ``soft``: Prefer layer order but allow violations if needed for layout

.. code-block:: python

    config = LayoutConfig(layer_priority="soft")  # More flexible layout
    result = apply_layout(view, config)

Troubleshooting
===============

Layout appears too dense
------------------------

- Increase ``spacing`` parameter (default 50, try 75-100)
- Try hierarchical algorithm instead of force-directed

Elements are scattered too far
------------------------------

- Increase ``margin`` parameter (adds inward force near edges)
- Try smaller ``spacing`` value

Layout takes too long
---------------------

- Force-directed with 500+ elements may take 5-10 seconds
- Use hierarchical algorithm for faster results
- Reduce spacing to decrease force calculation iterations

Connections overlap too much
-----------------------------

- Increase ``spacing`` to create more room
- Try different routing style (``mixed_45``)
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
node). These numbers are informational and never fail a connection.

.. code-block:: python

   from pyArchimate.view.layout import crossing_summary

   print(crossing_summary(view).format())
   # crossings: total=10 straight-line=2 excess=8 | double pairs=0 (avoidable 0) | near-edge=0 (avoidable 0)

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

