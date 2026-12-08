"""Crossing metrics and the enclosed-loop avoidability rule (feature 019, T005)."""

from __future__ import annotations

from src.pyArchimate.view.layout.routing.crossings import (
    CrossingSummary,
    RouteInfo,
    classify_crossings,
    crossing_points,
    straight_line_reference,
)
from src.pyArchimate.view.layout.utils.geometry import Point as P
from src.pyArchimate.view.layout.utils.geometry import Rectangle


def _far_boxes(*ids: str) -> dict[str, Rectangle]:
    """End nodes placed far away from every test route, so they never enclose anything."""
    return {nid: Rectangle(5000.0 + 200 * i, 5000.0, 50.0, 50.0) for i, nid in enumerate(ids)}


# ---------------------------------------------------------------------------
# crossing_points
# ---------------------------------------------------------------------------


class TestCrossingPoints:
    def test_perpendicular_crossing(self) -> None:
        assert crossing_points([P(0, 10), P(20, 10)], [P(10, 0), P(10, 20)]) == [(10.0, 10.0)]

    def test_touching_endpoint_is_not_a_crossing(self) -> None:
        assert crossing_points([P(0, 10), P(20, 10)], [P(20, 0), P(20, 20)]) == []

    def test_t_junction_is_not_a_crossing(self) -> None:
        assert crossing_points([P(0, 10), P(20, 10)], [P(10, 10), P(10, 20)]) == []

    def test_collinear_overlap_is_not_a_crossing(self) -> None:
        assert crossing_points([P(0, 10), P(20, 10)], [P(5, 10), P(30, 10)]) == []

    def test_points_are_sorted_and_distinct(self) -> None:
        a = [P(0, 50), P(100, 50)]
        b = [P(80, 0), P(80, 100), P(20, 100), P(20, 0)]
        assert crossing_points(a, b) == [(20.0, 50.0), (80.0, 50.0)]


# ---------------------------------------------------------------------------
# straight_line_reference
# ---------------------------------------------------------------------------


class TestStraightLineReference:
    def test_crossing_lines_without_shared_node(self) -> None:
        lines = [(P(0, 0), P(100, 100), "a", "b"), (P(0, 100), P(100, 0), "c", "d")]
        assert straight_line_reference(lines) == 1

    def test_shared_node_is_ignored(self) -> None:
        lines = [(P(0, 0), P(100, 100), "a", "b"), (P(0, 100), P(100, 0), "a", "d")]
        assert straight_line_reference(lines) == 0

    def test_collinear_lines_do_not_count(self) -> None:
        lines = [(P(0, 0), P(100, 0), "a", "b"), (P(50, 0), P(150, 0), "c", "d")]
        assert straight_line_reference(lines) == 0


# ---------------------------------------------------------------------------
# classify_crossings: double pairs
# ---------------------------------------------------------------------------


def _double_on_different_segments() -> list[RouteInfo]:
    # A: H(y=30) then V(x=50); B: V(x=30) then H(y=60). Crossings (30,30) and (50,60) lie on
    # different segments of both routes.
    return [
        RouteInfo("A", "a1", "a2", (P(0, 30), P(50, 30), P(50, 100))),
        RouteInfo("B", "b1", "b2", (P(30, 0), P(30, 60), P(100, 60))),
    ]


class TestDoubleCrossings:
    def test_double_pair_on_different_segments_is_avoidable(self) -> None:
        s = classify_crossings(_double_on_different_segments(), _far_boxes("a1", "a2", "b1", "b2"))
        assert (s.total, s.double_pairs, s.double_pairs_avoidable) == (2, 1, 1)
        rec = s.records[0]
        assert (rec.conn_a, rec.conn_b, rec.kind, rec.avoidable) == ("A", "B", "double", True)
        assert rec.points == ((30.0, 30.0), (50.0, 60.0))

    def test_double_pair_looping_around_a_node_is_unavoidable(self) -> None:
        routes = [
            RouteInfo("A", "a1", "a2", (P(0, 50), P(100, 50))),
            RouteInfo("B", "b1", "b2", (P(20, 0), P(20, 100), P(80, 100), P(80, 0))),
        ]
        boxes = _far_boxes("a1", "a2", "b1", "b2") | {"x": Rectangle(40, 70, 10, 10)}
        s = classify_crossings(routes, boxes)
        assert (s.double_pairs, s.double_pairs_avoidable) == (1, 0)
        assert s.records[0].avoidable is False

    def test_own_end_nodes_never_make_a_loop_unavoidable(self) -> None:
        routes = [
            RouteInfo("A", "a1", "a2", (P(0, 50), P(100, 50))),
            RouteInfo("B", "b1", "b2", (P(20, 0), P(20, 100), P(80, 100), P(80, 0))),
        ]
        boxes = _far_boxes("a1", "a2", "b2") | {"b1": Rectangle(40, 70, 10, 10)}
        assert classify_crossings(routes, boxes).double_pairs_avoidable == 1


# ---------------------------------------------------------------------------
# classify_crossings: near-edge fans
# ---------------------------------------------------------------------------


def _fan(turns: list[float]) -> list[RouteInfo]:
    """4 routes leaving the right edge of node N (0,0,100,100) at y=20..80, turning up at x=turns[i]."""
    return [
        RouteInfo(f"c{i}", "N", f"t{i}", (P(100, y), P(t, y), P(t, -100)))
        for i, (y, t) in enumerate(zip((20.0, 40.0, 60.0, 80.0), turns, strict=True))
    ]


class TestNearEdgeCrossings:
    BOXES = {"N": Rectangle(0, 0, 100, 100)} | _far_boxes("t0", "t1", "t2", "t3")

    def test_wrongly_ordered_fan_has_six_avoidable_near_edge_crossings(self) -> None:
        s = classify_crossings(_fan([180, 160, 140, 120]), self.BOXES)
        assert (s.total, s.near_edge, s.near_edge_avoidable) == (6, 6, 6)
        assert s.double_pairs == 0

    def test_nested_fan_has_no_crossing(self) -> None:
        s = classify_crossings(_fan([120, 140, 160, 180]), self.BOXES)
        assert (s.total, s.near_edge) == (0, 0)

    def test_node_inside_the_loop_makes_near_edge_crossing_unavoidable(self) -> None:
        routes = [
            RouteInfo("i", "N", "ti", (P(100, 20), P(200, 20), P(200, -100))),
            RouteInfo("j", "N", "tj", (P(100, 80), P(180, 80), P(180, -100))),
        ]
        boxes = {"N": Rectangle(0, 0, 100, 100), "x": Rectangle(120, 45, 10, 10)} | _far_boxes("ti", "tj")
        s = classify_crossings(routes, boxes)
        assert (s.near_edge, s.near_edge_avoidable) == (1, 0)


# ---------------------------------------------------------------------------
# CrossingSummary invariants
# ---------------------------------------------------------------------------


class TestSummaryInvariants:
    def test_excess_and_bounds(self) -> None:
        s = classify_crossings(_fan([180, 160, 140, 120]), TestNearEdgeCrossings.BOXES)
        assert isinstance(s, CrossingSummary)
        assert s.excess == s.total - s.straight_line_reference
        assert 0 <= s.double_pairs_avoidable <= s.double_pairs
        assert 0 <= s.near_edge_avoidable <= s.near_edge

    def test_records_are_deterministic(self) -> None:
        routes = _fan([180, 160, 140, 120])
        a = classify_crossings(routes, TestNearEdgeCrossings.BOXES)
        b = classify_crossings(list(reversed(routes)), TestNearEdgeCrossings.BOXES)
        assert a == b
        assert [(r.conn_a, r.conn_b) for r in a.records] == sorted((r.conn_a, r.conn_b) for r in a.records)

    def test_empty_input(self) -> None:
        s = classify_crossings([], {})
        assert (s.total, s.straight_line_reference, s.excess, s.records) == (0, 0, 0, ())


# ---------------------------------------------------------------------------
# Feature 022 (US5): route-shape fields on CrossingSummary (T031)
# ---------------------------------------------------------------------------


def test_summary_positional_construction_keeps_defaults() -> None:
    from src.pyArchimate.view.layout.routing.crossings import CrossingSummary

    s = CrossingSummary(0, 0, 0, 0, 0, 0, 0, ())
    assert (s.bends, s.length, s.overlaps) == (0, 0.0, 0)


def test_summary_format_ends_with_route_shape() -> None:
    from src.pyArchimate.view.layout.routing.crossings import CrossingSummary

    s = CrossingSummary(3, 1, 2, 0, 0, 0, 0, (), bends=7, length=1234.6, overlaps=2)
    assert s.format().endswith("| bends=7 length=1235 overlaps=2")


def test_sum_summaries_adds_route_shape() -> None:
    from src.pyArchimate.view.layout.routing.crossings import CrossingSummary
    from src.pyArchimate.view.layout.routing.validation import _sum_summaries

    a = CrossingSummary(1, 1, 0, 0, 0, 0, 0, (), bends=2, length=100.0, overlaps=1)
    b = CrossingSummary(2, 1, 1, 0, 0, 0, 0, (), bends=3, length=50.5, overlaps=0)
    total = _sum_summaries([a, b])
    assert (total.bends, total.length, total.overlaps) == (5, 150.5, 1)
