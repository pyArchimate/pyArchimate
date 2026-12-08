"""Route-shape metrics: bends, length and exact collinear overlaps (feature 022, US5).

``route_length`` and ``route_bends`` were defined in ``crossing_guard`` for the feature-019
change budget; they live here so the routing validation report can use them too, and
``crossing_guard`` re-exports them.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..utils.geometry import Point
from .segment_separation import detect_collinear_overlaps


def route_length(route: Sequence[Point]) -> float:
    """Manhattan length of an orthogonal route."""
    return sum(abs(q.x - p.x) + abs(q.y - p.y) for p, q in zip(route, route[1:], strict=False))


def route_bends(route: Sequence[Point]) -> int:
    """Number of direction changes (zero-length segments ignored)."""
    dirs = [(q.x - p.x == 0, q.y - p.y == 0) for p, q in zip(route, route[1:], strict=False) if p != q]
    return sum(1 for a, b in zip(dirs, dirs[1:], strict=False) if a != b)


def route_shape(routes: Sequence[Sequence[Point]]) -> tuple[int, float, int]:
    """``(bends, length, overlaps)`` of a set of routes drawn in one view.

    Bends and length are summed over the routes; overlaps counts segment pairs of different
    routes on the same line that share a positive length (``detect_collinear_overlaps``).
    """
    bends, length = 0, 0.0
    for route in routes:  # one pass per route: same results as route_bends / route_length
        prev: tuple[bool, bool] | None = None
        for p, q in zip(route, route[1:], strict=False):
            dx, dy = q.x - p.x, q.y - p.y
            if dx == 0 and dy == 0:
                continue
            length += abs(dx) + abs(dy)
            heading = (dx == 0, dy == 0)
            if prev is not None and heading != prev:
                bends += 1
            prev = heading
    overlaps = len(detect_collinear_overlaps([list(r) for r in routes]))
    return bends, length, overlaps
