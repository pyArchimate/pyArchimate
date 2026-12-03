"""CrossingGuard: the single acceptance check for crossing-reduction changes (feature 019, T006).

Base scene: route A is a U (down to y=50, across, back up); route B is a horizontal line at
y=35 that crosses both legs of A. Raising A's bottom to y=10 removes both crossings.
"""

from __future__ import annotations

from src.pyArchimate.view.layout import RoutingConfig
from src.pyArchimate.view.layout.routing.crossing_guard import CrossingGuard, RouteSnapshot
from src.pyArchimate.view.layout.utils.geometry import Point as P
from src.pyArchimate.view.layout.utils.geometry import Rectangle

A = [P(10, 0), P(10, 50), P(90, 50), P(90, 0)]
B = [P(0, 35), P(200, 35)]
A_RAISED = [P(10, 0), P(10, 10), P(90, 10), P(90, 0)]  # 0 crossings with B


def _guard(routes: list[list[P]], obstacles: list[Rectangle] | None = None, **cfg: float) -> CrossingGuard:
    config = RoutingConfig(**cfg)  # type: ignore[arg-type]
    return CrossingGuard(RouteSnapshot.from_routes(routes), obstacles or [], {}, config)


def test_accepts_change_that_removes_two_crossings() -> None:
    routes = [A, B]
    assert _guard(routes).accept(routes, {0: A_RAISED})


def test_rejects_diagonal_segment() -> None:
    routes = [A, B]
    assert not _guard(routes).accept(routes, {0: [P(10, 0), P(90, 20), P(90, 0)]})


def test_rejects_contact_with_a_node() -> None:
    routes = [A, B]
    node = Rectangle(40, 5, 20, 10)  # A_RAISED's bottom at y=10 runs through it
    assert not _guard(routes, [node]).accept(routes, {0: A_RAISED})


def test_node_already_crossed_by_the_snapshot_route_does_not_block() -> None:
    routes = [A, B]
    group = Rectangle(0, -10, 120, 100)  # e.g. a group that A legitimately runs inside
    assert _guard(routes, [group]).accept(routes, {0: A_RAISED})


def test_rejects_new_parallel_segment_closer_than_min_gap() -> None:
    c = [P(30, -5), P(70, -5)]  # 55 px from A's bottom before the change, 15 px after
    routes = [A, B, c]
    assert not _guard(routes, min_segment_gap=20.0).accept(routes, {0: A_RAISED})


def test_rejects_new_short_post_turn_segment() -> None:
    routes = [A, B]
    short = [P(10, 0), P(10, 10), P(80, 10), P(80, 0), P(90, 0)]  # interior leg of 10 px < 40
    assert not _guard(routes, min_turn_segment=40).accept(routes, {0: short})


def test_rejects_length_growth_over_ten_percent() -> None:
    routes = [A, B]
    long_way = [P(10, 0), P(10, -100), P(90, -100), P(90, 0)]  # 280 px > 1.10 x 180 px
    assert not _guard(routes).accept(routes, {0: long_way})


def test_rejects_more_than_one_extra_bend() -> None:
    routes = [A, B]
    wiggly = [P(10, 0), P(10, 20), P(50, 20), P(50, 10), P(90, 10), P(90, 0)]  # 4 bends > 2 + 1
    assert not _guard(routes, min_turn_segment=1).accept(routes, {0: wiggly})


def test_rejects_uturn() -> None:
    routes = [A, B]
    uturn = [P(10, 0), P(10, 20), P(95, 20), P(90, 20), P(90, 0)]
    assert not _guard(routes, min_turn_segment=1).accept(routes, {0: uturn})


def test_rejects_self_crossing() -> None:
    routes = [A, B]
    loop = [P(10, 0), P(10, 20), P(60, 20), P(60, 10), P(40, 10), P(40, 25), P(90, 25), P(90, 0)]
    guard = CrossingGuard(
        RouteSnapshot.from_routes(routes), [], {}, RoutingConfig(min_turn_segment=1, min_segment_gap=0.0)
    )
    guard_budget_free = guard.with_budget(length_growth=10.0, extra_bends=10)
    assert not guard_budget_free.accept(routes, {0: loop})


def test_rejects_change_without_net_crossing_decrease() -> None:
    routes = [A, B]
    still_crossing = [P(10, 0), P(10, 60), P(90, 60), P(90, 0)]
    assert not _guard(routes).accept(routes, {0: still_crossing})


def test_rejects_endpoint_moved_to_another_edge() -> None:
    routes = [A, B]
    ends = {(0, 0): Rectangle(0, -60, 20, 50)}  # A starts below its source node's bottom edge
    guard = CrossingGuard(RouteSnapshot.from_routes(routes), [], ends, RoutingConfig())
    moved = [P(25, -30), P(30, -30), P(30, 20), P(90, 20), P(90, 0)]  # now leaves the right edge
    assert not guard.accept(routes, {0: moved})


def test_max_net_zero_accepts_crossing_neutral_change() -> None:
    routes = [A, B]
    same = [P(10, 0), P(10, 55), P(90, 55), P(90, 0)]  # still two crossings with B, within budget
    assert not _guard(routes).accept(routes, {0: same})
    assert _guard(routes).accept(routes, {0: same}, max_net=0)


def test_max_net_one_allows_a_single_extra_crossing() -> None:
    routes = [A_RAISED, B]
    down = [P(10, 0), P(10, 50), P(90, 50), P(90, 0)]  # +2 crossings
    assert not _guard(routes).accept(routes, {0: down}, max_net=1)


def test_length_budget_ignores_the_fixed_edge_stubs() -> None:
    plain = [A, B]
    stubbed = [[P(10, -100), *A, P(90, -100)], B]  # 200 px of drawn edge stubs around A
    deeper = [P(10, -100), P(10, 0), P(10, 60), P(90, 60), P(90, 0), P(90, -100)]  # A: 180 -> 200 px
    diluted = CrossingGuard(RouteSnapshot.from_routes(stubbed), [], {}, RoutingConfig())
    assert diluted.accept(stubbed, {0: deeper}, max_net=0)  # +5 % of the stubbed length
    exact = CrossingGuard(RouteSnapshot.from_routes(stubbed, plain), [], {}, RoutingConfig())
    assert not exact.accept(stubbed, {0: deeper}, max_net=0)  # +11 % of the route itself


def test_two_changed_routes_may_not_gain_close_segment_pairs() -> None:
    x, y = [P(0, 0), P(100, 0)], [P(0, 5), P(100, 5)]  # one close pair, 5 px apart
    x2 = [P(0, 0), P(50, 0), P(50, 30), P(100, 30)]
    y2 = [P(0, 10), P(40, 10), P(40, 40), P(100, 40)]  # three close pairs, each 10 px apart
    routes = [x, y]
    guard = _guard(routes, min_segment_gap=20.0, min_turn_segment=1).with_budget(10.0, 5)
    assert not guard.accept(routes, {0: x2, 1: y2}, max_net=0)
