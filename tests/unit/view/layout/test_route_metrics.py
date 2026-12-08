"""Feature 022 (US5): route-shape metrics — bends, length, exact collinear overlaps (T030)."""

from __future__ import annotations

from src.pyArchimate.view.layout.routing.route_metrics import route_bends, route_length, route_shape
from src.pyArchimate.view.layout.utils.geometry import Point as P

REFERENCE = [
    [P(0, 0), P(100, 0), P(100, 100), P(200, 100)],  # 2 bends, 300 px
    [P(40, 0), P(80, 0)],  # shares 40 px of the first route's first segment
]


def test_reference_view() -> None:
    assert route_shape(REFERENCE) == (2, 340.0, 1)


def test_zero_length_segments_and_collinear_points_are_not_bends() -> None:
    route = [P(0, 0), P(50, 0), P(50, 0), P(100, 0), P(100, 40)]
    assert route_bends(route) == 1
    assert route_length(route) == 140.0


def test_touching_ends_are_not_an_overlap() -> None:
    routes = [[P(0, 0), P(50, 0)], [P(50, 0), P(90, 0)]]
    assert route_shape(routes)[2] == 0


def test_empty_and_single_point_routes() -> None:
    assert route_shape([]) == (0, 0.0, 0)
    assert route_shape([[P(5, 5)]]) == (0, 0.0, 0)


def test_crossing_guard_reexports_same_functions() -> None:
    from src.pyArchimate.view.layout.routing import crossing_guard

    assert crossing_guard.route_bends is route_bends
    assert crossing_guard.route_length is route_length


def test_route_shape_ignores_repeated_points() -> None:
    assert route_shape([[P(0, 0), P(0, 0), P(30, 0), P(30, 20)]]) == (1, 50.0, 0)
