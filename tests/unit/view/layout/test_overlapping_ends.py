"""Feature 022: slide a route end along its node edge to undo an exact overlap at that end."""

from __future__ import annotations

from collections.abc import Sequence

from src.pyArchimate.view.layout import RoutingConfig
from src.pyArchimate.view.layout.routing.crossing_guard import CrossingGuard, RouteSnapshot
from src.pyArchimate.view.layout.routing.overlapping_ends import _clean, separate_overlapping_ends
from src.pyArchimate.view.layout.routing.segment_separation import detect_collinear_overlaps
from src.pyArchimate.view.layout.utils.geometry import Point as P
from src.pyArchimate.view.layout.utils.geometry import Rectangle

ORDER_DB = Rectangle(40, 220, 120, 55)
ORDER_MANAGER = Rectangle(220, 220, 120, 55)
DB_SERVER = Rectangle(400, 400, 120, 55)
CONFIG = RoutingConfig(min_segment_gap=10.0, corner_clearance_pct=0.2, node_clearance=0)
EDGE_RANGE = (0.2, 0.8)


def _facing_routes() -> list[list[P]]:
    """The tutorial case: both routes run along y=263 in the 60 px gap between two facing nodes."""
    to_db_server = [P(160, 263), P(173, 263), P(193, 263), P(193, 280), P(133, 280), P(133, 380), P(387, 380),
                    P(387, 412), P(400, 412)]  # fmt: skip
    from_manager = [P(220, 263), P(207, 263), P(190, 263), P(190, 242), P(160, 242)]
    return [to_db_server, from_manager]


_ENDS = {(0, 0): ORDER_DB, (0, -1): DB_SERVER, (1, 0): ORDER_MANAGER, (1, -1): ORDER_DB}


def _guard(routes: Sequence[Sequence[P]]) -> CrossingGuard:
    return CrossingGuard(RouteSnapshot.from_routes(routes), [ORDER_DB, ORDER_MANAGER, DB_SERVER], _ENDS, CONFIG)


class _Never:
    def accept(self, routes: object, changed: object, *, max_net: int = -1) -> bool:  # noqa: ARG002
        return False


def test_facing_overlap_removed_by_sliding_the_free_end() -> None:
    routes = _facing_routes()
    assert len(detect_collinear_overlaps(routes)) == 1
    out = separate_overlapping_ends(routes, _ENDS, _guard(routes), 10.0, EDGE_RANGE)
    assert detect_collinear_overlaps(out) == []
    assert out[0] == routes[0], "the end that cannot slide inside its edge range is kept"
    assert out[1] == [P(220, 242), P(207, 242), P(190, 242), P(160, 242)], "jog removed, stubs kept"


def test_no_overlap_leaves_routes_unchanged() -> None:
    routes = [[P(160, 240), P(173, 240), P(173, 300)], [P(220, 260), P(207, 260), P(207, 320)]]
    ends = {(0, 0): ORDER_DB, (1, 0): ORDER_MANAGER}
    assert separate_overlapping_ends(routes, ends, _Never(), 10.0, EDGE_RANGE) == routes


def test_guard_refusal_keeps_routes() -> None:
    routes = _facing_routes()
    assert separate_overlapping_ends(routes, _ENDS, _Never(), 10.0, EDGE_RANGE) == routes


def test_slide_stays_inside_edge_range() -> None:
    routes = _facing_routes()
    narrow = (0.45, 0.55)  # y in [244.75, 250.25]: neither 242 nor any 10 px step fits
    out = separate_overlapping_ends(routes, _ENDS, _guard(routes), 10.0, narrow)
    assert out == routes


def test_end_without_known_node_never_slides() -> None:
    routes = _facing_routes()
    out = separate_overlapping_ends(routes, {}, _guard(routes), 10.0, EDGE_RANGE)
    assert out == routes


def test_clean_drops_repeats_and_straight_interior_points_but_keeps_stubs() -> None:
    pts = [P(0, 0), P(10, 0), P(10, 0), P(20, 0), P(30, 0), P(30, 40), P(30, 50)]
    assert _clean(pts) == [P(0, 0), P(10, 0), P(30, 0), P(30, 40), P(30, 50)]


def test_each_end_tried_once_and_diagonal_segments_ignored() -> None:
    """Three routes on one line: the same end shows up in two overlaps but is tried once; a
    diagonal segment (never an overlap) is skipped when counting."""
    routes = _facing_routes()
    routes[1] = [*routes[1][:-1], P(150, 230)]  # diagonal last segment
    routes.append([P(175, 263), P(185, 263), P(185, 300)])
    out = separate_overlapping_ends(routes, _ENDS, _Never(), 10.0, EDGE_RANGE)
    assert out == routes
