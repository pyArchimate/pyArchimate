"""Single acceptance guard for crossing-reduction changes (feature 019, R-5).

Every candidate change to a route is checked against a snapshot taken when crossing reduction
starts: orthogonality, node clearance, parallel gap, post-turn length, length/bend budget and
a strict decrease in net crossings. Nothing is committed unless ``CrossingGuard.accept`` says so.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from ..utils.geometry import Point, Rectangle
from .crossings import crossing_points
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

    @classmethod
    def from_routes(cls, routes: Sequence[Sequence[Point]]) -> RouteSnapshot:
        """Freeze the current routes."""
        frozen = tuple(tuple(r) for r in routes)
        return cls(frozen, tuple(route_length(r) for r in frozen), tuple(route_bends(r) for r in frozen))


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

    def with_budget(self, length_growth: float, extra_bends: int) -> CrossingGuard:
        """Copy of this guard with a different FR-007 budget (tests and diagnostics)."""
        clone = object.__new__(CrossingGuard)
        clone.__dict__.update(self.__dict__)
        clone._budget = replace(self._budget, length_growth=length_growth, extra_bends=extra_bends)
        return clone

    # -- public -------------------------------------------------------------------------

    def accept(self, routes: Sequence[Sequence[Point]], changed: dict[int, list[Point]]) -> bool:
        """True if replacing ``routes[i]`` by ``changed[i]`` keeps every invariant and lowers crossings."""
        if not changed:
            return False
        for ci, new in changed.items():
            if not self._route_ok(ci, routes[ci], new):
                return False
        if not self._spacing_ok(routes, changed):
            return False
        return self._net_crossings(routes, changed) < 0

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
        if route_length(new) > self._snap.lengths[ci] * self._budget.length_growth + _GAP_TOL:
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

    def _close_keys(self, routes: Sequence[Sequence[Point]], ids: set[int]) -> Counter[tuple[object, ...]]:
        """Neighbours that run parallel closer than the gap to a route in ``ids``.

        An unchanged neighbour segment is keyed by its own coordinates, so a change that moves a
        route next to a segment it was not close to before is caught even if it frees another.
        """
        limit = self._gap - _GAP_TOL
        keys: Counter[tuple[object, ...]] = Counter()
        for ci in sorted(ids):
            for cj, other in enumerate(routes):
                if cj == ci or (cj in ids and cj < ci):
                    continue
                for c, d in zip(other, other[1:], strict=False):
                    hits = sum(
                        1
                        for a, b in zip(routes[ci], routes[ci][1:], strict=False)
                        if _seg_pair_close(a, b, c, d, limit)
                    )
                    if hits:
                        key = ("pair", ci, cj) if cj in ids else ("seg", cj, c.x, c.y, d.x, d.y)
                        keys[key] += hits
        return keys

    def _spacing_ok(self, routes: Sequence[Sequence[Point]], changed: dict[int, list[Point]]) -> bool:
        if self._gap <= _GAP_TOL:
            return True
        after = [changed.get(i, r) for i, r in enumerate(routes)]
        ids = set(changed)
        before_keys, after_keys = self._close_keys(routes, ids), self._close_keys(after, ids)
        return all(n <= before_keys.get(k, 0) for k, n in after_keys.items())

    @staticmethod
    def _crossings_of(routes: Sequence[Sequence[Point]], ids: set[int]) -> int:
        total = 0
        for ci in sorted(ids):
            for cj, other in enumerate(routes):
                if cj == ci or (cj in ids and cj < ci):
                    continue
                total += len(crossing_points(routes[ci], other))
        return total

    def _net_crossings(self, routes: Sequence[Sequence[Point]], changed: dict[int, list[Point]]) -> int:
        after = [changed.get(i, r) for i, r in enumerate(routes)]
        ids = set(changed)
        return self._crossings_of(after, ids) - self._crossings_of(routes, ids)


__all__ = ["CrossingGuard", "RouteSnapshot", "route_bends", "route_length"]
