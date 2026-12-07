"""Shared Archi bendpoint / reference-point math (feature 021, research R-2)."""

from types import SimpleNamespace

import pytest

from src.pyArchimate.helpers.diagram import decode_bendpoint, encode_bendpoint, reference_point, round_offset
from src.pyArchimate.readers._archireader_helpers import _resolve_bp_coords
from src.pyArchimate.view.layout.utils.geometry import Point


class _Node(SimpleNamespace):
    """Duck-typed node with Archi's integer reference point."""

    @property
    def archi_reference_point(self) -> tuple[int, int]:
        return int(self.x) + int(self.w) // 2, int(self.y) + int(self.h) // 2


def _node(x: int, y: int, w: int, h: int) -> _Node:
    return _Node(x=x, y=y, w=w, h=h, cx=x + w / 2, cy=y + h / 2)


@pytest.mark.parametrize(
    ("x", "y", "w", "h", "expected"),
    [(0, 0, 120, 55, (60, 27)), (10, 20, 121, 56, (70, 48)), (5, 5, 1, 1, (5, 5))],
)
def test_reference_point_is_archi_integer_centre(x, y, w, h, expected):
    assert reference_point(_node(x, y, w, h)) == expected


def test_reference_point_falls_back_to_exact_centre():
    assert reference_point(SimpleNamespace(cx=10.5, cy=20.5)) == (10.5, 20.5)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0, 0), (0.5, 1), (-0.5, -1), (1.5, 2), (-1.5, -2), (2.4, 2), (-2.4, -2)],
)
def test_round_offset_half_away_from_zero(value, expected):
    assert round_offset(value) == expected


def test_encode_bendpoint_returns_integer_offsets():
    src, tgt = _node(0, 0, 120, 55), _node(300, 200, 121, 55)
    bp = encode_bendpoint(Point(100, 150), src, tgt)
    assert bp == {"startX": 40, "startY": 123, "endX": -260, "endY": -77}
    assert all(isinstance(v, int) for v in bp.values())


@pytest.mark.parametrize("point", [Point(100, 150), Point(0, 0), Point(361, 227), Point(-20, 400)])
def test_decode_inverts_encode_for_whole_pixels(point):
    src, tgt = _node(0, 0, 120, 55), _node(300, 200, 121, 55)
    assert decode_bendpoint(encode_bendpoint(point, src, tgt), src, tgt) == (point.x, point.y)


@pytest.mark.parametrize(
    "attrs",
    [
        {"startX": "10", "startY": "-5"},
        {"endX": "7", "endY": "8"},
        {},
        {"startX": "3"},
        {"endY": "-9"},
        {"startX": "1", "startY": "2", "endX": "3", "endY": "4"},
    ],
)
def test_decode_matches_reader_for_partial_attributes(attrs):
    src, tgt = _node(10, 10, 120, 55), _node(400, 300, 120, 55)
    assert decode_bendpoint(attrs, src, tgt) == _resolve_bp_coords(attrs, src, tgt)


def test_reference_point_of_a_connection_end_is_origin() -> None:
    """A connection drawn onto another connection: the end has no centre (archiWriter used (0, 0))."""
    connection_end = SimpleNamespace(uuid="c1")
    assert reference_point(connection_end) == (0.0, 0.0)
    source = _node(0, 0, 120, 55)
    encoded = encode_bendpoint(Point(100, 200), source, connection_end)
    assert (encoded["endX"], encoded["endY"]) == (100, 200)
    assert decode_bendpoint(encoded, source, connection_end) == (100, 200)
