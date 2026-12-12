"""Generalized double-crossing removal (feature 019, US2 / R-4).

Base scene: route A dips down in a U whose bottom lies 150 px below a horizontal route B, so
A's two legs cross B twice (beyond the 80 px cap of the 018 swap). Both routes keep their
first and last segment (the terminal stubs) fixed.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from src.pyArchimate.view.layout import RoutingConfig
from src.pyArchimate.view.layout.routing import double_crossings as _dc_module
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


_B_NO_INTERIOR = [P(40, 100), P(300, 100), P(310, 100)]  # 3 points: no interior segment to swap/shift onto


def _padded(n: int) -> list[list[P]]:
    """Route ``A``'s double-crossing scene against a 3-point ``B``, with ``n`` extra bends on
    A's top segment (regression for #237).

    ``B`` has only its two terminal segments (``_interior`` is empty), so no swap candidate can
    touch it, and a shift only ever moves a segment of ``A`` — never ``B`` — so it can only add
    crossings to the pair, not remove the two the dip legs already make. No candidate that
    involves only a bend can therefore ever pass ``_untangle_pair``'s cheap crossing-count
    prefilter, however many bends there are.
    """
    bends: list[P] = []
    x, y = 100.0, 250.0
    for _ in range(n):
        y = 255.0 if y == 250.0 else 250.0
        bends.append(P(x, y))
        x += 1.0
        bends.append(P(x, y))
    return [[*A[:4], *bends, *A[4:]], list(_B_NO_INTERIOR)]


def test_many_harmless_bends_do_not_blow_up_the_work_budget() -> None:
    """Regression for #237: a route with many bends that no single candidate move can use to
    reduce *this pair's* crossings must not force ``_untangle_pair`` to scan every one of them.

    Before the fix, neither the number of candidates scanned nor their (route-length-dependent)
    individual cost was bounded unless a candidate passed the cheap crossing-count prefilter —
    this is the unbounded scan behind the reported hang (stack trace landing in ``crossings.py``'s
    ``crossing_points``/``_bbox``, called from this same prefilter). The guard is a mock that
    always refuses, isolating the scanning cost from the guard's own (separately bounded)
    per-call cost.

    Asserts on the number of ``crossing_points`` calls rather than wall-clock time: measured
    directly, pre-fix this scales with the bend count (23 -> 815 -> 8 015 -> 40 015 calls for
    0 -> 100 -> 1 000 -> 5 000 bends); post-fix it stays bounded (23 -> 815 -> 53 -> 53). A
    timing assertion would be noisy under the project's parallel (``-n auto``) test run.
    """
    refuse = MagicMock()
    refuse.accept.return_value = False
    routes = _padded(5_000)
    counting = MagicMock(side_effect=crossing_points)
    with patch.object(_dc_module, "crossing_points", counting):
        out = untangle_double_crossings(routes, {}, [], refuse, 20.0, budget=20)
    assert counting.call_count < 1000, f"{counting.call_count} crossing_points calls: the prefilter scan is not bounded"
    assert out == routes  # nothing accepted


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
