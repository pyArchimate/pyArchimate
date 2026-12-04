"""Edge-fan untangling and spacing touch-up, run after routing (feature 019, R-3).

Three tools used by ``auto_route``'s crossing-reduction stage:

**Edge stubs** (``with_edge_points`` / ``strip_edge_points``). auto_route's waypoints start and
end at an anchor just outside the node; Archi and the SVG export draw the line on to the node
edge. The stages below work on routes extended with that edge point, so crossings on the last
stub count, and so the first/last segment (the stub) is never moved: the route's ends stay put.

**Fan untangling** (``untangle_edge_fans``). Connections that leave or reach the same node edge
form a fan. Seen from the edge, each route runs out along a perpendicular stub, turns at some
depth toward the low or high end of the edge (or keeps going straight), then follows a
corridor segment parallel to the edge::

        node edge
           |---- anchor 1 ----+            route 1 turns up at depth 1
           |                  |
           |---- anchor 2 ---------+       route 2 turns up at depth 2 > depth 1: it crosses
           |                  |    |       route 1's corridor. Swapping the two depths (or
                                           the two anchors) removes the crossing.

A fan nests (no two members cross near the node) when:

* routes turning toward the low end occupy the low end of the edge, and the one nearest that
  end turns first (smallest depth);
* routes turning toward the high end occupy the high end, the one nearest that end turning first;
* straight routes sit in between.

Two permutations restore that order without moving any route end or changing the set of values
used: swapping first-bend depths among the members (the corridor order reverses; anchors and
far ends stay put) and swapping anchor positions along the edge. The whole fan is tried first
(depths, anchors, both); if the guard refuses, crossing members are exchanged pairwise.

**Spacing touch-up** (``separate_close_segments``). Earlier stages can leave two interior
parallel segments closer than ``min_segment_gap`` (or exactly on top of each other) when the
anchors were reordered. One of them is moved to full gap, or the leg bounding it is slid so
the shared run disappears.

Every candidate goes through ``CrossingGuard.accept``; both stages spend at most a fixed number
of guard checks (``work_budget``), so the work stays bounded and deterministic on large views.
"""

from __future__ import annotations

import functools
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from ..utils.geometry import Point, Rectangle
from .crossings import crossing_points
from .segment_separation import _terminal_edge

Edge = Literal["left", "right", "top", "bottom"]
Turn = Literal[-1, 0, 1]
_TOL = 0.5  # px: a segment is axis-aligned when the other delta is within this
_STRAIGHT_DEPTH = float("inf")
_DEFAULT_PASSES = 2
_MIN_BUDGET = 300  # guard checks per stage on small views ...
_BUDGET_PER_ROUTE = 5  # ... and per route on large ones: bounded, deterministic work


def work_budget(n_routes: int) -> int:
    """Guard checks a stage may spend on a view with ``n_routes`` routes."""
    return max(_MIN_BUDGET, _BUDGET_PER_ROUTE * n_routes)


class _Counter:
    """Remaining guard checks for one stage; once spent, every candidate is refused."""

    def __init__(self, budget: int) -> None:
        self.left = budget

    def accept(
        self, guard: _Guard, routes: Sequence[Sequence[Point]], changed: dict[int, list[Point]], **kw: int
    ) -> bool:
        if self.left <= 0:
            return False
        self.left -= 1
        return guard.accept(routes, changed, **kw)


class _Guard(Protocol):
    def accept(
        self, routes: Sequence[Sequence[Point]], changed: dict[int, list[Point]], *, max_net: int = -1
    ) -> bool: ...


@dataclass(frozen=True)
class FanMember:
    """One route end attached to a fan."""

    route_index: int
    end: Literal[0, -1]
    anchor: Point
    turn: Turn
    turn_depth: float
    corridor_coord: float | None
    turn_index: int
    corridor_end: int  # index of the last point of the corridor run (parallel to the edge)


@dataclass(frozen=True)
class EdgeFan:
    """Route ends attached to one edge of one node, sorted by anchor position along the edge."""

    node_key: tuple[float, float, float, float]
    edge: Edge
    members: tuple[FanMember, ...]


# ---------------------------------------------------------------------------
# Coordinates relative to an edge
# ---------------------------------------------------------------------------


def _along_y(edge: str) -> bool:
    """True when the edge is vertical (left/right): positions along it are y values."""
    return edge in ("left", "right")


def _axis(p: Point, edge: str) -> float:
    return p.y if _along_y(edge) else p.x


def _normal(p: Point, edge: str) -> float:
    return p.x if _along_y(edge) else p.y


def _pt(edge: str, axis: float, normal: float) -> Point:
    return Point(normal, axis) if _along_y(edge) else Point(axis, normal)


def _outward(a: Point, b: Point, edge: str) -> bool:
    """Segment a-b runs perpendicular to the edge (along its normal)."""
    if _along_y(edge):
        return abs(a.y - b.y) < _TOL and abs(a.x - b.x) >= _TOL
    return abs(a.x - b.x) < _TOL and abs(a.y - b.y) >= _TOL


def _along(a: Point, b: Point, edge: str) -> bool:
    """Segment a-b runs parallel to the edge."""
    return _outward(a, b, "top" if _along_y(edge) else "left")


def _oriented(route: Sequence[Point], end: int) -> list[Point]:
    """Route points starting at the given end."""
    return list(route) if end == 0 else list(reversed(route))


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------


def _side(p: Point, rect: Rectangle) -> str | None:
    """Edge of ``rect`` that ``p`` lies on or just outside of (within the edge's span)."""
    in_x = rect.x - _TOL <= p.x <= rect.x + rect.width + _TOL
    in_y = rect.y - _TOL <= p.y <= rect.y + rect.height + _TOL
    if in_y and p.x <= rect.x + _TOL:
        return "left"
    if in_y and p.x >= rect.x + rect.width - _TOL:
        return "right"
    if in_x and p.y <= rect.y + _TOL:
        return "top"
    if in_x and p.y >= rect.y + rect.height - _TOL:
        return "bottom"
    return None


def _edge_normal(rect: Rectangle, edge: str) -> float:
    """Coordinate of the edge line itself (x of a left/right edge, y of a top/bottom edge)."""
    return {"left": rect.x, "right": rect.x + rect.width, "top": rect.y, "bottom": rect.y + rect.height}[edge]


def _member(ci: int, end: Literal[0, -1], route: Sequence[Point], rect: Rectangle) -> tuple[str, FanMember] | None:
    """The route end as a fan member; its first bend may be the anchor point itself (k = 0)."""
    pts = _oriented(route, end)  # walk the route from the end at this node
    edge = _side(pts[0], rect) if len(pts) >= 2 else None
    if edge is None:
        return None
    # k: first point where the route stops running away from the edge (its first bend)
    k = 0
    while k < len(pts) - 1 and _outward(pts[k], pts[k + 1], edge):
        k += 1
    if k == len(pts) - 1:
        return edge, FanMember(ci, end, pts[0], 0, _STRAIGHT_DEPTH, None, k, k)
    # direction of the corridor run: toward the low (-1) or high (+1) end of the edge
    delta = _axis(pts[k + 1], edge) - _axis(pts[k], edge)
    turn: Turn = 1 if delta > 0 else -1
    depth = abs(_normal(pts[k], edge) - _edge_normal(rect, edge))
    if depth < _TOL:
        return None  # runs along the edge line itself: not a fan member (and no corridor to lend)
    # j: last point of the corridor run (it may be split by straight-through points)
    j = k + 1
    while j < len(pts) - 1 and _along(pts[j], pts[j + 1], edge):
        j += 1
    return edge, FanMember(ci, end, pts[0], turn, depth, _normal(pts[k], edge), k, j)


def _position_on_edge(edge: str, member: FanMember) -> tuple[float, int]:
    """Sort key of a fan member: its anchor's position along the edge, then its route index."""
    return (_axis(member.anchor, edge), member.route_index)


def extract_edge_fans(routes: Sequence[Sequence[Point]], ends: dict[tuple[int, int], Rectangle]) -> list[EdgeFan]:
    """Fans (two or more route ends on the same node edge), in a deterministic order."""
    groups: dict[tuple[tuple[float, float, float, float], str], list[FanMember]] = {}
    for (ci, end), rect in sorted(ends.items()):
        if ci >= len(routes) or end not in (0, -1):
            continue
        found = _member(ci, end, routes[ci], rect)  # type: ignore[arg-type]
        if found is not None:
            key = (rect.x, rect.y, rect.width, rect.height)
            groups.setdefault((key, found[0]), []).append(found[1])
    fans = []
    for (key, edge), members in sorted(groups.items()):
        if len(members) >= 2 and len({m.route_index for m in members}) == len(members):
            ordered = tuple(sorted(members, key=functools.partial(_position_on_edge, edge)))
            fans.append(EdgeFan(key, edge, ordered))  # type: ignore[arg-type]
    return fans


def target_order(fan: EdgeFan) -> list[FanMember]:
    """Members in the nested order, from the low end of the edge to the high end."""
    low = sorted((m for m in fan.members if m.turn == -1), key=lambda m: (m.turn_depth, m.route_index))
    mid = [m for m in fan.members if m.turn == 0]
    high = sorted((m for m in fan.members if m.turn == 1), key=lambda m: (-m.turn_depth, m.route_index))
    return low + mid + high


# ---------------------------------------------------------------------------
# Candidate permutations
# ---------------------------------------------------------------------------


def _rebuild(route: Sequence[Point], m: FanMember, edge: str, anchor: float, corridor: float | None) -> list[Point]:
    """Route with the member's anchor moved along the edge and its corridor run at ``corridor``."""
    pts = _oriented(route, m.end)
    # the end point slides along the edge to the new anchor slot (same distance from the edge)
    start = _pt(edge, anchor, _normal(pts[0], edge))
    if m.corridor_coord is None or corridor is None:
        new = [start, *pts[1:]]
    else:
        # stub out to the new depth, corridor run at that depth up to where the old run ended,
        # then the untouched rest of the route (pts[j + 1:]) - the far end never moves
        j = m.corridor_end
        turn = _pt(edge, anchor, corridor)
        after = _pt(edge, _axis(pts[j], edge), corridor if j < len(pts) - 1 else _normal(pts[j], edge))
        # turn_index 0: the anchor point is the first bend, so it moves to the new depth itself
        head = [turn] if m.turn_index == 0 or start == turn else [start, turn]
        new = [*head, after, *pts[j + 1 :]]
    return new if m.end == 0 else list(reversed(new))


def _depth_movable(m: FanMember, n_points: int) -> bool:
    """The corridor run can shift without moving the route's far end."""
    return m.corridor_coord is not None and m.corridor_end < n_points - 1


def _depth_plan(members: Sequence[FanMember], n_points: dict[int, int], edge: str) -> dict[int, float]:
    """New corridor coordinate per route: nest each turn group while keeping its set of depths."""
    plan: dict[int, float] = {}
    # Within each turn group, the member nearest the end it turns toward gets the smallest depth:
    # low-turning members sorted by anchor ascending take depths ascending; high-turning ones
    # take them descending. The set of corridor coordinates is reused, so spacing is preserved.
    for turn in (-1, 1):
        group = [m for m in members if m.turn == turn and _depth_movable(m, n_points[m.route_index])]
        by_anchor = sorted(group, key=lambda m: (_axis(m.anchor, edge), m.route_index))
        depths = sorted((m.turn_depth, m.corridor_coord) for m in group)
        if turn == 1:
            depths.reverse()
        plan.update({m.route_index: coord for m, (_, coord) in zip(by_anchor, depths, strict=True)})  # type: ignore[misc]
    return plan


class _Builder:
    """Turns anchor / corridor assignments for a fan into changed routes."""

    def __init__(self, fan: EdgeFan, routes: Sequence[Sequence[Point]]) -> None:
        self.fan, self.routes, self.edge = fan, routes, fan.edge
        self.current = {m.route_index: _axis(m.anchor, fan.edge) for m in fan.members}
        self.n_points = {m.route_index: len(routes[m.route_index]) for m in fan.members}

    def build(self, anchors: dict[int, float], depths: dict[int, float]) -> dict[int, list[Point]]:
        out: dict[int, list[Point]] = {}
        for m in self.fan.members:
            ci = m.route_index
            anchor = anchors.get(ci, self.current[ci])
            corridor = depths.get(ci, m.corridor_coord)
            if anchor == self.current[ci] and corridor == m.corridor_coord:
                continue  # untouched member: keep its route exactly as it is
            if m.corridor_coord is None:
                return {}  # a straight route cannot move its anchor without moving its far end
            new = _rebuild(self.routes[ci], m, self.edge, anchor, corridor)
            if new != list(self.routes[ci]):
                out[ci] = new
        return out

    def whole_fan(self) -> list[dict[int, list[Point]]]:
        """Nest the whole fan: depth swap, anchor swap, both."""
        slots = sorted(self.current.values())
        swapped = {m.route_index: slots[i] for i, m in enumerate(target_order(self.fan))}
        moved = [_moved(m, swapped[m.route_index], self.edge) for m in self.fan.members]
        return [
            self.build({}, _depth_plan(self.fan.members, self.n_points, self.edge)),
            self.build(swapped, {}),
            self.build(swapped, _depth_plan(moved, self.n_points, self.edge)),
        ]

    def pair(self, a: FanMember, b: FanMember) -> list[dict[int, list[Point]]]:
        """Exchange the depths, the anchors, or both, of two crossing members."""
        ia, ib = a.route_index, b.route_index
        anchors = {ia: self.current[ib], ib: self.current[ia]}
        out = []
        if _depth_movable(a, self.n_points[ia]) and _depth_movable(b, self.n_points[ib]):
            depths = {ia: b.corridor_coord, ib: a.corridor_coord}
            out += [self.build({}, depths), self.build(anchors, depths)]  # type: ignore[arg-type]
        out.append(self.build(anchors, {}))
        return out


def _moved(m: FanMember, anchor: float, edge: str) -> FanMember:
    """The member as it would be after moving its anchor along the edge."""
    pos = _pt(edge, anchor, _normal(m.anchor, edge))
    return FanMember(m.route_index, m.end, pos, m.turn, m.turn_depth, m.corridor_coord, m.turn_index, m.corridor_end)


# ---------------------------------------------------------------------------
# Untangling
# ---------------------------------------------------------------------------


def _fan_crossings(fan: EdgeFan, routes: Sequence[Sequence[Point]]) -> int:
    ids = [m.route_index for m in fan.members]
    return sum(len(crossing_points(routes[a], routes[b])) for i, a in enumerate(ids) for b in ids[i + 1 :])


def _crossing_pairs(fan: EdgeFan, routes: Sequence[Sequence[Point]]) -> list[tuple[FanMember, FanMember]]:
    ms = fan.members
    return [
        (a, b)
        for i, a in enumerate(ms)
        for b in ms[i + 1 :]
        if crossing_points(routes[a.route_index], routes[b.route_index])
    ]


def _try(candidates: list[dict[int, list[Point]]], routes: list[list[Point]], guard: _Guard, work: _Counter) -> bool:
    for changed in candidates:
        if changed and work.accept(guard, routes, changed):
            for ci, new in changed.items():
                routes[ci] = new
            return True
    return False


def _untangle_fan(fan: EdgeFan, routes: list[list[Point]], guard: _Guard, work: _Counter) -> bool:
    """Nest the whole fan if the guard allows it, otherwise exchange crossing pairs one by one."""
    pairs = _crossing_pairs(fan, routes)
    if not pairs:
        return False  # already nested
    # one move per call: the caller re-reads the fan (bends moved) and calls again
    if _try(_Builder(fan, routes).whole_fan(), routes, guard, work):
        return True
    for a, b in pairs:
        if _try(_Builder(fan, routes).pair(a, b), routes, guard, work):
            return True  # the fan changed: re-extract it before trying more pairs
    return False


def untangle_edge_fans(
    routes: Sequence[Sequence[Point]],
    ends: dict[tuple[int, int], Rectangle],
    guard: _Guard,
    passes: int = _DEFAULT_PASSES,
    budget: int | None = None,
) -> list[list[Point]]:
    """Permute first-bend depths and anchor positions inside each fan so that fans nest (R-3)."""
    result = [list(r) for r in routes]
    work = _Counter(work_budget(len(result)) if budget is None else budget)
    for _ in range(passes):
        changed = False
        for fan in extract_edge_fans(result, ends):
            for _attempt in range(len(fan.members) ** 2):  # bounded: each success strictly lowers crossings
                current = _refresh(fan, result, ends)
                if current is None or not _untangle_fan(current, result, guard, work):
                    break
                changed = True
        if not changed:
            break
    return result


def _refresh(fan: EdgeFan, routes: Sequence[Sequence[Point]], ends: dict[tuple[int, int], Rectangle]) -> EdgeFan | None:
    """The same fan re-read from the current routes (members' bends may have moved)."""
    members = []
    for m in fan.members:
        found = _member(m.route_index, m.end, routes[m.route_index], ends[(m.route_index, m.end)])
        if found is None or found[0] != fan.edge:
            return None
        members.append(found[1])
    ordered = tuple(sorted(members, key=lambda m: (_axis(m.anchor, fan.edge), m.route_index)))
    return EdgeFan(fan.node_key, fan.edge, ordered)


# ---------------------------------------------------------------------------
# Implicit edge stubs
# ---------------------------------------------------------------------------


def _edge_point(anchor: Point, rect: Rectangle | None) -> Point | None:
    """Where the drawn line meets the node edge: the anchor projected perpendicularly onto it."""
    edge = _terminal_edge(anchor, rect) if rect is not None else None
    if edge is None or rect is None:
        return None
    return _pt(edge, _axis(anchor, edge), _edge_normal(rect, edge))


def with_edge_points(
    routes: Sequence[Sequence[Point]], ends: dict[tuple[int, int], Rectangle]
) -> tuple[list[list[Point]], list[tuple[bool, bool]]]:
    """Routes extended with the edge points the renderer draws to, and which ends were extended.

    auto_route's waypoints start at an anchor just outside the node; Archi and the SVG export
    draw the line on to the node edge. Crossings with that last stub are real, so crossing
    reduction works on the extended routes.
    """
    out: list[list[Point]] = []
    added: list[tuple[bool, bool]] = []
    for ci, route in enumerate(routes):
        pts = list(route)
        head = _edge_stub(pts, 0, ends.get((ci, 0)))
        tail = _edge_stub(pts, -1, ends.get((ci, -1)))
        out.append([*([head] if head is not None else []), *pts, *([tail] if tail is not None else [])])
        added.append((head is not None, tail is not None))
    return out, added


def _edge_stub(pts: list[Point], end: int, rect: Rectangle | None) -> Point | None:
    """The edge point to add before/after the route end ``pts[end]``, or None when the route is
    empty or that end already lies on the edge."""
    if not pts:
        return None
    edge = _edge_point(pts[end], rect)
    return None if edge == pts[end] else edge


def strip_edge_points(routes: Sequence[Sequence[Point]], added: Sequence[tuple[bool, bool]]) -> list[list[Point]]:
    """Inverse of :func:`with_edge_points`."""
    return [list(r[int(h) : len(r) - int(t)]) for r, (h, t) in zip(routes, added, strict=True)]


# ---------------------------------------------------------------------------
# Close parallel segments
# ---------------------------------------------------------------------------


def _horizontal(a: Point, b: Point) -> bool:
    return abs(a.y - b.y) < _TOL and abs(a.x - b.x) >= _TOL


def _vertical(a: Point, b: Point) -> bool:
    return abs(a.x - b.x) < _TOL and abs(a.y - b.y) >= _TOL


def _close(a1: Point, a2: Point, b1: Point, b2: Point, gap: float) -> tuple[float, float] | None:
    """(distance, shared length) of two parallel segments closer than ``gap``, else None."""
    if _horizontal(a1, a2) and _horizontal(b1, b2):
        dist, lo = abs(a1.y - b1.y), max(min(a1.x, a2.x), min(b1.x, b2.x))
        hi = min(max(a1.x, a2.x), max(b1.x, b2.x))
    elif _vertical(a1, a2) and _vertical(b1, b2):
        dist, lo = abs(a1.x - b1.x), max(min(a1.y, a2.y), min(b1.y, b2.y))
        hi = min(max(a1.y, a2.y), max(b1.y, b2.y))
    else:
        return None
    return (dist, hi - lo) if dist < gap and hi - lo > _TOL else None


# Parallel segments as (index, coord, lo, hi): coord is the first point's y (horizontal) or x
# (vertical), [lo, hi] the extent along the segment; same orientation tests as ``_close``.
_ParRun = tuple[list[tuple[int, float, float, float]], list[tuple[int, float, float, float]]]


def _parallel_runs(route: Sequence[Point], first: int, stop: int) -> _ParRun:
    """Horizontal and vertical segments ``first`` .. ``stop - 1`` of ``route``."""
    hs: list[tuple[int, float, float, float]] = []
    vs: list[tuple[int, float, float, float]] = []
    for k in range(first, stop):
        a, b = route[k], route[k + 1]
        dx, dy = abs(a.x - b.x), abs(a.y - b.y)
        if dy < _TOL and dx >= _TOL:
            hs.append((k, a.y, min(a.x, b.x), max(a.x, b.x)))
        elif dx < _TOL and dy >= _TOL:
            vs.append((k, a.x, min(a.y, b.y), max(a.y, b.y)))
    return hs, vs


def _close_hits(a: _ParRun, b: _ParRun, gap: float) -> list[tuple[int, int, float, float]]:
    """(index in a, index in b, distance, shared length) of every pair ``_close`` accepts."""
    hits = []
    for mine, theirs in ((a[0], b[0]), (a[1], b[1])):
        for i, ca, lo_a, hi_a in mine:
            for j, cb, lo_b, hi_b in theirs:
                dist = abs(ca - cb)
                if dist < gap:
                    shared = min(hi_a, hi_b) - max(lo_a, lo_b)
                    if shared > _TOL:
                        hits.append((i, j, dist, shared))
    return hits


def _box(route: Sequence[Point], pad: float) -> tuple[float, float, float, float]:
    if not route:
        return (0.0, 0.0, -1.0, -1.0)
    xs, ys = [p.x for p in route], [p.y for p in route]
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def _meet(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def _close_pairs(routes: Sequence[Sequence[Point]], gap: float) -> list[tuple[int, int, int, int, float, float]]:
    """Interior parallel segment pairs of different routes closer than ``gap`` (stubs excluded)."""
    found = []
    boxes = [_box(r, gap) for r in routes]
    runs = [_parallel_runs(r, 1, len(r) - 2) for r in routes]  # interior segments only
    for ci in range(len(routes)):
        for cj in range(ci + 1, len(routes)):
            if not _meet(boxes[ci], boxes[cj]):
                continue
            found += [(ci, si, cj, sj, dist, shared) for si, sj, dist, shared in _close_hits(runs[ci], runs[cj], gap)]
    return found


def _shifted(route: list[Point], k: int, delta: float) -> list[Point]:
    """Route with segment ``k`` moved ``delta`` px perpendicular to itself."""
    p1, p2 = route[k], route[k + 1]
    out = list(route)
    if abs(p1.y - p2.y) < _TOL:
        out[k], out[k + 1] = Point(p1.x, p1.y + delta), Point(p2.x, p2.y + delta)
    else:
        out[k], out[k + 1] = Point(p1.x + delta, p1.y), Point(p2.x + delta, p2.y)
    return out


def _moves(route: list[Point], k: int, away: float, dist: float, shared: float, gap: float) -> list[tuple[int, float]]:
    """(segment, delta) candidates: the segment itself away from its neighbour to full gap (or
    past it to the other side), then the legs bounding it, to shorten the shared run away."""
    push = gap - dist
    moves = [(k, away * push), (k, away * (push + gap)), (k, -away * (dist + gap)), (k, -away * (dist + 2 * gap))]
    for leg in (k - 1, k + 1):
        if 0 < leg < len(route) - 2:
            moves += [(leg, d) for d in (shared + gap, -(shared + gap), shared + 2 * gap, -(shared + 2 * gap))]
    return moves


def _closeness(a: list[Point], b: list[Point], gap: float) -> tuple[int, int]:
    """(exact overlaps, close parallel pairs) between two routes."""
    hits = _close_hits(_parallel_runs(a, 0, len(a) - 1), _parallel_runs(b, 0, len(b) - 1), gap)
    return sum(1 for _, _, dist, _ in hits if dist < _TOL), len(hits)


def _better(after: tuple[int, int], before: tuple[int, int]) -> bool:
    """Fewer overlaps without more close pairs, or as many overlaps and fewer close pairs."""
    return (after[0] < before[0] and after[1] <= before[1]) or (after[0] <= before[0] and after[1] < before[1])


def separate_close_segments(
    routes: Sequence[Sequence[Point]], guard: _Guard, gap: float, budget: int | None = None
) -> list[list[Point]]:
    """Move apart interior parallel segments of two routes that are closer than ``gap``.

    Earlier stages can leave such pairs (even exact overlaps) when anchors are reordered. One
    route of each pair is changed, and only if the pair ends up at least ``gap`` apart, every
    guard invariant holds and crossings do not increase. Runs on edge-extended routes, so the
    terminal stubs, and therefore the route ends, never move.
    """
    result = [list(r) for r in routes]
    limit = gap - 0.5
    if limit <= 0:
        return result
    work = _Counter(max(150, 2 * len(result)) if budget is None else budget)  # spacing touch-up: cheaper budget
    for _ in range(3):
        if not _separate_pass(result, guard, gap, limit, work) or work.left <= 0:
            break
    return result


def _separate_pass(result: list[list[Point]], guard: _Guard, gap: float, limit: float, work: _Counter) -> bool:
    """One sweep over the close pairs, closest (exact overlaps) first. True if anything moved."""
    before = [list(r) for r in result]
    # closest first: exact overlaps (distance 0) are the worst defects
    for ci, si, cj, sj, dist, shared in sorted(_close_pairs(result, limit), key=lambda h: (h[4], h[:4])):
        if work.left <= 0:
            break  # budget spent: stop scoring candidates nobody can accept
        if result[ci] != before[ci] or result[cj] != before[cj]:
            continue  # one of the pair already changed: its indices are stale
        # try moving the later route first, then the earlier one; first accepted move wins
        for c, k, other, ok in ((cj, sj, ci, si), (ci, si, cj, sj)):
            trial = _accepted_move(result, guard, ((c, k), (other, ok)), (dist, shared), (gap, limit), work)
            if trial is not None:
                result[c] = trial
                break
    return result != before


def _accepted_move(
    result: list[list[Point]],
    guard: _Guard,
    pair: tuple[tuple[int, int], tuple[int, int]],
    closeness: tuple[float, float],
    limits: tuple[float, float],
    work: _Counter,
) -> list[Point] | None:
    """The first move of segment ``pair[0]`` away from ``pair[1]`` that the guard accepts.

    ``pair`` is ((route, segment) to move, (route, segment) of the neighbour), ``closeness``
    their (distance, shared length) and ``limits`` the (gap, closeness limit).
    """
    (c, k), (other, ok) = pair
    dist, shared = closeness
    gap, limit = limits
    me, them = result[c][k], result[other][ok]
    # "away": the side of the neighbour this segment is already on
    offset = me.y - them.y if _horizontal(me, result[c][k + 1]) else me.x - them.x
    away = 1.0 if offset >= 0 else -1.0
    base = _closeness(result[c], result[other], limit)
    return next(
        (
            t
            for seg, d in _moves(result[c], k, away, dist, shared, gap)
            if _better(_closeness(t := _shifted(result[c], seg, d), result[other], limit), base)
            # an exact overlap may cost one crossing (two lines drawn as one are worse);
            # a near miss must not add any
            and work.accept(guard, result, {c: t}, max_net=1 if dist < _TOL else 0)
        ),
        None,
    )


__all__ = [
    "separate_close_segments",
    "strip_edge_points",
    "with_edge_points",
    "EdgeFan",
    "FanMember",
    "extract_edge_fans",
    "target_order",
    "untangle_edge_fans",
    "work_budget",
]
