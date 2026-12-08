"""Crossing metrics for routed connections (feature 019, R-6).

Counts strict perpendicular crossings between orthogonal routes, the straight-line reference
(crossings of centre-to-centre lines), double-crossing pairs and near-edge crossings, and
classifies each as avoidable or unavoidable with the enclosed-loop rule:

* double pair: the parts of both routes between two consecutive crossings X and Y form a closed
  loop; if no node other than the routes' own end nodes lies inside it, the pair is avoidable.
* near-edge crossing at shared node N: the loop runs from route A's anchor on N to the crossing
  and back along route B to its anchor on N; avoidable when no other node lies inside it.

Pure functions only: no routing, no I/O.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Literal, NamedTuple

from ..utils.geometry import Point, Rectangle

_TOL = 0.5  # px: a segment is horizontal/vertical when one delta is within this
_ROUND = 1  # decimals kept for crossing points (0.1 px)
_NEAR_SEGMENTS = 2  # near-edge: within the first/last two segments of both routes

CrossingKind = Literal["single", "double", "near_edge"]
XY = tuple[float, float]


class RouteInfo(NamedTuple):
    """One drawn connection: id, end node ids and its points (line ends included)."""

    conn_id: str
    source: str | None
    target: str | None
    points: Sequence[Point]


@dataclass(frozen=True)
class CrossingRecord:
    """Crossings between two connections that form a double pair or cross near a shared node."""

    conn_a: str
    conn_b: str
    points: tuple[XY, ...]
    kind: CrossingKind
    avoidable: bool | None


@dataclass(frozen=True)
class CrossingSummary:
    """Crossing and route-shape metrics of one view (informational; never fails a validation)."""

    total: int
    straight_line_reference: int
    excess: int
    double_pairs: int
    double_pairs_avoidable: int
    near_edge: int
    near_edge_avoidable: int
    records: tuple[CrossingRecord, ...]
    bends: int = 0  # feature 022: route-shape metrics (informational)
    length: float = 0.0
    overlaps: int = 0

    def format(self) -> str:
        """One-line human-readable summary."""
        return (
            f"crossings: total={self.total} straight-line={self.straight_line_reference} excess={self.excess}"
            f" | double pairs={self.double_pairs} (avoidable {self.double_pairs_avoidable})"
            f" | near-edge={self.near_edge} (avoidable {self.near_edge_avoidable})"
            f" | bends={self.bends} length={self.length:.0f} overlaps={self.overlaps}"
        )


EMPTY_SUMMARY = CrossingSummary(0, 0, 0, 0, 0, 0, 0, ())


# ---------------------------------------------------------------------------
# Segment-level geometry
# ---------------------------------------------------------------------------


def _is_h(a: Point, b: Point) -> bool:
    return abs(a.y - b.y) < _TOL and abs(a.x - b.x) >= _TOL


def _is_v(a: Point, b: Point) -> bool:
    return abs(a.x - b.x) < _TOL and abs(a.y - b.y) >= _TOL


def segment_crossing(a: Point, b: Point, c: Point, d: Point) -> XY | None:
    """Strict crossing point of two perpendicular axis-aligned segments, else None.

    One segment must be horizontal and the other vertical; the crossing point must lie strictly
    inside both (touching at an end point is not a crossing). Hot path: written out by hand.
    """
    ax, ay, bx, by = a.x, a.y, b.x, b.y
    cx, cy, dx, dy = c.x, c.y, d.x, d.y
    if abs(ay - by) < _TOL and abs(ax - bx) >= _TOL:  # a-b horizontal: c-d must be vertical
        if not (abs(cx - dx) < _TOL and abs(cy - dy) >= _TOL):
            return None
        hy, vx, vy0, vy1, hx0, hx1 = ay, cx, cy, dy, ax, bx
    elif abs(ax - bx) < _TOL and abs(ay - by) >= _TOL:  # a-b vertical: c-d must be horizontal
        if not (abs(cy - dy) < _TOL and abs(cx - dx) >= _TOL):
            return None
        hy, vx, vy0, vy1, hx0, hx1 = cy, ax, ay, by, cx, dx
    else:
        return None
    if hx0 > hx1:
        hx0, hx1 = hx1, hx0
    if vy0 > vy1:
        vy0, vy1 = vy1, vy0
    if hx0 < vx < hx1 and vy0 < hy < vy1:
        return (round(vx, _ROUND), round(hy, _ROUND))
    return None


def _bbox(points: Sequence[Point]) -> tuple[float, float, float, float]:
    xs, ys = [p.x for p in points], [p.y for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def _bboxes_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def _oriented(
    route: Sequence[Point],
) -> tuple[list[tuple[int, float, float, float]], list[tuple[int, float, float, float]]]:
    """Segments of ``route`` that ``segment_crossing`` accepts, as (index, coord, lo, hi).

    Horizontal: coord is the first point's y and [lo, hi] the x extent; vertical: coord is the
    first point's x and [lo, hi] the y extent. Diagonal and too-short segments are dropped.
    """
    hs: list[tuple[int, float, float, float]] = []
    vs: list[tuple[int, float, float, float]] = []
    for i in range(len(route) - 1):
        a, b = route[i], route[i + 1]
        ax, ay, bx, by = a.x, a.y, b.x, b.y
        if abs(ay - by) < _TOL and abs(ax - bx) >= _TOL:
            hs.append((i, ay, min(ax, bx), max(ax, bx)))
        elif abs(ax - bx) < _TOL and abs(ay - by) >= _TOL:
            vs.append((i, ax, min(ay, by), max(ay, by)))
    return hs, vs


def _hv_crossings(
    hs: list[tuple[int, float, float, float]], vs: list[tuple[int, float, float, float]]
) -> list[tuple[int, int, XY]]:
    """(horizontal index, vertical index, point) for each horizontal segment strictly crossing
    a vertical one."""
    hits: list[tuple[int, int, XY]] = []
    for i, hy, hx0, hx1 in hs:
        for j, vx, vy0, vy1 in vs:
            if hx0 < vx < hx1 and vy0 < hy < vy1:
                hits.append((i, j, (round(vx, _ROUND), round(hy, _ROUND))))
    return hits


def _crossings_by_segment(r1: Sequence[Point], r2: Sequence[Point]) -> dict[XY, tuple[int, int]]:
    """Crossing point -> (segment index in r1, segment index in r2); first hit wins.

    Same result as ``segment_crossing`` over every pair of segments in index order; only a
    horizontal and a vertical segment can cross, so only those pairs are compared.
    """
    h1, v1 = _oriented(r1)
    h2, v2 = _oriented(r2)
    hits = list(_hv_crossings(h1, v2))
    hits += [(i, j, pt) for j, i, pt in _hv_crossings(h2, v1)]
    # index order, as a nested loop would visit them (each (i, j) pair occurs at most once)
    hits.sort(key=lambda hit: (hit[0], hit[1]))
    out: dict[XY, tuple[int, int]] = {}
    for i, j, pt in hits:
        if pt not in out:
            out[pt] = (i, j)
    return out


def crossing_points(r1: Sequence[Point], r2: Sequence[Point]) -> list[XY]:
    """Sorted distinct points where two orthogonal routes strictly cross each other."""
    if len(r1) < 2 or len(r2) < 2 or not _bboxes_overlap(_bbox(r1), _bbox(r2)):
        return []
    return sorted(_crossings_by_segment(r1, r2))


# ---------------------------------------------------------------------------
# Straight-line reference
# ---------------------------------------------------------------------------


def _orient(a: Point, b: Point, c: Point) -> float:
    return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)


def _proper_intersection(p1: Point, p2: Point, p3: Point, p4: Point) -> bool:
    return _orient(p1, p2, p3) * _orient(p1, p2, p4) < 0 and _orient(p3, p4, p1) * _orient(p3, p4, p2) < 0


def straight_line_reference(lines: Sequence[tuple[Point, Point, str | None, str | None]]) -> int:
    """Crossings between centre-to-centre lines ``(p, q, src_id, tgt_id)`` of pairs sharing no node."""
    count = 0
    for (p1, p2, a1, a2), (p3, p4, b1, b2) in combinations(lines, 2):
        if {a1, a2} & {b1, b2}:
            continue
        count += _proper_intersection(p1, p2, p3, p4)
    return count


# ---------------------------------------------------------------------------
# Enclosed-loop rule
# ---------------------------------------------------------------------------


def _arc_position(route: Sequence[Point], seg: int, pt: XY) -> float:
    """Distance along ``route`` from its start to ``pt`` lying on segment ``seg``."""
    walked = sum(abs(route[k + 1].x - route[k].x) + abs(route[k + 1].y - route[k].y) for k in range(seg))
    return walked + abs(pt[0] - route[seg].x) + abs(pt[1] - route[seg].y)


def _sub_path(route: Sequence[Point], s0: int, p0: XY, s1: int, p1: XY) -> list[Point]:
    """Points of ``route`` from ``p0`` (on segment s0) to ``p1`` (on segment s1), in route order."""
    if (s0, _arc_position(route, s0, p0)) > (s1, _arc_position(route, s1, p1)):
        return list(reversed(_sub_path(route, s1, p1, s0, p0)))
    return [Point(*p0), *route[s0 + 1 : s1 + 1], Point(*p1)]


def _point_in_polygon(x: float, y: float, poly: Sequence[Point]) -> bool:
    """Even-odd rule; points on the boundary may go either way."""
    inside = False
    n = len(poly)
    for k in range(n):
        a, b = poly[k], poly[(k + 1) % n]
        if (a.y > y) != (b.y > y) and x < a.x + (y - a.y) * (b.x - a.x) / (b.y - a.y):
            inside = not inside
    return inside


def _edge_cuts_rect(a: Point, b: Point, r: Rectangle) -> bool:
    x0, x1, y0, y1 = min(a.x, b.x), max(a.x, b.x), min(a.y, b.y), max(a.y, b.y)
    return x0 < r.x + r.width and x1 > r.x and y0 < r.y + r.height and y1 > r.y


def loop_encloses_node(poly: Sequence[Point], rects: Sequence[Rectangle]) -> bool:
    """True if any rectangle lies inside, or is cut by, the closed orthogonal polygon ``poly``."""
    if len(poly) < 3:
        return False
    for r in rects:
        probes = ((r.x, r.y), (r.x + r.width, r.y), (r.x, r.y + r.height), (r.x + r.width, r.y + r.height))
        if _point_in_polygon(r.x + r.width / 2, r.y + r.height / 2, poly):
            return True
        if any(_point_in_polygon(px, py, poly) for px, py in probes):
            return True
        if any(_edge_cuts_rect(poly[k], poly[(k + 1) % len(poly)], r) for k in range(len(poly))):
            return True
    return False


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------


def _other_rects(boxes: dict[str, Rectangle], a: RouteInfo, b: RouteInfo) -> list[Rectangle]:
    own = {a.source, a.target, b.source, b.target}
    return [r for nid, r in sorted(boxes.items()) if nid not in own]


def _double_avoidable(a: RouteInfo, b: RouteInfo, hits: dict[XY, tuple[int, int]], rects: list[Rectangle]) -> bool:
    """Avoidable if the loop between some pair of consecutive crossings (along A) is empty."""
    ordered = sorted(hits.items(), key=lambda kv: (kv[1][0], _arc_position(a.points, kv[1][0], kv[0])))
    for (p0, (sa0, sb0)), (p1, (sa1, sb1)) in zip(ordered, ordered[1:], strict=False):
        poly = _sub_path(a.points, sa0, p0, sa1, p1) + list(reversed(_sub_path(b.points, sb0, p0, sb1, p1)))
        if not loop_encloses_node(poly, rects):
            return True
    return False


def _near_side(route: RouteInfo, node: str) -> tuple[int, int]:
    """Segment index range (lo, hi inclusive) of the two segments at ``node``'s end of ``route``."""
    n_seg = len(route.points) - 1
    if route.source == node:
        return 0, min(_NEAR_SEGMENTS, n_seg) - 1
    return max(0, n_seg - _NEAR_SEGMENTS), n_seg - 1


def _from_anchor(route: RouteInfo, node: str, seg: int, pt: XY) -> list[Point]:
    """Path from the route's anchor on ``node`` to ``pt`` (on segment ``seg``)."""
    pts = route.points
    if route.source == node:
        return _sub_path(pts, 0, (pts[0].x, pts[0].y), seg, pt)
    return list(reversed(_sub_path(pts, seg, pt, len(pts) - 2, (pts[-1].x, pts[-1].y))))


def _near_loop(a: RouteInfo, b: RouteInfo, node: str, pt: XY, sa: int, sb: int) -> list[Point]:
    """Loop A[anchor on node -> pt] + B[pt -> anchor on node] (closed along the node edge)."""
    return _from_anchor(a, node, sa, pt) + list(reversed(_from_anchor(b, node, sb, pt)))[1:]


def _near_edge_hits(
    a: RouteInfo, b: RouteInfo, hits: dict[XY, tuple[int, int]], rects: list[Rectangle]
) -> list[tuple[XY, bool]]:
    """(point, avoidable) for every crossing that lies near a node both routes attach to."""
    shared = sorted(n for n in {a.source, a.target} & {b.source, b.target} if n is not None)
    out: list[tuple[XY, bool]] = []
    for pt, (sa, sb) in sorted(hits.items()):
        for node in shared:
            (alo, ahi), (blo, bhi) = _near_side(a, node), _near_side(b, node)
            if alo <= sa <= ahi and blo <= sb <= bhi:
                out.append((pt, not loop_encloses_node(_near_loop(a, b, node, pt, sa, sb), rects)))
                break
    return out


def _pair_records(a: RouteInfo, b: RouteInfo, boxes: dict[str, Rectangle]) -> tuple[int, list[CrossingRecord]]:
    """Crossing count and the double / near-edge records of one ordered pair (a.conn_id < b.conn_id)."""
    if len(a.points) < 2 or len(b.points) < 2 or not _bboxes_overlap(_bbox(a.points), _bbox(b.points)):
        return 0, []
    hits = _crossings_by_segment(a.points, b.points)
    if not hits:
        return 0, []
    rects = _other_rects(boxes, a, b)
    records: list[CrossingRecord] = []
    if len(hits) >= 2:
        records.append(
            CrossingRecord(a.conn_id, b.conn_id, tuple(sorted(hits)), "double", _double_avoidable(a, b, hits, rects))
        )
    for pt, avoidable in _near_edge_hits(a, b, hits, rects):
        records.append(CrossingRecord(a.conn_id, b.conn_id, (pt,), "near_edge", avoidable))
    return len(hits), records


def _centre(r: Rectangle) -> Point:
    return Point(r.x + r.width / 2, r.y + r.height / 2)


def classify_crossings(routes: Sequence[RouteInfo], boxes: dict[str, Rectangle]) -> CrossingSummary:
    """Crossing metrics of a set of drawn routes, deterministic whatever the input order."""
    ordered = sorted(routes, key=lambda r: r.conn_id)
    total = 0
    records: list[CrossingRecord] = []
    for a, b in combinations(ordered, 2):
        n, recs = _pair_records(a, b, boxes)
        total += n
        records.extend(recs)
    lines = [
        (_centre(boxes[r.source]), _centre(boxes[r.target]), r.source, r.target)
        for r in ordered
        if r.source in boxes and r.target in boxes and r.source != r.target
    ]
    reference = straight_line_reference(lines)
    doubles = [r for r in records if r.kind == "double"]
    near = [r for r in records if r.kind == "near_edge"]
    return CrossingSummary(
        total=total,
        straight_line_reference=reference,
        excess=total - reference,
        double_pairs=len(doubles),
        double_pairs_avoidable=sum(1 for r in doubles if r.avoidable),
        near_edge=len(near),
        near_edge_avoidable=sum(1 for r in near if r.avoidable),
        records=tuple(records),
    )


__all__ = [
    "EMPTY_SUMMARY",
    "CrossingKind",
    "CrossingRecord",
    "CrossingSummary",
    "RouteInfo",
    "classify_crossings",
    "crossing_points",
    "loop_encloses_node",
    "segment_crossing",
    "straight_line_reference",
]
