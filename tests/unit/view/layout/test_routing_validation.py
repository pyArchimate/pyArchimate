"""Tests for routing validation (feature 018): geometry helpers, reports, validate_routing."""

from __future__ import annotations

import dataclasses
import re
import zipfile

import pytest

from src.pyArchimate import ArchiType, Model
from src.pyArchimate.view.layout import RoutingConfig
from src.pyArchimate.view.layout.routing.validation import (
    ConnectionReport,
    EdgeHit,
    RoutingReport,
    Violation,
    chopbox_anchor,
    diagonal_segments,
    edge_hit,
    edge_range,
    projection_anchor,
    validate_routing,
)
from src.pyArchimate.view.layout.utils.geometry import Point, Rectangle

BOX = Rectangle(40, 40, 120, 55)  # centre (100, 67.5)


# ---------------------------------------------------------------------------
# T004 — geometry helpers
# ---------------------------------------------------------------------------


class TestEdgeHit:
    @pytest.mark.parametrize(
        ("pt", "edge", "frac"),
        [
            (Point(40, 67.5), "left", 0.5),
            (Point(160, 51), "right", 0.2),
            (Point(70, 40), "top", 0.25),
            (Point(130, 95), "bottom", 0.75),
        ],
    )
    def test_each_edge(self, pt: Point, edge: str, frac: float) -> None:
        hit = edge_hit(BOX, pt, tol=0.5)
        assert hit is not None
        assert hit[0] == edge
        assert hit[1] == pytest.approx(frac)

    @pytest.mark.parametrize("pt", [Point(100, 67.5), Point(300, 300), Point(40, 200)])
    def test_interior_or_far_is_none(self, pt: Point) -> None:
        assert edge_hit(BOX, pt, tol=0.5) is None


class TestAnchors:
    def test_chopbox_horizontal(self) -> None:
        p = chopbox_anchor(BOX, Point(173, 67.5))
        assert (p.x, p.y) == pytest.approx((160, 67.5))

    def test_chopbox_diagonal_hits_border(self) -> None:
        p = chopbox_anchor(BOX, Point(747, 52))
        assert p.x == pytest.approx(160)
        assert 40 < p.y < 95

    def test_chopbox_point_on_border_is_itself(self) -> None:
        p = chopbox_anchor(BOX, Point(160, 52))
        assert (p.x, p.y) == pytest.approx((160, 52))

    def test_projection_facing_edge(self) -> None:
        p = projection_anchor(BOX, Point(173, 52))
        assert p is not None
        assert (p.x, p.y) == (160, 52)

    def test_projection_below(self) -> None:
        p = projection_anchor(BOX, Point(80, 120))
        assert p is not None
        assert (p.x, p.y) == (80, 95)

    def test_projection_diagonal_neighbour_is_none(self) -> None:
        assert projection_anchor(BOX, Point(300, 300)) is None


class TestDiagonalSegments:
    def test_orthogonal_has_none(self) -> None:
        pts = [Point(0, 0), Point(10, 0), Point(10, 10), Point(10, 10)]
        assert diagonal_segments(pts, tol=0.5) == []

    def test_reports_indices(self) -> None:
        pts = [Point(0, 0), Point(10, 0), Point(20, 5), Point(20, 30)]
        assert diagonal_segments(pts, tol=0.5) == [1]

    def test_tolerance(self) -> None:
        assert diagonal_segments([Point(0, 0), Point(10, 0.4)], tol=0.5) == []


class TestEdgeRange:
    @pytest.mark.parametrize(
        ("pct", "expected"),
        [(0.20, (0.20, 0.80)), (0.10, (0.10, 0.90)), (0.01, (0.05, 0.95)), (0.45, (0.45, 0.55))],
    )
    def test_from_config(self, pct: float, expected: tuple[float, float]) -> None:
        actual = edge_range(RoutingConfig(corner_clearance_pct=pct))
        assert actual == pytest.approx(expected)

    def test_default_config(self) -> None:
        assert edge_range(None) == pytest.approx((0.10, 0.90))


# ---------------------------------------------------------------------------
# T005 — report dataclasses
# ---------------------------------------------------------------------------


class TestReports:
    def _conn(self, violations: tuple[Violation, ...]) -> ConnectionReport:
        return ConnectionReport(
            conn_id="c1",
            view="V",
            source="A",
            target="B",
            points=(Point(0, 0), Point(10, 0)),
            start=EdgeHit("A", "right", 0.5),
            end=EdgeHit("B", "left", 0.5),
            violations=violations,
        )

    def test_ok_and_counts(self) -> None:
        good = self._conn(())
        bad = self._conn((Violation("diagonal", 0, None, "seg 0 diagonal"),))
        rep = RoutingReport("view", "projection", (good, bad))
        assert good.ok
        assert not bad.ok
        assert rep.passed == 1
        assert rep.failed == 1
        assert not rep.ok

    def test_frozen(self) -> None:
        hit = EdgeHit("A", "top", 0.3)
        with pytest.raises(dataclasses.FrozenInstanceError):
            hit.fraction = 0.9  # type: ignore[misc]

    def test_format_lists_failures(self) -> None:
        bad = self._conn((Violation("edge_fraction", None, "start", "start on A.right at 4.0%"),))
        text = RoutingReport("svg", "projection", (bad,)).format()
        assert "FAIL" in text
        assert "A -> B" in text
        assert "4.0%" in text
        assert "0/1 pass" in text


# ---------------------------------------------------------------------------
# T006 — validate_routing on in-memory views
# ---------------------------------------------------------------------------


def _two_node_view(a_xy=(40, 40), b_xy=(400, 40)):
    model = Model("v")
    a = model.add(ArchiType.ApplicationComponent, "A")
    b = model.add(ArchiType.ApplicationComponent, "B")
    rel = model.add_relationship(source=a, target=b, rel_type="Serving")
    view = model.add(ArchiType.View, "V")
    na = view.add(a, x=a_xy[0], y=a_xy[1], w=120, h=55)
    nb = view.add(b, x=b_xy[0], y=b_xy[1], w=120, h=55)
    conn = view.add_connection(ref=rel, source=na, target=nb)
    return model, view, conn


def _bp(x: float, y: float):
    from src.pyArchimate.view import Point as ViewPoint

    return ViewPoint(x, y)


class TestValidateView:
    def test_straight_aligned_passes(self) -> None:
        _, view, _ = _two_node_view()
        rep = validate_routing(view)
        assert rep.ok, rep.format()
        assert rep.connections[0].start is not None
        assert rep.connections[0].start.edge == "right"

    def test_l_route_passes(self) -> None:
        _, view, conn = _two_node_view(b_xy=(400, 300))
        conn.add_bendpoint(_bp(200, 67.5), _bp(200, 327.5))
        assert validate_routing(view).ok

    def test_zero_bendpoint_diagonal(self) -> None:
        _, view, _ = _two_node_view(b_xy=(400, 300))
        rep = validate_routing(view)
        kinds = {v.kind for v in rep.connections[0].violations}
        assert "diagonal" in kinds

    def test_endpoint_out_of_range(self) -> None:
        _, view, conn = _two_node_view(b_xy=(400, 300))
        # stub leaves A's right edge at y = 42 → (42-40)/55 = 3.6 %
        conn.add_bendpoint(_bp(200, 42), _bp(200, 327.5))
        rep = validate_routing(view)
        kinds = [v.kind for v in rep.connections[0].violations]
        assert kinds == ["edge_fraction"]

    def test_bendpoint_inside_node(self) -> None:
        _, view, conn = _two_node_view()
        conn.add_bendpoint(_bp(100, 67.5))
        kinds = {v.kind for v in validate_routing(view).connections[0].violations}
        assert "bendpoint_inside_node" in kinds

    def test_chopbox_flags_off_centre_stub(self) -> None:
        _, view, conn = _two_node_view(b_xy=(400, 300))
        conn.add_bendpoint(_bp(200, 52), _bp(200, 327.5))
        assert validate_routing(view, anchor_model="projection").ok
        rep = validate_routing(view, anchor_model="chopbox")
        assert {v.kind for v in rep.connections[0].violations} == {"diagonal"}

    def test_chopbox_on_border_bendpoint_passes(self) -> None:
        _, view, conn = _two_node_view(b_xy=(400, 300))
        conn.add_bendpoint(_bp(160, 52), _bp(200, 52), _bp(200, 327.5), _bp(400, 327.5))
        assert validate_routing(view, anchor_model="chopbox").ok

    def test_nested_child_uses_absolute_bounds(self) -> None:
        model = Model("n")
        g = model.add(ArchiType.Grouping, "G")
        a = model.add(ArchiType.ApplicationComponent, "A")
        b = model.add(ArchiType.ApplicationComponent, "B")
        rel = model.add_relationship(source=a, target=b, rel_type="Serving")
        view = model.add(ArchiType.View, "V")
        ng = view.add(g, x=100, y=100, w=400, h=200)
        na = ng.add(a, x=120, y=150, w=120, h=55)
        nb = view.add(b, x=700, y=150, w=120, h=55)
        view.add_connection(ref=rel, source=na, target=nb)
        rep = validate_routing(view)
        assert rep.ok, rep.format()
        assert rep.connections[0].source == "A"

    def test_junction_skips_edge_fraction(self) -> None:
        model = Model("j")
        a = model.add(ArchiType.ApplicationComponent, "A")
        j = model.add(ArchiType.Junction, "J")
        rel = model.add_relationship(source=a, target=j, rel_type="Serving")
        view = model.add(ArchiType.View, "V")
        na = view.add(a, x=40, y=40, w=120, h=55)
        nj = view.add(j, x=400, y=42, w=15, h=15)
        view.add_connection(ref=rel, source=na, target=nj)
        conn = view.conns[0]
        conn.add_bendpoint(_bp(300, 67.5), _bp(300, 49.5))
        rep = validate_routing(view)
        assert all(v.kind != "edge_fraction" for v in rep.connections[0].violations), rep.format()

    def test_explicit_range_clamped(self) -> None:
        _, view, conn = _two_node_view(b_xy=(400, 300))
        conn.add_bendpoint(_bp(200, 42), _bp(200, 327.5))  # 3.6 %
        rep = validate_routing(view, edge_range=(0.0, 1.0))
        assert not rep.ok  # clamped to [0.05, 0.95]

    def test_invalid_range(self) -> None:
        _, view, _ = _two_node_view()
        with pytest.raises(ValueError, match="edge_range"):
            validate_routing(view, edge_range=(0.6, 0.4))

    def test_config_range_used(self) -> None:
        _, view, conn = _two_node_view(b_xy=(400, 300))
        conn.add_bendpoint(_bp(200, 50), _bp(200, 327.5))  # 18.2 %
        assert validate_routing(view, config=RoutingConfig(corner_clearance_pct=0.10)).ok
        assert not validate_routing(view, config=RoutingConfig(corner_clearance_pct=0.20)).ok

    def test_does_not_mutate(self) -> None:
        _, view, conn = _two_node_view(b_xy=(400, 300))
        conn.add_bendpoint(_bp(200, 67.5), _bp(200, 327.5))
        before = [(p.x, p.y) for p in conn.bendpoints]
        validate_routing(view, anchor_model="chopbox")
        assert [(p.x, p.y) for p in conn.bendpoints] == before


# ---------------------------------------------------------------------------
# T007 — file loaders
# ---------------------------------------------------------------------------


def _routed_model():
    model, view, conn = _two_node_view(b_xy=(400, 300))
    conn.add_bendpoint(_bp(200, 52), _bp(200, 320), _bp(400, 320))
    return model, view


def _summary(rep: RoutingReport) -> list[tuple[str, str, bool]]:
    return sorted((c.source, c.target, c.ok) for c in rep.connections)


class TestFileLoaders:
    @pytest.mark.parametrize("ext", [".archimate", ".xml"])
    @pytest.mark.parametrize("anchor_model", ["projection", "chopbox"])
    def test_model_files_match_view(self, tmp_path, ext: str, anchor_model: str) -> None:
        model, view = _routed_model()
        path = tmp_path / f"m{ext}"
        model.write(str(path))
        from_view = validate_routing(view, anchor_model=anchor_model)
        from_file = validate_routing(path, anchor_model=anchor_model)
        assert _summary(from_file) == _summary(from_view)
        assert from_file.source_kind == ext.lstrip(".")

    def test_svg_matches_view(self, tmp_path) -> None:
        _, view = _routed_model()
        path = tmp_path / "v.svg"
        view.to_svg(str(path))
        rep = validate_routing(path)
        assert rep.source_kind == "svg"
        assert _summary(rep) == _summary(validate_routing(view))

    def test_svg_arrow_end_already_on_edge(self, tmp_path) -> None:
        """Regression: arrow-filled/-hollow marker-end is tip-anchored (svg_export never
        retreats it), so the raw polyline endpoint is already the true anchor. The loader
        must not also retreat it, or it reports a false off_edge."""
        _, view, _ = _two_node_view()
        path = tmp_path / "e.svg"
        view.to_svg(str(path))
        rep = validate_routing(path)
        assert "off_edge" not in {v.kind for v in rep.connections[0].violations}

    def _composition_view(self, *, long_stub: bool):
        model = Model("v")
        a = model.add(ArchiType.ApplicationComponent, "A")
        b = model.add(ArchiType.ApplicationComponent, "B")
        rel = model.add_relationship(source=a, target=b, rel_type="Composition")
        view = model.add(ArchiType.View, "V")
        na = view.add(a, x=40, y=40, w=120, h=55)
        nb = view.add(b, x=400, y=40, w=120, h=55)
        conn = view.add_connection(ref=rel, source=na, target=nb)
        if long_stub:
            from src.pyArchimate.view import Point as ViewPoint

            conn.add_bendpoint(ViewPoint(260, 67))
        return view

    def test_svg_diamond_start_short_stub_not_retreated(self, tmp_path) -> None:
        """Diamond marker-start on a stub no longer than marker_len is left untouched by
        svg_export (its own push-forward guard requires d > marker_offset); the loader
        must not retreat it either, or it walks an already-correct anchor off-edge."""
        view = self._composition_view(long_stub=False)
        path = tmp_path / "c_short.svg"
        view.to_svg(str(path))
        rep = validate_routing(path)
        assert "off_edge" not in {v.kind for v in rep.connections[0].violations}

    def test_svg_diamond_start_long_stub_retreated(self, tmp_path) -> None:
        """Diamond marker-start on a stub longer than marker_len is pushed past the true
        anchor by svg_export (far tip, refX=8); the loader must retreat it back to the edge."""
        view = self._composition_view(long_stub=True)
        path = tmp_path / "c_long.svg"
        view.to_svg(str(path))
        rep = validate_routing(path)
        assert "off_edge" not in {v.kind for v in rep.connections[0].violations}

    def test_svg_detects_diagonal(self, tmp_path) -> None:
        """Regression (T051): view.to_svg() always orthogonalizes per this feature's own
        FR-002 guarantee, so it can no longer produce a diagonal polyline to test against.
        Write the SVG `_load_svg` parses directly instead, so the diagonal-segment check
        in `_load_svg`/`diagonal_segments` stays covered independent of the exporter."""
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<g class="node"><rect x="0" y="0" width="100" height="50"/><text>A</text></g>'
            '<g class="node"><rect x="300" y="300" width="100" height="50"/><text>B</text></g>'
            '<polyline points="100,25 300,325" />'
            "</svg>"
        )
        path = tmp_path / "d.svg"
        path.write_text(svg)
        rep = validate_routing(path)
        assert {v.kind for v in rep.connections[0].violations} >= {"diagonal"}

    def test_archimate_inconsistent_bendpoint(self, tmp_path) -> None:
        model, _ = _routed_model()
        path = tmp_path / "m.archimate"
        model.write(str(path))
        with zipfile.ZipFile(path) as z:
            xml = z.read("model.xml").decode()
        xml = re.sub(r'endX="-?\d+"', 'endX="999"', xml, count=1)
        broken = tmp_path / "broken.archimate"
        with zipfile.ZipFile(broken, "w") as z:
            z.writestr("model.xml", xml)
        rep = validate_routing(broken)
        kinds = {v.kind for c in rep.connections for v in c.violations}
        assert "inconsistent_bendpoint" in kinds

    def test_unsupported_extension(self, tmp_path) -> None:
        with pytest.raises(ValueError, match=r"unsupported file type '\.png' \(expected \.archimate, \.xml or \.svg\)"):
            validate_routing(tmp_path / "x.png")

    def test_view_name_filter(self, tmp_path) -> None:
        model, _ = _routed_model()
        path = tmp_path / "m.archimate"
        model.write(str(path))
        assert len(validate_routing(path, view_name="V").connections) == 1
        assert len(validate_routing(path, view_name="nope").connections) == 0


# ---------------------------------------------------------------------------
# Archi OrthogonalAnchor model (T038 finding: border bendpoints snap to corners/centre)
# ---------------------------------------------------------------------------


class TestOrthogonalAnchor:
    """Port of Archi's default OrthogonalAnchor for BOX = (40, 40, 120, 55)."""

    @pytest.mark.parametrize(
        ("ref", "expected"),
        [
            (Point(173, 52), (160, 52)),  # right, within y-span → horizontal projection
            (Point(20, 60), (40, 60)),  # left
            (Point(90, 10), (90, 40)),  # above, within x-span → vertical projection
            (Point(90, 120), (90, 95)),  # below
            (Point(10, 10), (40, 40)),  # diagonal → corner
            (Point(200, 200), (160, 95)),
        ],
    )
    def test_outside(self, ref: Point, expected: tuple[float, float]) -> None:
        from src.pyArchimate.view.layout.routing.validation import orthogonal_anchor

        p = orthogonal_anchor(BOX, ref)
        actual = (p.x, p.y)
        assert actual == expected

    def test_left_border_counts_as_inside(self) -> None:
        """A bendpoint ON the left border is inside (draw2d half-open box) → corner snap."""
        from src.pyArchimate.view.layout.routing.validation import orthogonal_anchor

        p = orthogonal_anchor(BOX, Point(40, 52))
        assert (p.x, p.y) == (40, 40)  # corner, not (40, 52)

    def test_right_border_counts_as_outside(self) -> None:
        from src.pyArchimate.view.layout.routing.validation import orthogonal_anchor

        p = orthogonal_anchor(BOX, Point(160, 52))
        assert (p.x, p.y) == (160, 52)

    def test_border_bendpoint_route_fails_orthogonal_model(self) -> None:
        """The pre-T038 design (first bendpoint on the left/top border) is rejected."""
        _, view, conn = _two_node_view(a_xy=(400, 40), b_xy=(40, 300))
        conn.add_bendpoint(_bp(400, 52), _bp(300, 52), _bp(300, 327.5), _bp(160, 327.5))
        rep = validate_routing(view, anchor_model="orthogonal")
        assert not rep.ok

    def test_stub_route_passes_orthogonal_model(self) -> None:
        _, view, conn = _two_node_view(a_xy=(400, 40), b_xy=(40, 300))
        conn.add_bendpoint(_bp(387, 52), _bp(300, 52), _bp(300, 327.5), _bp(173, 327.5))
        assert validate_routing(view, anchor_model="orthogonal").ok

    def test_archi_center_integer_division(self) -> None:
        from src.pyArchimate.view.layout.routing.validation import archi_center

        c = archi_center(BOX)
        assert (c.x, c.y) == (100, 67)


class TestUTurnDetection:
    """Archi showed a U-turn: last stub moved AWAY from the node, then the anchor drew back."""

    def test_stub_pointing_away_is_uturn_in_archi(self) -> None:
        # B right edge x = 160 (box 40..160); route runs down x=167 then out to 173 (away from B)
        _, view, conn = _two_node_view(a_xy=(220, 220), b_xy=(40, 400))
        conn.add_bendpoint(_bp(207, 248), _bp(207, 372), _bp(167, 372), _bp(167, 412), _bp(173, 412))
        rep = validate_routing(view, anchor_model="orthogonal")
        kinds = [v.kind for v in rep.connections[0].violations]
        assert "uturn" in kinds, rep.format()

    def test_clean_route_has_no_uturn(self) -> None:
        _, view, conn = _two_node_view(a_xy=(220, 220), b_xy=(40, 400))
        conn.add_bendpoint(_bp(207, 248), _bp(207, 372), _bp(167, 372), _bp(167, 412))
        rep = validate_routing(view, anchor_model="orthogonal")
        assert rep.ok, rep.format()


class TestSelfCrossingAndHairpin:
    """Route-only ecommerce run: Kubernetes Cluster → Message Broker crossed itself."""

    def _view(self, bps):
        model = Model("k")
        a = model.add(ArchiType.Node, "Kubernetes Cluster")
        b = model.add(ArchiType.SystemSoftware, "Message Broker")
        rel = model.add_relationship(source=a, target=b, rel_type="Association")
        view = model.add(ArchiType.View, "V")
        na = view.add(a, x=700, y=40, w=160, h=80)
        nb = view.add(b, x=370, y=180, w=160, h=80)
        conn = view.add_connection(ref=rel, source=na, target=nb)
        conn.add_bendpoint(*[_bp(x, y) for x, y in bps])
        return view

    def test_self_crossing_detected(self) -> None:
        view = self._view([(662, 65), (560, 65), (560, 25), (608, 25), (608, 220), (568, 220)])
        kinds = {v.kind for v in validate_routing(view, anchor_model="orthogonal").connections[0].violations}
        assert "self_crossing" in kinds

    def test_hairpin_detected(self) -> None:
        # up 4 px, right 8 px, down: two opposite legs joined by an 8 px segment (< min_segment_gap 20)
        view = self._view([(662, 64), (560, 64), (560, 60), (568, 60), (568, 220)])
        kinds = {v.kind for v in validate_routing(view, anchor_model="orthogonal").connections[0].violations}
        assert "hairpin" in kinds

    def test_clean_route_passes(self) -> None:
        view = self._view([(662, 64), (568, 64), (568, 220)])
        rep = validate_routing(view, anchor_model="orthogonal")
        assert rep.ok, rep.format()


# ---------------------------------------------------------------------------
# Feature 019 — crossing metrics on the report (T027)
# ---------------------------------------------------------------------------


def _cross_model():
    """A->B horizontal and C->D vertical: one crossing, straight-line reference 1."""
    model = Model("x")
    elems = [model.add(ArchiType.ApplicationComponent, n) for n in "ABCD"]
    view = model.add(ArchiType.View, "X")
    pos = {"A": (40, 200), "B": (500, 200), "C": (270, 40), "D": (270, 400)}
    nodes = {e.name: view.add(e, x=pos[e.name][0], y=pos[e.name][1], w=120, h=55) for e in elems}
    for s, t in (("A", "B"), ("C", "D")):
        rel = model.add_relationship(source=elems["ABCD".index(s)], target=elems["ABCD".index(t)], rel_type="Serving")
        view.add_connection(ref=rel, source=nodes[s], target=nodes[t])
    return model, view


class TestCrossingSummaryOnReport:
    def test_view_report_carries_crossings(self) -> None:
        _, view = _cross_model()
        s = validate_routing(view).crossings
        assert s is not None
        assert (s.total, s.straight_line_reference, s.excess) == (1, 1, 0)

    @pytest.mark.parametrize("ext", [".archimate", ".xml", ".svg"])
    def test_file_reports_match_view(self, tmp_path, ext: str) -> None:
        model, view = _cross_model()
        path = tmp_path / f"x{ext}"
        if ext == ".svg":
            view.to_svg(str(path))
        else:
            model.write(str(path))
        s = validate_routing(path).crossings
        v = validate_routing(view).crossings
        assert s is not None
        assert v is not None
        assert (s.total, s.straight_line_reference, s.double_pairs, s.near_edge) == (
            v.total,
            v.straight_line_reference,
            v.double_pairs,
            v.near_edge,
        )

    def test_format_ends_with_crossings_line(self) -> None:
        _, view = _cross_model()
        last = validate_routing(view).format().splitlines()[-1]
        assert last.startswith(
            "  crossings: total=1 straight-line=1 excess=0 | double pairs=0 (avoidable 0) | near-edge=0 (avoidable 0)"
        )
        assert re.search(r"\| bends=\d+ length=\d+ overlaps=0$", last)

    def test_crossing_summary_helper(self) -> None:
        from src.pyArchimate.view.layout import crossing_summary

        _, view = _cross_model()
        assert crossing_summary(view) == validate_routing(view).crossings

    def test_crossings_never_fail_a_report(self) -> None:
        _, view = _cross_model()
        rep = validate_routing(view)
        assert rep.ok
        assert rep.failed == 0

    def test_report_without_crossings_still_builds(self) -> None:
        rep = RoutingReport("view", "projection", ())
        assert rep.crossings is None
        assert rep.ok


class TestResolvePoints:
    """_resolve_points fallbacks when a connection has no bendpoints (issue #203 refactor)."""

    def test_straight_connection_aims_at_opposite_centres(self) -> None:
        from src.pyArchimate.view.layout.routing import validation as v

        src = v._Box("S", Rectangle(0, 0, 100, 50))
        tgt = v._Box("T", Rectangle(300, 0, 100, 50))
        conn = v._Conn("c", "view", "s", "t", [])
        points = v._resolve_points(conn, src, tgt, "orthogonal")
        assert points[0] == v._anchor(src, Point(350, 25), "orthogonal")
        assert points[-1] == v._anchor(tgt, Point(50, 25), "orthogonal")

    def test_missing_box_falls_back_to_origin_and_neighbour(self) -> None:
        from src.pyArchimate.view.layout.routing import validation as v

        src = v._Box("S", Rectangle(0, 0, 100, 50))
        conn = v._Conn("c", "view", "s", None, [])
        points = v._resolve_points(conn, src, None, "chopbox")
        # unknown target: the source end aims at the origin, the target end is the source centre
        assert points[0] == v._anchor(src, Point(0, 0), "chopbox")
        assert points[-1] == Point(50, 25)


# ---------------------------------------------------------------------------
# Feature 022 (US5): route-shape metrics on the report (T032)
# ---------------------------------------------------------------------------


class TestRouteShapeOnReport:
    def test_view_metrics_match_resolved_points(self) -> None:
        from src.pyArchimate.view.layout.routing.route_metrics import route_shape

        _, view = _routed_model()
        rep = validate_routing(view)
        assert rep.crossings is not None
        expected = route_shape([list(c.points) for c in rep.connections])
        assert expected == (rep.crossings.bends, rep.crossings.length, rep.crossings.overlaps)
        assert rep.crossings.bends == 2

    @pytest.mark.parametrize("ext", [".archimate", ".xml", ".svg"])
    def test_file_metrics_match_view(self, tmp_path, ext: str) -> None:
        model, view = _routed_model()
        path = tmp_path / f"r{ext}"
        if ext == ".svg":
            view.to_svg(str(path))
        else:
            model.write(str(path))
        f, v = validate_routing(path).crossings, validate_routing(view).crossings
        assert f is not None
        assert v is not None
        assert (f.bends, f.overlaps) == (v.bends, v.overlaps)
        assert abs(f.length - v.length) <= 2.0

    def test_metrics_never_fail_a_report(self) -> None:
        _, view = _cross_model()
        rep = validate_routing(view)
        assert rep.ok
        assert rep.failed == 0
