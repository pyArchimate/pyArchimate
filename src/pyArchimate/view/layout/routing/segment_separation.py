"""Collinear segment detection and displacement for orthogonal connection routing."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator

from ..utils.geometry import Point, Rectangle

_EPSILON = 0.5  # tolerance for coordinate comparison (only detect truly collinear segments)
_ORTHO_TOL = 0.5  # px: a segment is horizontal/vertical when one delta is within this (feature 018)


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
    buckets: dict[tuple[str, int], list[tuple[int, int, int, Point, Point]]] = {}
    order = 0
    for ci, wps in enumerate(all_waypoints):
        for si, (p1, p2) in enumerate(_segments_from_waypoints(wps)):
            if _seg_is_horizontal(p1, p2):
                buckets.setdefault(("h", math.floor(p1.y)), []).append((order, ci, si, p1, p2))
            if _seg_is_vertical(p1, p2):
                buckets.setdefault(("v", math.floor(p1.x)), []).append((order, ci, si, p1, p2))
            order += 1

    found: dict[tuple[int, int], tuple[int, int, int, int, str]] = {}
    for (axis, key), members in buckets.items():
        candidates = members + buckets.get((axis, key + 1), [])
        for oa, ci, si, p1a, p2a in members:
            for ob, cj, sj, p1b, p2b in candidates:
                if ob <= oa or ci == cj or (oa, ob) in found:
                    continue
                pair_axis = _check_pair(p1a, p2a, p1b, p2b)
                if pair_axis is not None:
                    found[(oa, ob)] = (ci, si, cj, sj, pair_axis)
        for oa, ci, si, p1a, p2a in buckets.get((axis, key + 1), []):
            for ob, cj, sj, p1b, p2b in members:
                if ob <= oa or ci == cj or (oa, ob) in found:
                    continue
                pair_axis = _check_pair(p1a, p2a, p1b, p2b)
                if pair_axis is not None:
                    found[(oa, ob)] = (ci, si, cj, sj, pair_axis)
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
    for (ci, si), offset in offsets.items():
        if ci >= len(result) or si >= len(result[ci]) - 1:
            continue
        moved = _safe_shift(result[ci][si], result[ci][si + 1], offset, rect_index)
        if moved is None or not _endpoints_allowed(ci, si, len(result[ci]), moved, can_move_endpoint):
            continue
        result[ci][si], result[ci][si + 1] = moved

    return result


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
    p4 = result[p4_index]
    if seg_h_then_v and abs(p3.y - p4.y) < _EPSILON:
        if p4_index == len(result) - 1:
            _shift_back(result, i, min_len - curr_len, seg_h_then_v, obstacles or [], is_blocked)
            return
        result[p4_index] = Point(p4.x, new_p3.y)
    elif seg_v_then_h and abs(p3.x - p4.x) < _EPSILON:
        if p4_index == len(result) - 1:
            _shift_back(result, i, min_len - curr_len, seg_h_then_v, obstacles or [], is_blocked)
            return
        result[p4_index] = Point(new_p3.x, p4.y)
    result[i + 2] = new_p3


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
            i
            for i in range(len(pts) - 1)
            if abs(pts[i].x - pts[i + 1].x) > tol and abs(pts[i].y - pts[i + 1].y) > tol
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
