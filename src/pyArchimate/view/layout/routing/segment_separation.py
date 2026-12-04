"""Geometric post-processing of orthogonal routes: separation, cleanup and untangling.

All functions work on plain waypoint lists (one list of ``Point`` per connection) and keep
every segment horizontal or vertical. Sections, in pipeline order:

* **Collinear overlaps** (``detect_collinear_overlaps``, ``displace_collinear_segments``) -
  segments of different routes lying on the same line are grouped into clusters and spread
  evenly ``min_gap`` apart around their original coordinate; a shift that would run through a
  node, create a backtrack or a self-crossing is tried on the other side, else skipped.
* **Per-route cleanup** (``_merge_collinear_adjacent``, ``remove_uturn_waypoints``,
  ``_enforce_min_turn_segment``, ``_repair_orthogonality``, ``_snap_route_to_pixels``) -
  merge straight-through points, remove U-turns, lengthen too-short segments after a turn,
  replace any diagonal by an elbow, round to whole pixels.
* **Spatial indexes** (``RectGrid``, ``SegmentGrid``) - uniform grids so the checks above only
  look at nearby nodes / segments.
* **Terminal runs** (``separate_terminal_runs``) - routes that reach their anchor by running
  along the node edge share the stub column; all but one are pushed outward.
* **Double crossings** (``resolve_double_crossings``, feature 018) - for two routes crossing
  each other twice, exchange the coordinates of a pair of their parallel interior segments
  when that lowers their crossings without adding others (feature 019 extends this later in
  the pipeline, see ``double_crossings.py``).
* **Loops and hairpins** (``_route_is_clean``, ``_collapse_hairpins``) - detection of
  diagonals, self-crossings, U-turns and hairpins, and local fixes for hairpins.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator

from ..utils.geometry import Point, Rectangle
from .crossings import crossing_points

_EPSILON = 0.5  # tolerance for coordinate comparison (only detect truly collinear segments)
_ORTHO_TOL = 0.5  # px: a segment is horizontal/vertical when one delta is within this (feature 018)


# ---------------------------------------------------------------------------
# Segment predicates and collinear overlaps
# ---------------------------------------------------------------------------


def _segments_from_waypoints(waypoints: list[Point]) -> list[tuple[Point, Point]]:
    """Return list of (p1, p2) axis-aligned segments from a waypoint list."""
    if len(waypoints) < 2:
        return []
    return [(waypoints[i], waypoints[i + 1]) for i in range(len(waypoints) - 1)]


def _seg_is_horizontal(p1: Point, p2: Point) -> bool:
    return abs(p1.y - p2.y) < _EPSILON


def _seg_is_vertical(p1: Point, p2: Point) -> bool:
    return abs(p1.x - p2.x) < _EPSILON


def _intervals_overlap(a0: float, a1: float, b0: float, b1: float) -> bool:
    """Return True if [min(a0,a1), max(a0,a1)] overlaps [min(b0,b1), max(b0,b1)]."""
    lo_a, hi_a = min(a0, a1), max(a0, a1)
    lo_b, hi_b = min(b0, b1), max(b0, b1)
    return lo_a < hi_b and lo_b < hi_a


def _check_pair(p1a: Point, p2a: Point, p1b: Point, p2b: Point) -> str | None:
    """Return 'h', 'v', or None if segments are collinear-overlapping."""
    if _seg_is_horizontal(p1a, p2a) and _seg_is_horizontal(p1b, p2b):
        if abs(p1a.y - p1b.y) < _EPSILON:
            if _intervals_overlap(p1a.x, p2a.x, p1b.x, p2b.x):
                return "h"
    elif _seg_is_vertical(p1a, p2a) and _seg_is_vertical(p1b, p2b):
        if abs(p1a.x - p1b.x) < _EPSILON:
            if _intervals_overlap(p1a.y, p2a.y, p1b.y, p2b.y):
                return "v"
    return None


def _seg_pair_close(pa1: Point, pa2: Point, pb1: Point, pb2: Point, gap: float) -> bool:
    """True if two parallel segments overlap in range and are closer than ``gap``."""
    if (
        _seg_is_horizontal(pa1, pa2)
        and _seg_is_horizontal(pb1, pb2)
        and abs(pa1.y - pb1.y) < gap
        and _intervals_overlap(pa1.x, pa2.x, pb1.x, pb2.x)
    ):
        return True
    if (
        _seg_is_vertical(pa1, pa2)
        and _seg_is_vertical(pb1, pb2)
        and abs(pa1.x - pb1.x) < gap
        and _intervals_overlap(pa1.y, pa2.y, pb1.y, pb2.y)
    ):
        return True
    return False


_SegEntry = tuple[int, int, int, Point, Point]  # (order, conn_idx, seg_idx, p1, p2)
_Overlap = tuple[int, int, int, int, str]


def _bucket_segments(all_waypoints: list[list[Point]]) -> dict[tuple[str, int], list[_SegEntry]]:
    """Bucket every segment by axis and the integer part of its fixed coordinate."""
    buckets: dict[tuple[str, int], list[_SegEntry]] = {}
    order = 0
    for ci, wps in enumerate(all_waypoints):
        for si, (p1, p2) in enumerate(_segments_from_waypoints(wps)):
            if _seg_is_horizontal(p1, p2):
                buckets.setdefault(("h", math.floor(p1.y)), []).append((order, ci, si, p1, p2))
            if _seg_is_vertical(p1, p2):
                buckets.setdefault(("v", math.floor(p1.x)), []).append((order, ci, si, p1, p2))
            order += 1
    return buckets


def _collect_overlaps(found: dict[tuple[int, int], _Overlap], outer: list[_SegEntry], inner: list[_SegEntry]) -> None:
    """Record each overlapping pair (outer, inner) of different connections, earlier segment first."""
    for oa, ci, si, p1a, p2a in outer:
        for ob, cj, sj, p1b, p2b in inner:
            if ob <= oa or ci == cj or (oa, ob) in found:
                continue
            pair_axis = _check_pair(p1a, p2a, p1b, p2b)
            if pair_axis is not None:
                found[(oa, ob)] = (ci, si, cj, sj, pair_axis)


def detect_collinear_overlaps(
    all_waypoints: list[list[Point]],
) -> list[tuple[int, int, int, int, str]]:
    """Detect pairs of segments from different connections that are collinear and overlapping.

    Args:
        all_waypoints: List of waypoint lists, one per connection.

    Returns:
        List of (conn_i, seg_i, conn_j, seg_j, axis) where axis is 'h' or 'v'.
    """
    # Bucket segments by axis and integer coordinate so only candidates within the
    # collinearity tolerance are compared (was O(n²) over all segments; feature 018).
    buckets = _bucket_segments(all_waypoints)
    found: dict[tuple[int, int], _Overlap] = {}
    for (axis, key), members in buckets.items():
        neighbours = buckets.get((axis, key + 1), [])
        _collect_overlaps(found, members, members + neighbours)
        _collect_overlaps(found, neighbours, members)
    return [found[k] for k in sorted(found)]


def _find_overlap_components(
    overlaps: list[tuple[int, int, int, int, str]],
) -> list[list[tuple[int, int]]]:
    """Return connected components of (conn_idx, seg_idx) pairs from overlaps list."""
    from collections import defaultdict

    adjacency: dict[tuple[int, int], set[tuple[int, int]]] = defaultdict(set)
    for ci, si, cj, sj, _axis in overlaps:
        adjacency[(ci, si)].add((cj, sj))
        adjacency[(cj, sj)].add((ci, si))

    visited: set[tuple[int, int]] = set()
    components: list[list[tuple[int, int]]] = []
    for node in adjacency:
        if node in visited:
            continue
        component: list[tuple[int, int]] = []
        queue = [node]
        while queue:
            cur = queue.pop()
            if cur in visited:
                continue
            visited.add(cur)
            component.append(cur)
            queue.extend(adjacency[cur] - visited)
        components.append(component)
    return components


def displace_collinear_segments(
    all_waypoints: list[list[Point]],
    min_gap: float,
    obstacles: list[Rectangle] | None = None,
    can_move_endpoint: Callable[[int, int, Point], bool] | None = None,
) -> list[list[Point]]:
    """Displace overlapping collinear segments so all are separated by at least min_gap.

    Groups segments that share the same corridor (same axis-coordinate and overlapping
    range) into clusters, then spreads the whole cluster evenly around the original
    coordinate. This handles N > 2 concurrent overlapping segments correctly.

    Feature 018 safety rules:
    * terminal segments (first/last) move the connection's anchor; they are displaced only
      when ``can_move_endpoint(conn_idx, 0 | -1, new_point)`` approves the new anchor
      (default: never), so endpoints stay inside the allowed edge range;
    * when ``obstacles`` is given, a displacement that would push the segment through a
      node is retried with the opposite sign, and skipped if that is blocked too.
    """
    if min_gap <= 0:
        return all_waypoints

    overlaps = detect_collinear_overlaps(all_waypoints)
    if not overlaps:
        return all_waypoints

    components = _find_overlap_components(overlaps)

    # Assign evenly-spread offsets within each component.
    # The component members are sorted deterministically to produce stable output.
    offsets: dict[tuple[int, int], float] = {}
    for component in components:
        n = len(component)
        if n <= 1:
            continue
        # Sort by (conn_idx, seg_idx) for determinism
        members = sorted(component)
        # Spread: member[i] gets offset = (i - (n-1)/2) * min_gap
        for i, key in enumerate(members):
            offsets[key] = (i - (n - 1) / 2.0) * min_gap

    # Apply offsets
    result = [list(wps) for wps in all_waypoints]
    rect_index = RectGrid(obstacles or [], cell=100.0)
    seg_index = SegmentGrid(all_waypoints, cell=max(4.0 * min_gap, 100.0))
    for (ci, si), offset in sorted(offsets.items()):
        if ci >= len(result) or si >= len(result[ci]) - 1 or offset == 0:
            continue
        moved = _choose_shift(result, ci, si, offset, min_gap, rect_index, seg_index, can_move_endpoint)
        if moved is not None:
            result[ci][si], result[ci][si + 1] = moved

    return result


def _choose_shift(
    routes: list[list[Point]],
    ci: int,
    si: int,
    offset: float,
    gap: float,
    rect_index: RectGrid,
    seg_index: SegmentGrid,
    can_move_endpoint: Callable[[int, int, Point], bool] | None,
) -> tuple[Point, Point] | None:
    """Pick the shift for segment ``si`` of route ``ci`` (feature 018).

    The first candidate clear of nodes and at least ``gap`` from every other parallel route
    wins; otherwise the candidate with the largest clearance, provided it improves on staying.
    """
    p1, p2 = routes[ci][si], routes[ci][si + 1]
    best: tuple[float, tuple[Point, Point]] | None = None
    for a, b in _shift_candidates(p1, p2, offset, gap):
        if not _shift_is_valid(routes[ci], ci, si, (a, b), rect_index, can_move_endpoint):
            continue
        clearance = _parallel_clearance(a, b, ci, routes, seg_index, gap)
        if clearance >= gap - 0.5:
            return a, b
        if best is None or clearance > best[0]:
            best = (clearance, (a, b))
    if best is not None and best[0] > _parallel_clearance(p1, p2, ci, routes, seg_index, gap):
        return best[1]
    return None


def _shift_is_valid(
    route: list[Point],
    ci: int,
    si: int,
    shifted: tuple[Point, Point],
    rect_index: RectGrid,
    can_move_endpoint: Callable[[int, int, Point], bool] | None,
) -> bool:
    """True if segment ``si`` of ``route`` may move to ``shifted``: clear of nodes, ends allowed,
    and the route neither doubles back, crosses itself nor gains a diagonal."""
    a, b = shifted
    if any(_segment_touches_rect(a, b, r) for r in rect_index.query(a, b)):
        return False
    if not _endpoints_allowed(ci, si, len(route), (a, b), can_move_endpoint):
        return False
    if _creates_backtrack(route, si, a, b):
        return False
    trial = list(route)
    trial[si], trial[si + 1] = a, b
    return not (_self_crosses(trial) or _has_diagonal(trial))


def _segment_touches_rect(p1: Point, p2: Point, r: Rectangle) -> bool:
    """Like _segment_hits_rect but a segment lying ON the border also counts (closed box)."""
    x0, x1 = min(p1.x, p2.x), max(p1.x, p2.x)
    y0, y1 = min(p1.y, p2.y), max(p1.y, p2.y)
    return x0 <= r.x + r.width and x1 >= r.x and y0 <= r.y + r.height and y1 >= r.y


def _creates_backtrack(route: list[Point], si: int, a: Point, b: Point) -> bool:
    """True if replacing segment ``si`` by a→b makes the route double back on a line nearby."""
    pts = list(route)
    pts[si], pts[si + 1] = a, b
    for i in range(max(1, si - 1), min(len(pts) - 1, si + 3)):
        p, q, r = pts[i - 1], pts[i], pts[i + 1]
        if abs(p.x - q.x) < _EPSILON and abs(q.x - r.x) < _EPSILON:
            d1, d2 = q.y - p.y, r.y - q.y
        elif abs(p.y - q.y) < _EPSILON and abs(q.y - r.y) < _EPSILON:
            d1, d2 = q.x - p.x, r.x - q.x
        else:
            continue
        if abs(d1) > _EPSILON and abs(d2) > _EPSILON and d1 * d2 < 0:
            return True
    return False


def _shift_candidates(p1: Point, p2: Point, offset: float, gap: float) -> list[tuple[Point, Point]]:
    """Shifts to try, nearest first: ±offset, then one and two extra gaps further out."""
    sign = 1.0 if offset > 0 else -1.0
    deltas = [offset, -offset, offset + sign * gap, -(offset + sign * gap), offset + 2 * sign * gap]
    return [_shift_segment(p1, p2, d) for d in deltas]


def _parallel_clearance(
    a: Point, b: Point, ci: int, routes: list[list[Point]], index: SegmentGrid, gap: float
) -> float:
    """Distance from segment a→b to the nearest parallel, range-overlapping segment of another route.

    Capped at ``gap``. Candidates come from ``index`` (built on the original routes, padded by
    three gaps to cover segments that already moved); coordinates are read from ``routes``.
    """
    horizontal = _seg_is_horizontal(a, b)
    nearest = gap
    rescanned: set[int] = set()
    for cj, sj in index.query(a, b, 3.0 * gap):
        if cj == ci:
            continue
        route = routes[cj]
        if len(route) == index.lengths[cj]:
            pairs = [(route[sj], route[sj + 1])]  # unchanged route: indexed segment is current
        elif cj not in rescanned:
            rescanned.add(cj)  # points were inserted since indexing: scan the current route
            pairs = list(zip(route, route[1:], strict=False))
        else:
            continue
        for c, d in pairs:
            if horizontal and _seg_is_horizontal(c, d) and _intervals_overlap(a.x, b.x, c.x, d.x):
                nearest = min(nearest, abs(a.y - c.y))
            elif not horizontal and _seg_is_vertical(c, d) and _intervals_overlap(a.y, b.y, c.y, d.y):
                nearest = min(nearest, abs(a.x - c.x))
    return nearest


def _endpoints_allowed(
    ci: int,
    si: int,
    n_points: int,
    moved: tuple[Point, Point],
    can_move_endpoint: Callable[[int, int, Point], bool] | None,
) -> bool:
    """A terminal segment may move only if the caller approves each displaced anchor."""
    first, last = si == 0, si == n_points - 2
    if not (first or last):
        return True
    if can_move_endpoint is None:
        return False
    if first and not can_move_endpoint(ci, 0, moved[0]):
        return False
    return not (last and not can_move_endpoint(ci, -1, moved[1]))


def _shift_segment(p1: Point, p2: Point, offset: float) -> tuple[Point, Point]:
    if _seg_is_horizontal(p1, p2):
        return Point(p1.x, p1.y + offset), Point(p2.x, p2.y + offset)
    return Point(p1.x + offset, p1.y), Point(p2.x + offset, p2.y)


def _segment_hits_rect(p1: Point, p2: Point, r: Rectangle) -> bool:
    """True if the axis-aligned segment passes through the open interior of ``r``."""
    x0, x1 = min(p1.x, p2.x), max(p1.x, p2.x)
    y0, y1 = min(p1.y, p2.y), max(p1.y, p2.y)
    return x0 < r.x + r.width and x1 > r.x and y0 < r.y + r.height and y1 > r.y


def _safe_shift(p1: Point, p2: Point, offset: float, obstacles: RectGrid) -> tuple[Point, Point] | None:
    """Shift by ``offset``, or by ``-offset`` if that collides; None when both enter a node."""
    for delta in (offset, -offset):
        a, b = _shift_segment(p1, p2, delta)
        if not any(_segment_hits_rect(a, b, r) for r in obstacles.query(a, b)):
            return a, b
    return None


class RectGrid:
    """Uniform-grid index of rectangles; ``query`` returns those near a segment's box."""

    def __init__(self, rects: list[Rectangle], cell: float) -> None:
        """Index ``rects`` into square cells of size ``cell``."""
        self._cell = max(cell, 1.0)
        self._rects = rects
        self._grid: dict[tuple[int, int], list[int]] = {}
        for i, r in enumerate(rects):
            for key in self._keys(r.x, r.y, r.x + r.width, r.y + r.height):
                self._grid.setdefault(key, []).append(i)

    def _keys(self, x0: float, y0: float, x1: float, y1: float) -> Iterator[tuple[int, int]]:
        c = self._cell
        for gx in range(int(math.floor(x0 / c)), int(math.floor(x1 / c)) + 1):
            for gy in range(int(math.floor(y0 / c)), int(math.floor(y1 / c)) + 1):
                yield gx, gy

    def query(self, a: Point, b: Point) -> list[Rectangle]:
        """Rectangles whose cells overlap the bounding box of segment ``a``–``b``."""
        hits: set[int] = set()
        for key in self._keys(min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y)):
            hits.update(self._grid.get(key, ()))
        return [self._rects[i] for i in sorted(hits)]


# ---------------------------------------------------------------------------
# Per-route cleanup: collinear points, U-turns, post-turn length, orthogonality
# ---------------------------------------------------------------------------


def _merge_collinear_adjacent(waypoints: list[Point]) -> list[Point]:
    """Remove redundant intermediate waypoints where three consecutive points share the same axis.

    Collapses A→B→C into A→C when AB and BC are on the same axis (same x or same y),
    regardless of direction. Does not alter endpoints. Iterates until stable.
    """
    if len(waypoints) < 3:
        return list(waypoints)
    changed = True
    pts = list(waypoints)
    while changed:
        changed = False
        result: list[Point] = [pts[0]]
        i = 1
        while i < len(pts) - 1:
            prev = result[-1]
            cur = pts[i]
            nxt = pts[i + 1]
            same_horiz = abs(prev.y - cur.y) < _EPSILON and abs(cur.y - nxt.y) < _EPSILON
            same_vert = abs(prev.x - cur.x) < _EPSILON and abs(cur.x - nxt.x) < _EPSILON
            if same_horiz or same_vert:
                changed = True  # skip cur — it's redundant
            else:
                result.append(cur)
            i += 1
        result.append(pts[-1])
        pts = result
    return pts


def remove_uturn_waypoints(waypoints: list[Point]) -> list[Point]:
    """Remove intermediate waypoints that cause U-turns on the same axis.

    A U-turn occurs when three consecutive waypoints are collinear (same x or y)
    but the direction reverses — e.g. going right then left then right again.
    The intermediate point is redundant and the segment can be simplified.
    Iterates until stable (a single pass may expose new U-turns after removal).
    """
    if len(waypoints) < 3:
        return list(waypoints)
    changed = True
    pts = list(waypoints)
    while changed:
        changed = False
        result: list[Point] = [pts[0]]
        for i in range(1, len(pts) - 1):
            prev = result[-1]
            cur = pts[i]
            nxt = pts[i + 1]
            horiz_uturn = (
                abs(prev.y - cur.y) < _EPSILON
                and abs(cur.y - nxt.y) < _EPSILON
                and (cur.x - prev.x) * (nxt.x - cur.x) < 0
            )
            vert_uturn = (
                abs(prev.x - cur.x) < _EPSILON
                and abs(cur.x - nxt.x) < _EPSILON
                and (cur.y - prev.y) * (nxt.y - cur.y) < 0
            )
            if horiz_uturn or vert_uturn:
                changed = True
            else:
                result.append(cur)
        result.append(pts[-1])
        pts = result
    return pts


def _extend_post_turn_point(p2: Point, p3: Point, min_len: float, seg_h_then_v: bool) -> Point:
    """Return p3 extended along its post-turn axis to at least min_len from p2."""
    if seg_h_then_v:
        if p3.y > p2.y:
            return Point(p3.x, p2.y + min_len)
        return Point(p3.x, p2.y - min_len)
    if p3.x > p2.x:
        return Point(p2.x + min_len, p3.y)
    return Point(p2.x - min_len, p3.y)


def _maybe_extend_post_turn(
    result: list[Point],
    i: int,
    min_len: float,
    obstacles: list[Rectangle] | None = None,
    is_blocked: Callable[[list[tuple[Point, Point]]], bool] | None = None,
) -> None:
    """Extend p3 if the post-turn segment p2→p3 is shorter than min_len (in-place)."""
    p1, p2, p3 = result[i], result[i + 1], result[i + 2]
    seg_h_then_v = abs(p1.y - p2.y) < _EPSILON and abs(p2.x - p3.x) < _EPSILON
    seg_v_then_h = abs(p1.x - p2.x) < _EPSILON and abs(p2.y - p3.y) < _EPSILON
    if not (seg_h_then_v or seg_v_then_h):
        return
    if i + 2 == len(result) - 1:
        return
    curr_len = abs(p3.y - p2.y) if seg_h_then_v else abs(p3.x - p2.x)
    if curr_len >= min_len:
        return
    new_p3 = _extend_post_turn_point(p2, p3, min_len, seg_h_then_v)
    # Moving p3 alone would tilt the following segment p3→p4 when it is perpendicular
    # to p2→p3 (feature 018, RC-2). Shift the whole segment: p4 moves with p3 on the
    # extended axis. The final point is a fixed target anchor, so never move it.
    p4_index = i + 3
    trial = list(result)
    new_p4 = _following_p4(p3, result[p4_index], new_p3, seg_h_then_v, seg_v_then_h)
    if new_p4 is not None:
        if p4_index == len(result) - 1:
            _shift_back(result, i, min_len - curr_len, seg_h_then_v, obstacles or [], is_blocked)
            return
        trial[p4_index] = new_p4
    trial[i + 2] = new_p3
    if _extension_is_clear(trial, i, obstacles or []):
        result[:] = trial


def _following_p4(p3: Point, p4: Point, new_p3: Point, h_then_v: bool, v_then_h: bool) -> Point | None:
    """Where p4 goes when p3→p4 is perpendicular to p2→p3 and must move with p3; None otherwise."""
    if h_then_v and abs(p3.y - p4.y) < _EPSILON:
        return Point(p4.x, new_p3.y)
    if v_then_h and abs(p3.x - p4.x) < _EPSILON:
        return Point(new_p3.x, p4.y)
    return None


def _extension_is_clear(trial: list[Point], i: int, obstacles: list[Rectangle]) -> bool:
    """Never grow a jog into a loop, nor drag a segment through a node (feature 018)."""
    if _self_crosses(trial):
        return False
    moved = list(zip(trial[i + 1 : i + 5], trial[i + 2 : i + 5], strict=False))
    return not any(_segment_hits_rect(a, b, r) for a, b in moved for r in obstacles)


def _shift_back(
    result: list[Point],
    i: int,
    delta: float,
    h_then_v: bool,
    obstacles: list[Rectangle],
    is_blocked: Callable[[list[tuple[Point, Point]]], bool] | None = None,
) -> None:
    """Lengthen short p2→p3 by moving segment p1→p2 away from p3 (in-place; feature 018).

    Used when p3→p4 ends at the fixed target anchor, so p3 cannot move. Requires p1 not to
    be the start anchor and p0→p1 to be perpendicular to p1→p2 (so it stays orthogonal),
    and is skipped when any moved segment would pass through an obstacle or when the
    caller's ``is_blocked`` check rejects the moved segments (e.g. too close to another route).
    """
    if i < 1:
        return
    p0, p1, p2, p3 = result[i - 1], result[i], result[i + 1], result[i + 2]
    perpendicular = abs(p0.x - p1.x) < _EPSILON if h_then_v else abs(p0.y - p1.y) < _EPSILON
    if not perpendicular:
        return
    # Try the minimal lengthening first, then step further out to clear neighbouring routes.
    for extra in _SHIFT_BACK_STEPS:
        moved_pts = _shifted_pair(p1, p2, p3, delta + extra, h_then_v)
        moved = [(p0, moved_pts[0]), moved_pts, (moved_pts[1], p3)]
        if any(_segment_hits_rect(a, b, r) for a, b in moved for r in obstacles):
            continue
        if is_blocked is not None and is_blocked(moved):
            continue
        candidate = list(result)
        candidate[i], candidate[i + 1] = moved_pts
        if _self_crosses(candidate):
            continue
        result[i], result[i + 1] = moved_pts
        return


_SHIFT_BACK_STEPS = (0.0, 20.0, 40.0)  # px added to the minimal backward shift


def _shifted_pair(p1: Point, p2: Point, p3: Point, amount: float, h_then_v: bool) -> tuple[Point, Point]:
    """Move segment p1→p2 by ``amount`` away from p3 along the p2→p3 axis."""
    if h_then_v:  # p1→p2 horizontal: move it up/down
        dy = -amount if p3.y > p2.y else amount
        return Point(p1.x, p1.y + dy), Point(p2.x, p2.y + dy)
    dx = -amount if p3.x > p2.x else amount  # p1→p2 vertical: move it left/right
    return Point(p1.x + dx, p1.y), Point(p2.x + dx, p2.y)


def _enforce_min_turn_segment(
    waypoints: list[Point],
    min_len: float,
    obstacles: list[Rectangle] | None = None,
    is_blocked: Callable[[list[tuple[Point, Point]]], bool] | None = None,
) -> list[Point]:
    """Enforce minimum length for post-turn segments (FR-024, SC-012).

    Extends segments following 90° bends to at least min_len by moving the post-turn
    endpoint. Skips terminal arrival segment (last segment before target attachment).

    A 90° bend is detected when consecutive segments are orthogonal but
    perpendicular: horizontal→vertical or vertical→horizontal.

    Terminal segment = last segment (index len(pts)-2 to len(pts)-1).
    Do NOT extend terminal arrival segment even if it's shorter than min_len.

    Args:
        waypoints: List of waypoints defining the path
        min_len: Minimum allowed segment length (default 40px per FR-024)

    Returns:
        Modified waypoints with post-turn segments extended to >= min_len.
        WARNING: Extended waypoints must not cross node boundaries.
    """
    if len(waypoints) < 3 or min_len <= 0:
        return list(waypoints)

    result = list(waypoints)
    for i in range(len(result) - 2):
        _maybe_extend_post_turn(result, i, min_len, obstacles, is_blocked)

    return result


def _is_vertical(a: Point, b: Point, tol: float = _ORTHO_TOL) -> bool:
    return abs(a.x - b.x) <= tol


def _fix_first_diagonal(pts: list[Point], i: int, tol: float = _ORTHO_TOL) -> None:
    """Make segment ``pts[i]→pts[i+1]`` axis-aligned without tilting its neighbours (in place)."""
    a, b = pts[i], pts[i + 1]
    if i > 0:
        # Slide a along the axis of its (orthogonal) incoming segment.
        pts[i] = Point(a.x, b.y) if _is_vertical(pts[i - 1], a, tol) else Point(b.x, a.y)
    elif i + 2 < len(pts):
        # a is the fixed start anchor: slide b along the axis of its outgoing segment.
        pts[i + 1] = Point(b.x, a.y) if _is_vertical(b, pts[i + 2], tol) else Point(a.x, b.y)
    else:
        # Both ends are fixed anchors: insert an elbow.
        pts.insert(i + 1, Point(b.x, a.y))


def _repair_orthogonality(waypoints: list[Point], tol: float = _ORTHO_TOL) -> list[Point]:
    """Last-resort repair: remove every diagonal segment while keeping both endpoints fixed (feature 018).

    Each fix makes the first diagonal segment axis-aligned and only moves a point along the
    axis of its other (already orthogonal) segment, so the number of diagonals strictly
    decreases and the loop terminates.
    """
    pts = list(waypoints)
    for _ in range(4 * len(pts) + 4):
        bad = [
            i for i in range(len(pts) - 1) if abs(pts[i].x - pts[i + 1].x) > tol and abs(pts[i].y - pts[i + 1].y) > tol
        ]
        if not bad:
            break
        _fix_first_diagonal(pts, bad[0], tol)
    return [p for k, p in enumerate(pts) if k == 0 or p != pts[k - 1]]


class SegmentGrid:
    """Uniform-grid spatial index over the segments of many waypoint lists (feature 018).

    ``query`` returns ``(conn_idx, seg_idx)`` pairs whose bounding box may intersect the
    given box; callers still run their exact predicate on the candidates.
    """

    def __init__(self, all_waypoints: list[list[Point]], cell: float) -> None:
        """Index every segment of ``all_waypoints`` into square cells of size ``cell``."""
        self._cell = max(cell, 1.0)
        self._grid: dict[tuple[int, int], list[tuple[int, int]]] = {}
        self.lengths = [len(w) for w in all_waypoints]  # point counts at indexing time
        for ci, wps in enumerate(all_waypoints):
            for si in range(len(wps) - 1):
                for key in self._cells(wps[si], wps[si + 1], 0.0):
                    self._grid.setdefault(key, []).append((ci, si))

    def _cells(self, a: Point, b: Point, pad: float) -> Iterator[tuple[int, int]]:
        c = self._cell
        x0, x1 = int(math.floor((min(a.x, b.x) - pad) / c)), int(math.floor((max(a.x, b.x) + pad) / c))
        y0, y1 = int(math.floor((min(a.y, b.y) - pad) / c)), int(math.floor((max(a.y, b.y) + pad) / c))
        for gx in range(x0, x1 + 1):
            for gy in range(y0, y1 + 1):
                yield gx, gy

    def query(self, a: Point, b: Point, pad: float) -> set[tuple[int, int]]:
        """Candidate segments near the box spanned by ``a``–``b`` inflated by ``pad``."""
        out: set[tuple[int, int]] = set()
        for key in self._cells(a, b, pad):
            out.update(self._grid.get(key, ()))
        return out


_EXACT_TOL = 1e-6  # px: "exactly" orthogonal for the final pixel snap


def _snap_route_to_pixels(waypoints: list[Point]) -> list[Point]:
    """Make a route exactly orthogonal, then round every coordinate to a whole pixel (feature 018).

    Rounding maps equal coordinates to equal integers, so an exactly orthogonal route stays
    orthogonal; .archimate stores integer centre offsets and .xml integer coordinates, so whole
    pixel routes survive both round-trips without the 0.5-1 px tilts seen before.
    """
    exact = _repair_orthogonality(waypoints, _EXACT_TOL)
    snapped = [Point(float(math.floor(p.x + 0.5)), float(math.floor(p.y + 0.5))) for p in exact]
    return [p for k, p in enumerate(snapped) if k == 0 or (p.x, p.y) != (snapped[k - 1].x, snapped[k - 1].y)]


# ---------------------------------------------------------------------------
# Terminal runs: routes sharing the stub column next to a node edge
# ---------------------------------------------------------------------------


def _terminal_edge(anchor: Point, node: Rectangle) -> str | None:
    """Which side of ``node`` the anchor (just outside it) faces, or None if diagonal/inside."""
    in_x = node.x <= anchor.x <= node.x + node.width
    in_y = node.y <= anchor.y <= node.y + node.height
    if in_y and anchor.x < node.x:
        return "left"
    if in_y and anchor.x > node.x + node.width:
        return "right"
    if in_x and anchor.y < node.y:
        return "top"
    if in_x and anchor.y > node.y + node.height:
        return "bottom"
    return None


_OUTWARD = {"left": (-1.0, 0.0), "right": (1.0, 0.0), "top": (0.0, -1.0), "bottom": (0.0, 1.0)}


def _terminal_run(route: list[Point], end: int, node: Rectangle) -> tuple[str, float, float, float] | None:
    """(edge, coordinate, lo, hi) of a first/last segment that runs ALONG its node's edge."""
    if len(route) < 3:
        return None
    anchor, nxt = (route[0], route[1]) if end == 0 else (route[-1], route[-2])
    edge = _terminal_edge(anchor, node)
    if edge in ("left", "right") and _seg_is_vertical(anchor, nxt) and not _seg_is_horizontal(anchor, nxt):
        return edge, anchor.x, min(anchor.y, nxt.y), max(anchor.y, nxt.y)
    if edge in ("top", "bottom") and _seg_is_horizontal(anchor, nxt) and not _seg_is_vertical(anchor, nxt):
        return edge, anchor.y, min(anchor.x, nxt.x), max(anchor.x, nxt.x)
    return None


def _push_terminal_run(route: list[Point], end: int, edge: str, amount: float) -> list[Point] | None:
    """Move the along-edge end segment outward by ``amount`` and add a perpendicular stub to the anchor."""
    pts = list(route) if end == -1 else list(reversed(route))
    anchor, run_start, before = pts[-1], pts[-2], pts[-3]
    dx, dy = (v * amount for v in _OUTWARD[edge])
    vertical = edge in ("left", "right")
    # the segment feeding the run must be perpendicular to it, so it absorbs the shift
    if vertical and not _seg_is_horizontal(before, run_start):
        return None
    if not vertical and not _seg_is_vertical(before, run_start):
        return None
    moved = Point(run_start.x + dx, run_start.y + dy)
    # never reverse the feeding segment (that would create a U-turn-like step back)
    old_dir = (run_start.x - before.x) if vertical else (run_start.y - before.y)
    new_dir = (moved.x - before.x) if vertical else (moved.y - before.y)
    if old_dir * new_dir <= 0:
        return None
    stub = Point(anchor.x + dx, anchor.y + dy)
    pts[-2:] = [moved, stub, anchor]
    return pts if end == -1 else list(reversed(pts))


def separate_terminal_runs(
    all_waypoints: list[list[Point]],
    ends: dict[tuple[int, int], Rectangle],
    gap: float,
    obstacles: list[Rectangle] | None = None,
) -> list[list[Point]]:
    """Separate first/last segments that run along a node edge on the same line (feature 018).

    A route may reach its anchor (just outside a node edge) by running parallel to that edge;
    several routes on the same edge then share the stub column/row and overlap. For every
    group of such runs that overlap on the same line, the k-th run (in a stable order) is
    pushed k × ``gap`` away from its node and joined to its fixed anchor by a perpendicular
    stub. A push that would cross an obstacle is skipped.

    Args:
        all_waypoints: routes (first/last point = anchor).
        ends: ``(route_index, 0 | -1)`` → rectangle of the node at that end.
        gap: separation between parallel runs.
        obstacles: node rectangles a pushed run must not cross.
    """
    runs: list[tuple[tuple[int, int], str, float, float, float]] = []
    for (ci, end), node in sorted(ends.items()):
        info = _terminal_run(all_waypoints[ci], end, node)
        if info is not None:
            runs.append(((ci, end), *info))
    result = [list(w) for w in all_waypoints]
    if not runs:
        return result
    index = SegmentGrid(all_waypoints, cell=max(4.0 * gap, 100.0))
    claimed: set[tuple[int, int]] = set()
    for idx, (key, edge, coord, lo, hi) in enumerate(runs):
        if key in claimed:
            continue
        axis = edge in ("left", "right")
        group = [key] + [
            k2
            for k2, e2, c2, l2, h2 in runs[idx + 1 :]
            if k2 not in claimed
            and (e2 in ("left", "right")) == axis
            and abs(c2 - coord) < _EPSILON
            and l2 < hi
            and lo < h2
        ]
        claimed.update(group)
        if len(group) > 1:
            edge_of = {k: e for k, e, *_ in runs}
            _apply_best_push(result, group, edge_of, gap, obstacles or [], index)
    return result


def _try_push(
    routes: list[list[Point]],
    key: tuple[int, int],
    edge: str,
    rank: int,
    gap: float,
    obstacles: list[Rectangle],
    index: SegmentGrid,
) -> list[Point] | None:
    """Push run ``key`` outward by rank, rank+1 or rank+2 gaps.

    Returns the first push clear of nodes and at least ``gap`` from other routes; in a crowded
    corridor where none qualifies, the push with the largest non-zero clearance (no exact
    overlap) — a near-miss is better than collinear overlap (feature 018).
    """
    ci, end = key
    best: tuple[float, list[Point]] | None = None
    for steps in (rank, rank + 1, rank + 2):
        pushed = _push_terminal_run(routes[ci], end, edge, steps * gap)
        if pushed is None:
            return None
        segs = list(zip(pushed, pushed[1:], strict=False))
        if any(_segment_hits_rect(a, b, r) for a, b in segs for r in obstacles) or _self_crosses(pushed):
            continue
        run = segs[1] if end == 0 else segs[-2]
        clearance = _parallel_clearance(run[0], run[1], ci, routes, index, gap)
        if clearance >= gap - 0.5:
            return pushed
        if clearance > _EPSILON and (best is None or clearance > best[0]):
            best = (clearance, pushed)
    return best[1] if best is not None else None


def _apply_best_push(
    routes: list[list[Point]],
    group: list[tuple[int, int]],
    edge_of: dict[tuple[int, int], str],
    gap: float,
    obstacles: list[Rectangle],
    index: SegmentGrid,
) -> None:
    """Keep one run in place and push the others k × gap outward; pick the keeper that lets most move."""
    best: list[tuple[int, list[Point]]] = []
    for keeper in group:
        others = [k for k in group if k != keeper]
        moves = []
        for rank, key in enumerate(others, start=1):
            pushed = _try_push(routes, key, edge_of[key], rank, gap, obstacles, index)
            if pushed is not None:
                moves.append((key[0], pushed))
        if len(moves) > len(best):
            best = moves
        if len(moves) == len(others):
            break
    for ci, pushed in best:
        routes[ci] = pushed


# ---------------------------------------------------------------------------
# Double crossings: two routes crossing each other twice (feature 018, post-T038)
# ---------------------------------------------------------------------------


def _crossing_points(r1: list[Point], r2: list[Point]) -> set[tuple[float, float]]:
    """Points where a horizontal segment of one route strictly crosses a vertical one of the other."""
    return set(crossing_points(r1, r2))


def count_crossings(r1: list[Point], r2: list[Point]) -> int:
    """Number of distinct points where two orthogonal routes cross each other."""
    return len(_crossing_points(r1, r2))


_MAX_SWAP_DISTANCE = 80.0  # px: farthest apart two parallel segments may be and still be exchanged
_UNTANGLE_MIN_BUDGET = 200  # untangling attempts always allowed per resolve_double_crossings call
_UNTANGLE_BUDGET_PER_ROUTE = 4  # extra attempts per route (bounds work on huge views)


def _swap_coordinates(ra: list[Point], sa: int, rb: list[Point], sb: int) -> tuple[list[Point], list[Point]] | None:
    """Exchange the normal coordinate of parallel interior segments ``ra[sa]`` and ``rb[sb]``."""
    a1, a2, b1, b2 = ra[sa], ra[sa + 1], rb[sb], rb[sb + 1]
    if a1 == a2 or b1 == b2:
        return None  # zero-length segment
    horizontal = _seg_is_horizontal(a1, a2)
    if horizontal != _seg_is_horizontal(b1, b2):
        return None
    if horizontal and not _intervals_overlap(a1.x, a2.x, b1.x, b2.x):
        return None
    if not horizontal and not _intervals_overlap(a1.y, a2.y, b1.y, b2.y):
        return None
    if abs((a1.y - b1.y) if horizontal else (a1.x - b1.x)) > _MAX_SWAP_DISTANCE:
        return None  # only exchange segments that are genuinely close
    na, nb = list(ra), list(rb)
    if horizontal:
        na[sa], na[sa + 1] = Point(a1.x, b1.y), Point(a2.x, b1.y)
        nb[sb], nb[sb + 1] = Point(b1.x, a1.y), Point(b2.x, a1.y)
    else:
        na[sa], na[sa + 1] = Point(b1.x, a1.y), Point(b1.x, a2.y)
        nb[sb], nb[sb + 1] = Point(a1.x, b1.y), Point(a1.x, b2.y)
    return na, nb


def _swap_is_clean(route: list[Point], si: int, obstacles: RectGrid) -> bool:
    """Moved segment and its two neighbours: no node contact, no U-turn, no zero-length segment."""
    for k in range(max(0, si - 1), min(len(route) - 1, si + 2)):
        p, q = route[k], route[k + 1]
        if p == q or any(_segment_touches_rect(p, q, r) for r in obstacles.query(p, q)):
            return False
    if _has_diagonal(route):
        return False
    return not _creates_backtrack(route, si, route[si], route[si + 1]) and not _self_crosses(route)


def _seg_cross(a: Point, b: Point, c: Point, d: Point) -> tuple[float, float] | None:
    """Strict crossing point of two perpendicular axis-aligned segments, else None."""
    if a == b or c == d:
        return None
    for h1, h2, v1, v2 in ((a, b, c, d), (c, d, a, b)):
        if _seg_is_horizontal(h1, h2) and _seg_is_vertical(v1, v2):
            hx0, hx1 = min(h1.x, h2.x), max(h1.x, h2.x)
            vy0, vy1 = min(v1.y, v2.y), max(v1.y, v2.y)
            if hx0 < v1.x < hx1 and vy0 < h1.y < vy1:
                return (round(v1.x, 1), round(h1.y, 1))
            return None
    return None


def _local_crossings(
    route: list[Point], seg_ids: range, owner: int, skip: int, routes: list[list[Point]], index: SegmentGrid
) -> int:
    """Crossings between segments ``seg_ids`` of ``route`` and every other route except owner/skip."""
    pts: set[tuple[int, tuple[float, float]]] = set()
    for k in seg_ids:
        a, b = route[k], route[k + 1]
        for cj, sj in index.query(a, b, _MAX_SWAP_DISTANCE):
            if cj in (owner, skip) or sj >= len(routes[cj]) - 1:
                continue
            pt = _seg_cross(a, b, routes[cj][sj], routes[cj][sj + 1])
            if pt is not None:
                pts.add((cj, pt))
    return len(pts)


def _try_untangle(
    routes: list[list[Point]], i: int, j: int, obstacles: RectGrid, index: SegmentGrid
) -> tuple[list[Point], list[Point]] | None:
    """Best coordinate swap between interior segments of routes i and j, or None.

    Only the three segments a swap changes (the moved one and its two neighbours) are
    re-scored against other routes, via the spatial index.
    """
    ri, rj = routes[i], routes[j]
    base_pair = count_crossings(ri, rj)
    best: _ScoredSwap | None = None
    for si in range(1, len(ri) - 2):
        for sj in range(1, len(rj) - 2):
            scored = _score_swap(routes, (i, si), (j, sj), base_pair, obstacles, index)
            if scored is not None and (best is None or scored[0] < best[0]):
                best = scored
    return best[1] if best is not None else None


_ScoredSwap = tuple[tuple[int, float], tuple[list[Point], list[Point]]]


def _score_swap(
    routes: list[list[Point]],
    seg_i: tuple[int, int],
    seg_j: tuple[int, int],
    base_pair: int,
    obstacles: RectGrid,
    index: SegmentGrid,
) -> _ScoredSwap | None:
    """Score of swapping segment ``seg_i`` = (route i, segment si) with ``seg_j``, or None if it
    does not lower the pair's crossings, is unclean, or adds crossings with other routes.

    The score sorts most crossings removed first, then the smallest move.
    """
    (i, si), (j, sj) = seg_i, seg_j
    ri, rj = routes[i], routes[j]
    swapped = _swap_coordinates(ri, si, rj, sj)
    if swapped is None:
        return None
    ni, nj = swapped
    pair = count_crossings(ni, nj)
    if pair >= base_pair:
        return None
    if not (_swap_is_clean(ni, si, obstacles) and _swap_is_clean(nj, sj, obstacles)):
        return None
    ids_i, ids_j = range(si - 1, si + 2), range(sj - 1, sj + 2)
    delta = (
        _local_crossings(ni, ids_i, i, j, routes, index)
        - _local_crossings(ri, ids_i, i, j, routes, index)
        + _local_crossings(nj, ids_j, j, i, routes, index)
        - _local_crossings(rj, ids_j, j, i, routes, index)
    )
    if delta > 0:
        return None
    moved = abs(ni[si].x - ri[si].x) + abs(ni[si].y - ri[si].y)
    return (pair - base_pair + delta, moved), (ni, nj)


def _tangled_pairs(routes: list[list[Point]], index: SegmentGrid) -> list[tuple[int, int]]:
    """Pairs (i < j) of routes that cross each other at two or more distinct points."""
    pairs: list[tuple[int, int]] = []
    for i, route in enumerate(routes):
        pts: dict[int, set[tuple[float, float]]] = {}
        for k in range(len(route) - 1):
            a, b = route[k], route[k + 1]
            for cj, sj in index.query(a, b, 0.5):
                if cj <= i or sj >= len(routes[cj]) - 1:
                    continue
                pt = _seg_cross(a, b, routes[cj][sj], routes[cj][sj + 1])
                if pt is not None:
                    pts.setdefault(cj, set()).add(pt)
        pairs.extend((i, j) for j in sorted(pts) if len(pts[j]) >= 2)
    return pairs


def resolve_double_crossings(
    all_waypoints: list[list[Point]],
    obstacles: list[Rectangle] | None = None,
    max_passes: int = 3,
) -> list[list[Point]]:
    """Untangle pairs of routes that cross each other two or more times (feature 018).

    Two nested U/Z shapes often cross twice: the outer route's parallel segment lies inside
    the inner one. Exchanging the normal coordinates of a pair of parallel, range-overlapping
    interior segments (one per route) keeps their mutual gap but can remove both crossings.
    A swap is applied only if it lowers the pair's crossings, does not add crossings with any
    nearby route, and the moved segments touch no node, create no U-turn and no zero-length
    segment. Endpoints (anchors) never move; orthogonality is preserved because segments move
    along their normal only. Work is bounded to max(200, 4 × routes) untangling attempts.
    """
    result = [list(w) for w in all_waypoints]
    rects = RectGrid(obstacles or [], cell=100.0)
    budget = max(_UNTANGLE_MIN_BUDGET, _UNTANGLE_BUDGET_PER_ROUTE * len(result))
    for _ in range(max_passes):
        index = SegmentGrid(result, cell=100.0)  # swaps never change route lengths
        changed = False
        for i, j in _tangled_pairs(result, index):
            if budget <= 0:
                return result  # bounded work on huge, heavily tangled views
            if count_crossings(result[i], result[j]) < 2:
                continue  # already untangled by an earlier swap in this pass
            budget -= 1
            untangled = _try_untangle(result, i, j, rects, index)
            if untangled is not None:
                result[i], result[j] = untangled
                changed = True
        if not changed:
            break
    return result


# ---------------------------------------------------------------------------
# Loops and hairpins (feature 018, route-only ecommerce run)
# ---------------------------------------------------------------------------


def _has_diagonal(route: list[Point]) -> bool:
    """True if any segment is neither horizontal nor vertical."""
    return any(
        abs(p.x - q.x) >= _ORTHO_TOL and abs(p.y - q.y) >= _ORTHO_TOL for p, q in zip(route, route[1:], strict=False)
    )


def _self_crosses(route: list[Point]) -> bool:
    """True if two non-adjacent segments of the same route cross each other (a loop)."""
    for i in range(len(route) - 1):
        for j in range(i + 2, len(route) - 1):
            if _seg_cross(route[i], route[i + 1], route[j], route[j + 1]) is not None:
                return True
    return False


def _has_uturn(route: list[Point]) -> bool:
    for i in range(1, len(route) - 1):
        p, q, r = route[i - 1], route[i], route[i + 1]
        if abs(p.x - q.x) < _EPSILON and abs(q.x - r.x) < _EPSILON:
            d1, d2 = q.y - p.y, r.y - q.y
        elif abs(p.y - q.y) < _EPSILON and abs(q.y - r.y) < _EPSILON:
            d1, d2 = q.x - p.x, r.x - q.x
        else:
            continue
        if abs(d1) > _EPSILON and abs(d2) > _EPSILON and d1 * d2 < 0:
            return True
    return False


def _route_is_clean(route: list[Point], obstacles: RectGrid, ignore: set[int] | None = None) -> bool:
    """Orthogonal, no U-turn, no self-crossing, no zero-length segment, no segment through a node.

    Obstacles whose ``id`` is in ``ignore`` do not count (already crossed by the original route).
    """
    ignore = ignore or set()
    for p, q in zip(route, route[1:], strict=False):
        if p == q or (abs(p.x - q.x) >= _ORTHO_TOL and abs(p.y - q.y) >= _ORTHO_TOL):
            return False
        if any(id(r) not in ignore and _segment_hits_rect(p, q, r) for r in obstacles.query(p, q)):
            return False
    return not _has_uturn(route) and not _self_crosses(route)


def _hairpin_at(pts: list[Point], k: int, min_gap: float) -> bool | None:
    """True for vertical legs, False for horizontal legs, None if no hairpin starts at k."""
    a, b, c, d = pts[k], pts[k + 1], pts[k + 2], pts[k + 3]
    if abs(a.x - b.x) < _EPSILON and abs(c.x - d.x) < _EPSILON and abs(b.y - c.y) < _EPSILON:
        d1, d2, mid, vertical = b.y - a.y, d.y - c.y, abs(c.x - b.x), True
    elif abs(a.y - b.y) < _EPSILON and abs(c.y - d.y) < _EPSILON and abs(b.x - c.x) < _EPSILON:
        d1, d2, mid, vertical = b.x - a.x, d.x - c.x, abs(c.y - b.y), False
    else:
        return None
    if abs(d1) > _EPSILON and abs(d2) > _EPSILON and d1 * d2 < 0 and _EPSILON < mid < min_gap:
        return vertical
    return None


def _hairpin_fixes(pts: list[Point], k: int, vertical: bool) -> list[list[Point]]:
    """Candidate routes removing the hairpin a→b→c→d starting at index k."""
    candidates = (
        _slide_outer_corner(pts, k, vertical),
        _slide_far_corner(pts, k, vertical),
        _move_feeding_segment(pts, k, vertical),
        _move_leaving_segment(pts, k, vertical),
    )
    return [route for route in candidates if route is not None]


def _same_line(p: Point, q: Point, vertical: bool) -> bool:
    """True if p→q runs perpendicular to the hairpin legs (horizontal when the legs are vertical)."""
    return abs(p.y - q.y) < _EPSILON if vertical else abs(p.x - q.x) < _EPSILON


def _slide_outer_corner(pts: list[Point], k: int, vertical: bool) -> list[Point] | None:
    """1) Slide the outer corner a onto the second leg's line (needs a perpendicular feed into a)."""
    if k == 0:
        return None
    a, c = pts[k], pts[k + 2]
    if not _same_line(pts[k - 1], a, vertical):
        return None
    a2 = Point(c.x, a.y) if vertical else Point(a.x, c.y)
    return [*pts[:k], a2, *pts[k + 3 :]]


def _slide_far_corner(pts: list[Point], k: int, vertical: bool) -> list[Point] | None:
    """2) Mirror of 1: slide the far corner d onto the first leg's line (d must not be the fixed end)."""
    if k + 4 >= len(pts):
        return None
    a, d = pts[k], pts[k + 3]
    if not _same_line(d, pts[k + 4], vertical):
        return None
    d2 = Point(a.x, d.y) if vertical else Point(d.x, a.y)
    return [*pts[: k + 1], d2, *pts[k + 4 :]]


def _move_feeding_segment(pts: list[Point], k: int, vertical: bool) -> list[Point] | None:
    """3) Move the segment FEEDING leg 1 onto the hairpin's middle line (route overshoots, then
    comes back): ..., P, F, a, b(=middle), c, d → ..., P, F', b, c, d with F' on the middle line.

    Legs vertical: the middle is horizontal at y=b.y, feed→a horizontal, prev→feed vertical
    (and the other way round for horizontal legs).
    """
    if k < 2:
        return None
    a, b = pts[k], pts[k + 1]
    prev, feed = pts[k - 2], pts[k - 1]
    if not (_same_line(feed, a, vertical) and _same_line(prev, feed, not vertical)):
        return None
    moved = Point(feed.x, b.y) if vertical else Point(b.x, feed.y)
    return [*pts[: k - 1], moved, *pts[k + 1 :]]


def _move_leaving_segment(pts: list[Point], k: int, vertical: bool) -> list[Point] | None:
    """4) Mirror of 3 on the far side: move the segment leaving leg 2 onto the middle line."""
    if k + 5 >= len(pts):
        return None
    c, d = pts[k + 2], pts[k + 3]
    nxt, nxt2 = pts[k + 4], pts[k + 5]
    if not (_same_line(d, nxt, vertical) and _same_line(nxt, nxt2, not vertical)):
        return None
    moved = Point(nxt.x, c.y) if vertical else Point(c.x, nxt.y)
    return [*pts[: k + 3], moved, *pts[k + 5 :]]


def _collapse_hairpins(
    waypoints: list[Point],
    min_gap: float,
    obstacles: list[Rectangle] | RectGrid | None = None,
    accept: Callable[[list[Point]], bool] | None = None,
) -> list[Point]:
    """Remove narrow hairpins: two opposite legs joined by a segment shorter than ``min_gap``.

    Such jogs come from snapping A*'s grid path onto exact anchors; later stages used to
    amplify them into hooks and self-crossing loops. A fix is applied only if the resulting
    route stays orthogonal, has no U-turn or self-crossing, and crosses no obstacle. The
    route's first and last points (anchors) never move.
    """
    pts = list(waypoints)
    grid = obstacles if isinstance(obstacles, RectGrid) else RectGrid(obstacles or [], cell=100.0)
    # obstacles the route already crosses were made passable for it (trapped end point):
    # do not let them veto a fix
    crossed = {
        id(r) for p, q in zip(pts, pts[1:], strict=False) for r in grid.query(p, q) if _segment_hits_rect(p, q, r)
    }
    for _ in range(len(pts)):
        for k in range(len(pts) - 3):
            vertical = _hairpin_at(pts, k, min_gap)
            if vertical is None:
                continue
            fixed = next(
                (
                    c
                    for c in _hairpin_fixes(pts, k, vertical)
                    if _route_is_clean(c, grid, crossed) and (accept is None or accept(c))
                ),
                None,
            )
            if fixed is not None:
                pts = fixed
                break
        else:
            break
    return pts
