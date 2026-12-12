"""Generalized double-crossing removal (feature 019, R-4).

Two routes that cross each other twice (or more) form a closed loop between two consecutive
crossings: route A goes "over" B and comes back. Unless that loop encloses a node (then the
crossings are forced by the layout and the pair is left alone), one of the two routes can be
moved so the loop disappears.

The 018 stage ``resolve_double_crossings`` only exchanges the coordinates of two parallel
segments at most 80 px apart. This stage runs later, on the routes as drawn (edge stubs
included), and tries for each avoidable pair, cheapest first:

1. **swap** - exchange the normal coordinates of one parallel interior segment of each route
   (no distance cap: the guard judges the result);
2. **shift** - move one interior segment of one route across the partner: to the coordinate of
   one of the partner's parallel segments, plus or minus one gap;
3. **double shift** - move two same-axis segments of one route (``s`` and ``s + 2``, i.e. the
   two legs of a U or the two runs of a Z) by the same amount, for loops whose two crossings
   lie on different segments.

Every candidate goes through ``CrossingGuard.accept`` (orthogonality, node clearance, spacing,
length and bend budget, strict net decrease of crossings). Work is bounded by a deterministic
guard-check budget, as in :mod:`.edge_fans`.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from itertools import islice

from ..utils.geometry import Point, Rectangle
from .crossings import RouteInfo, _crossings_by_segment, _double_avoidable, crossing_points
from .edge_fans import _Counter, _Guard, _shifted, work_budget

_TOL = 0.5  # px: axis-alignment tolerance
_PASSES = 2  # sweeps over the tangled pairs; a later sweep sees routes changed by the earlier one
_MAX_PREFILTER_SCANS = 4000  # candidates one pair may cheap-filter before giving up (#237); a
# route with many bends can make swap x shift candidates grow with the square of the bend
# count, and the guard-check budget alone does not bound that scan: only a candidate that
# strictly lowers this pair's own crossings ever reaches it.
_PREFILTER_POINT_BUDGET = 400_000  # each candidate costs ~route length to build and crossing-check
# (#237): for very long routes the per-candidate cost, not just the candidate count, has to be
# bounded, or ``_MAX_PREFILTER_SCANS`` candidates on a huge route still takes too long.


def _is_h(a: Point, b: Point) -> bool:
    return abs(a.y - b.y) < _TOL and abs(a.x - b.x) >= _TOL


def _is_v(a: Point, b: Point) -> bool:
    return abs(a.x - b.x) < _TOL and abs(a.y - b.y) >= _TOL


def _axis_of(a: Point, b: Point) -> str | None:
    """'h' or 'v' for an axis-aligned segment, None for a degenerate one."""
    if _is_h(a, b):
        return "h"
    if _is_v(a, b):
        return "v"
    return None


def _coord(a: Point, axis: str) -> float:
    """Normal coordinate of a segment on ``axis``: y of a horizontal, x of a vertical one."""
    return a.y if axis == "h" else a.x


def _collinear(a: Point, b: Point, c: Point) -> bool:
    """b lies on a straight axis-aligned line through a and c."""
    return (abs(a.x - b.x) < _TOL and abs(b.x - c.x) < _TOL) or (abs(a.y - b.y) < _TOL and abs(b.y - c.y) < _TOL)


def simplified(route: Sequence[Point]) -> list[Point]:
    """Same drawn line without zero-length segments or straight-through points.

    The two end points and the two anchor points (``route[1]``, ``route[-2]``) are always kept,
    so the terminal stubs never change. Moves are built on this form: shifting a segment whose
    neighbour is collinear with it would otherwise create a diagonal.
    """
    pts = list(route)
    if len(pts) <= 4:
        return pts
    out = pts[:2]  # end point and anchor: fixed
    for p in pts[2:-1]:  # interior points, then the far anchor
        if p == out[-1]:
            continue  # zero-length segment
        if len(out) >= 3 and _collinear(out[-2], out[-1], p):
            out[-1] = p  # the previous interior point was straight-through: replace it
            continue
        out.append(p)
    out.append(pts[-1])
    return out


def _interior(route: Sequence[Point]) -> range:
    """Indices of interior segments: never the first or last one (the terminal stubs)."""
    return range(1, len(route) - 2)


# ---------------------------------------------------------------------------
# Which pairs to work on
# ---------------------------------------------------------------------------


def _box(route: Sequence[Point]) -> tuple[float, float, float, float]:
    xs, ys = [p.x for p in route], [p.y for p in route]
    return min(xs), min(ys), max(xs), max(ys)


def _meet(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def tangled_pairs(routes: Sequence[Sequence[Point]]) -> list[tuple[int, int]]:
    """Pairs (i < j) of routes that cross each other at two or more distinct points."""
    boxes = [_box(r) if len(r) >= 2 else (0.0, 0.0, -1.0, -1.0) for r in routes]
    return [
        (i, j)
        for i in range(len(routes))
        for j in range(i + 1, len(routes))
        if _meet(boxes[i], boxes[j]) and len(crossing_points(routes[i], routes[j])) >= 2
    ]


def _avoidable(
    i: int,
    j: int,
    routes: Sequence[Sequence[Point]],
    ends: dict[tuple[int, int], Rectangle],
    obstacles: list[Rectangle],
) -> bool:
    """False when every loop between consecutive crossings encloses a node (other than the
    four end nodes of the pair): then no local move can remove the crossings."""
    own = {id(ends[k]) for k in ((i, 0), (i, -1), (j, 0), (j, -1)) if k in ends}
    own_boxes = {(r.x, r.y, r.width, r.height) for k, r in ends.items() if k[0] in (i, j)}
    rects = [r for r in obstacles if id(r) not in own and (r.x, r.y, r.width, r.height) not in own_boxes]
    a = RouteInfo(str(i), None, None, tuple(routes[i]))
    b = RouteInfo(str(j), None, None, tuple(routes[j]))
    return _double_avoidable(a, b, _crossings_by_segment(routes[i], routes[j]), rects)


# ---------------------------------------------------------------------------
# Candidate moves for one pair
# ---------------------------------------------------------------------------


def _swaps(ri: list[Point], rj: list[Point], i: int, j: int) -> Iterator[dict[int, list[Point]]]:
    """Exchange the normal coordinates of one parallel interior segment of each route."""
    for si in _interior(ri):
        ax = _axis_of(ri[si], ri[si + 1])
        if ax is None:
            continue
        for sj in _interior(rj):
            if _axis_of(rj[sj], rj[sj + 1]) != ax:
                continue
            delta = _coord(rj[sj], ax) - _coord(ri[si], ax)
            if abs(delta) >= _TOL:
                yield {i: _shifted(ri, si, delta), j: _shifted(rj, sj, -delta)}


def _targets(partner: list[Point], axis: str, gap: float) -> list[float]:
    """Coordinates just beside each of the partner's parallel segments (one gap either side)."""
    out: set[float] = set()
    for k in range(len(partner) - 1):
        if _axis_of(partner[k], partner[k + 1]) == axis:
            c = _coord(partner[k], axis)
            out.update((c - gap, c + gap, c - 2 * gap, c + 2 * gap))
    return sorted(out)


def _shifts(me: list[Point], partner: list[Point], ci: int, gap: float) -> Iterator[dict[int, list[Point]]]:
    """Move one interior segment of ``me`` (or two same-axis ones, s and s+2) beside the partner.

    Smallest moves first, so the cheapest accepted change wins.
    """
    moves: list[tuple[float, int, int, float]] = []  # (|delta|, segments moved, segment, delta)
    for s in _interior(me):
        ax = _axis_of(me[s], me[s + 1])
        if ax is None:
            continue
        for t in _targets(partner, ax, gap):
            delta = t - _coord(me[s], ax)
            if abs(delta) < _TOL:
                continue
            moves.append((abs(delta), 1, s, delta))
            if s + 2 in _interior(me) and _axis_of(me[s + 2], me[s + 3]) == ax:
                moves.append((abs(delta), 2, s, delta))
    for _, count, s, delta in sorted(moves):
        moved = _shifted(me, s, delta)
        if count == 2:
            moved = _shifted(moved, s + 2, delta)
        yield {ci: moved}


def _candidates(routes: list[list[Point]], i: int, j: int, gap: float) -> Iterator[dict[int, list[Point]]]:
    ri, rj = simplified(routes[i]), simplified(routes[j])
    yield from _swaps(ri, rj, i, j)
    yield from _shifts(ri, rj, i, gap)
    yield from _shifts(rj, ri, j, gap)


# ---------------------------------------------------------------------------
# Stage
# ---------------------------------------------------------------------------


def untangle_double_crossings(
    routes: Sequence[Sequence[Point]],
    ends: dict[tuple[int, int], Rectangle],
    obstacles: list[Rectangle],
    guard: _Guard,
    gap: float,
    budget: int | None = None,
) -> list[list[Point]]:
    """Remove avoidable double crossings between pairs of routes (R-4).

    For each pair that crosses twice or more and whose loop is avoidable, the first candidate
    move (swap, shift, double shift; smallest first) the guard accepts is applied. Routes are
    expected with their edge stubs (see ``with_edge_points``), so the ends never move.
    """
    result = [list(r) for r in routes]
    work = _Counter(3 * work_budget(len(result)) if budget is None else budget)  # main 019 lever: 3x
    for _ in range(_PASSES):
        changed = False
        for i, j in tangled_pairs(result):
            if work.left <= 0:
                return result
            # fewer than two crossings: already untangled by an earlier change in this sweep
            if (
                len(crossing_points(result[i], result[j])) >= 2
                and _avoidable(i, j, result, ends, obstacles)
                and _untangle_pair(result, (i, j), guard, gap, work)
            ):
                changed = True
        if not changed:
            break
    return result


def _untangle_pair(result: list[list[Point]], pair: tuple[int, int], guard: _Guard, gap: float, work: _Counter) -> bool:
    """Apply the first candidate for routes ``pair`` the guard accepts (in place). True if one was.

    Stops, returning False, when the work budget runs out; the caller then stops too.
    """
    i, j = pair
    base = len(crossing_points(result[i], result[j]))
    route_len = max(len(result[i]), len(result[j]), 1)
    scan_cap = min(_MAX_PREFILTER_SCANS, max(50, _PREFILTER_POINT_BUDGET // route_len))
    for cand in islice(_candidates(result, i, j, gap), scan_cap):
        if work.left <= 0:
            return False
        # cheap prefilter: the pair itself must cross less, else skip the costly guard
        if len(crossing_points(cand.get(i, result[i]), cand.get(j, result[j]))) >= base:
            continue
        if work.accept(guard, result, cand):
            for ci, new in cand.items():
                result[ci] = new
            return True
    return False


__all__ = ["tangled_pairs", "untangle_double_crossings"]
