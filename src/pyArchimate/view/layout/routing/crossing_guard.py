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
in full, since they may meet anywhere. Segments near a changed region are found through a grid
index of route segments (``_RouteIndex``) rather than by scanning every route, and the
segment pair loops compare only perpendicular (crossings) or parallel (spacing) segments,
pre-sorted by orientation, with the tests of ``segment_crossing`` and ``_seg_pair_close``
written out inline.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from ..utils.geometry import Point, Rectangle
from .crossings import _ROUND as _XY_ROUND
from .crossings import _TOL as _XY_TOL
from .crossings import crossing_points
from .segment_separation import (
    RectGrid,
    _hairpin_at,
    _has_diagonal,
    _route_is_clean,
    _segment_hits_rect,
    _terminal_edge,
)

if TYPE_CHECKING:
    from ..core import RoutingConfig

_MAX_LENGTH_GROWTH = 1.10  # FR-007: a changed route may be at most 10 % longer than in the snapshot
_MAX_EXTRA_BENDS = 1  # FR-007: ... and gain at most one bend
_GAP_TOL = 0.5  # px: parallel segments exactly at min_segment_gap are fine
_RECT_CELL = 100.0  # px cell size of the obstacle index
_ROUTE_CELL = 200.0  # px cell size of the route bounding-box index
_PAR_TOL = 0.5  # px: same tolerance as segment_separation._seg_is_horizontal / _vertical


def _bbox(route: Sequence[Point], pad: float = 0.0) -> tuple[float, float, float, float]:
    xs, ys = [p.x for p in route], [p.y for p in route]
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def _boxes_meet(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


_Box = tuple[float, float, float, float]


# The region where one route changed: the padded bounding box of every segment it gains or
# loses, and the padded box of each such segment on its own.
_Changed = tuple[_Box, list[_Box]]


def _changed_box(old: Sequence[Point], new: Sequence[Point], pad: float) -> _Changed | None:
    """Region (padded) of the segments one route gains or loses, or None if identical."""
    old_s = {(a.x, a.y, b.x, b.y) for a, b in zip(old, old[1:], strict=False)}
    new_s = {(a.x, a.y, b.x, b.y) for a, b in zip(new, new[1:], strict=False)}
    diff = old_s ^ new_s
    if not diff:
        return None
    parts = [(min(x1, x2) - pad, min(y1, y2) - pad, max(x1, x2) + pad, max(y1, y2) + pad) for x1, y1, x2, y2 in diff]
    box = (min(b[0] for b in parts), min(b[1] for b in parts), max(b[2] for b in parts), max(b[3] for b in parts))
    return box, parts


def _seg_meets(a: Point, b: Point, box: _Box) -> bool:
    x0, y0, x1, y1 = box
    return min(a.x, b.x) <= x1 and x0 <= max(a.x, b.x) and min(a.y, b.y) <= y1 and y0 <= max(a.y, b.y)


def _all_segments(route: Sequence[Point]) -> list[tuple[Point, Point]]:
    return list(zip(route, route[1:], strict=False))


def _segments_in(route: Sequence[Point], box: _Box) -> list[tuple[Point, Point]]:
    return [(a, b) for a, b in zip(route, route[1:], strict=False) if _seg_meets(a, b, box)]


# A run of segments sorted by orientation for crossing tests: horizontal ones as
# (y, x_lo, x_hi), vertical ones as (x, y_lo, y_hi). y / x are taken from the segment's first
# point, as ``segment_crossing`` does.
_HV = tuple[list[tuple[float, float, float]], list[tuple[float, float, float]]]


def _split_hv(segs: list[tuple[Point, Point]]) -> _HV:
    """Sort segments into the horizontal and vertical ones ``segment_crossing`` would accept."""
    hs: list[tuple[float, float, float]] = []
    vs: list[tuple[float, float, float]] = []
    for a, b in segs:
        ax, ay, bx, by = a.x, a.y, b.x, b.y
        if abs(ay - by) < _XY_TOL and abs(ax - bx) >= _XY_TOL:
            hs.append((ay, min(ax, bx), max(ax, bx)))
        elif abs(ax - bx) < _XY_TOL and abs(ay - by) >= _XY_TOL:
            vs.append((ax, min(ay, by), max(ay, by)))
    return hs, vs


def _crossings_in(mine: _HV, theirs: _HV) -> int:
    """Distinct crossing points between segments ``mine`` and ``theirs`` (both already
    restricted to the segments meeting one box, and split by ``_split_hv``).

    Every crossing inside ``box`` is found (both segments through it meet the box), so when
    only segments inside ``box`` change, the difference of two counts is the exact change.
    Same result as ``segment_crossing`` over every pair: only a horizontal and a vertical
    segment can cross, strictly inside both.
    """
    points: set[tuple[float, float]] = set()
    for hs, vs in ((mine[0], theirs[1]), (theirs[0], mine[1])):
        if not hs or not vs:
            continue
        for hy, hx0, hx1 in hs:
            for vx, vy0, vy1 in vs:
                if hx0 < vx < hx1 and vy0 < hy < vy1:
                    points.add((round(vx, _XY_ROUND), round(hy, _XY_ROUND)))
    return len(points)


# A run of segments sorted by orientation for spacing tests. Each entry is
# (a, b, coord, lo, hi, other): ``coord`` is the first point's y (horizontal) or x (vertical),
# [lo, hi] the extent along the segment, ``other`` whether the segment also counts as the other
# orientation (shorter than the tolerance both ways). Same predicates as ``_seg_pair_close``.
_ParSeg = tuple[Point, Point, float, float, float, bool]
_Par = tuple[list[_ParSeg], list[_ParSeg]]


def _split_par(segs: list[tuple[Point, Point]]) -> _Par:
    hs: list[_ParSeg] = []
    vs: list[_ParSeg] = []
    for a, b in segs:
        is_h = abs(a.y - b.y) < _PAR_TOL
        is_v = abs(a.x - b.x) < _PAR_TOL
        if is_h:
            hs.append((a, b, a.y, min(a.x, b.x), max(a.x, b.x), is_v))
        if is_v:
            vs.append((a, b, a.x, min(a.y, b.y), max(a.y, b.y), is_h))
    return hs, vs


def _h_close(a: Point, b: Point, c: Point, d: Point, limit: float) -> bool:
    """The horizontal test of ``_seg_pair_close`` (used to avoid counting a pair twice)."""
    return abs(a.y - c.y) < limit and min(a.x, b.x) < max(c.x, d.x) and min(c.x, d.x) < max(a.x, b.x)


def _scan_close(keys: dict[tuple[object, ...], float], limit: float, mine: _Par, theirs: _Par, key_of: object) -> None:
    """Record in ``keys`` the closest parallel distance (< ``limit``) of ``mine`` to ``theirs``.

    ``key_of`` is a neighbour route index (each of its segments keyed by its coordinates) or a
    ``("pair", ci, cj)`` key for two changed routes (one key, plus a negated count of close
    segment pairs). Same pairs as ``_seg_pair_close``.
    """
    for horizontal, group_m, group_t in ((True, mine[0], theirs[0]), (False, mine[1], theirs[1])):
        if group_m and group_t:
            _scan_group(keys, limit, horizontal, group_m, group_t, key_of)


def _scan_group(
    keys: dict[tuple[object, ...], float],
    limit: float,
    horizontal: bool,
    group_m: list[_ParSeg],
    group_t: list[_ParSeg],
    key_of: object,
) -> None:
    """``_scan_close`` for one orientation: the horizontal or the vertical segments."""
    pair = isinstance(key_of, tuple)
    for c, d, tc, tlo, thi, t_other in group_t:
        key: tuple[object, ...] = key_of if isinstance(key_of, tuple) else ("seg", key_of, c.x, c.y, d.x, d.y)
        for a, b, mc, mlo, mhi, m_other in group_m:
            if not (abs(mc - tc) < limit and mlo < thi and tlo < mhi):
                continue
            # ``_seg_pair_close`` tests horizontal first: a pair of tiny segments that
            # passes both tests is counted once, under horizontal.
            if not horizontal and m_other and t_other and _h_close(a, b, c, d, limit):
                continue
            _record_close(keys, key, limit, (a, b, c), pair)


def _record_close(
    keys: dict[tuple[object, ...], float],
    key: tuple[object, ...],
    limit: float,
    segs: tuple[Point, Point, Point],
    pair: bool,
) -> None:
    """Keep the smaller parallel distance under ``key``; for a pair of changed routes
    (``pair``), also count the close segment pair."""
    a, b, c = segs
    dist = abs(a.y - c.y) if abs(a.y - b.y) < _GAP_TOL else abs(a.x - c.x)
    keys[key] = min(keys.get(key, limit), dist)
    if pair:
        count_key: tuple[object, ...] = (*key, "count")
        keys[count_key] = keys.get(count_key, 0.0) - 1.0


class _RouteIndex:
    """Grid index of route segments: which segments of which routes meet a region.

    Routes are replaced, never mutated, so ``sync`` re-indexes exactly the routes whose object
    changed since the last call.
    """

    def __init__(self, cell: float = _ROUTE_CELL) -> None:
        self._cell = cell
        self._refs: list[Sequence[Point] | None] = []
        self._keys_of: list[list[tuple[int, int]]] = []  # cells each route was entered in
        # cell -> {(route, segment): segment bounding box}
        self._cells: dict[tuple[int, int], dict[tuple[int, int], _Box]] = {}

    def _keys(self, box: _Box) -> list[tuple[int, int]]:
        c = self._cell
        i0, i1 = math.floor(box[0] / c), math.floor(box[2] / c)
        j0, j1 = math.floor(box[1] / c), math.floor(box[3] / c)
        return [(i, j) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1)]

    def _put(self, k: int, route: Sequence[Point]) -> None:
        for key in self._keys_of[k]:
            cell = self._cells[key]
            for e in [e for e in cell if e[0] == k]:
                del cell[e]
        self._refs[k] = route
        entered: set[tuple[int, int]] = set()
        for s in range(len(route) - 1):
            a, b = route[s], route[s + 1]
            seg_box = (min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y))
            for key in self._keys(seg_box):
                self._cells.setdefault(key, {})[(k, s)] = seg_box
                entered.add(key)
        self._keys_of[k] = list(entered)

    def sync(self, routes: Sequence[Sequence[Point]]) -> None:
        if len(self._refs) != len(routes):
            self._refs, self._cells = [None] * len(routes), {}
            self._keys_of = [[] for _ in routes]
            stale: list[int] = list(range(len(routes)))
        else:
            stale = [k for k, (r, s) in enumerate(zip(routes, self._refs, strict=True)) if r is not s]
        for k in stale:
            self._put(k, routes[k])

    def near(self, boxes: list[_Box]) -> dict[int, list[tuple[Point, Point]]]:
        """Route index -> its segments (in route order) that meet any of ``boxes``; routes ascending."""
        found: set[tuple[int, int]] = set()
        cells = self._cells
        for x0, y0, x1, y1 in boxes:
            for key in self._keys((x0, y0, x1, y1)):
                cell = cells.get(key)
                if not cell:
                    continue
                # same test as _seg_meets, on the stored segment box
                found.update(
                    e for e, (sx0, sy0, sx1, sy1) in cell.items() if sx0 <= x1 and x0 <= sx1 and sy0 <= y1 and y0 <= sy1
                )
        out: dict[int, list[tuple[Point, Point]]] = {}
        refs = self._refs
        for k, s in sorted(found):
            route = refs[k]
            if route is None:  # never: every indexed segment belongs to a stored route
                continue
            out.setdefault(k, []).append((route[s], route[s + 1]))
        return out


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
        self._index = _RouteIndex()
        self._memo: dict[int, tuple[list[_Box], dict[int, list[tuple[Point, Point]]]]] = {}

    def with_budget(self, length_growth: float, extra_bends: int) -> CrossingGuard:
        """Copy of this guard with a different FR-007 budget (tests and diagnostics)."""
        clone = object.__new__(CrossingGuard)
        clone.__dict__.update(self.__dict__)
        clone._budget = replace(self._budget, length_growth=length_growth, extra_bends=extra_bends)
        return clone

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
        near: dict[int, _Changed],
        theirs_cache: dict[tuple[int, int], _Par],
    ) -> dict[tuple[object, ...], float]:
        """Closest parallel distance (< gap) to each neighbour of a route in ``ids``.

        An unchanged neighbour segment is keyed by its own coordinates, so moving a route next
        to a segment it was not close to before, or closer to one it already was close to, is
        caught even if the same change frees another neighbour. Against unchanged routes only
        the region ``near[ci]`` (where route ci changed) is scanned: elsewhere nothing moved.
        Of each unchanged route only the segments within ``gap`` of a changed segment (meeting
        its padded box) are keyed: any other segment keeps the same closest distance before and
        after, so it can never fail the comparison.
        Two changed routes may meet anywhere, so such pairs are scanned in full: both move, so
        their segments cannot be keyed by coordinates; the pair gets two keys instead, its
        closest distance and (stored negated, so "may not decrease" reads the same) its number
        of close segment pairs.
        """
        limit = self._gap - _GAP_TOL
        keys: dict[tuple[object, ...], float] = {}

        for ci in sorted(ids):
            whole = _split_par(_all_segments(routes[ci]))
            for cj in sorted(ids):
                if cj > ci:
                    _scan_close(keys, limit, whole, _split_par(_all_segments(routes[cj])), ("pair", ci, cj))
            region = near.get(ci)
            if region is not None:
                self._close_to_unchanged(keys, limit, (routes[ci], ci), ids, region, theirs_cache)
        return keys

    def _close_to_unchanged(
        self,
        keys: dict[tuple[object, ...], float],
        limit: float,
        route: tuple[Sequence[Point], int],
        ids: set[int],
        region: _Changed,
        theirs_cache: dict[tuple[int, int], _Par],
    ) -> None:
        """``_close_keys`` against the unchanged routes near the changed region of one route
        (``route`` = its points and index)."""
        points, ci = route
        box, parts = region
        mine = _split_par(_segments_in(points, box))
        for cj, segs in self._segments_near(ci, parts).items():
            if cj in ids:
                continue
            key = (ci, cj)  # unchanged route: same segments before and after
            if key not in theirs_cache:
                theirs_cache[key] = _split_par(segs)
            _scan_close(keys, limit, mine, theirs_cache[key], cj)

    def _near(
        self, routes: Sequence[Sequence[Point]], changed: dict[int, list[Point]], pad: float
    ) -> dict[int, _Changed]:
        """Per changed route, the region (padded by ``pad``) of the segments it gains or loses."""
        out = {}
        for ci, new in changed.items():
            region = _changed_box(routes[ci], new, pad)
            if region is not None:
                out[ci] = region
        return out

    def _segments_near(self, ci: int, parts: list[_Box]) -> dict[int, list[tuple[Point, Point]]]:
        """``_RouteIndex.near(parts)``, computed once per changed route for the before and the
        after count of one check (``_memo`` is reset at the start of each check)."""
        hit = self._memo.get(ci)
        if hit is None or hit[0] is not parts:
            hit = (parts, self._index.near(parts))
            self._memo[ci] = hit
        return hit[1]

    def _spacing_ok(self, routes: Sequence[Sequence[Point]], changed: dict[int, list[Point]]) -> bool:
        if self._gap <= _GAP_TOL:
            return True
        self._index.sync(routes)
        self._memo = {}
        after = [changed.get(i, r) for i, r in enumerate(routes)]
        ids = set(changed)
        near = self._near(routes, changed, self._gap)
        cache: dict[tuple[int, int], _Par] = {}
        before_keys, after_keys = self._close_keys(routes, ids, near, cache), self._close_keys(after, ids, near, cache)
        return all(k in before_keys and d >= before_keys[k] - _GAP_TOL for k, d in after_keys.items())

    def _crossings_of(
        self,
        routes: Sequence[Sequence[Point]],
        ids: set[int],
        near: dict[int, _Changed],
        theirs_cache: dict[tuple[int, int], _HV],
    ) -> int:
        """Crossings that involve a route in ``ids``, counted only where they can differ.

        Against an unchanged route, only crossings inside the changed region ``near[ci]`` can
        differ before/after; between two changed routes every crossing is counted. Of each
        unchanged route, only the segments meeting one of the changed segments' own boxes are
        compared: a segment that meets none of them crosses no changed segment, and none of its
        crossings with the unchanged part of route ci can sit on a changed segment (it would
        then pass through that segment's box), so leaving it out removes the same points from
        the before and the after count.
        ``theirs_cache`` keeps the in-region segments of unchanged routes, which are the same
        in the before and after counts.
        """
        total = 0
        for ci in sorted(ids):
            for cj in sorted(ids):
                if cj > ci:
                    total += len(crossing_points(routes[ci], routes[cj]))
            region = near.get(ci)
            if region is not None:
                total += self._crossings_with_unchanged((routes[ci], ci), ids, region, theirs_cache)
        return total

    def _crossings_with_unchanged(
        self,
        route: tuple[Sequence[Point], int],
        ids: set[int],
        region: _Changed,
        theirs_cache: dict[tuple[int, int], _HV],
    ) -> int:
        """``_crossings_of`` against the unchanged routes near the changed region of one route
        (``route`` = its points and index)."""
        points, ci = route
        box, parts = region
        mine = _split_hv(_segments_in(points, box))  # once per changed route
        if not mine[0] and not mine[1]:
            return 0
        total = 0
        for cj, segs in self._segments_near(ci, parts).items():
            if cj in ids:
                continue
            key = (ci, cj)
            if key not in theirs_cache:
                theirs_cache[key] = _split_hv(segs)
            total += _crossings_in(mine, theirs_cache[key])
        return total

    def _net_crossings(self, routes: Sequence[Sequence[Point]], changed: dict[int, list[Point]]) -> int:
        self._index.sync(routes)
        self._memo = {}
        after = [changed.get(i, r) for i, r in enumerate(routes)]
        ids = set(changed)
        near = self._near(routes, changed, 0.0)
        cache: dict[tuple[int, int], _HV] = {}
        return self._crossings_of(after, ids, near, cache) - self._crossings_of(routes, ids, near, cache)


__all__ = ["CrossingGuard", "RouteSnapshot", "route_bends", "route_length"]
