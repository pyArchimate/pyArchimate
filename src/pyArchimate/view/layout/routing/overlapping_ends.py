"""Slide a route end along its node edge to undo an exact overlap at that end (feature 022).

Two routes can leave facing node edges at the same height (for example the right edge of one
node and the left edge of its neighbour across a narrow gap) and run along the same line for a
few pixels before they turn: an exact collinear overlap that ``displace_collinear_segments``
cannot undo, because it never moves a route's anchor. Crossing-aware node ordering (feature 022)
makes such facing neighbours more frequent.

Here, for every overlap that involves the terminal run of a route (the edge point, the anchor
stub and every following point on the same line, up to the first turn), that run is slid along
the node edge: first onto the line of the route's first turn (the jog disappears), then by
whole multiples of ``min_segment_gap`` either way. A candidate must stay inside the edge range
allowed by ``corner_clearance_pct``, remove overlaps, and pass the shared ``CrossingGuard``
(no new crossing, spacing, length / bend budget, same edge).
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from typing import Protocol

from ..utils.geometry import Point, Rectangle
from .edge_fans import _side
from .segment_separation import _bucket_segments, _check_pair, detect_collinear_overlaps

MAX_GAP_STEPS = 3  # candidate shifts: 1..3 x min_segment_gap on each side
_TOL = 0.5


class _Guard(Protocol):
    def accept(
        self, routes: Sequence[Sequence[Point]], changed: dict[int, list[Point]], *, max_net: int = -1
    ) -> bool: ...


def separate_overlapping_ends(
    routes: Sequence[Sequence[Point]],
    ends: dict[tuple[int, int], Rectangle],
    guard: _Guard,
    min_segment_gap: float,
    edge_range: tuple[float, float],
) -> list[list[Point]]:
    """Routes with overlapping terminal runs slid apart along their node edge where the guard allows.

    ``routes`` include the edge points (``with_edge_points``); ``ends`` maps ``(route, 0 | -1)``
    to the rectangle of the node at that end. Each route end is tried at most once, so the work
    stays linear in the number of overlapping ends.
    """
    out = [list(r) for r in routes]
    tried: set[tuple[int, int]] = set()
    while True:
        if not _fix_one(out, ends, guard, min_segment_gap, edge_range, tried):
            break
    return out


def _fix_one(
    routes: list[list[Point]],
    ends: dict[tuple[int, int], Rectangle],
    guard: _Guard,
    gap: float,
    edge_range: tuple[float, float],
    tried: set[tuple[int, int]],
) -> bool:
    """Slide the first untried overlapping end that can move; False when none is left."""
    overlaps = detect_collinear_overlaps(routes)
    if not overlaps:
        return False
    buckets = _bucket_segments(routes)
    for ci, si, cj, sj, _ in overlaps:
        for c, s in ((ci, si), (cj, sj)):
            if _try_fix_end(routes, ends, guard, gap, edge_range, tried, buckets, c, s):
                return True
    return False


def _try_fix_end(
    routes: list[list[Point]],
    ends: dict[tuple[int, int], Rectangle],
    guard: _Guard,
    gap: float,
    edge_range: tuple[float, float],
    tried: set[tuple[int, int]],
    buckets: dict[tuple[str, int], list[tuple[int, int, int, Point, Point]]],
    c: int,
    s: int,
) -> bool:
    """Slide the first untried end of route ``c`` whose terminal run contains segment ``s``."""
    for end in _ends_at(routes[c], s, ends, c):
        if (c, end) in tried:
            continue
        tried.add((c, end))
        before = _overlaps_of(buckets, c, routes[c])
        for cand in _candidates(routes[c], end, ends[(c, end)], gap, edge_range):
            if _overlaps_of(buckets, c, cand) < before and guard.accept(routes, {c: cand}, max_net=0):
                routes[c] = cand
                return True
    return False


def _ends_at(route: list[Point], seg: int, ends: dict[tuple[int, int], Rectangle], ci: int) -> Iterator[int]:
    """Ends (0 / -1) of ``route`` whose terminal run contains segment ``seg``."""
    for end in (0, -1):
        rect = ends.get((ci, end))
        run = _run_length(route, end, rect)
        if run == 0:
            continue
        if (end == 0 and seg < run) or (end == -1 and seg >= len(route) - 1 - run):
            yield end


def _run_length(route: Sequence[Point], end: int, rect: Rectangle | None) -> int:
    """Number of segments in the terminal run at ``end`` (0 when the end cannot slide)."""
    pts = list(route) if end == 0 else list(reversed(route))
    edge = _side(pts[0], rect) if rect is not None and pts else None
    if edge is None:
        return 0
    along_y = edge in ("left", "right")
    k = 0
    while k + 1 < len(pts) and abs(_coord(pts[k + 1], along_y) - _coord(pts[0], along_y)) <= _TOL:
        k += 1
    return k if 0 < k < len(pts) - 1 else 0  # a turn must follow, or the whole route would move


def _coord(p: Point, along_y: bool) -> float:
    return p.y if along_y else p.x


def _candidates(
    route: list[Point], end: int, rect: Rectangle, gap: float, edge_range: tuple[float, float]
) -> Iterator[list[Point]]:
    """Routes with the terminal run at ``end`` slid along the edge, most promising first."""
    pts = list(route) if end == 0 else list(reversed(route))
    along_y = _side(pts[0], rect) in ("left", "right")
    run = _run_length(route, end, rect)
    here = _coord(pts[0], along_y)
    lo, hi = (rect.y, rect.height) if along_y else (rect.x, rect.width)
    low, high = lo + edge_range[0] * hi, lo + edge_range[1] * hi
    targets = [_coord(pts[run + 1], along_y)]
    targets += [here + sign * step * gap for step in range(1, MAX_GAP_STEPS + 1) for sign in (1, -1)]
    for target in targets:
        if low - _TOL <= target <= high + _TOL and abs(target - here) > _TOL:
            moved = [_slide(p, target, along_y) if i <= run else p for i, p in enumerate(pts)]
            cleaned = _clean(moved)
            yield cleaned if end == 0 else list(reversed(cleaned))


def _slide(p: Point, target: float, along_y: bool) -> Point:
    return Point(p.x, target) if along_y else Point(target, p.y)


def _clean(pts: list[Point]) -> list[Point]:
    """Drop repeated points and interior points on a straight line, keeping both anchor stubs."""
    out: list[Point] = []
    for p in pts:
        if out and abs(out[-1].x - p.x) <= _TOL and abs(out[-1].y - p.y) <= _TOL:
            continue
        out.append(p)
    keep = {0, 1, len(out) - 2, len(out) - 1}
    result = [out[0]]
    for i in range(1, len(out) - 1):
        a, b, c = result[-1], out[i], out[i + 1]
        straight = (abs(a.x - b.x) <= _TOL and abs(b.x - c.x) <= _TOL) or (
            abs(a.y - b.y) <= _TOL and abs(b.y - c.y) <= _TOL
        )
        if i in keep or not straight:
            result.append(b)
    result.append(out[-1])
    return result


def _overlaps_of(
    buckets: dict[tuple[str, int], list[tuple[int, int, int, Point, Point]]], ci: int, route: Sequence[Point]
) -> int:
    """Exact collinear overlaps between ``route`` (standing for route ``ci``) and the other routes."""
    count = 0
    for p, q in zip(route, route[1:], strict=False):
        horizontal = abs(p.y - q.y) < _TOL
        if not horizontal and abs(p.x - q.x) >= _TOL:
            continue
        axis, key = ("h", math.floor(p.y)) if horizontal else ("v", math.floor(p.x))
        for k in (key - 1, key, key + 1):
            count += sum(1 for _o, cj, _s, a, b in buckets.get((axis, k), ()) if cj != ci and _check_pair(p, q, a, b))
    return count
