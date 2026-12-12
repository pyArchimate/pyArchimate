"""Routing validation: verify connections are orthogonal and attach inside an edge range.

Feature 018. ``validate_routing`` accepts an in-memory View or a path to an
``.archimate``, ``.xml`` (Open Group exchange) or ``.svg`` file and reports, per
connection, diagonal segments and endpoints that fall outside the allowed
fraction of the attached node edge.

Two anchor models are supported for model files (which store only bendpoints):

* ``projection`` — the endpoint is the perpendicular drop of the adjacent
  bendpoint onto the facing node edge (what the SVG exporter draws).
* ``orthogonal`` — Archi's default ``OrthogonalAnchor`` (preference ``orthogonalAnchor``,
  default on): perpendicular projection when the adjacent bendpoint lies outside the node
  within its span, the nearest corner when it is diagonal, and an edge/corner snap when it
  is on the left/top border or inside the node (draw2d boxes include left/top, exclude
  right/bottom). This is what Archi renders out of the box.
* ``chopbox`` — draw2d ``ChopboxAnchor`` (Archi with orthogonal anchors switched off): the
  ray from the node centre towards the adjacent bendpoint, clipped at the border.

Layer rule: this module must not import pyArchimate readers/writers; files are
parsed directly with lxml/zipfile.
"""

from __future__ import annotations

import dataclasses
import math
import os
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from lxml import etree

from ..core import RoutingConfig
from ..utils.geometry import Point, Rectangle
from .crossings import EMPTY_SUMMARY, CrossingRecord, CrossingSummary, RouteInfo, classify_crossings
from .route_metrics import route_shape

MIN_EDGE_FRACTION = 0.05
ORTHO_TOL = 0.5
EDGE_TOL = 1.0
SVG_MARKER_LEN = 8.0
BENDPOINT_CONSISTENCY_TOL = 1.01

AnchorModel = Literal["projection", "orthogonal", "chopbox"]
Edge = Literal["left", "right", "top", "bottom"]
ViolationKind = Literal[
    "diagonal",
    "edge_fraction",
    "off_edge",
    "bendpoint_inside_node",
    "unroutable",
    "inconsistent_bendpoint",
    "uturn",
    "self_crossing",
    "hairpin",
]

_XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
_SVG_NS = "{http://www.w3.org/2000/svg}"
_SUPPORTED = (".archimate", ".xml", ".svg")


# ---------------------------------------------------------------------------
# Report dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EdgeHit:
    """Where a connection endpoint touches a node edge."""

    node_name: str
    edge: Edge
    fraction: float


@dataclass(frozen=True)
class Violation:
    """A single rule violation on a connection."""

    kind: ViolationKind
    segment_index: int | None
    role: Literal["start", "end"] | None
    detail: str


@dataclass(frozen=True)
class ConnectionReport:
    """Validation result for one connection."""

    conn_id: str
    view: str
    source: str
    target: str
    points: tuple[Point, ...]
    start: EdgeHit | None
    end: EdgeHit | None
    violations: tuple[Violation, ...]

    @property
    def ok(self) -> bool:
        """True when the connection has no violations."""
        return not self.violations


@dataclass(frozen=True)
class RoutingReport:
    """Validation result for all connections of one target."""

    source_kind: Literal["view", "archimate", "xml", "svg"]
    anchor_model: AnchorModel
    connections: tuple[ConnectionReport, ...]
    crossings: CrossingSummary | None = None  # feature 019; informational, ignored by ok/passed/failed

    @property
    def passed(self) -> int:
        """Number of connections without violations."""
        return sum(1 for c in self.connections if c.ok)

    @property
    def failed(self) -> int:
        """Number of connections with at least one violation."""
        return len(self.connections) - self.passed

    @property
    def ok(self) -> bool:
        """True when every connection passed."""
        return self.failed == 0

    def format(self) -> str:
        """Human-readable per-connection report (failures only, plus a summary)."""
        lines = [f"=== {self.source_kind} ({self.anchor_model}) ==="]
        for c in self.connections:
            if c.ok:
                continue
            lines.append(f"  FAIL [{c.view}] {c.source} -> {c.target} ({len(c.points)} pts)")
            lines.extend(f"       - {v.kind}: {v.detail}" for v in c.violations)
        lines.append(f"  -> {self.passed}/{len(self.connections)} pass")
        if self.crossings is not None:
            lines.append(f"  {self.crossings.format()}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------


def _fmt(p: Point) -> str:
    return f"({p.x:.1f},{p.y:.1f})"


def _center(box: Rectangle) -> Point:
    return Point(box.x + box.width / 2, box.y + box.height / 2)


def edge_hit(box: Rectangle, p: Point, tol: float = EDGE_TOL) -> tuple[Edge, float] | None:
    """Return ``(edge, fraction)`` if ``p`` lies on an edge of ``box`` (within ``tol``)."""
    x0, y0, x1, y1 = box.x, box.y, box.x + box.width, box.y + box.height
    in_y = y0 - tol <= p.y <= y1 + tol
    in_x = x0 - tol <= p.x <= x1 + tol
    candidates: list[tuple[float, Edge, float]] = []
    if in_y and abs(p.x - x0) <= tol:
        candidates.append((abs(p.x - x0), "left", (p.y - y0) / box.height))
    if in_y and abs(p.x - x1) <= tol:
        candidates.append((abs(p.x - x1), "right", (p.y - y0) / box.height))
    if in_x and abs(p.y - y0) <= tol:
        candidates.append((abs(p.y - y0), "top", (p.x - x0) / box.width))
    if in_x and abs(p.y - y1) <= tol:
        candidates.append((abs(p.y - y1), "bottom", (p.x - x0) / box.width))
    if not candidates:
        return None
    _, edge, frac = min(candidates, key=lambda c: c[0])
    return edge, frac


def archi_center(box: Rectangle) -> Point:
    """Archi/draw2d ``Rectangle.getCenter()``: integer division of width and height."""
    return Point(int(box.x) + int(box.width) // 2, int(box.y) + int(box.height) // 2)


def _orthogonal_position(v: float, lo: float, hi: float) -> int:
    """-1 before ``lo``, 0 within ``[lo, hi)``, +1 at/after ``hi`` (draw2d half-open boxes)."""
    if v < lo:
        return -1
    return 0 if v < hi else 1


def orthogonal_anchor(box: Rectangle, reference: Point) -> Point:
    """Archi ``OrthogonalAnchor.getLocation`` for a plain rectangle (no rounded corners).

    Ported from com.archimatetool.editor.diagram.editparts.OrthogonalAnchor (Archi master).
    """
    x0, y0 = float(box.x), float(box.y)
    x1, y1 = x0 + float(box.width), y0 + float(box.height)
    px = _orthogonal_position(reference.x, x0, x1)
    py = _orthogonal_position(reference.y, y0, y1)
    if px == 0 and py != 0:  # above/below within the x-range: vertical projection
        return Point(reference.x, _side(py, y0, y1))
    if py == 0 and px != 0:  # left/right within the y-range: horizontal projection
        return Point(_side(px, x0, x1), reference.y)
    if px != 0 and py != 0:  # diagonal: nearest corner
        return Point(_side(px, x0, x1), _side(py, y0, y1))
    c = archi_center(box)  # inside (or on the left/top border): edge/corner snap
    return Point(_snap(reference.x, c.x, x0, x1), _snap(reference.y, c.y, y0, y1))


def _side(position: int, lo: float, hi: float) -> float:
    """``lo`` for a position before the box (-1), else ``hi``."""
    return lo if position < 0 else hi


def _snap(v: float, centre: float, lo: float, hi: float) -> float:
    """``lo`` before the centre, ``hi`` after it, the centre itself when equal."""
    if v < centre:
        return lo
    return hi if v > centre else centre


def chopbox_anchor(box: Rectangle, toward: Point) -> Point:
    """Archi/GEF ChopboxAnchor: intersect the ray centre→``toward`` with the box border."""
    c = _center(box)
    dx, dy = toward.x - c.x, toward.y - c.y
    if dx == 0 and dy == 0:
        return c
    tx = (box.width / 2) / abs(dx) if dx else math.inf
    ty = (box.height / 2) / abs(dy) if dy else math.inf
    t = min(tx, ty)
    return Point(c.x + dx * t, c.y + dy * t)


def projection_anchor(box: Rectangle, neighbour: Point) -> Point | None:
    """Perpendicular drop of ``neighbour`` onto the facing edge of ``box`` (None if diagonal)."""
    x0, y0, x1, y1 = box.x, box.y, box.x + box.width, box.y + box.height
    x, y = neighbour.x, neighbour.y
    if y0 <= y <= y1:
        if x <= x0:
            return Point(x0, y)
        if x >= x1:
            return Point(x1, y)
    if x0 <= x <= x1:
        if y <= y0:
            return Point(x, y0)
        if y >= y1:
            return Point(x, y1)
    return None


def diagonal_segments(points: list[Point] | tuple[Point, ...], tol: float = ORTHO_TOL) -> list[int]:
    """Indices ``i`` of segments ``points[i]→points[i+1]`` that are neither horizontal nor vertical."""
    return [
        i
        for i in range(len(points) - 1)
        if abs(points[i].x - points[i + 1].x) > tol and abs(points[i].y - points[i + 1].y) > tol
    ]


def uturn_points(points: list[Point] | tuple[Point, ...], tol: float = ORTHO_TOL) -> list[int]:
    """Indices ``i`` where ``points[i-1] → points[i] → points[i+1]`` doubles back on one line."""
    out = []
    for i in range(1, len(points) - 1):
        a, b, c = points[i - 1], points[i], points[i + 1]
        same_x = abs(a.x - b.x) <= tol and abs(b.x - c.x) <= tol
        same_y = abs(a.y - b.y) <= tol and abs(b.y - c.y) <= tol
        if not (same_x or same_y):
            continue
        d1 = (b.y - a.y) if same_x else (b.x - a.x)
        d2 = (c.y - b.y) if same_x else (c.x - b.x)
        if abs(d1) > tol and abs(d2) > tol and d1 * d2 < 0:
            out.append(i)
    return out


def self_crossing_points(points: list[Point] | tuple[Point, ...]) -> list[tuple[int, int]]:
    """Pairs (i, j) of non-adjacent segments of ONE route that strictly cross (a loop)."""
    from .segment_separation import _seg_cross

    out = []
    for i in range(len(points) - 1):
        for j in range(i + 2, len(points) - 1):
            if _seg_cross(points[i], points[i + 1], points[j], points[j + 1]) is not None:
                out.append((i, j))
    return out


def hairpin_points(points: list[Point] | tuple[Point, ...], min_gap: float, tol: float = ORTHO_TOL) -> list[int]:
    """Indices k where segments k and k+2 are parallel, opposite, and joined by a segment < min_gap."""
    out = []
    for k in range(len(points) - 3):
        a, b, c, d = points[k], points[k + 1], points[k + 2], points[k + 3]
        vertical_legs = abs(a.x - b.x) <= tol and abs(c.x - d.x) <= tol and abs(b.y - c.y) <= tol
        horizontal_legs = abs(a.y - b.y) <= tol and abs(c.y - d.y) <= tol and abs(b.x - c.x) <= tol
        if vertical_legs:
            d1, d2, mid = b.y - a.y, d.y - c.y, abs(c.x - b.x)
        elif horizontal_legs:
            d1, d2, mid = b.x - a.x, d.x - c.x, abs(c.y - b.y)
        else:
            continue
        if abs(d1) > tol and abs(d2) > tol and d1 * d2 < 0 and tol < mid < min_gap:
            out.append(k)
    return out


def edge_range(config: RoutingConfig | None) -> tuple[float, float]:
    """Allowed endpoint fraction range ``[p, 1-p]`` with ``p = max(corner_clearance_pct, 5 %)``."""
    pct = (config or RoutingConfig()).corner_clearance_pct
    p = max(pct, MIN_EDGE_FRACTION)
    return p, 1.0 - p


def _resolve_range(config: RoutingConfig | None, explicit: tuple[float, float] | None) -> tuple[float, float]:
    if explicit is None:
        return edge_range(config)
    lo, hi = explicit
    if not (0.0 <= lo < hi <= 1.0):
        raise ValueError(f"validate_routing: edge_range must satisfy 0 <= lo < hi <= 1, got {explicit!r}")
    return max(lo, MIN_EDGE_FRACTION), min(hi, 1.0 - MIN_EDGE_FRACTION)


def _strictly_inside(box: Rectangle, p: Point, tol: float = ORTHO_TOL) -> bool:
    return box.x + tol < p.x < box.x + box.width - tol and box.y + tol < p.y < box.y + box.height - tol


# ---------------------------------------------------------------------------
# Neutral geometry structure produced by every loader
# ---------------------------------------------------------------------------


@dataclass
class _Box:
    name: str
    rect: Rectangle
    is_junction: bool = False


@dataclass
class _Conn:
    conn_id: str
    view: str
    source: str | None
    target: str | None
    bendpoints: list[Point]
    endpoints: tuple[Point, Point] | None = None  # explicit (SVG) endpoints
    pre_violations: list[Violation] = field(default_factory=list)


@dataclass
class _Geometry:
    boxes: dict[str, _Box]
    conns: list[_Conn]


@dataclass(frozen=True)
class _Rules:
    anchor_model: AnchorModel
    lo: float
    hi: float
    ortho_tol: float
    edge_tol: float
    min_gap: float


# ---------------------------------------------------------------------------
# Checking
# ---------------------------------------------------------------------------


def _anchor(box: _Box | None, neighbour: Point, model: AnchorModel) -> Point:
    if box is None:
        return neighbour
    if model == "orthogonal":
        return orthogonal_anchor(box.rect, neighbour)
    if model == "projection":
        proj = projection_anchor(box.rect, neighbour)
        if proj is not None:
            return proj
    return chopbox_anchor(box.rect, neighbour)


def _check_endpoint(
    role: Literal["start", "end"], box: _Box | None, p: Point, rules: _Rules
) -> tuple[EdgeHit | None, list[Violation]]:
    if box is None or box.is_junction:
        return None, []
    hit = edge_hit(box.rect, p, rules.edge_tol)
    if hit is None:
        return None, [Violation("off_edge", None, role, f"{role} {_fmt(p)} not on an edge of {box.name}")]
    edge, frac = hit
    eh = EdgeHit(box.name, edge, frac)
    if not (rules.lo - 1e-9 <= frac <= rules.hi + 1e-9):
        msg = f"{role} on {box.name}.{edge} at {frac:.1%} (allowed {rules.lo:.0%}-{rules.hi:.0%})"
        return eh, [Violation("edge_fraction", None, role, msg)]
    return eh, []


def _box_center(box: _Box | None) -> Point:
    """Centre of ``box``, or the origin when the box is unknown."""
    if box is None:
        return Point(0, 0)
    return _center(box.rect)


def _resolve_points(conn: _Conn, src: _Box | None, tgt: _Box | None, model: AnchorModel) -> list[Point]:
    if conn.endpoints is not None:
        return [conn.endpoints[0], *conn.bendpoints, conn.endpoints[1]]
    bps = conn.bendpoints
    if bps:
        first, last = bps[0], bps[-1]
    else:
        # No bendpoints: each end aims at the centre of the opposite node.
        first, last = _box_center(tgt), _box_center(src)
    return [_anchor(src, first, model), *bps, _anchor(tgt, last, model)]


def _check_connection(conn: _Conn, geo: _Geometry, rules: _Rules) -> ConnectionReport:
    src = geo.boxes.get(conn.source) if conn.source else None
    tgt = geo.boxes.get(conn.target) if conn.target else None
    pts = _resolve_points(conn, src, tgt, rules.anchor_model)
    violations = list(conn.pre_violations)
    violations += _bendpoints_inside(conn, (src, tgt))
    violations += _shape_violations(pts, rules)
    start, v_start = _check_endpoint("start", src, pts[0], rules)
    end, v_end = _check_endpoint("end", tgt, pts[-1], rules)
    return ConnectionReport(
        conn_id=conn.conn_id,
        view=conn.view,
        source=src.name if src else (conn.source or "?"),
        target=tgt.name if tgt else (conn.target or "?"),
        points=tuple(pts),
        start=start,
        end=end,
        violations=tuple(violations + v_start + v_end),
    )


def _bendpoints_inside(conn: _Conn, boxes: tuple[_Box | None, _Box | None]) -> list[Violation]:
    """A violation for each stored bendpoint strictly inside the source or target node."""
    violations = []
    for i, bp in enumerate(conn.bendpoints):
        for box in boxes:
            if box is not None and not box.is_junction and _strictly_inside(box.rect, bp):
                violations.append(
                    Violation("bendpoint_inside_node", None, None, f"bendpoint#{i} {_fmt(bp)} inside {box.name}")
                )
    return violations


def _shape_violations(pts: list[Point], rules: _Rules) -> list[Violation]:
    """U-turns, self-crossings, narrow hairpins and diagonal segments of the drawn route."""
    violations = []
    for i in uturn_points(pts, rules.ortho_tol):
        violations.append(Violation("uturn", i, None, f"route reverses at {_fmt(pts[i])}"))
    for i, j in self_crossing_points(pts):
        violations.append(Violation("self_crossing", i, None, f"segment {i} crosses segment {j} of the same route"))
    for k in hairpin_points(pts, rules.min_gap, rules.ortho_tol):
        violations.append(
            Violation("hairpin", k, None, f"route doubles back through a narrow loop at {_fmt(pts[k + 1])}")
        )
    for i in diagonal_segments(pts, rules.ortho_tol):
        violations.append(Violation("diagonal", i, None, f"segment {i} {_fmt(pts[i])}->{_fmt(pts[i + 1])}"))
    return violations


# ---------------------------------------------------------------------------
# Loader: in-memory View
# ---------------------------------------------------------------------------


def _iter_nodes(nodes: Iterable[Any]) -> Iterator[Any]:
    for n in nodes:
        yield n
        yield from _iter_nodes(getattr(n, "nodes", []) or [])


def _is_junction_type(type_name: str | None) -> bool:
    return bool(type_name) and "Junction" in str(type_name)


def _load_view(view: Any) -> _Geometry:
    view_name = str(getattr(view, "name", "") or "")
    boxes: dict[str, _Box] = {}
    for n in _iter_nodes(getattr(view, "nodes", [])):
        rect = Rectangle(float(n.x), float(n.y), float(n.w), float(n.h))
        boxes[n.uuid] = _Box(str(n.name or n.uuid), rect, _is_junction_type(getattr(n, "type", None)))
    conns = [
        _Conn(
            conn_id=str(getattr(c, "uuid", id(c))),
            view=view_name,
            source=getattr(c, "_source", None),
            target=getattr(c, "_target", None),
            bendpoints=[Point(float(p.x), float(p.y)) for p in getattr(c, "bendpoints", [])],
        )
        for c in getattr(view, "conns", [])
    ]
    return _Geometry(boxes, conns)


# ---------------------------------------------------------------------------
# Loader: Archi .archimate (zip with model.xml, or plain XML)
# ---------------------------------------------------------------------------


def _parse_xml_bytes(data: bytes) -> Any:
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)
    return etree.fromstring(data, parser)


def _read_archimate_root(path: Path) -> Any:
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            return _parse_xml_bytes(z.read("model.xml"))
    return _parse_xml_bytes(path.read_bytes())


def _archi_bendpoints(sc: Any, src: _Box | None, tgt: _Box | None) -> tuple[list[Point], list[Violation]]:
    bps: list[Point] = []
    issues: list[Violation] = []
    for i, bp in enumerate(sc.findall("bendpoint")):
        sx, sy = float(bp.get("startX", 0)), float(bp.get("startY", 0))
        ex, ey = float(bp.get("endX", 0)), float(bp.get("endY", 0))
        # Archi measures offsets from the integer centre (draw2d Rectangle.getCenter()).
        a = Point(archi_center(src.rect).x + sx, archi_center(src.rect).y + sy) if src else Point(sx, sy)
        if src and tgt:
            b = Point(archi_center(tgt.rect).x + ex, archi_center(tgt.rect).y + ey)
            if max(abs(a.x - b.x), abs(a.y - b.y)) > BENDPOINT_CONSISTENCY_TOL:
                msg = f"bendpoint#{i} start-relative {_fmt(a)} != end-relative {_fmt(b)}"
                issues.append(Violation("inconsistent_bendpoint", None, None, msg))
        bps.append(a)
    return bps, issues


def _walk_archi_children(
    parent: Any, ox: float, oy: float, names: dict[str, tuple[str, str]], boxes: dict[str, _Box], conns: list[Any]
) -> None:
    for ch in parent.findall("child"):
        b = ch.find("bounds")
        if b is None:
            continue
        x, y = ox + float(b.get("x", 0)), oy + float(b.get("y", 0))
        name, etype = names.get(ch.get("archimateElement", ""), (ch.get("name") or ch.get("id", "?"), ""))
        rect = Rectangle(x, y, float(b.get("width", 0)), float(b.get("height", 0)))
        boxes[ch.get("id", "")] = _Box(name, rect, _is_junction_type(etype))
        conns.extend(ch.findall("sourceConnection"))
        _walk_archi_children(ch, x, y, names, boxes, conns)


def _load_archimate(path: Path, view_name: str | None) -> _Geometry:
    root = _read_archimate_root(path)
    names = {
        e.get("id", ""): (e.get("name") or e.get("id", ""), (e.get(_XSI_TYPE) or "").split(":")[-1])
        for e in root.iter("element")
    }
    boxes: dict[str, _Box] = {}
    out: list[_Conn] = []
    for v in root.iter("element"):
        if not (v.get(_XSI_TYPE) or "").endswith("DiagramModel"):
            continue
        vname = v.get("name", "")
        if view_name is not None and vname != view_name:
            continue
        raw: list[Any] = []
        _walk_archi_children(v, 0.0, 0.0, names, boxes, raw)
        for sc in raw:
            src, tgt = boxes.get(sc.get("source", "")), boxes.get(sc.get("target", ""))
            bps, issues = _archi_bendpoints(sc, src, tgt)
            out.append(_Conn(sc.get("id", ""), vname, sc.get("source"), sc.get("target"), bps, None, issues))
    return _Geometry(boxes, out)


# ---------------------------------------------------------------------------
# Loader: Open Group exchange .xml
# ---------------------------------------------------------------------------


def _local(tag: Any) -> str:
    return etree.QName(tag).localname if isinstance(tag, str) else ""


def _exchange_elements(root: Any) -> dict[str, tuple[str, str]]:
    """Map each element identifier to its (name, xsi:type); the name falls back to the id."""
    elements: dict[str, tuple[str, str]] = {}
    for e in root.iter():
        if _local(e.tag) == "element" and e.get("identifier"):
            name_el = next((c for c in e if _local(c.tag) == "name"), None)
            name = (name_el.text if name_el is not None else None) or e.get("identifier", "")
            elements[e.get("identifier", "")] = (name, e.get(_XSI_TYPE) or "")
    return elements


def _exchange_view_nodes(view: Any, elements: dict[str, tuple[str, str]], boxes: dict[str, _Box]) -> None:
    """Add a box for every node of ``view`` to ``boxes``."""
    for n in (e for e in view.iter() if _local(e.tag) == "node"):
        name, etype = elements.get(n.get("elementRef", ""), (n.get("identifier", "?"), ""))
        rect = Rectangle(float(n.get("x", 0)), float(n.get("y", 0)), float(n.get("w", 0)), float(n.get("h", 0)))
        boxes[n.get("identifier", "")] = _Box(name, rect, _is_junction_type(etype))


def _exchange_view_connections(view: Any, vname: str) -> list[_Conn]:
    """Every connection of ``view`` with its bendpoints."""
    out: list[_Conn] = []
    for c in (e for e in view.iter() if _local(e.tag) == "connection"):
        bps = [Point(float(b.get("x", 0)), float(b.get("y", 0))) for b in c if _local(b.tag) == "bendpoint"]
        out.append(_Conn(c.get("identifier", ""), vname, c.get("source"), c.get("target"), bps))
    return out


def _load_exchange(path: Path, view_name: str | None) -> _Geometry:
    root = _parse_xml_bytes(path.read_bytes())
    elements = _exchange_elements(root)
    boxes: dict[str, _Box] = {}
    out: list[_Conn] = []
    for v in (e for e in root.iter() if _local(e.tag) == "view"):
        vname = next((c.text or "" for c in v if _local(c.tag) == "name"), "")
        if view_name is not None and vname != view_name:
            continue
        _exchange_view_nodes(v, elements, boxes)
        out.extend(_exchange_view_connections(v, vname))
    return _Geometry(boxes, out)


# ---------------------------------------------------------------------------
# Loader: SVG produced by SVGExporter
# ---------------------------------------------------------------------------


def _svg_boxes(root: Any) -> dict[str, _Box]:
    boxes: dict[str, _Box] = {}
    for i, g in enumerate(e for e in root.iter(_SVG_NS + "g") if e.get("class") == "node"):
        r = g.find(_SVG_NS + "rect")
        if r is None:
            continue
        name = " ".join(t.text or "" for t in g.findall(_SVG_NS + "text")).strip() or f"node{i}"
        rect = Rectangle(*(float(r.get(k, 0)) for k in ("x", "y", "width", "height")))
        boxes[f"svgnode{i}"] = _Box(name, rect)
    return boxes


def _extend(p: Point, prev: Point, length: float) -> Point:
    dx, dy = p.x - prev.x, p.y - prev.y
    d = math.hypot(dx, dy)
    if d == 0:
        return p
    return Point(p.x + dx / d * length, p.y + dy / d * length)


def _on_any_edge(boxes: dict[str, _Box], p: Point, tol: float) -> bool:
    return any(edge_hit(b.rect, p, tol) is not None for b in boxes.values())


def _match_box(boxes: dict[str, _Box], p: Point, tol: float) -> str | None:
    hits = [(b.rect.width * b.rect.height, k) for k, b in boxes.items() if edge_hit(b.rect, p, tol) is not None]
    if hits:
        return min(hits)[1]
    if not boxes:
        return None
    return min(boxes, key=lambda k: _dist_to_box(boxes[k].rect, p))


def _dist_to_box(r: Rectangle, p: Point) -> float:
    dx = max(r.x - p.x, 0.0, p.x - (r.x + r.width))
    dy = max(r.y - p.y, 0.0, p.y - (r.y + r.height))
    return math.hypot(dx, dy)


def _inside_node_group(el: Any) -> bool:
    parent = el.getparent()
    while parent is not None:
        if parent.get("class") == "node":
            return True
        parent = parent.getparent()
    return False


def _load_svg(path: Path, marker_len: float, edge_tol: float) -> _Geometry:
    root = _parse_xml_bytes(path.read_bytes())
    boxes = _svg_boxes(root)
    out: list[_Conn] = []
    lines = [pl for pl in root.iter(_SVG_NS + "polyline") if not _inside_node_group(pl)]
    for i, pl in enumerate(lines):
        pts = [Point(*map(float, tok.split(","))) for tok in (pl.get("points") or "").split()]
        if len(pts) < 2:
            continue
        start, end = pts[0], pts[-1]
        # Mirrors svg_export._offset_points_for_markers: only a diamond marker-start can be
        # pushed past the true anchor (its far tip, refX=8, draws outside the element edge),
        # and even then only when the first stub is longer than marker_len — a short stub
        # (<= marker_len) is left untouched, landing right back on the element edge. Arrow
        # markers (filled/hollow, at either end) are always tip-anchored — the polyline's own
        # endpoint already lands on the element edge; retreating it would walk off-edge.
        # So retreat only when the raw point is not already sitting on a node edge.
        if "diamond" in (pl.get("marker-start") or "") and not _on_any_edge(boxes, start, edge_tol):
            start = _extend(start, pts[1], marker_len)
        src, tgt = _match_box(boxes, start, edge_tol), _match_box(boxes, end, edge_tol)
        out.append(_Conn(f"polyline{i}", path.stem, src, tgt, pts[1:-1], (start, end)))
    return _Geometry(boxes, out)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def _load(target: Any, view_name: str | None, marker_len: float, edge_tol: float) -> tuple[str, _Geometry]:
    if not isinstance(target, (str, os.PathLike)):
        return "view", _load_view(target)
    path = Path(target)
    ext = path.suffix.lower()
    if ext not in _SUPPORTED:
        raise ValueError(f"validate_routing: unsupported file type '{ext}' (expected .archimate, .xml or .svg)")
    if ext == ".archimate":
        return "archimate", _load_archimate(path, view_name)
    if ext == ".xml":
        return "xml", _load_exchange(path, view_name)
    return "svg", _load_svg(path, marker_len, edge_tol)


def validate_routing(
    target: Any,
    *,
    view_name: str | None = None,
    anchor_model: AnchorModel = "projection",
    config: RoutingConfig | None = None,
    edge_range: tuple[float, float] | None = None,
    ortho_tol: float = ORTHO_TOL,
    edge_tol: float = EDGE_TOL,
    marker_len: float = SVG_MARKER_LEN,
) -> RoutingReport:
    """Validate that every connection is orthogonal and attaches inside the allowed edge range.

    Args:
        target: an in-memory View, or a path to an ``.archimate``, ``.xml`` or ``.svg`` file.
        view_name: restrict model files to the view with this name (default: all views).
        anchor_model: ``"projection"`` (SVG semantics), ``"orthogonal"`` (Archi default
            rendering) or ``"chopbox"`` (Archi with orthogonal anchors disabled).
        config: RoutingConfig whose ``corner_clearance_pct`` defines the edge range.
        edge_range: explicit ``(lo, hi)`` override, clamped to ``[0.05, 0.95]``.
        ortho_tol: px tolerance for a segment to count as horizontal/vertical.
        edge_tol: px tolerance for a point to count as lying on a node edge.
        marker_len: px by which an SVG polyline's start is retreated when it carries a
            diamond marker-start (the only marker pushed past the true anchor).

    Returns:
        RoutingReport with one ConnectionReport per connection. The input is never mutated.

    Raises:
        ValueError: unsupported file extension or invalid ``edge_range``.
    """
    lo, hi = _resolve_range(config, edge_range)
    source_kind, geo = _load(target, view_name, marker_len, edge_tol)
    rules = _Rules(anchor_model, lo, hi, ortho_tol, edge_tol, (config or RoutingConfig()).min_segment_gap)
    reports = tuple(_check_connection(c, geo, rules) for c in geo.conns)
    return RoutingReport(source_kind, anchor_model, reports, _crossings(geo, reports))  # type: ignore[arg-type]


def _crossings(geo: _Geometry, reports: tuple[ConnectionReport, ...]) -> CrossingSummary:
    """Crossing metrics per view (connections of different views never cross), summed (feature 019)."""
    boxes = {nid: box.rect for nid, box in geo.boxes.items()}
    by_view: dict[str, list[RouteInfo]] = {}
    for conn, rep in zip(geo.conns, reports, strict=True):
        by_view.setdefault(conn.view, []).append(RouteInfo(conn.conn_id, conn.source, conn.target, rep.points))
    summaries = [_view_summary(routes, boxes) for _, routes in sorted(by_view.items())]
    return _sum_summaries(summaries)


def _view_summary(routes: list[RouteInfo], boxes: dict[str, Rectangle]) -> CrossingSummary:
    """Crossing metrics plus route-shape metrics (bends, length, overlaps; feature 022) of one view."""
    bends, length, overlaps = route_shape([r.points for r in routes])
    # SonarQube's analyzer (S5890/S5886) sees dataclasses.replace() as returning the generic
    # DataclassInstance protocol; mypy's typeshed overload already narrows it to CrossingSummary
    # here (a cast would be flagged redundant), so the two tools disagree and this is correct.
    summary: CrossingSummary = dataclasses.replace(  # NOSONAR
        classify_crossings(routes, boxes), bends=bends, length=length, overlaps=overlaps
    )
    return summary  # NOSONAR


def _sum_summaries(summaries: list[CrossingSummary]) -> CrossingSummary:
    if not summaries:
        return EMPTY_SUMMARY
    if len(summaries) == 1:
        return summaries[0]
    return CrossingSummary(
        total=sum(s.total for s in summaries),
        straight_line_reference=sum(s.straight_line_reference for s in summaries),
        excess=sum(s.excess for s in summaries),
        double_pairs=sum(s.double_pairs for s in summaries),
        double_pairs_avoidable=sum(s.double_pairs_avoidable for s in summaries),
        near_edge=sum(s.near_edge for s in summaries),
        near_edge_avoidable=sum(s.near_edge_avoidable for s in summaries),
        records=tuple(r for s in summaries for r in s.records),
        bends=sum(s.bends for s in summaries),
        length=sum(s.length for s in summaries),
        overlaps=sum(s.overlaps for s in summaries),
    )


def crossing_summary(
    target: Any,
    *,
    view_name: str | None = None,
    anchor_model: AnchorModel = "projection",
    config: RoutingConfig | None = None,
) -> CrossingSummary:
    """Crossing and route-shape metrics of a View or a ``.archimate`` / ``.xml`` / ``.svg`` file.

    Crossings come from feature 019; bends, total length and exact collinear overlaps
    (``bends``, ``length``, ``overlaps``) from feature 022. All are informational.

    Same inputs and errors as :func:`validate_routing`, whose ``crossings`` field it returns.
    """
    report = validate_routing(target, view_name=view_name, anchor_model=anchor_model, config=config)
    return report.crossings or EMPTY_SUMMARY


__all__ = [
    "MIN_EDGE_FRACTION",
    "ConnectionReport",
    "CrossingRecord",
    "CrossingSummary",
    "crossing_summary",
    "EdgeHit",
    "RoutingReport",
    "Violation",
    "archi_center",
    "chopbox_anchor",
    "orthogonal_anchor",
    "diagonal_segments",
    "edge_hit",
    "edge_range",
    "projection_anchor",
    "uturn_points",
    "self_crossing_points",
    "hairpin_points",
    "validate_routing",
]
