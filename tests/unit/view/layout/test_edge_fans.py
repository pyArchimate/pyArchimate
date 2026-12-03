"""Edge-fan ordering (R-2) and post-routing fan untangling (R-3), feature 019 (T013/T014).

Node N is the rectangle (0, 0, 100, 100); its right edge is x = 100. Routes leave it from
anchors just outside the edge (x = 110), as auto_route's waypoints do.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

from src.pyArchimate.view.layout import RoutingConfig
from src.pyArchimate.view.layout.routing.crossing_guard import CrossingGuard, RouteSnapshot
from src.pyArchimate.view.layout.routing.crossings import crossing_points
from src.pyArchimate.view.layout.routing.edge_fans import extract_edge_fans, target_order, untangle_edge_fans
from src.pyArchimate.view.layout.utils.geometry import Point as P
from src.pyArchimate.view.layout.utils.geometry import Rectangle

N = Rectangle(0, 0, 100, 100)


def _total(routes: list[list[P]]) -> int:
    return sum(len(crossing_points(a, b)) for i, a in enumerate(routes) for b in routes[i + 1 :])


def _guard(routes: list[list[P]], ends: dict[tuple[int, int], Rectangle]) -> CrossingGuard:
    return CrossingGuard(RouteSnapshot.from_routes(routes), [N], ends, RoutingConfig())


def _depth_fan() -> list[list[P]]:
    """4 routes leaving N's right edge at y=20..80, turning UP, then right to x=600.

    The anchor order matches the end order (upper anchor ends higher), but the turn depths are
    inverted (the upper route turns last), so every pair crosses twice.
    """
    ys, depths, ends_y = (20, 40, 60, 80), (180, 160, 140, 120), (-190, -160, -130, -100)
    return [[P(110, y), P(t, y), P(t, e), P(600, e)] for y, t, e in zip(ys, depths, ends_y, strict=True)]


def _src_ends(n: int) -> dict[tuple[int, int], Rectangle]:
    return {(i, 0): N for i in range(n)}


# ---------------------------------------------------------------------------
# Fan extraction and target order
# ---------------------------------------------------------------------------


class TestExtraction:
    def test_fan_members_turn_and_depth(self) -> None:
        fans = extract_edge_fans(_depth_fan(), _src_ends(4))
        assert len(fans) == 1
        fan = fans[0]
        assert fan.edge == "right"
        assert [(m.route_index, m.turn, m.turn_depth) for m in fan.members] == [
            (0, -1, 80.0),
            (1, -1, 60.0),
            (2, -1, 40.0),
            (3, -1, 20.0),
        ]

    def test_route_turning_at_its_anchor_is_a_member(self) -> None:
        routes = [[P(110, 20), P(110, -100), P(600, -100)], [P(110, 60), P(140, 60), P(140, -60), P(600, -60)]]
        fan = extract_edge_fans(routes, _src_ends(2))[0]
        assert [(m.turn_index, m.turn_depth) for m in fan.members] == [(0, 10.0), (1, 40.0)]

    def test_single_route_is_not_a_fan(self) -> None:
        assert extract_edge_fans(_depth_fan()[:1], _src_ends(1)) == []

    def test_target_order_groups_by_turn_direction(self) -> None:
        routes = [
            [P(110, 20), P(130, 20), P(130, 300), P(600, 300)],  # turns down (+)
            [P(110, 50), P(600, 50)],  # straight on (0)
            [P(110, 80), P(150, 80), P(150, -100), P(600, -100)],  # turns up (-)
        ]
        fan = extract_edge_fans(routes, _src_ends(3))[0]
        assert [m.route_index for m in target_order(fan)] == [2, 1, 0]


# ---------------------------------------------------------------------------
# Untangling
# ---------------------------------------------------------------------------


class TestUntangle:
    def test_user_example_depth_swap_removes_all_crossings(self) -> None:
        routes = _depth_fan()
        assert _total(routes) == 12
        out = untangle_edge_fans(routes, _src_ends(4), _guard(routes, _src_ends(4)))
        assert _total(out) == 0
        # anchors and far ends never move; the corridor order is reversed
        assert [r[0] for r in out] == [r[0] for r in routes]
        assert [r[-1] for r in out] == [r[-1] for r in routes]
        assert [r[1].x for r in out] == [120, 140, 160, 180]

    def test_mixed_directions_swap_anchors(self) -> None:
        routes = [
            [P(110, 20), P(130, 20), P(130, 300), P(600, 300)],  # upper anchor turns down
            [P(110, 80), P(150, 80), P(150, -100), P(600, -100)],  # lower anchor turns up
        ]
        assert _total(routes) == 1
        out = untangle_edge_fans(routes, _src_ends(2), _guard(routes, _src_ends(2)))
        assert _total(out) == 0
        assert sorted(r[0].y for r in out) == [20, 80]  # same anchor slots, exchanged
        assert out[1][0].y == 20

    def test_fan_in_is_untangled_the_same_way(self) -> None:
        routes = [list(reversed(r)) for r in _depth_fan()]
        ends = {(i, -1): N for i in range(4)}
        out = untangle_edge_fans(routes, ends, _guard(routes, ends))
        assert _total(out) == 0
        assert [r[-1] for r in out] == [r[-1] for r in routes]

    def test_rejected_fan_is_left_untouched(self) -> None:
        routes = _depth_fan()
        refuse = MagicMock()
        refuse.accept.return_value = False
        out = untangle_edge_fans(routes, _src_ends(4), refuse)
        assert out == routes

    def test_nested_fan_is_not_changed(self) -> None:
        routes = [
            [P(110, y), P(t, y), P(t, e), P(600, e)] for y, t, e in zip((20, 40), (120, 140), (-190, -160), strict=True)
        ]
        guard = MagicMock()
        out = untangle_edge_fans(routes, _src_ends(2), guard)
        assert out == routes
        guard.accept.assert_not_called()


# ---------------------------------------------------------------------------
# R-2: pre-routing anchor order
# ---------------------------------------------------------------------------


def _node(uuid: str, x: float, y: float, w: float = 20, h: float = 20) -> Any:
    n = MagicMock()
    n.uuid, n.x, n.y, n.w, n.h = uuid, x, y, w, h
    n.cx, n.cy = x + w / 2, y + h / 2
    return n


def _conn(uuid: str, src: str, tgt: str) -> Any:
    c = MagicMock()
    c.uuid, c._source, c._target = uuid, src, tgt
    return c


class TestAnchorOrder:
    NODES = {
        "N": _node("N", 0, 0, 100, 100),
        "low": _node("low", 400, 300),
        "high": _node("high", 400, -200),
        "mid": _node("mid", 400, 40),
    }
    CONNS = [_conn("c-low", "N", "low"), _conn("c-high", "N", "high"), _conn("c-mid", "N", "mid")]

    def _anchor_ys(self, reduce: bool) -> dict[str, float]:
        from src.pyArchimate.view.layout import _precompute_spread_anchors

        anchors = _precompute_spread_anchors(self.CONNS, self.NODES, RoutingConfig(reduce_crossings=reduce))
        return {c.uuid: anchors[(c.uuid, "src")].y for c in self.CONNS}

    def test_sorted_by_far_node_position(self) -> None:
        ys = self._anchor_ys(reduce=True)
        assert ys["c-high"] < ys["c-mid"] < ys["c-low"]

    def test_target_side_is_sorted_too(self) -> None:
        from src.pyArchimate.view.layout import _precompute_spread_anchors

        conns = [_conn("c-low", "low", "N"), _conn("c-high", "high", "N"), _conn("c-mid", "mid", "N")]
        anchors = _precompute_spread_anchors(conns, self.NODES, RoutingConfig())
        ys = {c.uuid: anchors[(c.uuid, "tgt")].y for c in conns}
        assert ys["c-high"] < ys["c-mid"] < ys["c-low"]

    def test_switch_off_keeps_connection_order(self) -> None:
        ys = self._anchor_ys(reduce=False)
        assert ys["c-low"] < ys["c-high"] < ys["c-mid"]

    def test_ties_broken_by_distance_then_uuid(self) -> None:
        from src.pyArchimate.view.layout import _precompute_spread_anchors

        nodes = {"N": self.NODES["N"], "near": _node("near", 200, 40), "far": _node("far", 600, 40)}
        conns = [_conn("b", "N", "far"), _conn("a", "N", "near")]
        anchors = _precompute_spread_anchors(conns, nodes, RoutingConfig())
        assert anchors[("a", "src")].y < anchors[("b", "src")].y


# ---------------------------------------------------------------------------
# Edge stubs and close-segment separation
# ---------------------------------------------------------------------------


class TestEdgeStubs:
    def test_adds_and_strips_the_drawn_edge_point(self) -> None:
        from src.pyArchimate.view.layout.routing.edge_fans import strip_edge_points, with_edge_points

        routes = [[P(110, 20), P(300, 20)]]
        extended, added = with_edge_points(routes, {(0, 0): N})
        assert extended == [[P(100, 20), P(110, 20), P(300, 20)]]
        assert added == [(True, False)]
        assert strip_edge_points(extended, added) == routes

    def test_route_already_on_the_edge_is_not_extended(self) -> None:
        from src.pyArchimate.view.layout.routing.edge_fans import with_edge_points

        routes = [[P(100, 20), P(300, 20)]]
        extended, added = with_edge_points(routes, {(0, 0): N})
        assert extended == routes
        assert added == [(False, False)]

    def test_route_along_the_edge_line_is_not_a_fan_member(self) -> None:
        routes = [
            [P(100, 20), P(100, 300), P(600, 300)],  # runs down the edge line itself
            [P(110, 60), P(140, 60), P(140, -60), P(600, -60)],
        ]
        assert extract_edge_fans(routes, _src_ends(2)) == []


class TestSeparateCloseSegments:
    @staticmethod
    def _routes() -> list[list[P]]:
        # two U-ish routes whose middle horizontal runs share y=200 over x=300..400
        return [
            [P(200, 0), P(200, 100), P(250, 100), P(250, 200), P(400, 200), P(400, 300), P(400, 500)],
            [P(600, 0), P(600, 100), P(550, 100), P(550, 200), P(300, 200), P(300, 300), P(300, 500)],
        ]

    def test_exact_overlap_is_moved_to_full_gap(self) -> None:
        from src.pyArchimate.view.layout.routing.edge_fans import _close_pairs, separate_close_segments

        routes = self._routes()
        assert _close_pairs(routes, 19.5)
        guard = CrossingGuard(RouteSnapshot.from_routes(routes), [], {}, RoutingConfig(min_turn_segment=1))
        out = separate_close_segments(routes, guard, 20.0)
        assert _close_pairs(out, 19.5) == []
        assert [r[0] for r in out] == [r[0] for r in routes]  # ends never move
        assert [r[-1] for r in out] == [r[-1] for r in routes]

    def test_nothing_moves_when_the_guard_refuses(self) -> None:
        from src.pyArchimate.view.layout.routing.edge_fans import separate_close_segments

        routes = self._routes()
        refuse = MagicMock()
        refuse.accept.return_value = False
        assert separate_close_segments(routes, refuse, 20.0) == routes


class TestLonePairAlignment:
    """A connection alone on two facing edges gets one straight segment (no few-px jog)."""

    def _anchors(self, tgt_y: float, reduce: bool = True, tgt_x: float = 400) -> tuple[Any, Any]:
        from src.pyArchimate.view.layout import _precompute_spread_anchors

        nodes = {"A": _node("A", 0, 0, 200, 80), "B": _node("B", tgt_x, tgt_y, 160, 76)}
        anchors = _precompute_spread_anchors([_conn("c", "A", "B")], nodes, RoutingConfig(reduce_crossings=reduce))
        return anchors[("c", "src")], anchors[("c", "tgt")]

    def test_offset_centres_share_one_coordinate(self) -> None:
        src, tgt = self._anchors(tgt_y=0)  # centres at y=40 and y=38
        assert src.y == tgt.y
        assert src.y == float(round(src.y))  # whole pixel

    def test_off_switch_keeps_edge_centres(self) -> None:
        src, tgt = self._anchors(tgt_y=0, reduce=False)
        assert (src.y, tgt.y) == (40.0, 38.0)

    def test_edges_without_overlap_keep_their_own_anchors(self) -> None:
        src, tgt = self._anchors(tgt_y=300)  # B is entirely below A's usable edge range
        assert src.y != tgt.y

    def test_nodes_too_close_for_a_straight_run_keep_their_anchors(self) -> None:
        src, tgt = self._anchors(tgt_y=0, tgt_x=250)  # 50 px gap: the anchors pass each other
        assert src.x > tgt.x
        assert (src.y, tgt.y) == (40.0, 38.0)
