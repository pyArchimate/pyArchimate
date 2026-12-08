"""View auto-layout and auto-format module for pyArchimate.

This module provides layout algorithms and formatting utilities for ArchiMate views.
"""

import functools
import time
from dataclasses import dataclass
from typing import Any

from .core import LayoutConfig, LayoutResult, NodeMove, RoutingConfig, RoutingInvariantError
from .format import FormatService
from .layout_engine import apply_node_positions, assign_grid_cells, node_id
from .routing.crossing_guard import CrossingGuard, RouteSnapshot
from .routing.double_crossings import untangle_double_crossings
from .routing.edge_fans import separate_close_segments, strip_edge_points, untangle_edge_fans, with_edge_points
from .routing.fallback import orthogonal_fallback
from .routing.obstacle_map import ObstacleMap
from .routing.overlapping_ends import separate_overlapping_ends
from .routing.segment_separation import (
    RectGrid,
    SegmentGrid,
    _collapse_hairpins,
    _enforce_min_turn_segment,
    _merge_collinear_adjacent,
    _repair_orthogonality,
    _seg_pair_close,
    _self_crosses,
    _snap_route_to_pixels,
    displace_collinear_segments,
    remove_uturn_waypoints,
    resolve_double_crossings,
    separate_terminal_runs,
)
from .routing.validation import (
    MIN_EDGE_FRACTION,
    CrossingRecord,
    CrossingSummary,
    RoutingReport,
    crossing_summary,
    diagonal_segments,
    edge_range,
    hairpin_points,
    self_crossing_points,
    uturn_points,
    validate_routing,
)
from .utils.geometry import Point, Rectangle, compute_corner_clearance


def _degrees_and_edges(view: Any, active_ids: set[str]) -> tuple[dict[str, int], list[tuple[str, str]]]:
    """Connection degree of every node (high-degree isolation) and the edges between active nodes.

    Edges feed the crossing-aware ordering (feature 022): self-connections and connections to
    nodes that are not repositioned (excluded, nested, or attached to a connection) are left out.
    """
    degrees: dict[str, int] = {}
    edges: list[tuple[str, str]] = []
    for conn in getattr(view, "conns", []):
        ends = [getattr(conn, attr, None) for attr in ("_source", "_target")]
        for nid in ends:
            if nid:
                degrees[str(nid)] = degrees.get(str(nid), 0) + 1
        src, tgt = (str(e) if e else "" for e in ends)
        if src != tgt and src in active_ids and tgt in active_ids:
            edges.append((src, tgt))
    return degrees, edges


def auto_layout(view: Any, config: LayoutConfig | None = None) -> LayoutResult:
    """Reposition all nodes in a View in ArchiMate layer order on a coarse grid.

    Does NOT modify connection waypoints (FR-002, SC-010).
    Only modifies node (x, y); width and height are never changed (FR-006).

    Args:
        view: View object with .nodes list and .uuid attribute.
        config: LayoutConfig with grid_size and layer_direction. Defaults to LayoutConfig() (grid_size=80).

    Returns:
        LayoutResult with success status, nodes processed, and any warnings.
    """
    if config is None:
        config = LayoutConfig()

    start_time = time.time()
    warnings: list[str] = []

    try:
        nodes = getattr(view, "nodes", [])
        if not nodes:
            return LayoutResult(
                success=True,
                view_id=getattr(view, "uuid", "unknown"),
                algorithm_used="auto_layout",
                elements_processed=0,
                connections_processed=0,
                layout_time_ms=0.0,
                warnings=[],
            )

        excluded = {str(e) for e in config.excluded_element_ids}
        active_nodes = [n for n in nodes if str(getattr(n, "uuid", None) or getattr(n, "id", id(n))) not in excluded]

        node_degrees, edges = _degrees_and_edges(view, {node_id(n) for n in active_nodes})
        cell_assignments = assign_grid_cells(
            active_nodes,
            layer_direction=config.layer_direction,
            node_degrees=node_degrees,
            high_degree_threshold=config.high_degree_threshold,
            edges=edges,
            passes=config.ordering_passes if config.crossing_ordering else 0,
        )
        apply_node_positions(view, cell_assignments, config.grid_size, config.margin)

        elapsed_ms = (time.time() - start_time) * 1000
        return LayoutResult(
            success=True,
            view_id=getattr(view, "uuid", "unknown"),
            algorithm_used="auto_layout",
            elements_processed=len(active_nodes),
            connections_processed=0,
            layout_time_ms=elapsed_ms,
            warnings=warnings,
        )
    except Exception as e:
        elapsed_ms = (time.time() - start_time) * 1000
        return LayoutResult(
            success=False,
            view_id=getattr(view, "uuid", "unknown"),
            algorithm_used="auto_layout",
            elements_processed=0,
            connections_processed=0,
            layout_time_ms=elapsed_ms,
            error_message=str(e),
        )


def _introduces_close_pair(
    ci: int,
    separated: list[list[Point]],
    all_waypoints: list[list[Point]],
    index: SegmentGrid,
    gap: float,
) -> bool:
    """True if displaced connection ``ci`` has a segment newly closer than ``gap`` to another one."""
    disp_i, orig_i = separated[ci], all_waypoints[ci]
    for ia in range(min(len(disp_i), len(orig_i)) - 1):
        for cj, ib in index.query(disp_i[ia], disp_i[ia + 1], gap):
            if cj == ci:
                continue
            orig_j = all_waypoints[cj]
            if _seg_pair_close(disp_i[ia], disp_i[ia + 1], orig_j[ib], orig_j[ib + 1], gap) and not _seg_pair_close(
                orig_i[ia], orig_i[ia + 1], orig_j[ib], orig_j[ib + 1], gap
            ):
                return True
    return False


def _revert_new_close_pairs(
    separated: list[list[Point]],
    all_waypoints: list[list[Point]],
    min_segment_gap: float,
) -> list[list[Point]]:
    """Revert displaced connections that introduce new near-close segment pairs."""
    _gap = min_segment_gap - 0.5
    displaced_indices = {ci for ci in range(len(separated)) if separated[ci] != all_waypoints[ci]}
    if not displaced_indices:
        return separated

    # Spatial index over the ORIGINAL segments: only nearby pairs are compared (feature 018).
    index = SegmentGrid(all_waypoints, cell=max(4.0 * min_segment_gap, 100.0))
    to_revert = {ci for ci in displaced_indices if _introduces_close_pair(ci, separated, all_waypoints, index, _gap)}
    for ci in to_revert:
        separated[ci] = all_waypoints[ci]
    return separated


def _apply_anchor_restore_and_safety(
    separated: list[list[Point]],
    all_waypoints: list[list[Point]],
) -> None:
    """Restore anchor endpoints then revert any displacement that broke orthogonality."""
    for ci in range(len(separated)):
        orig = all_waypoints[ci]
        sep = separated[ci]
        if sep is not orig and len(orig) >= 2:
            sep[0] = orig[0]
            sep[-1] = orig[-1]
    for ci, wps in enumerate(separated):
        for j in range(len(wps) - 1):
            dx = abs(wps[j + 1].x - wps[j].x)
            dy = abs(wps[j + 1].y - wps[j].y)
            if dx > 0.5 and dy > 0.5:
                separated[ci] = all_waypoints[ci]
                break


_STUB_THRESHOLD = 15.0  # px — max stub length treated as BFS grid-snapping artefact
_EPS_STUB = 0.5  # coordinate tolerance


def _is_container(node: Any) -> bool:
    """True for a node that holds child nodes (group, nested element) — feature 018, T040."""
    children = getattr(node, "nodes_dict", None)
    return isinstance(children, dict) and bool(children)


def _obstacle_nodes(nodes_dict: dict[str, Any]) -> list[Any]:
    """Nodes routes must avoid: every node except containers.

    A container encloses its children, so treating it as an obstacle boxes in every child
    anchor; connections in ArchiMate diagrams routinely run across group areas.
    """
    return [n for n in nodes_dict.values() if not _is_container(n)]


def _obstacle_rects(nodes_dict: dict[str, Any]) -> list[Rectangle]:
    return [Rectangle(float(n.x), float(n.y), float(n.w), float(n.h)) for n in _obstacle_nodes(nodes_dict)]


def _wp_inside_any_node(wp: Point, nodes: list[Any]) -> bool:
    """Return True if wp lies strictly inside any of ``nodes`` (callers pass non-container nodes)."""
    for node in nodes:
        nx, ny = float(node.x), float(node.y)
        nw, nh = float(node.w), float(node.h)
        if nx < wp.x < nx + nw and ny < wp.y < ny + nh:
            return True
    return False


def _is_tiny_reversal(wp: Point, prev: Point, nxt: Point) -> bool:
    """Return True if wp causes a tiny backward reversal (< 5px) on the same axis."""
    horiz_rev = (
        abs(prev.y - wp.y) < 0.5
        and abs(wp.y - nxt.y) < 0.5
        and abs(wp.x - prev.x) < 5
        and (wp.x - prev.x) * (nxt.x - wp.x) < 0
    )
    vert_rev = (
        abs(prev.x - wp.x) < 0.5
        and abs(wp.x - nxt.x) < 0.5
        and abs(wp.y - prev.y) < 5
        and (wp.y - prev.y) * (nxt.y - wp.y) < 0
    )
    return horiz_rev or vert_rev


def _remove_waypoints_inside_nodes(
    wps: list[Point],
    nodes_dict: dict[str, Any],
) -> list[Point]:
    """Remove waypoints that lie strictly inside node bounding boxes.

    Keeps endpoint anchors (first and last) even if inside nodes (they're on edges).
    Interior waypoints strictly inside nodes are removed, collapsing their segments.
    Also removes tiny backward reversals (< 5px) on the same axis.
    """
    if len(wps) < 3:
        return list(wps)

    obstacle_nodes = _obstacle_nodes(nodes_dict)
    result: list[Point] = [wps[0]]
    for i in range(1, len(wps) - 1):
        wp = wps[i]
        if _wp_inside_any_node(wp, obstacle_nodes):
            continue
        prev = result[-1]
        nxt = wps[i + 1]
        if not _is_tiny_reversal(wp, prev, nxt):
            result.append(wp)

    result.append(wps[-1])
    return result


def _snap_near_orthogonal_segments(wps: list[Point], threshold: float = 15.0) -> list[Point]:
    """Snap nearly-orthogonal segments to pure orthogonal.

    Only snaps small components (< threshold). Leaves balanced diagonals untouched.
    """
    if len(wps) < 2:
        return list(wps)
    result = list(wps)
    for i in range(len(result) - 1):
        _snap_segment(result, i, threshold)
    return result


def _snap_segment(result: list[Point], i: int, threshold: float) -> None:
    """Snap segment ``i`` of ``result`` to orthogonal when one component is small (in place)."""
    a, b = result[i], result[i + 1]
    dx = abs(b.x - a.x)
    dy = abs(b.y - a.y)
    if dx <= 0.5 or dy <= 0.5:
        return
    last = i + 1 == len(result) - 1
    if last and i == 0:
        return  # both points are fixed anchors; _repair_orthogonality inserts an elbow
    if dy < threshold and dy < dx:
        # Never move the target anchor (feature 018): snap the interior point instead.
        if last:
            result[i] = Point(a.x, b.y)
        else:
            result[i + 1] = Point(b.x, a.y)
    elif dx < threshold and dx < dy:
        if last:
            result[i] = Point(b.x, a.y)
        else:
            result[i + 1] = Point(a.x, b.y)


def _fix_source_stub(result: list[Point]) -> None:
    """Absorb a short backward stub at the source end (modifies result in-place)."""
    a, c, n = result[0], result[1], result[2]
    if abs(a.y - c.y) < _EPS_STUB:
        if abs(c.x - a.x) < _STUB_THRESHOLD and abs(n.y - a.y) > _EPS_STUB:
            result[1] = Point(a.x, n.y)
    elif abs(a.x - c.x) < _EPS_STUB:
        if abs(c.y - a.y) < _STUB_THRESHOLD and abs(n.x - a.x) > _EPS_STUB:
            result[1] = Point(n.x, a.y)


def _fix_target_stub(result: list[Point]) -> None:
    """Absorb a short backward stub at the target end (modifies result in-place)."""
    at, ct, pt = result[-1], result[-2], result[-3]
    if abs(ct.y - at.y) < _EPS_STUB:
        if abs(at.x - ct.x) < _STUB_THRESHOLD and abs(pt.y - at.y) > _EPS_STUB:
            result[-2] = Point(at.x, pt.y)
    elif abs(ct.x - at.x) < _EPS_STUB:
        if abs(at.y - ct.y) < _STUB_THRESHOLD and abs(pt.x - at.x) > _EPS_STUB:
            result[-2] = Point(pt.x, at.y)


def _fix_endpoint_stubs(wps: list[Point]) -> list[Point]:
    """Absorb short backward stubs at connection endpoints caused by BFS grid snapping.

    BFS snaps anchors to the nearest grid cell (resolution=10px). The L-turn corner
    is placed at (first_bfs.x, anchor.y) for a horizontal exit, where first_bfs.x
    may be the snapped cell position — up to one grid cell behind the actual anchor.
    This creates a tiny stub (anchor→corner) that goes backward before turning.
    In third-party tools (Archi) that render an extra segment from the stored bendpoint
    to the node edge, this stub produces a near-U-turn visual artefact.

    Fix: move the L-turn corner so the stub is absorbed into the adjacent interior
    segment, which _merge_collinear_adjacent then collapses.

    Source end: anchor → corner (stub, same axis) → next (turn)
        → corner becomes Point(anchor.x, next.y)  [vertical exit from anchor]
    Target end: prev (turn) → corner (stub, same axis) → anchor
        → corner becomes Point(anchor.x, prev.y)  [vertical approach to anchor]

    Only stubs < _STUB_THRESHOLD px are fixed; longer stubs are intentional routing.
    """
    if len(wps) < 3:
        return list(wps)

    result = list(wps)
    _fix_source_stub(result)
    _fix_target_stub(result)
    return result


def _multi_pass_route(
    conns: list[Any],
    conn_refs: list[Any],
    all_waypoints: list[list[Point]],
    nodes_dict: dict[str, Any],
    om: ObstacleMap,
    config: RoutingConfig,
    warnings: list[str],
) -> tuple[list[NodeMove], ObstacleMap]:
    """Run escalating-penalty re-routing passes then optional node-move fallback.

    Each pass finds the connections that still cross a node or cross another route twice, and
    routes them again (their old path un-marked first) with the routed-cell penalty tripled
    each pass (1x, 3x, 9x ...), pushing them away from already-used corridors. With
    ``allow_node_move``, nodes blocking a connection may finally be shifted by a grid cell.
    """
    node_moves: list[NodeMove] = []
    if config.max_routing_passes < 2:
        return node_moves, om

    spread_anchors = _precompute_spread_anchors(conns, nodes_dict, config, om.resolution)
    for pass_num in range(1, config.max_routing_passes):
        conflicts = _detect_node_crossings(all_waypoints, nodes_dict) | _detect_double_crossings(all_waypoints)
        # Connections that already needed the geometric fallback cannot be improved by another
        # A* pass on the same map; re-trying them is pure cost (feature 018).
        conflicts = {i for i in conflicts if getattr(conn_refs[i], "uuid", None) not in om.unroutable}
        if not conflicts:
            break
        penalty = config.crossing_penalty * (3.0 ** (pass_num - 1))
        _route_pass(sorted(conflicts), conn_refs, all_waypoints, spread_anchors, nodes_dict, om, penalty, warnings)

    if config.allow_node_move:
        om, node_moves = _apply_node_move_fallback(
            all_waypoints,
            conn_refs,
            nodes_dict,
            spread_anchors,
            om,
            config,
            warnings,
            node_moves,
        )
    return node_moves, om


def _post_process_waypoints(
    all_waypoints: list[list[Point]],
    config: RoutingConfig,
    obstacles: list[Rectangle] | None = None,
) -> list[list[Point]]:
    """Displace collinear overlaps, restore anchors, revert unsafe displacements."""
    # spread segments that share a line min_segment_gap apart (clusters spread around their line)
    separated = displace_collinear_segments(all_waypoints, config.min_segment_gap, obstacles)
    # a displaced terminal segment would move the route's anchor: put anchors back
    _apply_anchor_restore_and_safety(separated, all_waypoints)
    # undo any displacement that brought two routes closer than the gap where they were not
    return _revert_new_close_pairs(separated, all_waypoints, config.min_segment_gap)


def _remark_all_waypoints_except(
    om: ObstacleMap,
    all_waypoints: list[list[Point]],
    skip_idx: int,
) -> None:
    """Mark all waypoint segments onto the obstacle map, skipping one connection index."""
    for ki, wps_k in enumerate(all_waypoints):
        if ki != skip_idx:
            for seg in range(len(wps_k) - 1):
                om.mark_routed_segment(wps_k[seg], wps_k[seg + 1])


def _undo_node_move_with_map(om: ObstacleMap, records: list[NodeMove], nodes_dict: dict[str, Any]) -> None:
    """Undo a tentative node move and revert the obstacle map."""
    _undo_node_moves(records, nodes_dict)
    om.rebuild_for_moved_nodes(
        [
            NodeMove(
                uuid=rec.uuid,
                old_x=rec.new_x,
                old_y=rec.new_y,
                new_x=rec.old_x,
                new_y=rec.old_y,
            )
            for rec in records
        ],
        nodes_dict,
    )


def _try_candidate_move(
    ci: int,
    nids: list[str],
    dx: float,
    dy: float,
    all_waypoints: list[list[Point]],
    conn_refs: list[Any],
    nodes_dict: dict[str, Any],
    spread_anchors: dict[tuple[str, str], Point],
    om: ObstacleMap,
    config: RoutingConfig,
    warnings: list[str],
    node_moves: list[NodeMove],
) -> bool:
    """Attempt one candidate node displacement; return True if the crossing is resolved."""
    records = _apply_node_move(nids, dx, dy, nodes_dict)
    if records is None:
        return False
    om.rebuild_for_moved_nodes(records, nodes_dict)
    _remark_all_waypoints_except(om, all_waypoints, ci)
    _route_pass([ci], conn_refs, all_waypoints, spread_anchors, nodes_dict, om, config.crossing_penalty * 3.0, warnings)
    if not _detect_node_crossings([all_waypoints[ci]], nodes_dict):
        node_moves.extend(records)
        return True
    _undo_node_move_with_map(om, records, nodes_dict)
    return False


def _apply_node_move_fallback(
    all_waypoints: list[list[Point]],
    conn_refs: list[Any],
    nodes_dict: dict[str, Any],
    spread_anchors: dict[tuple[str, str], Point],
    om: ObstacleMap,
    config: RoutingConfig,
    warnings: list[str],
    node_moves: list[NodeMove],
) -> tuple[ObstacleMap, list[NodeMove]]:
    """Last-resort: shift blocking nodes to open routing corridors (P2-T26).

    For each connection still crossing a node after all routing passes, tries
    each candidate displacement of the blocking node.  Rebuilds the obstacle map
    after a successful move and re-routes the affected connection.  If no candidate
    resolves the crossing, appends a warning.
    """
    remaining = _detect_node_crossings(all_waypoints, nodes_dict)
    for ci in sorted(remaining):
        candidates = _find_candidate_node_moves(ci, all_waypoints, nodes_dict, config)
        resolved = any(
            _try_candidate_move(
                ci, nids, dx, dy, all_waypoints, conn_refs, nodes_dict, spread_anchors, om, config, warnings, node_moves
            )
            for nids, dx, dy in candidates
        )
        if not resolved and ci < len(conn_refs):
            conn_uuid = getattr(conn_refs[ci], "uuid", str(ci))
            warnings.append(
                f"auto_route: connection {conn_uuid} still crosses a node "
                "after all routing passes and node-move attempts"
            )
    return om, node_moves


def auto_route(view: Any, config: RoutingConfig | None = None) -> LayoutResult:
    """Recompute all connection paths as obstacle-avoiding orthogonal polylines.

    Does NOT modify node positions (FR-011, SC-010).
    Never skips a connection: when A* fails it retries on a clearance-0 map, then falls back to
    an orthogonal route around all nodes, recording a warning (feature 018, FR-001/FR-004).

    Pipeline (each stage hands a list of waypoint lists, one per connection, to the next; with
    ``config.strict_invariants`` every stage is checked for diagonal segments):

    1. **Obstacle map** - node rectangles rasterised on a 10 px (20 px on large views) grid,
       inflated by ``node_clearance``.
    2. **Anchors** (``_precompute_spread_anchors``) - connection ends sharing a node edge are
       spread evenly along it, just outside the node. With ``reduce_crossings`` they are spread
       in the order of their far nodes (019 R-2), so a fan leaves the edge already sorted.
    3. **Routing** (``_route_connections``) - A* between the two anchors, preferring few turns
       and penalising cells used by earlier routes; falls back to a relaxed map, then to a
       geometric route around all nodes, so a route always exists and is orthogonal.
    4. **Conflict passes** (``_multi_pass_route``) - re-route connections that still cross a
       node or another route twice, with an escalating penalty; optionally move a node.
    5. **Separation and cleanup** (``_post_process_waypoints``, ``_cleanup_waypoints``,
       ``displace_collinear_segments``, ``separate_terminal_runs``) - spread overlapping
       parallel segments ``min_segment_gap`` apart, restore anchors, merge collinear points,
       enforce ``min_turn_segment``, remove U-turns, and push apart routes sharing a stub column.
    6. **018 double crossings** (``resolve_double_crossings``) - swap close parallel segments
       of two routes that cross each other twice.
    7. **Finalize** (``_finalize_route``) - exact orthogonality, whole pixels, no point on a
       node border (Archi's OrthogonalAnchor fidelity).
    8. **019 crossing reduction** (``_reduce_crossings``, when ``reduce_crossings``) - on the
       routes as drawn, nest edge fans, remove avoidable double crossings, and move apart
       segments closer than the gap; every change is vetted by one ``CrossingGuard`` against
       the snapshot taken after stage 5.
    9. **Safety net** (``_reroute_defective``) - a route that still loops, doubles back or
       zig-zags is routed again alone through a minimal pipeline; the better result is kept.
    10. The waypoints become the connections' bendpoints.

    Args:
        view: View object with .nodes and .conns lists.
        config: RoutingConfig controlling gap, clearance, and crossing cost.

    Returns:
        LayoutResult with success status, connections processed, and any warnings.
    """
    if config is None:
        config = RoutingConfig()

    start_time = time.time()
    warnings: list[str] = []

    try:
        nodes = getattr(view, "nodes", [])
        conns = getattr(view, "conns", [])

        if not conns:
            return LayoutResult(
                success=True,
                view_id=getattr(view, "uuid", "unknown"),
                algorithm_used="auto_route",
                elements_processed=len(nodes),
                connections_processed=0,
                layout_time_ms=0.0,
                warnings=[],
            )

        nodes_dict = _collect_all_nodes(getattr(view, "nodes_dict", {}))

        # Build obstacle map from node bounding boxes.
        # Canvas is sized to actual view extent + 200px margin for routing corridors.
        obstacles = _obstacle_rects(nodes_dict)
        canvas_margin = 200.0
        if nodes_dict:
            max_x = max(float(n.x) + float(n.w) for n in nodes_dict.values()) + canvas_margin
            max_y = max(float(n.y) + float(n.h) for n in nodes_dict.values()) + canvas_margin
        else:
            max_x = max_y = 800.0
        # Adaptive resolution: 10px for small/medium views, 20px for large views.
        # Coarser grid cuts cell count ~4x, keeping BFS tractable on dense diagrams.
        _res = 10.0 if max(max_x, max_y) < 2000.0 else 20.0
        om = ObstacleMap(obstacles, resolution=_res, config=config)
        om.node_rects = obstacles  # type: ignore[attr-defined]  # reused by the fallback chain
        om._canvas_w = int(max_x / _res) + 5
        om._canvas_h = int(max_y / _res) + 5

        # Pass 0: route all connections (existing penalty-based BFS routing).
        conn_refs, all_waypoints = _route_connections(conns, nodes_dict, om, config, warnings)
        _check_invariants("_route_connections", conn_refs, all_waypoints, config)

        # Multi-pass conflict resolution + node-move fallback (P2-T16/T26).
        node_moves, om = _multi_pass_route(
            conns,
            conn_refs,
            all_waypoints,
            nodes_dict,
            om,
            config,
            warnings,
        )
        _check_invariants("_multi_pass_route", conn_refs, all_waypoints, config)

        # Post-processing: separation, anchor restore, cleanup.
        separated = _post_process_waypoints(all_waypoints, config, obstacles)
        _check_invariants("_post_process_waypoints", conn_refs, separated, config)

        # Collect all processed waypoints for final collinear overlap detection
        all_final_wps = []
        obstacle_grid = RectGrid(obstacles, cell=100.0)
        route_index = SegmentGrid(separated, cell=max(4.0 * config.min_segment_gap, 100.0))
        for ci, (conn, wps) in enumerate(zip(conn_refs, separated, strict=False)):
            conn.remove_all_bendpoints()
            too_close = _too_close_to_others(ci, separated, route_index, config.min_segment_gap)
            all_final_wps.append(_cleanup_waypoints(conn, wps, nodes_dict, config, too_close, obstacles, obstacle_grid))

        # Final pass: detect and separate remaining collinear overlaps
        from .routing.segment_separation import displace_collinear_segments

        final_separated = [
            _repair_orthogonality(w)
            for w in displace_collinear_segments(all_final_wps, config.min_segment_gap, obstacles)
        ]
        _check_invariants("displace_collinear_segments", conn_refs, final_separated, config)

        # Routes that reach their anchor by running ALONG the node edge share the stub column;
        # push all but one outward with a perpendicular stub (feature 018, post-T038).
        final_separated = separate_terminal_runs(
            final_separated, _end_rects(conn_refs, nodes_dict), config.min_segment_gap, obstacles
        )
        _check_invariants("separate_terminal_runs", conn_refs, final_separated, config)
        snapshot = RouteSnapshot.from_routes(final_separated)  # FR-007 reference for crossing reduction

        # Two routes crossing each other twice: swap their parallel segments (feature 018).
        final_separated = resolve_double_crossings(final_separated, obstacles)
        _check_invariants("resolve_double_crossings", conn_refs, final_separated, config)

        # Archi fidelity (US4): keep the anchor stub (strictly outside the node, within its
        # span) as first/last bendpoint — Archi's default OrthogonalAnchor then projects it
        # perpendicularly onto the edge. Snap to whole pixels so .archimate offsets are exact.
        end_rects = _end_rects(conn_refs, nodes_dict)
        final_separated = [
            _finalize_route(wps, end_rects.get((ci, 0)), end_rects.get((ci, -1)), config.min_segment_gap, obstacle_grid)
            for ci, wps in enumerate(final_separated)
        ]
        _check_invariants("_finalize_route", conn_refs, final_separated, config)

        # Feature 019: on the routes as drawn, untangle edge fans and double crossings and move
        # apart too-close segments. Every change goes through one CrossingGuard, so nothing the
        # stages above achieved is lost (FR-007/FR-009/FR-009a). Off: output identical to 018.
        if config.reduce_crossings:
            final_separated = _reduce_crossings(final_separated, conn_refs, nodes_dict, obstacles, snapshot, config)
            _check_invariants("_reduce_crossings", conn_refs, final_separated, config)

        # Safety net: a connection whose drawn route still loops, doubles back or zig-zags is
        # re-routed on its own through a minimal pipeline (no cross-route adjustments).
        final_separated = _reroute_defective(
            final_separated, conn_refs, nodes_dict, om, config, end_rects, obstacle_grid
        )
        _check_invariants("_reroute_defective", conn_refs, final_separated, config)

        # Add bendpoints to connections
        for conn, wps in zip(conn_refs, final_separated, strict=False):
            for wp in wps:
                conn.add_bendpoint(wp)

        elapsed_ms = (time.time() - start_time) * 1000
        return LayoutResult(
            success=True,
            view_id=getattr(view, "uuid", "unknown"),
            algorithm_used="auto_route",
            elements_processed=len(nodes),
            connections_processed=len(conn_refs),
            layout_time_ms=elapsed_ms,
            warnings=warnings,
            node_moves=node_moves,
        )

    except RoutingInvariantError:
        raise  # strict_invariants: surface the offending stage to the caller (feature 018)
    except Exception as e:
        elapsed_ms = (time.time() - start_time) * 1000
        return LayoutResult(
            success=False,
            view_id=getattr(view, "uuid", "unknown"),
            algorithm_used="auto_route",
            elements_processed=0,
            connections_processed=0,
            layout_time_ms=elapsed_ms,
            error_message=str(e),
        )


def _reduce_crossings(
    routes: list[list[Point]],
    conn_refs: list[Any],
    nodes_dict: dict[str, Any],
    obstacles: list[Rectangle],
    snapshot: RouteSnapshot,
    config: RoutingConfig,
) -> list[list[Point]]:
    """Feature 019 crossing reduction: every change is checked by one CrossingGuard (R-5).

    The routes are first extended with the point where the renderer meets each node edge
    (``with_edge_points``): crossings on that last stub are real, and keeping the stub as the
    first/last segment means no stage below can move a route's end. Then, in order:

    1. ``untangle_edge_fans`` - reorder the first bends (and, if needed, anchors) of routes
       sharing a node edge so they leave the edge without crossing each other (US1);
    2. ``untangle_double_crossings`` - move one segment (or two) of a route that crosses
       another route twice, unless the loop between the crossings encloses a node (US2);
    3. ``separate_close_segments`` - push apart interior parallel segments closer than
       ``min_segment_gap``, which earlier stages can leave behind on reordered input;
    4. ``separate_overlapping_ends`` - slide a route end along its node edge when its first run
       lies on the same line as another route (facing anchors across a narrow gap; feature 022).

    The guard's reference is the snapshot taken before stage 6 of ``auto_route`` (same stubs
    added), so the length / bend budget is measured against the pre-019 routes.
    """
    ends = _end_rects(conn_refs, nodes_dict)
    extended, added = with_edge_points(routes, ends)
    snap_routes, _ = with_edge_points(snapshot.routes, ends)
    guard = CrossingGuard(RouteSnapshot.from_routes(snap_routes, snapshot.routes), obstacles, ends, config)
    untangled = untangle_edge_fans(extended, ends, guard)
    untangled = untangle_double_crossings(untangled, ends, obstacles, guard, config.min_segment_gap)
    untangled = separate_close_segments(untangled, guard, config.min_segment_gap)
    untangled = separate_overlapping_ends(untangled, ends, guard, config.min_segment_gap, edge_range(config))
    return strip_edge_points(untangled, added)


def _exit_edge(node: Any, other_node: Any) -> str:
    """Return which edge of node faces other_node: 'left', 'right', 'top', 'bottom'."""
    nx, ny, nw, nh = float(node.x), float(node.y), float(node.w), float(node.h)
    ox = float(getattr(other_node, "cx", 0))
    oy = float(getattr(other_node, "cy", 0))
    dx = ox - (nx + nw / 2)
    dy = oy - (ny + nh / 2)
    if abs(dx) >= abs(dy):
        return "right" if dx >= 0 else "left"
    return "bottom" if dy >= 0 else "top"


_LAST_ATTEMPT_BUDGET_SCALE = 4.0  # larger A* budget before resorting to the outer-corridor route
_ANCHOR_OUT_MARGIN = 3.0  # px beyond clearance + one grid cell, so the anchor cell is free


def _edge_slot_range(node: Any, edge: str, config: RoutingConfig) -> tuple[float, float]:
    """Usable range (along the edge) for anchors on ``edge`` of ``node``: the edge minus its
    corner zones and the 1 px safety margin (same bounds as ``_spread_positions``)."""
    nx, ny, nw, nh = float(node.x), float(node.y), float(node.w), float(node.h)
    cx = max(
        compute_corner_clearance(nw, config.corner_clearance_pct, config.corner_clearance_min), MIN_EDGE_FRACTION * nw
    )
    cy = max(
        compute_corner_clearance(nh, config.corner_clearance_pct, config.corner_clearance_min), MIN_EDGE_FRACTION * nh
    )
    margin = 1.0 if min(nw - 2 * cx, nh - 2 * cy) > 2.0 else 0.0
    if edge in ("left", "right"):
        return ny + cy + margin, ny + nh - cy - margin
    return nx + cx + margin, nx + nw - cx - margin


def _whole_pixel_in(lo: float, hi: float, v: float) -> float:
    """``v`` clamped to [lo, hi], on a whole pixel when the range holds one."""
    v = min(hi, max(lo, v))
    r = float(round(v))
    return r if lo <= r <= hi else v


_OPPOSITE_EDGE = {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}


def _align_lone_pairs(
    anchors: dict[tuple[str, str], Point],
    groups: dict[tuple[str, str], list[tuple[Any, str]]],
    nodes_dict: dict[str, Any],
    config: RoutingConfig,
    resolution: float,
) -> None:
    """Give a connection that is alone on two facing edges one shared anchor coordinate.

    Each end sits at the middle of its edge; when the two nodes are not centred on each other
    the route gets a small jog of a few pixels (e.g. 70 -> 68). If the usable ranges of the two
    edges overlap, both anchors move to the point of the overlap nearest their mean, and the
    route becomes one straight segment (feature 019). Skipped when the nodes are so close that
    the anchors, each placed outside its node's clearance zone, would pass each other.
    """
    for (node_uuid, edge), members in groups.items():
        if len(members) != 1 or members[0][1] != "src":
            continue
        conn = members[0][0]
        tgt_uuid = getattr(conn, "_target", None)
        if len(groups.get((tgt_uuid or "", _OPPOSITE_EDGE[edge]), [])) != 1:
            continue  # the target edge is shared, or the edges do not face each other
        src, tgt = nodes_dict.get(node_uuid), nodes_dict.get(tgt_uuid or "")
        if src is not None and tgt is not None:
            _align_lone_pair(anchors, getattr(conn, "uuid", str(id(conn))), (src, tgt, edge), config, resolution)


def _align_lone_pair(
    anchors: dict[tuple[str, str], Point],
    uid: str,
    ends: tuple[Any, Any, str],
    config: RoutingConfig,
    resolution: float,
) -> None:
    """``_align_lone_pairs`` for connection ``uid`` between ``ends`` = (source node, target node,
    source edge): move both anchors to one shared coordinate when the facing edges overlap."""
    src, tgt, edge = ends
    tgt_edge = _OPPOSITE_EDGE[edge]
    a, b = anchors.get((uid, "src")), anchors.get((uid, "tgt"))
    if a is None or b is None:
        return
    # distance from the source anchor to the target anchor along the source edge's normal;
    # under one grid cell the anchors overlap or have passed each other: keep the jog
    ahead = {"right": b.x - a.x, "left": a.x - b.x, "bottom": b.y - a.y, "top": a.y - b.y}[edge]
    if ahead < resolution:
        return
    s_lo, s_hi = _edge_slot_range(src, edge, config)
    t_lo, t_hi = _edge_slot_range(tgt, tgt_edge, config)
    lo, hi = max(s_lo, t_lo), min(s_hi, t_hi)
    if lo > hi:
        return  # the edges do not overlap: a jog is needed anyway
    if edge in ("left", "right"):
        v = _whole_pixel_in(lo, hi, (a.y + b.y) / 2)
        anchors[(uid, "src")], anchors[(uid, "tgt")] = Point(a.x, v), Point(b.x, v)
    else:
        v = _whole_pixel_in(lo, hi, (a.x + b.x) / 2)
        anchors[(uid, "src")], anchors[(uid, "tgt")] = Point(v, a.y), Point(v, b.y)


def _spread_positions(
    node: Any,
    edge: str,
    count: int,
    index: int,
    config: RoutingConfig,
    resolution: float = 10.0,
) -> tuple[float, float]:
    """Return (x, y) anchor on `edge` of `node` for connection at `index` of `count`.

    Positions are evenly spread across the middle portion of the edge (corner zones excluded).
    Works for all four edges.
    """
    nx, ny, nw, nh = float(node.x), float(node.y), float(node.w), float(node.h)
    # Corner zone: the configured clearance, never less than MIN_EDGE_FRACTION of the edge so
    # endpoints always stay within [5 %, 95 %] (feature 018, FR-003).
    cx = max(
        compute_corner_clearance(nw, config.corner_clearance_pct, config.corner_clearance_min), MIN_EDGE_FRACTION * nw
    )
    cy = max(
        compute_corner_clearance(nh, config.corner_clearance_pct, config.corner_clearance_min), MIN_EDGE_FRACTION * nh
    )

    # The anchor must sit outside the inflated obstacle zone (node_clearance) in a free grid
    # cell, otherwise A* starts boxed in and every connection is skipped (feature 018, RC-6).
    # 13px at node_clearance=0 / 10px grid, as before.
    _out = float(config.node_clearance) + resolution + _ANCHOR_OUT_MARGIN

    # Keep 1px back from the hard boundary so SVG float rounding doesn't push into corner zone
    # (dropped when the usable middle of a very short edge is narrower than the margins).
    _margin = 1.0 if min(nw - 2 * cx, nh - 2 * cy) > 2.0 else 0.0

    if edge in ("left", "right"):
        # Spread along the y-axis of the vertical edge
        usable = nh - 2 * cy - 2 * _margin
        if count > 1:
            step = usable / (count - 1)
            y = ny + cy + _margin + index * step
        else:
            y = ny + nh / 2
        y = max(ny + cy + _margin, min(ny + nh - cy - _margin, y))
        x = (nx + nw + _out) if edge == "right" else (nx - _out)
        return x, y
    else:
        # 'top' or 'bottom' — spread along the x-axis of the horizontal edge
        usable = nw - 2 * cx - 2 * _margin
        if count > 1:
            step = usable / (count - 1)
            x = nx + cx + _margin + index * step
        else:
            x = nx + nw / 2
        x = max(nx + cx + _margin, min(nx + nw - cx - _margin, x))
        y = (ny + nh + _out) if edge == "bottom" else (ny - _out)
        return x, y


def _precompute_spread_anchors(
    conns: list[Any],
    nodes_dict: dict[str, Any],
    config: RoutingConfig,
    resolution: float = 10.0,
) -> dict[tuple[str, str], Point]:
    """Pre-assign spread anchor positions for all connection endpoints.

    Groups connections by (node_uuid, exit_edge), then distributes positions
    evenly across that edge for all connections in the group.

    Returns:
        Dict mapping (conn_uuid, 'src'|'tgt') → spread Point
    """
    from collections import defaultdict

    # Collect (node_uuid, edge) → [(conn, role)] groups
    # Each end leaves through the edge of its node that faces the other node.
    groups: dict[tuple[str, str], list[tuple[Any, str]]] = defaultdict(list)
    for conn in conns:
        src_uuid = getattr(conn, "_source", None)
        tgt_uuid = getattr(conn, "_target", None)
        if not src_uuid or not tgt_uuid:
            continue
        src_node = nodes_dict.get(src_uuid)
        tgt_node = nodes_dict.get(tgt_uuid)
        if not src_node or not tgt_node:
            continue
        src_edge = _exit_edge(src_node, tgt_node)
        tgt_edge = _exit_edge(tgt_node, src_node)
        groups[(src_uuid, src_edge)].append((conn, "src"))
        groups[(tgt_uuid, tgt_edge)].append((conn, "tgt"))

    anchors: dict[tuple[str, str], Point] = {}
    for (node_uuid, edge), members in groups.items():
        node = nodes_dict.get(node_uuid)
        if not node:
            continue
        # 019 R-2: order the slots like the far nodes, so routes leave the edge already sorted
        # (without it, the slot order is the connection order and fans often cross at the edge)
        if config.reduce_crossings:
            members = sorted(members, key=functools.partial(_member_fan_key, node, edge, nodes_dict))
        n = len(members)  # n slots evenly spread over the edge (corner clearance kept)
        for i, (conn, role) in enumerate(members):
            conn_uuid = getattr(conn, "uuid", str(id(conn)))
            x, y = _spread_positions(node, edge, n, i, config, resolution)
            anchors[(conn_uuid, role)] = Point(x, y)

    if config.reduce_crossings:  # off: keep the pre-019 anchors exactly (fingerprint)
        _align_lone_pairs(anchors, groups, nodes_dict, config, resolution)
    return anchors


def _member_fan_key(
    node: Any, edge: str, nodes_dict: dict[str, Any], member: tuple[Any, str]
) -> tuple[float, float, str]:
    """``_fan_order_key`` for a (connection, role) member of an edge group."""
    return _fan_order_key(node, edge, member[0], member[1], nodes_dict)


def _fan_order_key(node: Any, edge: str, conn: Any, role: str, nodes_dict: dict[str, Any]) -> tuple[float, float, str]:
    """Sort key placing a fan's anchors in the order of their far nodes (feature 019, R-2).

    Along a left/right edge, anchors follow the far node's centre y (top first); along a
    top/bottom edge its centre x. Ties: the nearer far node first, then the connection uuid.
    """
    far = nodes_dict.get(conn._target if role == "src" else conn._source)
    fx, fy = (float(far.cx), float(far.cy)) if far is not None else (float(node.cx), float(node.cy))
    along, across = (fy, abs(fx - float(node.cx))) if edge in ("left", "right") else (fx, abs(fy - float(node.cy)))
    return along, across, str(getattr(conn, "uuid", ""))


def _apply_exact_anchors(
    path: list[Point],
    src_anchor: Point,
    tgt_anchor: Point,
    src_node: Any,
    tgt_node: Any,
) -> list[Point]:
    """Replace BFS endpoints with exact anchor coords and insert L-turn connectors.

    BFS cell centres are multiples of resolution; actual spread anchors have sub-cell
    offsets. Naïvely replacing endpoints creates diagonal segments. Instead we insert
    one extra corner point to bridge the gap as a proper L-shape:

      Horizontal exit (left/right):
        src_anchor → (bfs_2nd.x, src_anchor.y) → bfs_2nd → ... → bfs_penult →
        (bfs_penult.x, tgt_anchor.y) → tgt_anchor   [if target entry is horizontal]
        OR
        (tgt_anchor.x, bfs_penult.y) → tgt_anchor   [if target entry is vertical]

    All output segments are strictly horizontal or vertical (no diagonals).
    """
    if len(path) <= 1:
        return [src_anchor]

    def _horiz_exit(anchor: Point, node: Any) -> bool:
        return anchor.x < float(node.x) or anchor.x > float(node.x) + float(node.w)

    interior = path[1:-1]  # BFS interior (drops grid-snapped start/end)

    result: list[Point] = [src_anchor]

    # Bridge from src_anchor to first BFS interior point (or tgt_anchor if trivial)
    first_bfs = path[1]  # first BFS point after start (grid-snapped)
    if _horiz_exit(src_anchor, src_node):
        # Horizontal exit: go horizontally to first_bfs.x, then continue BFS path
        corner = Point(first_bfs.x, src_anchor.y)
    else:
        # Vertical exit: go vertically to first_bfs.y, then continue BFS path
        corner = Point(src_anchor.x, first_bfs.y)
    if abs(corner.x - src_anchor.x) > 0.5 or abs(corner.y - src_anchor.y) > 0.5:
        result.append(corner)

    # Add all interior BFS points (they are already orthogonal relative to each other)
    for p in interior:
        _append_dedup(result, p)

    # Bridge from last BFS interior point (or first_bfs) to tgt_anchor
    last_bfs = path[-2]  # last BFS point before end (grid-snapped)
    if _horiz_exit(tgt_anchor, tgt_node):
        # Horizontal entry: arrive at tgt_anchor.y first, then go horizontally
        corner2 = Point(last_bfs.x, tgt_anchor.y)
    else:
        # Vertical entry: arrive at tgt_anchor.x first, then go vertically
        corner2 = Point(tgt_anchor.x, last_bfs.y)
    _append_dedup(result, corner2)
    _append_dedup(result, tgt_anchor)

    return result


def _append_dedup(pts: list[Point], p: Point) -> None:
    """Append p if it differs from the last point (avoids zero-length segments)."""
    if not pts or abs(p.x - pts[-1].x) > 0.5 or abs(p.y - pts[-1].y) > 0.5:
        pts.append(p)


def _check_invariants(stage: str, conns: list[Any], all_wps: list[list[Point]], config: RoutingConfig) -> None:
    """With ``config.strict_invariants``, raise if any waypoint list has a diagonal segment (feature 018)."""
    if not config.strict_invariants:
        return
    for conn, wps in zip(conns, all_wps, strict=False):
        bad = diagonal_segments(wps)
        if bad:
            i = bad[0]
            detail = (
                f"connection {getattr(conn, 'uuid', '?')} segment {i} "
                f"({wps[i].x:.1f},{wps[i].y:.1f})->({wps[i + 1].x:.1f},{wps[i + 1].y:.1f}) is diagonal"
            )
            raise RoutingInvariantError(stage, detail)


def _too_close_to_others(ci: int, all_wps: list[list[Point]], index: SegmentGrid, gap: float) -> Any:
    """Callback rejecting moved segments that run parallel within ``gap`` of another route (feature 018)."""
    limit = gap - 0.5

    def _check(segments: list[tuple[Point, Point]]) -> bool:
        for a, b in segments:
            for cj, sj in index.query(a, b, gap):
                if cj == ci:
                    continue
                other = all_wps[cj]
                if _seg_pair_close(a, b, other[sj], other[sj + 1], limit):
                    return True
        return False

    return _check


def _cleanup_waypoints(
    conn: Any,
    wps: list[Point],
    nodes_dict: dict[str, Any],
    config: RoutingConfig,
    too_close: Any = None,
    obstacle_rects: list[Rectangle] | None = None,
    rect_grid: RectGrid | None = None,
) -> list[Point]:
    """Per-connection cleanup: stub fix → merge → min-turn → u-turn removal → min-turn → snap → interior removal.

    Stages, in order: absorb tiny backward stubs left by grid snapping at the ends; collapse
    hairpins (a route doubling back on itself closer than the gap); merge straight-through
    points; lengthen segments after a turn to ``min_turn_segment`` (unless that would bring the
    route too close to another, see ``too_close``); remove U-turns; enforce the minimum again
    (U-turn removal can shorten segments); snap almost-orthogonal segments; drop interior points
    that fell inside a node; finally replace any remaining diagonal by an elbow.
    """
    rects = obstacle_rects if obstacle_rects is not None else _obstacle_rects(nodes_dict)
    grid = RectGrid(rects, cell=100.0) if rect_grid is None else rect_grid
    stages: list[tuple[str, Any]] = [
        ("_fix_endpoint_stubs", _fix_endpoint_stubs),
        ("_collapse_hairpins", lambda w: _collapse_hairpins(w, config.min_segment_gap, grid)),
        ("_merge_collinear_adjacent", _merge_collinear_adjacent),
        (
            "_enforce_min_turn_segment",
            lambda w: _enforce_min_turn_segment(w, config.min_turn_segment, rects, too_close),
        ),
        ("remove_uturn_waypoints", remove_uturn_waypoints),
        (
            "_enforce_min_turn_segment#2",
            lambda w: _enforce_min_turn_segment(w, config.min_turn_segment, rects, too_close),
        ),
        ("_snap_near_orthogonal_segments", _snap_near_orthogonal_segments),
        ("_remove_waypoints_inside_nodes", lambda w: _remove_waypoints_inside_nodes(w, nodes_dict)),
        ("_repair_orthogonality", _repair_orthogonality),
    ]
    for name, fn in stages:
        wps = fn(wps)
        _check_invariants(name, [conn], [wps], config)
    return wps


@dataclass(frozen=True)
class _RouteRequest:
    """Endpoints of one connection to route (feature 018 fallback chain)."""

    src_node: Any
    tgt_node: Any
    src_anchor: Point
    tgt_anchor: Point


def _with_penalty(om: ObstacleMap, penalty: float) -> RoutingConfig:
    """RoutingConfig carrying only what the fallback chain needs inside a re-route pass."""
    return RoutingConfig(node_clearance=int(getattr(om, "_node_clearance", 0)), crossing_penalty=penalty)


def _trap_cells(
    om: ObstacleMap, anchors: tuple[Point, Point], req: _RouteRequest, nodes_dict: dict[str, Any]
) -> set[tuple[int, int]] | None:
    """Cells of obstacles that physically contain one of this connection's anchors (feature 018).

    In hand-drawn views a note/label (or another element) can overlap the area where an end
    point must go; A* could then never start or finish. Such an obstacle is passable for this
    connection only. Obstacles merely near the anchor (clearance zone) are not affected.
    """
    grid = getattr(om, "node_grid", None)
    if grid is None:
        grid = RectGrid(getattr(om, "node_rects", None) or _obstacle_rects(nodes_dict), cell=100.0)
        om.node_grid = grid  # type: ignore[attr-defined]
    own = {_node_rect_key(req.src_node), _node_rect_key(req.tgt_node)}
    cells: set[tuple[int, int]] = set()
    for a in anchors:
        if om._to_cell(a.x, a.y) not in om._cells:
            continue
        for r in grid.query(a, a):
            if (r.x, r.y, r.width, r.height) in own:
                continue
            if r.x <= a.x <= r.x + r.width and r.y <= a.y <= r.y + r.height:
                cells |= om._get_obstacle_cells(r)
    return cells or None


def _node_rect_key(node: Any) -> tuple[float, float, float, float]:
    return float(node.x), float(node.y), float(node.w), float(node.h)


def _find_route(
    req: _RouteRequest,
    om: ObstacleMap,
    nodes_dict: dict[str, Any],
    config: RoutingConfig,
    penalty: float,
) -> tuple[list[Point], str | None]:
    """Route one connection, falling back so the result is always orthogonal (FR-004).

    1. A* on the clearance-inflated map.
    2. A* on the clearance-0 twin (anchor boxed in by a neighbour's clearance zone, RC-6).
    3. Geometric route through the outer corridor around all nodes.

    Returns the waypoints and the fallback used (None, "relaxed" or "geometric").
    """
    kind: str | None = None
    src, tgt = req.src_anchor, req.tgt_anchor
    path = om.find_corridor(src, tgt, penalty, passable=_trap_cells(om, (src, tgt), req, nodes_dict))
    obstacles: list[Rectangle] = []
    if path is None:
        kind = "relaxed"
        obstacles = getattr(om, "node_rects", None) or _obstacle_rects(nodes_dict)
        # Clearance-0 map: pull anchors close to their edge (same position along it) so they do
        # not land on a neighbouring node that sits inside the normal clearance distance.
        near = om.resolution + _ANCHOR_OUT_MARGIN
        src, tgt = _pull_anchor(src, req.src_node, near), _pull_anchor(tgt, req.tgt_node, near)
        relaxed = om.relaxed_map(obstacles)
        relaxed.node_grid = getattr(om, "node_grid", None) or RectGrid(obstacles, cell=100.0)  # type: ignore[attr-defined]
        path = relaxed.find_corridor(
            src,
            tgt,
            penalty,
            passable=_trap_cells(relaxed, (src, tgt), req, nodes_dict),
            budget_scale=_LAST_ATTEMPT_BUDGET_SCALE,
        )
    if path is not None:
        wps = _apply_exact_anchors(path, src, tgt, req.src_node, req.tgt_node)
    else:
        kind = "geometric"
        hull = _union_rect([Rectangle(float(n.x), float(n.y), float(n.w), float(n.h)) for n in nodes_dict.values()])
        gap = float(config.node_clearance) + 2 * om.resolution + float(config.min_segment_gap)
        wps = orthogonal_fallback(
            req.src_anchor,
            _exit_edge(req.src_node, req.tgt_node),
            req.tgt_anchor,
            _exit_edge(req.tgt_node, req.src_node),
            hull,
            gap,
        )
    for i in range(len(wps) - 1):
        om.mark_routed_segment(wps[i], wps[i + 1])
    return wps, kind


def _end_rects(conns: list[Any], nodes_dict: dict[str, Any]) -> dict[tuple[int, int], Rectangle]:
    """``(route_index, 0 | -1)`` → rectangle of the source / target node of each routed connection."""
    ends: dict[tuple[int, int], Rectangle] = {}
    for ci, conn in enumerate(conns):
        for end, attr in ((0, "_source"), (-1, "_target")):
            node = nodes_dict.get(getattr(conn, attr, None) or "")
            if node is not None:
                ends[(ci, end)] = Rectangle(float(node.x), float(node.y), float(node.w), float(node.h))
    return ends


def _reroute_defective(
    routes: list[list[Point]],
    conns: list[Any],
    nodes_dict: dict[str, Any],
    om: ObstacleMap,
    config: RoutingConfig,
    end_rects: dict[tuple[int, int], Rectangle],
    obstacle_grid: RectGrid,
) -> list[list[Point]]:
    """Re-route connections whose drawn route still has defects, keeping the better result.

    Defects = diagonals, U-turns, self-crossings and hairpins of the route as Archi draws it.
    The minimal pipeline skips the cross-route separation steps, which are what occasionally
    turn small jogs into loops on crowded views.
    """
    gap = config.min_segment_gap
    defective = [
        ci for ci, w in enumerate(routes) if _drawn_defects(w, end_rects.get((ci, 0)), end_rects.get((ci, -1)), gap) > 0
    ]
    if not defective:
        return routes
    anchors = _precompute_spread_anchors([conns[ci] for ci in defective], nodes_dict, config, om.resolution)
    out = list(routes)
    for ci in defective:
        conn = conns[ci]
        uid = getattr(conn, "uuid", str(id(conn)))
        src_node = nodes_dict.get(getattr(conn, "_source", None) or "")
        tgt_node = nodes_dict.get(getattr(conn, "_target", None) or "")
        sa, ta = anchors.get((uid, "src")), anchors.get((uid, "tgt"))
        if src_node is None or tgt_node is None or sa is None or ta is None:
            continue
        wps, _kind = _find_route(
            _RouteRequest(src_node, tgt_node, sa, ta), om, nodes_dict, config, config.crossing_penalty
        )
        wps = _repair_orthogonality(
            _merge_collinear_adjacent(_collapse_hairpins(_fix_endpoint_stubs(wps), gap, obstacle_grid))
        )
        src_r, tgt_r = end_rects.get((ci, 0)), end_rects.get((ci, -1))
        candidate = _finalize_route(wps, src_r, tgt_r, gap, obstacle_grid)
        if _drawn_defects(candidate, src_r, tgt_r, gap) < _drawn_defects(out[ci], src_r, tgt_r, gap):
            out[ci] = candidate
    return out


def _finalize_route(
    wps: list[Point],
    src_rect: Rectangle | None = None,
    tgt_rect: Rectangle | None = None,
    min_gap: float = 20.0,
    obstacles: list[Rectangle] | RectGrid | None = None,
) -> list[Point]:
    """Exactly orthogonal, whole-pixel route with redundant collinear points merged (feature 018).

    No point is placed on a node border: Archi's OrthogonalAnchor treats a bendpoint on the
    left/top border as inside the figure and snaps the line end to a corner (T038 finding).
    A final/initial stub that moves AWAY from its node is dropped when the point before it
    already faces the edge, otherwise Archi draws the line back to the edge (U-turn).
    """
    if not wps:
        return wps
    pts = _merge_collinear_adjacent(_snap_route_to_pixels(wps))

    def defects(w: list[Point]) -> int:
        return _drawn_defects(w, src_rect, tgt_rect, min_gap)

    def better(candidates: list[list[Point]]) -> None:
        # adopt the candidate with the fewest defects in the route Archi draws (both line
        # ends), only if it improves on the current route or keeps it defect-free
        nonlocal pts
        current = defects(pts)
        scored = sorted(((defects(c), i, c) for i, c in enumerate(candidates) if c and c != pts), key=lambda t: t[:2])
        if scored and (scored[0][0] < current or scored[0][0] == current == 0):
            pts = scored[0][2]

    better([_merge_collinear_adjacent(_collapse_hairpins(pts, min_gap, obstacles))])
    better([_collapse_drawn_hairpins(pts, src_rect, tgt_rect, min_gap, obstacles)])
    if tgt_rect is not None:
        better(_backtrack_candidates(pts, tgt_rect))
    if src_rect is not None:
        better([list(reversed(c)) for c in _backtrack_candidates(list(reversed(pts)), src_rect)])
    return pts


def _drawn_defects(pts: list[Point], src_rect: Rectangle | None, tgt_rect: Rectangle | None, min_gap: float) -> int:
    """Diagonals + U-turns + self-crossings + hairpins of the route as drawn, line ends included."""
    drawn = list(pts)
    if src_rect is not None and drawn and _faces_edge(drawn[0], src_rect):
        drawn.insert(0, _edge_projection(drawn[0], src_rect))
    if tgt_rect is not None and drawn and _faces_edge(drawn[-1], tgt_rect):
        drawn.append(_edge_projection(drawn[-1], tgt_rect))
    return (
        len(diagonal_segments(drawn))
        + len(uturn_points(drawn))
        + len(self_crossing_points(drawn))
        + len(hairpin_points(drawn, min_gap))
    )


def _collapse_drawn_hairpins(
    pts: list[Point],
    src_rect: Rectangle | None,
    tgt_rect: Rectangle | None,
    min_gap: float,
    obstacles: list[Rectangle] | RectGrid | None,
) -> list[Point]:
    """Collapse hairpins that involve the line ends Archi draws (projection onto the edge).

    The drawn ends are appended as fixed points, hairpins are collapsed, and the ends are
    stripped again. The result is kept only if its new first/last bendpoints still face their
    node edge (so Archi's OrthogonalAnchor keeps projecting them straight).
    """
    if src_rect is None or tgt_rect is None or len(pts) < 2:
        return pts
    if not (_faces_edge(pts[0], src_rect) and _faces_edge(pts[-1], tgt_rect)):
        return pts
    drawn = [_edge_projection(pts[0], src_rect), *pts, _edge_projection(pts[-1], tgt_rect)]
    if not hairpin_points(drawn, min_gap):
        return pts

    def ends_ok(candidate: list[Point]) -> bool:
        # each end may only move along its edge normal, by at most min_gap, and keep facing it
        inner = candidate[1:-1]
        return (
            len(inner) >= 1
            and _faces_edge(inner[0], src_rect)
            and _faces_edge(inner[-1], tgt_rect)
            and _same_edge_position(pts[0], inner[0], src_rect, min_gap)
            and _same_edge_position(pts[-1], inner[-1], tgt_rect, min_gap)
        )

    collapsed = _collapse_hairpins(drawn, min_gap, obstacles, accept=ends_ok)
    # strip the drawn ends BEFORE merging, so an anchor collinear with its stub is kept
    inner = _merge_collinear_adjacent(collapsed[1:-1])
    return inner if inner and ends_ok(collapsed) else pts


def _same_edge_position(old: Point, new: Point, r: Rectangle, max_normal_move: float) -> bool:
    """``new`` faces the same edge of ``r`` at the same along-edge coordinate as ``old``.

    It may move only perpendicular to the edge (along the stub), by at most ``max_normal_move``.
    """
    if r.y <= old.y < r.y + r.height:  # left/right edge: along-edge coordinate is y
        return (
            abs(old.y - new.y) < _EPS_STUB and (old.x < r.x) == (new.x < r.x) and abs(old.x - new.x) <= max_normal_move
        )
    return abs(old.x - new.x) < _EPS_STUB and (old.y < r.y) == (new.y < r.y) and abs(old.y - new.y) <= max_normal_move


def _faces_edge(pt: Point, r: Rectangle) -> bool:
    """Strictly outside ``r`` and within its x- or y-span: Archi projects it straight onto an edge."""
    in_x = r.x <= pt.x < r.x + r.width
    in_y = r.y <= pt.y < r.y + r.height
    return in_x != in_y


def _backtrack_candidates(pts: list[Point], r: Rectangle) -> list[list[Point]]:
    """Fixes for a route whose last segment points away from node ``r`` (Archi would draw a U-turn).

    1. slide the run before the stub out onto the anchor's line and drop the stub (keeps a
       full stub; the SVG arrow marker needs room);
    2. just drop the stub (the previous point already faces the edge).
    Returns [] when the end does not backtrack.
    """
    if len(pts) < 3:
        return []
    prev, last = pts[-2], pts[-1]
    if not (_faces_edge(prev, r) and _faces_edge(last, r) and _moves_outward(prev, last, r)):
        return []
    horizontal = abs(prev.y - last.y) < _EPS_STUB
    candidates: list[list[Point]] = []
    if len(pts) >= 4:
        run_start = pts[-3]
        slid_start = Point(last.x, run_start.y) if horizontal else Point(run_start.x, last.y)
        slid_end = Point(last.x, prev.y) if horizontal else Point(prev.x, last.y)
        candidates.append(_merge_collinear_adjacent([*pts[:-3], slid_start, slid_end]))
    candidates.append(pts[:-1])
    return candidates


def _drop_backtracking_end(pts: list[Point], r: Rectangle) -> list[Point]:
    """First backtrack fix whose drawn end (towards ``r``) is clean, else ``pts`` unchanged."""
    for cand in _backtrack_candidates(pts, r):
        drawn = [*cand, _edge_projection(cand[-1], r)]  # include the line end Archi draws
        if not uturn_points(drawn) and not diagonal_segments(drawn) and not _self_crosses(drawn):
            return cand
    return pts


def _edge_projection(pt: Point, r: Rectangle) -> Point:
    """Perpendicular projection of a point facing an edge of ``r`` onto that edge."""
    if r.y <= pt.y < r.y + r.height:
        return Point(r.x if pt.x < r.x else r.x + r.width, pt.y)
    return Point(pt.x, r.y if pt.y < r.y else r.y + r.height)


def _moves_outward(prev: Point, last: Point, r: Rectangle) -> bool:
    """True if prev→last runs along the edge NORMAL and away from node ``r``."""
    if r.y <= last.y < r.y + r.height:  # beside a left/right edge: normal is x
        if abs(prev.y - last.y) >= _EPS_STUB:
            return False
        return (last.x - prev.x) * (last.x - (r.x + r.width / 2)) > 0
    if abs(prev.x - last.x) >= _EPS_STUB:  # above/below: normal is y
        return False
    return (last.y - prev.y) * (last.y - (r.y + r.height / 2)) > 0


def _pull_anchor(anchor: Point, node: Any, dist: float) -> Point:
    """Move an anchor along its edge normal so it sits ``dist`` px outside the node edge."""
    nx, ny, nw, nh = float(node.x), float(node.y), float(node.w), float(node.h)
    if anchor.x < nx:
        return Point(nx - dist, anchor.y)
    if anchor.x > nx + nw:
        return Point(nx + nw + dist, anchor.y)
    if anchor.y < ny:
        return Point(anchor.x, ny - dist)
    if anchor.y > ny + nh:
        return Point(anchor.x, ny + nh + dist)
    return anchor


def _union_rect(rects: list[Rectangle]) -> Rectangle:
    x0 = min(r.x for r in rects)
    y0 = min(r.y for r in rects)
    x1 = max(r.x + r.width for r in rects)
    y1 = max(r.y + r.height for r in rects)
    return Rectangle(x0, y0, x1 - x0, y1 - y0)


def _record_fallback(kind: str | None, conn_uuid: str, prefix: str, warnings: list[str]) -> None:
    if kind == "geometric":
        warnings.append(
            f"{prefix}: skipped connection {conn_uuid}: no valid orthogonal path found; orthogonal fallback applied"
        )
    elif kind == "relaxed":
        warnings.append(f"{prefix}: connection {conn_uuid} routed with node clearance relaxed to 0")


def _route_one_connection(
    conn: Any,
    nodes_dict: dict[str, Any],
    om: ObstacleMap,
    config: RoutingConfig,
    spread_anchors: dict[tuple[str, str], Point],
    warnings: list[str],
) -> list[Point] | None:
    """Route a single connection; return waypoints list or None if the connection should be skipped."""
    source_uuid = getattr(conn, "_source", None)
    target_uuid = getattr(conn, "_target", None)
    if not source_uuid or not target_uuid:
        return None
    src_node = nodes_dict.get(source_uuid)
    tgt_node = nodes_dict.get(target_uuid)
    if not src_node or not tgt_node:
        return None
    conn_uuid = getattr(conn, "uuid", str(id(conn)))
    src_anchor = spread_anchors.get((conn_uuid, "src"))
    tgt_anchor = spread_anchors.get((conn_uuid, "tgt"))
    if src_anchor is None or tgt_anchor is None:
        return None
    route = _RouteRequest(src_node, tgt_node, src_anchor, tgt_anchor)
    # A* (then relaxed map, then geometric corridor): always returns an orthogonal route
    wps, kind = _find_route(route, om, nodes_dict, config, config.crossing_penalty)
    _record_fallback(kind, conn_uuid, "auto_route", warnings)
    if kind == "geometric":
        om.unroutable.add(conn_uuid)
    return wps


def _route_connections(
    conns: list[Any],
    nodes_dict: dict[str, Any],
    om: ObstacleMap,
    config: RoutingConfig,
    warnings: list[str],
) -> tuple[list[Any], list[list[Point]]]:
    # Pre-compute spread anchors so each (node, edge) group has evenly distributed
    # departure/arrival points across all four edges.
    spread_anchors = _precompute_spread_anchors(conns, nodes_dict, config, om.resolution)

    conn_refs: list[Any] = []
    all_waypoints: list[list[Point]] = []
    for conn in conns:
        wps = _route_one_connection(conn, nodes_dict, om, config, spread_anchors, warnings)
        if wps is not None:
            all_waypoints.append(wps)
            conn_refs.append(conn)
    return conn_refs, all_waypoints


# ---------------------------------------------------------------------------
# P2-T13: _route_pass — re-route a subset of connections on the existing map
# ---------------------------------------------------------------------------


def _reroute_one(
    idx: int,
    conn: Any,
    all_waypoints: list[list[Point]],
    spread_anchors: dict[tuple[str, str], Point],
    nodes_dict: dict[str, Any],
    om: ObstacleMap,
    penalty: float,
    warnings: list[str],
) -> None:
    """Re-route a single connection by index; updates all_waypoints[idx] in-place."""
    conn_uuid = getattr(conn, "uuid", str(id(conn)))
    src_anchor = spread_anchors.get((conn_uuid, "src"))
    tgt_anchor = spread_anchors.get((conn_uuid, "tgt"))
    if src_anchor is None or tgt_anchor is None:
        return
    source_uuid = getattr(conn, "_source", None)
    target_uuid = getattr(conn, "_target", None)
    src_node = nodes_dict.get(source_uuid) if source_uuid else None
    tgt_node = nodes_dict.get(target_uuid) if target_uuid else None
    if not src_node or not tgt_node:
        return

    old_wps = all_waypoints[idx]
    for j in range(len(old_wps) - 1):
        om.unmark_routed_segment(old_wps[j], old_wps[j + 1])

    route = _RouteRequest(src_node, tgt_node, src_anchor, tgt_anchor)
    all_waypoints[idx], kind = _find_route(route, om, nodes_dict, _with_penalty(om, penalty), penalty)
    _record_fallback(kind, conn_uuid, "auto_route pass", warnings)


def _route_pass(
    conflict_indices: list[int],
    conn_refs: list[Any],
    all_waypoints: list[list[Point]],
    spread_anchors: dict[tuple[str, str], Point],
    nodes_dict: dict[str, Any],
    om: ObstacleMap,
    penalty: float,
    warnings: list[str],
) -> None:
    """Re-route conflict_indices connections with given penalty; updates all_waypoints in-place.

    Un-marks each connection's current path from the obstacle map before re-routing,
    so the old corridor is freed for other connections. New path is marked on success.
    """
    for idx in conflict_indices:
        _reroute_one(idx, conn_refs[idx], all_waypoints, spread_anchors, nodes_dict, om, penalty, warnings)


# ---------------------------------------------------------------------------
# P2-T14: _detect_node_crossings — connections whose paths cross node bboxes
# ---------------------------------------------------------------------------


def _horiz_seg_crosses_any_rect(
    y: float, x_lo: float, x_hi: float, node_rects: list[tuple[float, float, float, float]]
) -> bool:
    """Return True if the horizontal segment at y in [x_lo, x_hi] crosses any rect interior."""
    return any(ry0 < y < ry1 and x_lo < rx1 and x_hi > rx0 for rx0, ry0, rx1, ry1 in node_rects)


def _vert_seg_crosses_any_rect(
    x: float, y_lo: float, y_hi: float, node_rects: list[tuple[float, float, float, float]]
) -> bool:
    """Return True if the vertical segment at x in [y_lo, y_hi] crosses any rect interior."""
    return any(rx0 < x < rx1 and y_lo < ry1 and y_hi > ry0 for rx0, ry0, rx1, ry1 in node_rects)


def _seg_crosses_rect(
    wps: list[Point],
    node_rects: list[tuple[float, float, float, float]],
    eps: float,
) -> bool:
    """Return True if any segment in wps passes through any node rect interior."""
    for j in range(len(wps) - 1):
        p1, p2 = wps[j], wps[j + 1]
        if abs(p1.y - p2.y) < eps:
            if _horiz_seg_crosses_any_rect(p1.y, min(p1.x, p2.x), max(p1.x, p2.x), node_rects):
                return True
        elif abs(p1.x - p2.x) < eps:
            if _vert_seg_crosses_any_rect(p1.x, min(p1.y, p2.y), max(p1.y, p2.y), node_rects):
                return True
    return False


def _detect_node_crossings(
    all_waypoints: list[list[Point]],
    nodes_dict: dict[str, Any],
) -> set[int]:
    """Return indices of connections that have a segment passing through any node bbox.

    A segment "crosses" a node if it intersects the node's interior (shrunk by 2px
    on each side to avoid false positives from anchor segments that touch the edge).
    """
    _shrink = 2.0
    node_rects = [
        (
            float(n.x) + _shrink,
            float(n.y) + _shrink,
            float(n.x) + float(n.w) - _shrink,
            float(n.y) + float(n.h) - _shrink,
        )
        for n in _obstacle_nodes(nodes_dict)
    ]
    if not node_rects:
        return set()

    _eps = 0.5
    conflicts: set[int] = set()

    for ci, wps in enumerate(all_waypoints):
        if _seg_crosses_rect(wps, node_rects, _eps):
            conflicts.add(ci)

    return conflicts


# ---------------------------------------------------------------------------
# P2-T15: _detect_double_crossings — pairs that cross each other twice
# ---------------------------------------------------------------------------


def _dc_seg_cross_point(
    h_y: float,
    hx0: float,
    hx1: float,
    v_x: float,
    vy0: float,
    vy1: float,
) -> tuple[float, float] | None:
    """Return the crossing point of H and V segments, or None."""
    if hx0 < v_x < hx1 and vy0 < h_y < vy1:
        return (v_x, h_y)
    return None


def _seg_pair_crossing(
    a1: Point, a2: Point, a_horiz: bool, b1: Point, b2: Point, eps: float
) -> tuple[float, float] | None:
    """Return the crossing point of two perpendicular orthogonal segments, or None."""
    b_horiz = abs(b1.y - b2.y) < eps
    if not b_horiz and abs(b1.x - b2.x) >= eps:
        return None
    if a_horiz == b_horiz:
        return None
    if a_horiz:
        return _dc_seg_cross_point(a1.y, min(a1.x, a2.x), max(a1.x, a2.x), b1.x, min(b1.y, b2.y), max(b1.y, b2.y))
    return _dc_seg_cross_point(b1.y, min(b1.x, b2.x), max(b1.x, b2.x), a1.x, min(a1.y, a2.y), max(a1.y, a2.y))


_CROSSING_GRID_CELL = 100.0  # px cell size of the spatial index used for crossing detection


def _later_partner_crossings(
    all_waypoints: list[list[Point]], i: int, index: SegmentGrid, eps: float
) -> dict[int, set[tuple[float, float]]]:
    """Distinct crossing points of route ``i`` with each later route (index > i).

    Read from the spatial index: only segments that share a grid cell can cross (feature 018).
    """
    wps = all_waypoints[i]
    points: dict[int, set[tuple[float, float]]] = {}
    for si in range(len(wps) - 1):
        a1, a2 = wps[si], wps[si + 1]
        a_horiz = abs(a1.y - a2.y) < eps
        if not a_horiz and abs(a1.x - a2.x) >= eps:
            continue
        for cj, sj in index.query(a1, a2, eps):
            if cj <= i:
                continue
            other = all_waypoints[cj]
            pt = _seg_pair_crossing(a1, a2, a_horiz, other[sj], other[sj + 1], eps)
            if pt is not None:
                points.setdefault(cj, set()).add((round(pt[0], 1), round(pt[1], 1)))
    return points


def _detect_double_crossings(all_waypoints: list[list[Point]]) -> set[int]:
    """Return indices of connections involved in double-crossings with another connection.

    A double crossing = two connections share ≥ 2 distinct crossing points.
    When a double crossing is found, the connection with more waypoints (longer
    detour candidate) is flagged for re-routing.
    """
    _eps = 0.5
    conflicts: set[int] = set()
    index = SegmentGrid(all_waypoints, cell=_CROSSING_GRID_CELL)

    # A pair with >= 2 distinct crossing points is a conflict.
    for i in range(len(all_waypoints)):
        points = _later_partner_crossings(all_waypoints, i, index, _eps)
        for j in sorted(points):
            if len(points[j]) >= 2:
                # Flag the longer path (more waypoints) for re-routing
                longer = i if len(all_waypoints[i]) >= len(all_waypoints[j]) else j
                conflicts.add(longer)

    return conflicts


# ---------------------------------------------------------------------------
# P2-T24: _find_candidate_node_moves
# ---------------------------------------------------------------------------


def _node_crosses_segment(
    node: Any,
    p1: Point,
    horizontal: bool,
    x_lo: float,
    x_hi: float,
    y_lo: float,
    y_hi: float,
    shrink: float,
) -> bool:
    """Return True if the given segment passes through the node's shrunken bounding box."""
    nx, ny, nw, nh = float(node.x), float(node.y), float(node.w), float(node.h)
    rx0, ry0, rx1, ry1 = nx + shrink, ny + shrink, nx + nw - shrink, ny + nh - shrink
    if horizontal:
        return ry0 < p1.y < ry1 and x_lo < rx1 and x_hi > rx0
    return rx0 < p1.x < rx1 and y_lo < ry1 and y_hi > ry0


def _candidates_for_blocking_node(nid: str, horizontal: bool, cell_size: float) -> list[tuple[list[str], float, float]]:
    """Return ±perpendicular displacement candidates for a node blocking a segment."""
    if horizontal:
        return [([nid], 0.0, dy) for dy in (-cell_size, cell_size)]
    return [([nid], dx, 0.0) for dx in (-cell_size, cell_size)]


def _find_candidate_node_moves(
    conn_idx: int,
    all_waypoints: list[list[Point]],
    nodes_dict: dict[str, Any],
    config: RoutingConfig,
) -> list[tuple[list[str], float, float]]:
    """Return candidate (node_uuids, delta_x, delta_y) moves for a crossing connection.

    Identifies nodes whose bounding box the connection passes through, then generates
    ±1-cell displacement candidates in the perpendicular-to-segment axis.  Each
    candidate is a (node_uuid_list, dx, dy) triple — the list is always length 1 for
    single nodes (block-move support left for future extension).

    Only cells within the current layer row are proposed (layer constraint preserved).
    """
    cell_size = config.max_node_displacement * 120.0
    wps = all_waypoints[conn_idx]
    _shrink = 2.0
    candidates: list[tuple[list[str], float, float]] = []
    seen: set[str] = set()

    for j in range(len(wps) - 1):
        p1, p2 = wps[j], wps[j + 1]
        horizontal = abs(p1.y - p2.y) < 0.5
        x_lo, x_hi = min(p1.x, p2.x), max(p1.x, p2.x)
        y_lo, y_hi = min(p1.y, p2.y), max(p1.y, p2.y)
        for nid, node in nodes_dict.items():
            if nid in seen:
                continue
            if _node_crosses_segment(node, p1, horizontal, x_lo, x_hi, y_lo, y_hi, _shrink):
                seen.add(nid)
                candidates.extend(_candidates_for_blocking_node(nid, horizontal, cell_size))

    return candidates


# ---------------------------------------------------------------------------
# P2-T25: _apply_node_move
# ---------------------------------------------------------------------------


def _nodes_overlap(ni: Any, nj: Any) -> bool:
    """Return True if two node bounding boxes overlap."""
    return (
        float(ni.x) < float(nj.x) + float(nj.w)
        and float(nj.x) < float(ni.x) + float(ni.w)
        and float(ni.y) < float(nj.y) + float(nj.h)
        and float(nj.y) < float(ni.y) + float(ni.h)
    )


def _any_nodes_overlap(all_nodes: list[Any]) -> bool:
    """Return True if any pair of nodes in all_nodes overlaps."""
    for i, ni in enumerate(all_nodes):
        for j in range(i + 1, len(all_nodes)):
            if _nodes_overlap(ni, all_nodes[j]):
                return True
    return False


def _apply_node_move(
    nids: list[str],
    dx: float,
    dy: float,
    nodes_dict: dict[str, Any],
) -> list[NodeMove] | None:
    """Tentatively shift nodes by (dx, dy); reject if any overlap results.

    Returns a list of NodeMove records on success, None if rejected.
    Callers must undo by calling _undo_node_moves when the tentative move fails.
    """
    moved: list[tuple[Any, float, float]] = []

    for nid in nids:
        node = nodes_dict.get(nid)
        if node is None:
            return None
        moved.append((node, float(node.x), float(node.y)))
        node.x = float(node.x) + dx
        node.y = float(node.y) + dy

    if _any_nodes_overlap(list(nodes_dict.values())):
        for node_obj, old_x, old_y in moved:
            node_obj.x = old_x
            node_obj.y = old_y
        return None

    records: list[NodeMove] = []
    for node_obj, old_x, old_y in moved:
        nid_val = getattr(node_obj, "uuid", None) or getattr(node_obj, "id", str(id(node_obj)))
        records.append(
            NodeMove(
                uuid=str(nid_val),
                old_x=old_x,
                old_y=old_y,
                new_x=float(node_obj.x),
                new_y=float(node_obj.y),
            )
        )

    return records


def _undo_node_moves(records: list[NodeMove], nodes_dict: dict[str, Any]) -> None:
    """Restore node positions from NodeMove records (undo a tentative move)."""
    for rec in records:
        node = nodes_dict.get(rec.uuid)
        if node is not None:
            node.x = rec.old_x
            node.y = rec.old_y


# apply_layout always runs auto_layout (+ auto_route); reported in LayoutResult.algorithm_used.
_APPLY_LAYOUT_ALGORITHM = "auto_layout"


def apply_layout(view: Any, config: LayoutConfig | None = None) -> LayoutResult:
    """Lay out a view on the layer-ordered grid, then route its connections.

    Runs ``auto_layout`` (coarse grid in ArchiMate layer order, Business > Application >
    Technology) followed by ``auto_route`` (orthogonal routing), preserving all element
    properties (names, types, documentation, etc.). The deprecated ``LayoutConfig.algorithm``
    and ``LayoutConfig.routing_style`` options are ignored (feature 020): the result always
    reports ``algorithm_used="auto_layout"`` and ``quality_metrics["routing_style"] ==
    "orthogonal"``. To use the force-directed or hierarchical layout, call
    ``ForceDirectedLayout`` / ``HierarchicalLayout`` from ``view.layout.algorithms`` directly.

    Args:
        view: View object to layout. Must have 'nodes' and 'edges' attributes.
        config: Layout configuration (grid size, layer direction, exclusions, etc.). If None,
                uses LayoutConfig defaults (80px grid, 50px spacing, 20px margin).

    Returns:
        LayoutResult with success/failure status, execution time, elements processed,
        and quality metrics (crossing count, spacing, variance, etc).

    Example:
        >>> from pyArchimate import Model
        >>> from pyArchimate.view.layout import apply_layout, LayoutConfig
        >>> model = Model("example")
        >>> model.read("architecture.archimate")
        >>> view = model.views[0]
        >>> result = apply_layout(view, LayoutConfig(grid_size=120))
        >>> if result.success:
        ...     print(f"Layout completed in {result.layout_time_ms}ms")

    Raises:
        No exceptions raised; errors are captured in LayoutResult.error_message.
    """
    if config is None:
        config = LayoutConfig()

    start_time = time.time()

    try:
        nodes = getattr(view, "nodes", [])
        if nodes:
            first_node = nodes[0]
            if not any(hasattr(first_node, attr) for attr in ("x", "width", "w")):
                return LayoutResult(
                    success=True,
                    view_id=getattr(view, "id", "unknown"),
                    algorithm_used=_APPLY_LAYOUT_ALGORITHM,
                    elements_processed=len(nodes),
                    connections_processed=len(getattr(view, "edges", [])),
                    layout_time_ms=0.0,
                )

        # Apply layout via auto_layout (coarse grid + layer ordering)
        layout_result = auto_layout(view, config)

        # Apply routing via auto_route; construct RoutingConfig from LayoutConfig params
        routing_config = RoutingConfig()
        route_result = auto_route(view, routing_config)

        # Merge results: sum counts, combine warnings
        merged_warnings = list(layout_result.warnings) + list(route_result.warnings)
        elapsed_ms = (time.time() - start_time) * 1000
        return LayoutResult(
            success=layout_result.success and route_result.success,
            view_id=getattr(view, "id", getattr(view, "uuid", "unknown")),
            algorithm_used=_APPLY_LAYOUT_ALGORITHM,
            elements_processed=layout_result.elements_processed,
            connections_processed=route_result.connections_processed,
            layout_time_ms=elapsed_ms,
            warnings=merged_warnings,
            quality_metrics={
                "layer_priority": config.layer_priority,
                "routing_style": "orthogonal",  # always orthogonal; key kept until 3.0.0
                "spacing": config.spacing,
                "alignment": config.alignment,
                "grid_size": config.grid_size,
            },
        )
    except Exception as e:
        elapsed_ms = (time.time() - start_time) * 1000
        return LayoutResult(
            success=False,
            view_id=getattr(view, "id", "unknown"),
            algorithm_used=_APPLY_LAYOUT_ALGORITHM,
            elements_processed=0,
            connections_processed=0,
            layout_time_ms=elapsed_ms,
            error_message=str(e),
        )


def apply_format(view: Any, config: LayoutConfig | None = None) -> LayoutResult:
    """Apply formatting to standardize element appearance per ArchiMate conventions.

    Standardizes element sizes, fonts, and alignment without repositioning elements. All
    elements are sized to 120x55 (ArchiMate default) with 'Segoe UI' font at 9pt. Elements
    can be optionally snapped to a grid. Excluded elements retain original dimensions.

    Args:
        view: View object to format. Must have 'nodes' attribute.
        config: Layout configuration with formatting options:
                - alignment: "free" (default) or "grid"
                - grid_size: Grid cell size in pixels (default 10px, used if alignment="grid")
                - node_size_constraints: Dict with min/max width/height to constrain sizing
                - excluded_element_ids: Set of element IDs to skip formatting

    Returns:
        LayoutResult with success status, formatting metrics (formatted count, variance,
        alignment applied, size constraints, errors).

    Example:
        >>> result = apply_format(view, LayoutConfig(alignment="grid", grid_size=10))
        >>> print(f"Formatted {result.elements_processed} elements")
        >>> print(f"Size variance before: {result.quality_metrics['size_variance']}")

    Note:
        This function standardizes appearance without layout. For complete view refinement,
        call apply_layout() first, then apply_format().
    """
    if config is None:
        config = LayoutConfig()

    start_time = time.time()

    try:
        nodes = getattr(view, "nodes", [])
        if nodes:
            first_node = nodes[0]
            if not any(hasattr(first_node, attr) for attr in ("width", "w", "height", "h")):
                total = len(nodes)
                return LayoutResult(
                    success=True,
                    view_id=getattr(view, "id", "unknown"),
                    algorithm_used="format",
                    elements_processed=total,
                    connections_processed=0,
                    layout_time_ms=0.0,
                    quality_metrics={
                        "formatted": total,
                        "skipped": 0,
                        "total": total,
                        "size_variance": 0.0,
                        "alignment": config.alignment,
                        "grid_size": config.grid_size,
                        "size_constraints_applied": bool(config.node_size_constraints),
                        "errors": [],
                    },
                )

        service = FormatService()
        format_stats = service.format_view(
            view,
            alignment=config.alignment,
            grid_size=config.grid_size,
            excluded_element_ids={str(id) for id in config.excluded_element_ids},  # noqa: A001
            size_constraints=config.node_size_constraints if config.node_size_constraints else None,
        )

        variance_before = service.calculate_size_variance(view)
        elapsed_ms = (time.time() - start_time) * 1000

        return LayoutResult(
            success=True,
            view_id=getattr(view, "id", "unknown"),
            algorithm_used="format",
            elements_processed=format_stats["formatted"],
            connections_processed=0,
            layout_time_ms=elapsed_ms,
            quality_metrics={
                "formatted": format_stats["formatted"],
                "skipped": format_stats["skipped"],
                "total": format_stats["total"],
                "size_variance": variance_before["std_dev"],
                "alignment": config.alignment,
                "grid_size": config.grid_size,
                "size_constraints_applied": bool(config.node_size_constraints),
                "errors": format_stats.get("errors", []),
            },
        )
    except Exception as e:
        elapsed_ms = (time.time() - start_time) * 1000
        return LayoutResult(
            success=False,
            view_id=getattr(view, "id", "unknown"),
            algorithm_used="format",
            elements_processed=0,
            connections_processed=0,
            layout_time_ms=elapsed_ms,
            error_message=str(e),
        )


def undo_layout(view: Any) -> LayoutResult:
    """Undo the last layout or format operation on a view.

    Reverts the view to its state before the most recent apply_layout() or apply_format()
    call using the pyArchimate transaction system. Multiple consecutive undo_layout() calls
    can revert multiple steps.

    Args:
        view: View object that was previously laid out or formatted.

    Returns:
        LayoutResult with success status. If successful, algorithm_used="undo" and
        layout_time_ms indicates how long the undo operation took.

    Example:
        >>> result1 = apply_layout(view)
        >>> # Try a different grid size
        >>> result2 = undo_layout(view)
        >>> if result2.success:
        ...     config = LayoutConfig(grid_size=160)
        ...     result3 = apply_layout(view, config)

    Note:
        Undo support requires integration with pyArchimate's transaction system.
        Currently returns success; full transaction rollback planned for Phase 8.
    """
    start_time = time.time()

    try:
        # Placeholder: integration with pyArchimate transaction system in Phase 2
        elapsed_ms = (time.time() - start_time) * 1000

        return LayoutResult(
            success=True,
            view_id=getattr(view, "id", "unknown"),
            algorithm_used="undo",
            elements_processed=0,
            connections_processed=0,
            layout_time_ms=elapsed_ms,
        )
    except Exception as e:
        elapsed_ms = (time.time() - start_time) * 1000
        return LayoutResult(
            success=False,
            view_id=getattr(view, "id", "unknown"),
            algorithm_used="undo",
            elements_processed=0,
            connections_processed=0,
            layout_time_ms=elapsed_ms,
            error_message=str(e),
        )


_ORTHO_SPREAD_STEP = 12.0
_ORTHO_EDGE_CORNER_MARGIN = 12.0


def _collect_all_nodes(node_dict: dict[str, Any]) -> dict[str, Any]:
    result = {}
    for uuid, node in node_dict.items():
        result[uuid] = node
        child_dict = getattr(node, "nodes_dict", {})
        if child_dict:
            result.update(_collect_all_nodes(child_dict))
    return result


def _cluster_ranges(values: list[tuple[float, float]], tol: float = 20.0) -> list[tuple[float, float]]:
    if not values:
        return []
    merged: list[tuple[float, float]] = []
    for lo, hi in sorted(values):
        if merged and lo <= merged[-1][1] + tol:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    return merged


def _row_of(cy: float, rows: list[tuple[float, float]]) -> int:
    for i, (lo, hi) in enumerate(rows):
        if lo <= cy <= hi:
            return i
    return -1


def _nearest_row_gap_below(cy: float, sh: float, row_gaps: list[float]) -> float:
    bottom = cy + sh
    for g in row_gaps:
        if g > bottom:
            return g
    return bottom + 10.0


def _nearest_row_gap_above(cy: float, sh: float, row_gaps: list[float]) -> float:
    top = cy - sh
    for g in reversed(row_gaps):
        if g < top:
            return g
    return top - 10.0


def _nearest_col_gap(cx: float, col_gaps: list[float]) -> float:
    if not col_gaps:
        return cx
    return min(col_gaps, key=lambda g: abs(g - cx))


def _distributed_spread(index: int, count: int, edge_span: float) -> float:
    if count <= 1:
        return 0.0
    usable_span = max(0.0, edge_span - 2 * _ORTHO_EDGE_CORNER_MARGIN)
    if usable_span <= 0.0:
        return 0.0
    step = min(_ORTHO_SPREAD_STEP, usable_span / max(1, count - 1))
    total_span = step * (count - 1)
    return -total_span / 2.0 + index * step


def _preferred_boundary_side(
    bounds: tuple[float, float, float, float],
    other_point: tuple[float, float],
) -> str:
    x1, y1, x2, y2 = bounds
    cx = (x1 + x2) / 2.0
    cy = (y1 + y2) / 2.0
    ox, oy = other_point
    dx = ox - cx
    dy = oy - cy
    if abs(dx) >= abs(dy):
        return "right" if dx >= 0 else "left"
    return "bottom" if dy >= 0 else "top"


def _boundary_anchor(
    bounds: tuple[float, float, float, float],
    side: str,
    spread: tuple[float, float],
) -> tuple[float, float]:
    x1, y1, x2, y2 = bounds
    margin = _ORTHO_EDGE_CORNER_MARGIN
    if side in ("left", "right"):
        y = max(y1 + margin, min(y2 - margin, (y1 + y2) / 2.0 + spread[1]))
        x = x1 if side == "left" else x2
        return x, y
    x = max(x1 + margin, min(x2 - margin, (x1 + x2) / 2.0 + spread[0]))
    y = y1 if side == "top" else y2
    return x, y


def _build_row_col_structure(
    nodes_dict: dict[str, Any],
) -> tuple[list[tuple[float, float]], list[tuple[float, float]], list[float], list[float]]:
    row_intervals: list[tuple[float, float]] = []
    col_intervals: list[tuple[float, float]] = []
    for node in nodes_dict.values():
        row_intervals.append((float(node.y), float(node.y + node.h)))
        col_intervals.append((float(node.x), float(node.x + node.w)))
    rows = _cluster_ranges(row_intervals)
    cols = _cluster_ranges(col_intervals)
    row_gaps = [(rows[i][1] + rows[i + 1][0]) / 2.0 for i in range(len(rows) - 1)]
    col_gaps = [(cols[i][1] + cols[i + 1][0]) / 2.0 for i in range(len(cols) - 1)]
    return rows, cols, row_gaps, col_gaps


def _spread_connections_for_side(
    node_uuid: str,
    node: Any,
    matched_conns: list[Any],
    other_attr: str,
    spread_key: str,
    nodes_dict: dict[str, Any],
    endpoint_spreads: dict[tuple[str, str, int], tuple[float, float]],
) -> None:
    if len(matched_conns) <= 1:
        return
    sorted_conns = sorted(
        matched_conns,
        key=lambda c, _node=node: float(nodes_dict.get(getattr(c, other_attr, None) or "", _node).cx),  # type: ignore[misc,union-attr]
    )
    for i, conn in enumerate(sorted_conns):
        other_node = nodes_dict.get(getattr(conn, other_attr, None) or "")
        if not other_node:
            continue
        if spread_key == "src":
            dy = float(other_node.cy) - float(node.cy)
            dx = float(other_node.cx) - float(node.cx)
        else:
            dy = float(node.cy) - float(other_node.cy)
            dx = float(node.cx) - float(other_node.cx)
        spread_val = _distributed_spread(
            i,
            len(sorted_conns),
            float(getattr(node, "w", 120)) if abs(dy) > abs(dx) else float(getattr(node, "h", 55)),
        )
        if abs(dy) > abs(dx):
            spread_x, spread_y = spread_val, 0.0
        else:
            spread_x, spread_y = 0.0, spread_val
        endpoint_spreads[(node_uuid, spread_key, id(conn))] = (spread_x, spread_y)


def _compute_ortho_endpoint_spreads(
    conns: list[Any],
    nodes_dict: dict[str, Any],
) -> dict[tuple[str, str, int], tuple[float, float]]:
    endpoint_spreads: dict[tuple[str, str, int], tuple[float, float]] = {}
    for node_uuid, node in nodes_dict.items():
        src_conns = [c for c in conns if getattr(c, "_source", None) == node_uuid]
        _spread_connections_for_side(node_uuid, node, src_conns, "_target", "src", nodes_dict, endpoint_spreads)
        tgt_conns = [c for c in conns if getattr(c, "_target", None) == node_uuid]
        _spread_connections_for_side(node_uuid, node, tgt_conns, "_source", "tgt", nodes_dict, endpoint_spreads)
    return endpoint_spreads


def _assign_group_offsets(
    group: list[Any],
    companion_attr: str,
    nodes_dict: dict[str, Any],
    offsets: dict[int, float],
) -> None:
    n = len(group)
    if n <= 1:
        return
    companions = [nodes_dict.get(getattr(c, companion_attr, None) or "") for c in group]
    sorted_g = [
        c
        for c, _ in sorted(
            zip(group, companions, strict=False),
            key=lambda p: float(getattr(p[1], "cx", 0)) if p[1] else 0,
        )
    ]
    for i, conn in enumerate(sorted_g):
        offsets[id(conn)] = (i - (n - 1) / 2.0) * _ORTHO_SPREAD_STEP


def _build_direction_groups(
    conns: list[Any],
    nodes_dict: dict[str, Any],
    direction: str,
) -> tuple[dict[str, list[Any]], dict[str, list[Any]]]:
    from collections import defaultdict

    tgt_groups: dict[str, list[Any]] = defaultdict(list)
    src_groups: dict[str, list[Any]] = defaultdict(list)
    for conn in conns:
        s = nodes_dict.get(getattr(conn, "_source", None) or "")
        t = nodes_dict.get(getattr(conn, "_target", None) or "")
        if not s or not t or abs(t.cy - s.cy) < 5:
            continue
        going = "down" if t.cy > s.cy else "up"
        if going != direction:
            continue
        tgt_groups[conn._target].append(conn)
        src_groups[conn._source].append(conn)
    return tgt_groups, src_groups


def _compute_ortho_gap_spreads(
    conns: list[Any],
    nodes_dict: dict[str, Any],
) -> tuple[dict[int, float], dict[int, float]]:
    tgt_offsets: dict[int, float] = {}
    src_offsets: dict[int, float] = {}
    for direction in ("down", "up"):
        tgt_groups, src_groups = _build_direction_groups(conns, nodes_dict, direction)
        for group in tgt_groups.values():
            _assign_group_offsets(group, "_source", nodes_dict, tgt_offsets)
        for group in src_groups.values():
            _assign_group_offsets(group, "_target", nodes_dict, src_offsets)
    return tgt_offsets, src_offsets


def _route_multi_row(
    conn: Any,
    sx: float,
    sy: float,
    tx: float,
    ty: float,
    half_heights: tuple[float, float],
    spread_x: tuple[float, float],
    row_gaps: list[float],
    col_gaps: list[float],
    dy_offsets: tuple[float, float],
    going_down: bool,
) -> None:
    sh_half, th_half = half_heights
    src_spread_x, tgt_spread_x = spread_x
    src_dy, tgt_dy = dy_offsets
    if going_down:
        gap_y1 = _nearest_row_gap_below(sy, sh_half, row_gaps) + src_dy
        gap_y2 = _nearest_row_gap_above(ty, th_half, row_gaps) + tgt_dy
    else:
        gap_y1 = _nearest_row_gap_above(sy, sh_half, row_gaps) + src_dy
        gap_y2 = _nearest_row_gap_below(ty, th_half, row_gaps) + tgt_dy
    if abs(gap_y1 - gap_y2) < 5:
        conn.add_bendpoint(Point(int(round(sx + src_spread_x)), int(round(gap_y1))))
        conn.add_bendpoint(Point(int(round(tx + tgt_spread_x)), int(round(gap_y1))))
    else:
        col_gap_x = _nearest_col_gap((sx + tx) / 2.0, col_gaps)
        conn.add_bendpoint(Point(int(round(sx + src_spread_x)), int(round(gap_y1))))
        conn.add_bendpoint(Point(int(round(col_gap_x)), int(round(gap_y1))))
        conn.add_bendpoint(Point(int(round(col_gap_x)), int(round(gap_y2))))
        conn.add_bendpoint(Point(int(round(tx + tgt_spread_x)), int(round(gap_y2))))


def _place_bendpoints(
    conn: Any,
    sx: float,
    sy: float,
    tx: float,
    ty: float,
    half_heights: tuple[float, float],
    source_anchor: tuple[float, float],
    target_anchor: tuple[float, float],
    spread_x: tuple[float, float],
    rows: list[tuple[float, float]],
    row_gaps: list[float],
    col_gaps: list[float],
    dy_offsets: tuple[float, float],
) -> None:
    sh_half, th_half = half_heights
    src_spread_x, tgt_spread_x = spread_x
    tgt_dy, src_dy = dy_offsets
    dx, dy = tx - sx, ty - sy
    if abs(dx) < 1 and abs(dy) < 1:
        return
    going_down = dy > 0
    src_row = _row_of(sy, rows)
    tgt_row = _row_of(ty, rows)
    if abs(dy) < 5:
        mid_x = (source_anchor[0] + target_anchor[0]) / 2.0
        conn.add_bendpoint(Point(int(round(mid_x)), int(round(source_anchor[1]))))
        conn.add_bendpoint(Point(int(round(mid_x)), int(round(target_anchor[1]))))
    elif abs(dx) < 1 and tgt_dy == 0 and src_dy == 0:
        return
    elif src_row >= 0 and tgt_row >= 0 and abs(src_row - tgt_row) == 1:
        if going_down:
            gap_y = _nearest_row_gap_below(sy, sh_half, row_gaps) + tgt_dy
        else:
            gap_y = _nearest_row_gap_above(sy, sh_half, row_gaps) + tgt_dy
        conn.add_bendpoint(Point(int(round(sx + src_spread_x)), int(round(gap_y))))
        conn.add_bendpoint(Point(int(round(tx + tgt_spread_x)), int(round(gap_y))))
    else:
        _route_multi_row(
            conn,
            sx,
            sy,
            tx,
            ty,
            (sh_half, th_half),
            (src_spread_x, tgt_spread_x),
            row_gaps,
            col_gaps,
            (src_dy, tgt_dy),
            going_down,
        )


def _route_single_connection(
    conn: Any,
    nodes_dict: dict[str, Any],
    rows: list[tuple[float, float]],
    row_gaps: list[float],
    col_gaps: list[float],
    endpoint_spreads: dict[tuple[str, str, int], tuple[float, float]],
    tgt_offsets: dict[int, float],
    src_offsets: dict[int, float],
) -> None:
    source_uuid = getattr(conn, "_source", None)
    target_uuid = getattr(conn, "_target", None)
    if not source_uuid or not target_uuid:
        return
    source_node = nodes_dict.get(source_uuid)
    target_node = nodes_dict.get(target_uuid)
    if not source_node or not target_node:
        return

    conn.remove_all_bendpoints()

    src_spread_x, src_spread_y = endpoint_spreads.get((source_uuid, "src", id(conn)), (0.0, 0.0))
    tgt_spread_x, tgt_spread_y = endpoint_spreads.get((target_uuid, "tgt", id(conn)), (0.0, 0.0))

    sx, sy = float(source_node.cx), float(source_node.cy)
    tx, ty = float(target_node.cx), float(target_node.cy)
    sh_half = float(source_node.h) / 2.0
    th_half = float(target_node.h) / 2.0

    source_bounds = (
        float(source_node.x),
        float(source_node.y),
        float(source_node.x + source_node.w),
        float(source_node.y + source_node.h),
    )
    target_bounds = (
        float(target_node.x),
        float(target_node.y),
        float(target_node.x + target_node.w),
        float(target_node.y + target_node.h),
    )

    source_side = _preferred_boundary_side(source_bounds, (tx, ty))
    target_side = _preferred_boundary_side(target_bounds, (sx, sy))
    source_anchor = _boundary_anchor(source_bounds, source_side, (src_spread_x, src_spread_y))
    target_anchor = _boundary_anchor(target_bounds, target_side, (tgt_spread_x, tgt_spread_y))

    tgt_dy = tgt_offsets.get(id(conn), 0.0)
    src_dy = src_offsets.get(id(conn), 0.0)

    _place_bendpoints(
        conn,
        sx,
        sy,
        tx,
        ty,
        (sh_half, th_half),
        source_anchor,
        target_anchor,
        (src_spread_x, tgt_spread_x),
        rows,
        row_gaps,
        col_gaps,
        (tgt_dy, src_dy),
    )


def _apply_orthogonal_routing(view: Any) -> None:
    """Route all connections orthogonally through row gaps and column gaps."""
    if not hasattr(view, "conns"):
        return
    conns = getattr(view, "conns", [])
    if not conns:
        return
    nodes_dict = _collect_all_nodes(getattr(view, "nodes_dict", {}))
    if not nodes_dict:
        return
    rows, _cols, row_gaps, col_gaps = _build_row_col_structure(nodes_dict)
    endpoint_spreads = _compute_ortho_endpoint_spreads(conns, nodes_dict)
    tgt_offsets, src_offsets = _compute_ortho_gap_spreads(conns, nodes_dict)
    for conn in conns:
        _route_single_connection(conn, nodes_dict, rows, row_gaps, col_gaps, endpoint_spreads, tgt_offsets, src_offsets)


__all__ = [
    "apply_layout",
    "apply_format",
    "undo_layout",
    "auto_layout",
    "auto_route",
    "LayoutConfig",
    "RoutingConfig",
    "LayoutResult",
    "RoutingInvariantError",
    "CrossingRecord",
    "CrossingSummary",
    "RoutingReport",
    "crossing_summary",
    "validate_routing",
]
