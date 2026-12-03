"""Generalized double-crossing removal (feature 019, US2 / R-4).

Base scene: route A dips down in a U whose bottom lies 150 px below a horizontal route B, so
A's two legs cross B twice (beyond the 80 px cap of the 018 swap). Both routes keep their
first and last segment (the terminal stubs) fixed.
"""

from __future__ import annotations

from unittest.mock import MagicMock

from src.pyArchimate.view.layout import RoutingConfig
from src.pyArchimate.view.layout.routing.crossing_guard import CrossingGuard, RouteSnapshot
from src.pyArchimate.view.layout.routing.crossings import crossing_points
from src.pyArchimate.view.layout.routing.double_crossings import (
    simplified,
    tangled_pairs,
    untangle_double_crossings,
)
from src.pyArchimate.view.layout.utils.geometry import Point as P
from src.pyArchimate.view.layout.utils.geometry import Rectangle

A = [P(0, 0), P(0, 10), P(100, 10), P(100, 250), P(250, 250), P(250, 10), P(350, 10), P(350, 0)]
B = [P(40, 100), P(50, 100), P(300, 100), P(310, 100)]


def _guard(routes: list[list[P]], obstacles: list[Rectangle] | None = None) -> CrossingGuard:
    return CrossingGuard(RouteSnapshot.from_routes(routes), obstacles or [], {}, RoutingConfig(min_turn_segment=1))


def test_scene_is_a_double_crossing() -> None:
    assert len(crossing_points(A, B)) == 2
    assert tangled_pairs([A, B]) == [(0, 1)]


def test_far_apart_pair_is_untangled() -> None:
    routes = [list(A), list(B)]
    out = untangle_double_crossings(routes, {}, [], _guard(routes), 20.0)
    assert len(crossing_points(out[0], out[1])) < 2
    for old, new in zip(routes, out, strict=True):  # the end points (on the node edges) never move
        assert new[0] == old[0]
        assert new[-1] == old[-1]


def test_loop_around_a_node_is_left_alone() -> None:
    node = Rectangle(150, 150, 50, 50)  # inside the loop between the two crossings
    routes = [list(A), list(B)]
    guard = MagicMock()
    out = untangle_double_crossings(routes, {}, [node], guard, 20.0)
    assert out == routes
    guard.accept.assert_not_called()


def test_rejected_candidates_leave_routes_untouched() -> None:
    routes = [list(A), list(B)]
    refuse = MagicMock()
    refuse.accept.return_value = False
    assert untangle_double_crossings(routes, {}, [], refuse, 20.0) == routes


def test_budget_zero_does_nothing() -> None:
    routes = [list(A), list(B)]
    guard = MagicMock()
    assert untangle_double_crossings(routes, {}, [], guard, 20.0, budget=0) == routes
    guard.accept.assert_not_called()


class TestSimplified:
    def test_drops_straight_through_and_zero_length_points(self) -> None:
        route = [P(0, 0), P(0, 10), P(0, 50), P(0, 50), P(0, 100), P(80, 100), P(80, 110)]
        assert simplified(route) == [P(0, 0), P(0, 10), P(0, 100), P(80, 100), P(80, 110)]

    def test_keeps_both_stubs(self) -> None:
        route = [P(0, 0), P(0, 10), P(0, 20), P(0, 30)]  # all collinear, but too short to touch
        assert simplified(route) == route
        longer = [P(0, 0), P(0, 10), P(0, 20), P(0, 30), P(0, 40)]
        assert simplified(longer)[:2] == longer[:2]
        assert simplified(longer)[-2:] == longer[-2:]
