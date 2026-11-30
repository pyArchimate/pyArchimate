"""Tests for the geometric orthogonal fallback route (feature 018, T018)."""

from __future__ import annotations

import itertools

import pytest

from src.pyArchimate.view.layout.routing.fallback import orthogonal_fallback
from src.pyArchimate.view.layout.utils.geometry import Point, Rectangle

EDGES = ("left", "right", "top", "bottom")
GAP = 20.0
OUT = 13.0

# Two nodes inside a hull: A at (100,100,120,55), B at (500,400,120,55).
NODE_A = Rectangle(100, 100, 120, 55)
NODE_B = Rectangle(500, 400, 120, 55)
HULL = Rectangle(100, 100, 520, 355)


def _anchor(node: Rectangle, edge: str, frac: float = 0.5) -> Point:
    if edge == "left":
        return Point(node.x - OUT, node.y + frac * node.height)
    if edge == "right":
        return Point(node.x + node.width + OUT, node.y + frac * node.height)
    if edge == "top":
        return Point(node.x + frac * node.width, node.y - OUT)
    return Point(node.x + frac * node.width, node.y + node.height + OUT)


def _diagonals(pts: list[Point]) -> list[int]:
    return [i for i in range(len(pts) - 1) if abs(pts[i].x - pts[i + 1].x) > 0.5 and abs(pts[i].y - pts[i + 1].y) > 0.5]


def _strictly_inside(r: Rectangle, p: Point) -> bool:
    return r.x < p.x < r.x + r.width and r.y < p.y < r.y + r.height


@pytest.mark.parametrize(("src_edge", "tgt_edge"), list(itertools.product(EDGES, EDGES)))
def test_all_edge_pairs(src_edge: str, tgt_edge: str) -> None:
    s, t = _anchor(NODE_A, src_edge), _anchor(NODE_B, tgt_edge)
    path = orthogonal_fallback(s, src_edge, t, tgt_edge, HULL, GAP)
    assert path[0] == s
    assert path[-1] == t
    assert _diagonals(path) == [], path
    inflated_inner = Rectangle(HULL.x - GAP, HULL.y - GAP, HULL.width + 2 * GAP, HULL.height + 2 * GAP)
    for p in path[1:-1]:
        assert not _strictly_inside(inflated_inner, p), f"interior point {p} inside hull corridor"
    for a, b in zip(path, path[1:], strict=False):
        assert (a.x, a.y) != (b.x, b.y), f"zero-length segment in {path}"


@pytest.mark.parametrize("edge", EDGES)
def test_same_node_side(edge: str) -> None:
    s, t = _anchor(NODE_A, edge, 0.3), _anchor(NODE_A, edge, 0.7)
    path = orthogonal_fallback(s, edge, t, edge, HULL, GAP)
    assert (path[0], path[-1]) == (s, t)
    assert _diagonals(path) == []


def test_leaves_perpendicular_to_source_edge() -> None:
    s, t = _anchor(NODE_A, "right"), _anchor(NODE_B, "left")
    path = orthogonal_fallback(s, "right", t, "left", HULL, GAP)
    assert abs(path[0].y - path[1].y) < 0.5  # first segment horizontal (perpendicular to right edge)
    assert abs(path[-2].y - path[-1].y) < 0.5  # last segment horizontal (perpendicular to left edge)


def test_unknown_edge_rejected() -> None:
    with pytest.raises(ValueError, match="edge"):
        orthogonal_fallback(Point(0, 0), "diagonal", Point(1, 1), "left", HULL, GAP)
