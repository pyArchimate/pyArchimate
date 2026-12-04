"""Fast paths of the crossing-reduction checks give exactly the brute-force results.

The guard, ``crossing_points`` and the close-segment scans sort segments by orientation and
use a segment grid index instead of testing every segment pair with ``segment_crossing`` /
``_seg_pair_close`` / ``_close``. Routing output must not change, so each fast path is compared
with the pairwise original on random routes that include the awkward cases: collinear and
overlapping runs, zero-length and sub-tolerance segments, diagonals and shared points.
"""

from __future__ import annotations

import random

import pytest

from src.pyArchimate.view.layout.routing.crossing_guard import (
    _GAP_TOL,
    _crossings_in,
    _RouteIndex,
    _scan_close,
    _segments_in,
    _split_hv,
    _split_par,
)
from src.pyArchimate.view.layout.routing.crossings import _crossings_by_segment, segment_crossing
from src.pyArchimate.view.layout.routing.edge_fans import _close, _close_hits, _parallel_runs
from src.pyArchimate.view.layout.routing.segment_separation import _seg_pair_close
from src.pyArchimate.view.layout.utils.geometry import Point

SEEDS = range(40)


def _route(rng: random.Random, n: int) -> list[Point]:
    """Mostly orthogonal route on a coarse grid, with jitter, zero-length and diagonal steps."""
    x, y = rng.randrange(0, 12) * 10.0, rng.randrange(0, 12) * 10.0
    pts = [Point(x, y)]
    horizontal = rng.random() < 0.5
    for _ in range(n):
        step = rng.choice([-30.0, -20.0, -10.0, 0.0, 10.0, 20.0, 30.0]) + rng.choice([0.0, 0.0, 0.3, 0.6])
        jitter = rng.choice([0.0, 0.0, 0.0, 0.2, 0.4])
        if rng.random() < 0.05:  # occasional diagonal
            x, y = x + step, y + step
        elif horizontal:
            x, y = x + step, y + jitter
        else:
            x, y = x + jitter, y + step
        pts.append(Point(x, y))
        horizontal = not horizontal
    return pts


def _segments(route: list[Point]) -> list[tuple[Point, Point]]:
    return list(zip(route, route[1:], strict=False))


@pytest.mark.parametrize("seed", SEEDS)
def test_crossings_by_segment_matches_pairwise(seed: int) -> None:
    rng = random.Random(seed)
    r1, r2 = _route(rng, 8), _route(rng, 8)
    expected: dict[tuple[float, float], tuple[int, int]] = {}
    for i in range(len(r1) - 1):
        for j in range(len(r2) - 1):
            pt = segment_crossing(r1[i], r1[i + 1], r2[j], r2[j + 1])
            if pt is not None and pt not in expected:
                expected[pt] = (i, j)
    assert _crossings_by_segment(r1, r2) == expected


@pytest.mark.parametrize("seed", SEEDS)
def test_guard_crossings_in_matches_pairwise(seed: int) -> None:
    rng = random.Random(seed)
    mine, theirs = _segments(_route(rng, 8)), _segments(_route(rng, 8))
    expected = {pt for a, b in mine for c, d in theirs if (pt := segment_crossing(a, b, c, d)) is not None}
    assert _crossings_in(_split_hv(mine), _split_hv(theirs)) == len(expected)


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("gap", [5.0, 12.0])
def test_close_hits_match_close(seed: int, gap: float) -> None:
    rng = random.Random(seed)
    a, b = _route(rng, 8), _route(rng, 8)
    expected = {
        (i, j, *hit)
        for i in range(len(a) - 1)
        for j in range(len(b) - 1)
        if (hit := _close(a[i], a[i + 1], b[j], b[j + 1], gap)) is not None
    }
    got = _close_hits(_parallel_runs(a, 0, len(a) - 1), _parallel_runs(b, 0, len(b) - 1), gap)
    assert sorted(got) == sorted(expected)


def _reference_scan(
    keys: dict[tuple[object, ...], float],
    limit: float,
    mine: list[tuple[Point, Point]],
    theirs: list[tuple[Point, Point]],
    key_of: object,
) -> None:
    """The pairwise scan the guard used before the fast path (feature 019)."""
    for c, d in theirs:
        key = key_of if isinstance(key_of, tuple) else ("seg", key_of, c.x, c.y, d.x, d.y)
        for a, b in mine:
            if _seg_pair_close(a, b, c, d, limit):
                dist = abs(a.y - c.y) if abs(a.y - b.y) < _GAP_TOL else abs(a.x - c.x)
                keys[key] = min(keys.get(key, limit), dist)
                if isinstance(key_of, tuple):
                    count_key = (*key_of, "count")
                    keys[count_key] = keys.get(count_key, 0.0) - 1.0


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("key_of", [3, ("pair", 0, 1)])
def test_scan_close_matches_pairwise(seed: int, key_of: object) -> None:
    rng = random.Random(seed)
    mine, theirs = _segments(_route(rng, 8)), _segments(_route(rng, 8))
    limit = 11.5
    expected: dict[tuple[object, ...], float] = {}
    _reference_scan(expected, limit, mine, theirs, key_of)
    got: dict[tuple[object, ...], float] = {}
    _scan_close(got, limit, _split_par(mine), _split_par(theirs), key_of)
    assert got == expected


@pytest.mark.parametrize("seed", SEEDS)
def test_route_index_matches_segments_in(seed: int) -> None:
    rng = random.Random(seed)
    routes: list[list[Point]] = [_route(rng, rng.randrange(1, 7)) for _ in range(12)]
    routes[5] = []  # an empty route is never returned
    index = _RouteIndex(cell=25.0)
    for step in range(4):
        index.sync(routes)
        for _ in range(6):
            x, y = rng.uniform(-40, 160), rng.uniform(-40, 160)
            boxes = [(x, y, x + rng.uniform(0, 60), y + rng.uniform(0, 60)) for _ in range(rng.randrange(1, 4))]
            expected = {}
            for k, r in enumerate(routes):
                segs = [s for s in _segments(r) if any(s in _segments_in(r, box) for box in boxes)]
                if segs:
                    expected[k] = segs
            got = index.near(boxes)
            assert list(got) == sorted(got)
            assert got == expected, f"step {step}"
        routes[rng.randrange(len(routes))] = _route(rng, rng.randrange(1, 7))  # replace one route


def test_crossing_point_reached_twice_keeps_first_segment_pair() -> None:
    """(50, 50) is crossed by r1 segment 0 x r2 segment 0 and by r1 segment 3 x r2 segment 3:
    the pair met first in index order, (0, 0), must win, as in the nested loop."""
    r1 = [Point(50, 0), Point(50, 100), Point(0, 100), Point(0, 50), Point(100, 50)]
    r2 = [Point(20, 50), Point(80, 50), Point(80, 20), Point(50, 20), Point(50, 80)]
    expected: dict[tuple[float, float], tuple[int, int]] = {}
    for i in range(len(r1) - 1):
        for j in range(len(r2) - 1):
            pt = segment_crossing(r1[i], r1[i + 1], r2[j], r2[j + 1])
            if pt is not None:
                expected.setdefault(pt, (i, j))
    assert expected[(50.0, 50.0)] == (0, 0)
    assert _crossings_by_segment(r1, r2) == expected


def test_tiny_segments_close_both_ways_count_once() -> None:
    """Two sub-tolerance segments pass both the horizontal and the vertical test of
    ``_seg_pair_close``; the pairwise scan counts them once (horizontal first)."""
    mine = [(Point(10, 10), Point(10.2, 10.3))]
    theirs = [(Point(10.1, 10.1), Point(10.3, 10.4))]
    for key_of in (3, ("pair", 0, 1)):
        expected: dict[tuple[object, ...], float] = {}
        _reference_scan(expected, 11.5, mine, theirs, key_of)
        got: dict[tuple[object, ...], float] = {}
        _scan_close(got, 11.5, _split_par(mine), _split_par(theirs), key_of)
        assert got == expected
