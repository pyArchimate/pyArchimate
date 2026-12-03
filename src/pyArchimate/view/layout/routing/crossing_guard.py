"""Single acceptance guard for crossing-reduction changes (feature 019, R-5).

Every candidate change to a route is checked against a snapshot taken when crossing reduction
starts. Nothing is committed unless ``CrossingGuard.accept`` says so. Checks, cheapest first:

1. per changed route (``_route_ok``): no diagonal; clean (no node contact except nodes the
   snapshot route already runs through, no U-turn, no self-crossing); no more hairpins and no
   more short post-turn segments than before; length <= 1.10 x and bends <= +1 versus the
   snapshot (FR-007); each end still on the same node edge;
2. crossings (``_net_crossings``): the change in crossings involving the changed routes must
   be <= ``max_net`` (default -1: a strict decrease);
3. spacing (``_spacing_ok``): no changed segment ends up closer than ``min_segment_gap`` to a
   parallel segment it was not already that close to, and never closer than it was.

Speed: a change usually moves one to three segments, so crossings and spacing are recounted
only in the bounding box of the segments that changed ("changed region"); outside it nothing
differs before/after, so the difference is still exact. Pairs of changed routes are compared
in full, since they may meet anywhere.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from ..utils.geometry import Point, Rectangle
from .crossings import crossing_points, segment_crossing
from .segment_separation import (
    RectGrid,
    _hairpin_at,
    _has_diagonal,
    _route_is_clean,
    _seg_pair_close,
    _segment_hits_rect,
    _terminal_edge,
)

if TYPE_CHECKING:
    from ..core import RoutingConfig

_MAX_LENGTH_GROWTH = 1.10  # FR-007: a changed route may be at most 10 % longer than in the snapshot
_MAX_EXTRA_BENDS = 1  # FR-007: ... and gain at most one bend
_GAP_TOL = 0.5  # px: parallel segments exactly at min_segment_gap are fine
_RECT_CELL = 100.0  # px cell size of the obstacle index


def _bbox(route: Sequence[Point], pad: float = 0.0) -> tuple[float, float, float, float]:
    xs, ys = [p.x for p in route], [p.y for p in route]
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def _boxes_meet(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


_Box = tuple[float, float, float, float]


def _changed_box(old: Sequence[Point], new: Sequence[Point], pad: float) -> _Box | None:
    """Bounding box (padded) of the segments one route gains or loses, or None if identical."""
    old_s = {(a.x, a.y, b.x, b.y) for a, b in zip(old, old[1:], strict=False)}
    new_s = {(a.x, a.y, b.x, b.y) for a, b in zip(new, new[1:], strict=False)}
    diff = old_s ^ new_s
    if not diff:
        return None
    xs = [v for x1, _, x2, _ in diff for v in (x1, x2)]
    ys = [v for _, y1, _, y2 in diff for v in (y1, y2)]
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def _seg_meets(a: Point, b: Point, box: _Box) -> bool:
    x0, y0, x1, y1 = box
    return min(a.x, b.x) <= x1 and x0 <= max(a.x, b.x) and min(a.y, b.y) <= y1 and y0 <= max(a.y, b.y)


def _all_segments(route: Sequence[Point]) -> list[tuple[Point, Point]]:
    return list(zip(route, route[1:], strict=False))


def _segments_in(route: Sequence[Point], box: _Box) -> list[tuple[Point, Point]]:
    return [(a, b) for a, b in zip(route, route[1:], strict=False) if _seg_meets(a, b, box)]


def _crossings_in(mine: list[tuple[Point, Point]], theirs: list[tuple[Point, Point]]) -> int:
    """Distinct crossing points between segments ``mine`` and ``theirs`` (both already
    restricted to the segments meeting one box).

    Every crossing inside ``box`` is found (both segments through it meet the box), so when
    only segments inside ``box`` change, the difference of two counts is the exact change.
    """
    return len({pt for a, b in mine for c, d in theirs if (pt := segment_crossing(a, b, c, d)) is not None})


def route_length(route: Sequence[Point]) -> float:
    """Manhattan length of an orthogonal route."""
    return sum(abs(q.x - p.x) + abs(q.y - p.y) for p, q in zip(route, route[1:], strict=False))


def route_bends(route: Sequence[Point]) -> int:
    """Number of direction changes (zero-length segments ignored)."""
    dirs = [(q.x - p.x == 0, q.y - p.y == 0) for p, q in zip(route, route[1:], strict=False) if p != q]
    return sum(1 for a, b in zip(dirs, dirs[1:], strict=False) if a != b)


@dataclass(frozen=True)
class RouteSnapshot:
    """Routes, lengths and bend counts when crossing reduction starts (the FR-007 reference)."""

    routes: tuple[tuple[Point, ...], ...]
    lengths: tuple[float, ...]
    bends: tuple[int, ...]
    fixed: tuple[float, ...] = ()  # length of the fixed edge stubs per route (not budgeted)

    @classmethod
    def from_routes(
        cls, routes: Sequence[Sequence[Point]], plain: Sequence[Sequence[Point]] | None = None
    ) -> RouteSnapshot:
        """Freeze the current routes.

        ``plain`` are the same routes without the drawn edge stubs added by
        ``with_edge_points``; when given, the stubs' length is excluded from the length budget
        (the stubs never move, and counting them would let a short route grow by more than
        10 %).
        """
        frozen = tuple(tuple(r) for r in routes)
        lengths = tuple(route_length(r) for r in frozen)
        fixed = tuple(lengths[k] - route_length(p) for k, p in enumerate(plain)) if plain is not None else ()
        return cls(frozen, lengths, tuple(route_bends(r) for r in frozen), fixed)


@dataclass(frozen=True)
class _Budget:
    length_growth: float = _MAX_LENGTH_GROWTH
    extra_bends: int = _MAX_EXTRA_BENDS


class CrossingGuard:
    """Accepts a set of route changes only if every 018/019 invariant still holds (R-5)."""

    def __init__(
        self,
        snapshot: RouteSnapshot,
        obstacles: list[Rectangle],
        ends: dict[tuple[int, int], Rectangle],
        config: RoutingConfig,
    ) -> None:
        """Bind the guard to a snapshot, the node rectangles, route end nodes and the routing config."""
        self._snap = snapshot
        self._rects = RectGrid(obstacles, cell=_RECT_CELL)
        self._ends = ends
        self._gap = float(config.min_segment_gap)
        self._min_turn = float(config.min_turn_segment)
        self._budget = _Budget()
        self._ignore: dict[int, set[int]] = {}
        self._boxes: dict[int, tuple[Sequence[Point], _Box]] = {}

    def with_budget(self, length_growth: float, extra_bends: int) -> CrossingGuard:
        """Copy of this guard with a different FR-007 budget (tests and diagnostics)."""
        clone = object.__new__(CrossingGuard)
        clone.__dict__.update(self.__dict__)
        clone._budget = replace(self._budget, length_growth=length_growth, extra_bends=extra_bends)
        return clone

    def _box_of(self, route: Sequence[Point]) -> _Box:
        """Bounding box of a route, cached by identity (routes are replaced, never mutated)."""
        hit = self._boxes.get(id(route))
        if hit is None or hit[0] is not route:
            hit = (route, _bbox(route))
            self._boxes[id(route)] = hit
        return hit[1]

    # -- public -------------------------------------------------------------------------

    def accept(self, routes: Sequence[Sequence[Point]], changed: dict[int, list[Point]], *, max_net: int = -1) -> bool:
        """True if replacing ``routes[i]`` by ``changed[i]`` keeps every invariant and lowers crossings.

        ``max_net`` is the largest allowed change in crossings: -1 (default) demands a strict
        decrease; separating close segments uses 0, and 1 to undo an exact overlap.
        """
        if not changed:
            return False
        for ci, new in changed.items():  # 1. per-route invariants (cheap, local)
            if not self._route_ok(ci, routes[ci], new):
                return False
        if self._net_crossings(routes, changed) > max_net:  # 2. crossings
            return False
        return self._spacing_ok(routes, changed)  # 3. spacing to other routes

    # -- per-route checks ---------------------------------------------------------------

    def _route_ok(self, ci: int, old: Sequence[Point], new: list[Point]) -> bool:
        if len(new) < 2 or _has_diagonal(new):
            return False
        if not _route_is_clean(new, self._rects, self._snapshot_hits(ci)):
            return False
        if self._hairpins(new) > self._hairpins(old) or self._short_turns(new) > self._short_turns(old):
            return False
        return self._within_budget(ci, new) and self._ends_ok(ci, new)

    def _snapshot_hits(self, ci: int) -> set[int]:
        """Obstacles the snapshot route already runs through (e.g. its own group): allowed."""
        if ci not in self._ignore:
            route = self._snap.routes[ci] if ci < len(self._snap.routes) else ()
            self._ignore[ci] = {
                id(r)
                for p, q in zip(route, route[1:], strict=False)
                for r in self._rects.query(p, q)
                if _segment_hits_rect(p, q, r)
            }
        return self._ignore[ci]

    def _hairpins(self, route: Sequence[Point]) -> int:
        pts = list(route)
        return sum(1 for k in range(len(pts) - 3) if _hairpin_at(pts, k, self._gap) is not None)

    def _short_turns(self, route: Sequence[Point]) -> int:
        """Interior (post-turn) segments shorter than ``min_turn_segment``."""
        segs = list(zip(route, route[1:], strict=False))[1:-1]
        return sum(1 for p, q in segs if p != q and abs(q.x - p.x) + abs(q.y - p.y) < self._min_turn)

    def _within_budget(self, ci: int, new: list[Point]) -> bool:
        if ci >= len(self._snap.routes):
            return True
        stubs = self._snap.fixed[ci] if ci < len(self._snap.fixed) else 0.0
        budget = (self._snap.lengths[ci] - stubs) * self._budget.length_growth + stubs
        if route_length(new) > budget + _GAP_TOL:
            return False
        return route_bends(new) <= self._snap.bends[ci] + self._budget.extra_bends

    def _ends_ok(self, ci: int, new: list[Point]) -> bool:
        """Each end still leaves the same edge of its node as in the snapshot."""
        if ci >= len(self._snap.routes):
            return True
        snap = self._snap.routes[ci]
        for end, now, then in ((0, new[0], snap[0]), (-1, new[-1], snap[-1])):
            rect = self._ends.get((ci, end))
            if rect is not None and _terminal_edge(now, rect) != _terminal_edge(then, rect):
                return False
        return True

    # -- cross-route checks -------------------------------------------------------------

    def _close_keys(
        self,
        routes: Sequence[Sequence[Point]],
        ids: set[int],
        near: dict[int, _Box],
        theirs_cache: dict[tuple[int, int], list[tuple[Point, Point]]],
    ) -> dict[tuple[object, ...], float]:
        """Closest parallel distance (< gap) to each neighbour of a route in ``ids``.

        An unchanged neighbour segment is keyed by its own coordinates, so moving a route next
        to a segment it was not close to before, or closer to one it already was close to, is
        caught even if the same change frees another neighbour. Against unchanged routes only
        the region ``near[ci]`` (where route ci changed) is scanned: elsewhere nothing moved.
        Two changed routes may meet anywhere, so such pairs are scanned in full: both move, so
        their segments cannot be keyed by coordinates; the pair gets two keys instead, its
        closest distance and (stored negated, so "may not decrease" reads the same) its number
        of close segment pairs.
        """
        limit = self._gap - _GAP_TOL
        keys: dict[tuple[object, ...], float] = {}

        def scan(mine: list[tuple[Point, Point]], theirs: list[tuple[Point, Point]], key_of: object) -> None:
            for c, d in theirs:
                key = key_of if isinstance(key_of, tuple) else ("seg", key_of, c.x, c.y, d.x, d.y)
                for a, b in mine:
                    if _seg_pair_close(a, b, c, d, limit):
                        dist = abs(a.y - c.y) if abs(a.y - b.y) < _GAP_TOL else abs(a.x - c.x)
                        keys[key] = min(keys.get(key, limit), dist)
                        if isinstance(key_of, tuple):  # pair of changed routes: count close pairs
                            count_key = (*key_of, "count")
                            keys[count_key] = keys.get(count_key, 0.0) - 1.0

        for ci in sorted(ids):
            whole = _all_segments(routes[ci])
            for cj in sorted(ids):
                if cj > ci:
                    scan(whole, _all_segments(routes[cj]), ("pair", ci, cj))
            box = near.get(ci)
            if box is None:
                continue
            mine = _segments_in(routes[ci], box)
            for cj, other in enumerate(routes):
                if cj in ids or not other or not _boxes_meet(box, self._box_of(other)):
                    continue
                key = (ci, cj)  # unchanged route: same segments before and after
                if key not in theirs_cache:
                    theirs_cache[key] = _segments_in(other, box)
                scan(mine, theirs_cache[key], cj)
        return keys

    def _near(self, routes: Sequence[Sequence[Point]], changed: dict[int, list[Point]], pad: float) -> dict[int, _Box]:
        """Per changed route, the region (padded by ``pad``) of the segments it gains or loses."""
        out = {}
        for ci, new in changed.items():
            box = _changed_box(routes[ci], new, pad)
            if box is not None:
                out[ci] = box
        return out

    def _spacing_ok(self, routes: Sequence[Sequence[Point]], changed: dict[int, list[Point]]) -> bool:
        if self._gap <= _GAP_TOL:
            return True
        after = [changed.get(i, r) for i, r in enumerate(routes)]
        ids = set(changed)
        near = self._near(routes, changed, self._gap)
        cache: dict[tuple[int, int], list[tuple[Point, Point]]] = {}
        before_keys, after_keys = self._close_keys(routes, ids, near, cache), self._close_keys(after, ids, near, cache)
        return all(k in before_keys and d >= before_keys[k] - _GAP_TOL for k, d in after_keys.items())

    def _crossings_of(
        self,
        routes: Sequence[Sequence[Point]],
        ids: set[int],
        near: dict[int, _Box],
        theirs_cache: dict[tuple[int, int], list[tuple[Point, Point]]],
    ) -> int:
        """Crossings that involve a route in ``ids``, counted only where they can differ.

        Against an unchanged route, only crossings inside the changed region ``near[ci]`` can
        differ before/after; between two changed routes every crossing is counted.
        ``theirs_cache`` keeps the in-region segments of unchanged routes, which are the same
        in the before and after counts.
        """
        total = 0
        for ci in sorted(ids):
            for cj in sorted(ids):
                if cj > ci:
                    total += len(crossing_points(routes[ci], routes[cj]))
            box = near.get(ci)
            if box is None:
                continue
            mine = _segments_in(routes[ci], box)  # once per changed route, not per neighbour
            if not mine:
                continue
            for cj, other in enumerate(routes):
                if cj in ids or not other or not _boxes_meet(box, self._box_of(other)):
                    continue
                key = (ci, cj)
                if key not in theirs_cache:
                    theirs_cache[key] = _segments_in(other, box)
                total += _crossings_in(mine, theirs_cache[key])
        return total

    def _net_crossings(self, routes: Sequence[Sequence[Point]], changed: dict[int, list[Point]]) -> int:
        after = [changed.get(i, r) for i, r in enumerate(routes)]
        ids = set(changed)
        near = self._near(routes, changed, 0.0)
        cache: dict[tuple[int, int], list[tuple[Point, Point]]] = {}
        return self._crossings_of(after, ids, near, cache) - self._crossings_of(routes, ids, near, cache)


__all__ = ["CrossingGuard", "RouteSnapshot", "route_bends", "route_length"]
