"""Edge cases of small routing helpers (branches the corpus tests do not reach)."""

from __future__ import annotations

import pytest

from src.pyArchimate.view.layout import _snap_near_orthogonal_segments
from src.pyArchimate.view.layout.routing.edge_fans import strip_edge_points, with_edge_points
from src.pyArchimate.view.layout.routing.validation import orthogonal_anchor
from src.pyArchimate.view.layout.utils.geometry import Point, Rectangle

BOX = Rectangle(40, 40, 120, 55)  # Archi centre (100, 67): integer halves


@pytest.mark.parametrize(
    ("reference", "expected"),
    [
        (Point(50, 60), Point(40, 40)),  # inside, before the centre on both axes: top-left corner
        (Point(150, 80), Point(160, 95)),  # inside, after the centre on both axes: bottom-right
        (Point(100, 67), Point(100, 67)),  # exactly on the centre: stays there
        (Point(100, 50), Point(100, 40)),  # on the centre's x: only y snaps
    ],
)
def test_orthogonal_anchor_inside_snaps_per_axis(reference: Point, expected: Point) -> None:
    assert orthogonal_anchor(BOX, reference) == expected


def test_with_edge_points_leaves_an_empty_route_alone() -> None:
    routes, added = with_edge_points([[]], {})
    assert routes == [[]]
    assert added == [(False, False)]
    assert strip_edge_points(routes, added) == [[]]


def test_two_point_diagonal_is_not_snapped() -> None:
    """Both points are fixed anchors: the elbow is inserted later, not here."""
    route = [Point(0, 0), Point(100, 5)]
    assert _snap_near_orthogonal_segments(route) == route


def test_near_horizontal_last_segment_moves_the_interior_point() -> None:
    """The target anchor never moves: the point before it is snapped instead."""
    route = [Point(0, 0), Point(0, 50), Point(100, 55)]
    assert _snap_near_orthogonal_segments(route) == [Point(0, 0), Point(0, 55), Point(100, 55)]
