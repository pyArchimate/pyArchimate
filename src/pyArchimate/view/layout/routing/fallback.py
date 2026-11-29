"""Orthogonal fallback routes for connections the corridor search cannot route (feature 018).

When A* finds no path, ``auto_route`` must still emit a strictly orthogonal route whose
endpoints stay on the precomputed spread anchors (FR-004). The fallback leaves the source
anchor perpendicular to its node edge, travels to the outer corridor that surrounds every
node (the union bounding box inflated by ``gap``), follows that corridor around to the side
facing the target edge, and enters the target anchor perpendicular to its edge.
"""

from __future__ import annotations

from ..utils.geometry import Point, Rectangle

_EDGES = ("left", "right", "top", "bottom")
_EPS = 1e-6

# Corner indices of the corridor rectangle, clockwise: 0=TL, 1=TR, 2=BR, 3=BL.
# Each side runs clockwise from its start corner to its end corner.
_SIDE_CORNERS = {"top": (0, 1), "right": (1, 2), "bottom": (2, 3), "left": (3, 0)}


def orthogonal_fallback(
    src_anchor: Point,
    src_edge: str,
    tgt_anchor: Point,
    tgt_edge: str,
    hull: Rectangle,
    gap: float,
) -> list[Point]:
    """Return an orthogonal route ``src_anchor → … → tgt_anchor`` via the outer corridor.

    Args:
        src_anchor: start point (spread anchor just outside the source node edge).
        src_edge: source node edge the anchor sits on ('left', 'right', 'top', 'bottom').
        tgt_anchor: end point (spread anchor just outside the target node edge).
        tgt_edge: target node edge the anchor sits on.
        hull: union bounding box of all nodes in the view.
        gap: distance between the hull and the corridor.

    Raises:
        ValueError: for an unknown edge name.
    """
    for edge in (src_edge, tgt_edge):
        if edge not in _EDGES:
            raise ValueError(f"orthogonal_fallback: unknown edge {edge!r} (expected one of {_EDGES})")
    corridor = Rectangle(hull.x - gap, hull.y - gap, hull.width + 2 * gap, hull.height + 2 * gap)
    corners = _corners(corridor)
    p = _exit_point(src_anchor, src_edge, corridor)
    q = _exit_point(tgt_anchor, tgt_edge, corridor)
    route = [src_anchor, p, *_perimeter_walk(p, src_edge, q, tgt_edge, corners), q, tgt_anchor]
    return _simplify(route)


def _corners(r: Rectangle) -> list[Point]:
    x0, y0, x1, y1 = r.x, r.y, r.x + r.width, r.y + r.height
    return [Point(x0, y0), Point(x1, y0), Point(x1, y1), Point(x0, y1)]


def _exit_point(anchor: Point, edge: str, corridor: Rectangle) -> Point:
    """Perpendicular projection of the anchor onto the corridor side matching its edge."""
    if edge == "left":
        return Point(corridor.x, anchor.y)
    if edge == "right":
        return Point(corridor.x + corridor.width, anchor.y)
    if edge == "top":
        return Point(anchor.x, corridor.y)
    return Point(anchor.x, corridor.y + corridor.height)


def _path_length(points: list[Point]) -> float:
    return sum(abs(a.x - b.x) + abs(a.y - b.y) for a, b in zip(points, points[1:], strict=False))


def _perimeter_walk(p: Point, p_side: str, q: Point, q_side: str, corners: list[Point]) -> list[Point]:
    """Corners visited going around the corridor from ``p`` to ``q`` (shorter direction)."""
    if p_side == q_side:
        return []
    cw: list[Point] = []
    idx = _SIDE_CORNERS[p_side][1]
    while True:
        cw.append(corners[idx])
        if idx == _SIDE_CORNERS[q_side][0]:
            break
        idx = (idx + 1) % 4
    ccw: list[Point] = []
    idx = _SIDE_CORNERS[p_side][0]
    while True:
        ccw.append(corners[idx])
        if idx == _SIDE_CORNERS[q_side][1]:
            break
        idx = (idx - 1) % 4
    return cw if _path_length([p, *cw, q]) <= _path_length([p, *ccw, q]) else ccw


def _simplify(points: list[Point]) -> list[Point]:
    """Drop consecutive duplicates and interior points collinear with both neighbours."""
    dedup: list[Point] = []
    for pt in points:
        if not dedup or abs(pt.x - dedup[-1].x) > _EPS or abs(pt.y - dedup[-1].y) > _EPS:
            dedup.append(pt)
    out: list[Point] = [dedup[0]]
    for i in range(1, len(dedup) - 1):
        a, b, c = out[-1], dedup[i], dedup[i + 1]
        collinear = (abs(a.x - b.x) < _EPS and abs(b.x - c.x) < _EPS) or (
            abs(a.y - b.y) < _EPS and abs(b.y - c.y) < _EPS
        )
        if not collinear:
            out.append(b)
    if len(dedup) > 1:
        out.append(dedup[-1])
    return out
