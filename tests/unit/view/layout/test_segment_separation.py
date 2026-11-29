"""Tests for segment separation enforcement (FR-015, SC-008).

Verify that collinear segments from different connections are separated by
min_segment_gap (default 20px, configurable).
"""

from src.pyArchimate.view.layout.core import RoutingConfig
from src.pyArchimate.view.layout.routing.segment_separation import displace_collinear_segments
from src.pyArchimate.view.layout.utils.geometry import Point


class TestSegmentSeparation20pxDefault:
    """Default min_segment_gap is 20px."""

    def test_routing_config_default_min_segment_gap(self) -> None:
        """Default min_segment_gap is 20.0 (FR-015)."""
        config = RoutingConfig()
        assert config.min_segment_gap == 20.0, "Default min_segment_gap should be 20.0 per FR-015"

    def test_two_collinear_horizontal_segments_separated_20px(self) -> None:
        """Two horizontal overlapping collinear segments are separated by ≥20px.

        Simulates two connections routing through the same corridor.
        The displacement function should offset them by min_segment_gap.
        """
        config = RoutingConfig()

        # Two identical interior horizontal segments at y=100, x range [0,100].
        # Feature 018: terminal segments are anchored to node edges and never displaced,
        # so the shared corridor is the middle segment of a U-shaped route.
        waypoints_a = [Point(0, 0), Point(0, 100), Point(100, 100), Point(100, 0)]
        waypoints_b = [Point(0, 0), Point(0, 100), Point(100, 100), Point(100, 0)]

        result = displace_collinear_segments([waypoints_a, waypoints_b], min_gap=config.min_segment_gap)

        # After displacement, the middle segments are offset in y by min_segment_gap
        seg_a_y = result[0][1].y
        seg_b_y = result[1][1].y
        separation = abs(seg_a_y - seg_b_y)

        assert separation >= config.min_segment_gap, f"Separation {separation}px must be >= {config.min_segment_gap}px"

    def test_two_collinear_vertical_segments_separated_20px(self) -> None:
        """Two vertical overlapping collinear segments are separated by ≥20px."""
        config = RoutingConfig()

        # Two identical interior vertical segments at x=50, y range [0,100]
        waypoints_a = [Point(0, 0), Point(50, 0), Point(50, 100), Point(0, 100)]
        waypoints_b = [Point(0, 0), Point(50, 0), Point(50, 100), Point(0, 100)]

        result = displace_collinear_segments([waypoints_a, waypoints_b], min_gap=config.min_segment_gap)

        seg_a_x = result[0][1].x
        seg_b_x = result[1][1].x
        separation = abs(seg_a_x - seg_b_x)

        assert separation >= config.min_segment_gap, f"Separation {separation}px must be >= {config.min_segment_gap}px"


class TestSegmentSeparationCustom5px:
    """Custom min_segment_gap values are honored."""

    def test_custom_5px_gap_accepted(self) -> None:
        """RoutingConfig with min_segment_gap=5 is valid."""
        config = RoutingConfig(min_segment_gap=5.0)
        assert config.min_segment_gap == 5.0

    def test_two_collinear_segments_separated_5px(self) -> None:
        """Two collinear segments separated to ≥5px with custom min_gap=5."""
        waypoints_a = [Point(0, 0), Point(0, 100), Point(100, 100), Point(100, 0)]
        waypoints_b = [Point(0, 0), Point(0, 100), Point(100, 100), Point(100, 0)]

        result = displace_collinear_segments([waypoints_a, waypoints_b], min_gap=5.0)

        seg_a_y = result[0][1].y
        seg_b_y = result[1][1].y
        separation = abs(seg_a_y - seg_b_y)

        assert separation >= 5.0, f"Separation {separation}px must be >= 5.0px (custom gap)"


# ---------------------------------------------------------------------------
# Feature 018 — _repair_orthogonality: last-resort removal of diagonal segments
# ---------------------------------------------------------------------------


def _diag(pts):
    return [i for i in range(len(pts) - 1) if abs(pts[i].x - pts[i + 1].x) > 0.5 and abs(pts[i].y - pts[i + 1].y) > 0.5]


class TestRepairOrthogonality:
    def test_moves_interior_point_along_previous_axis(self) -> None:
        from src.pyArchimate.view.layout.routing.segment_separation import _repair_orthogonality

        pts = [Point(413, 68), Point(413, 80), Point(747, 83)]
        out = _repair_orthogonality(pts)
        assert out == [Point(413, 68), Point(413, 83), Point(747, 83)]

    def test_endpoints_never_move(self) -> None:
        from src.pyArchimate.view.layout.routing.segment_separation import _repair_orthogonality

        pts = [Point(60, 588), Point(60, 600), Point(65, 987)]
        out = _repair_orthogonality(pts)
        assert (out[0], out[-1]) == (pts[0], pts[-1])
        assert _diag(out) == []

    def test_first_segment_moves_second_point(self) -> None:
        from src.pyArchimate.view.layout.routing.segment_separation import _repair_orthogonality

        pts = [Point(0, 0), Point(100, 5), Point(100, 200)]
        out = _repair_orthogonality(pts)
        assert out == [Point(0, 0), Point(100, 0), Point(100, 200)]

    def test_two_point_diagonal_gets_elbow(self) -> None:
        from src.pyArchimate.view.layout.routing.segment_separation import _repair_orthogonality

        out = _repair_orthogonality([Point(0, 0), Point(100, 50)])
        assert len(out) == 3
        assert _diag(out) == []

    def test_orthogonal_unchanged(self) -> None:
        from src.pyArchimate.view.layout.routing.segment_separation import _repair_orthogonality

        pts = [Point(0, 0), Point(10, 0), Point(10, 10)]
        assert _repair_orthogonality(pts) == pts

    def test_randomized(self) -> None:
        import random

        from src.pyArchimate.view.layout.routing.segment_separation import _repair_orthogonality

        rng = random.Random(18)
        for _ in range(500):
            pts = [Point(float(rng.randrange(500)), float(rng.randrange(500))) for _ in range(rng.randint(2, 7))]
            out = _repair_orthogonality(pts)
            assert _diag(out) == [], (pts, out)
            assert (out[0], out[-1]) == (pts[0], pts[-1])


class TestDisplacementSafety:
    """Feature 018: displacement must not move anchors nor push segments into nodes."""

    def test_terminal_segments_keep_anchors(self) -> None:
        a = [Point(0, 0), Point(0, 100), Point(200, 100)]
        b = [Point(0, 50), Point(0, 150), Point(-100, 150)]  # first segment collinear with a's first
        out = displace_collinear_segments([a, b], 20.0)
        assert out[0][0] == a[0] and out[0][-1] == a[-1]
        assert out[1][0] == b[0] and out[1][-1] == b[-1]

    def test_displacement_avoids_obstacle(self) -> None:
        from src.pyArchimate.view.layout.utils.geometry import Rectangle

        # Two connections share the interior horizontal corridor y=100 from x=100..400.
        a = [Point(100, 0), Point(100, 100), Point(400, 100), Point(400, 300)]
        b = [Point(150, 0), Point(150, 100), Point(350, 100), Point(350, 300)]
        # A node sits just above the corridor: displacing upward by 10 would enter it.
        node = Rectangle(200, 80, 50, 15)
        out = displace_collinear_segments([a, b], 20.0, obstacles=[node])
        for wps in out:
            for p, q in zip(wps, wps[1:], strict=False):
                if abs(p.y - q.y) < 0.5 and min(p.x, q.x) < 200 and max(p.x, q.x) > 250:
                    assert not (80 < p.y < 95), f"segment pushed into node: {p}->{q}"


class TestPixelSnap:
    """Feature 018: final routes are exactly orthogonal on whole pixels (lossless .archimate round-trip)."""

    def test_half_pixel_tilt_removed(self) -> None:
        from src.pyArchimate.view.layout.routing.segment_separation import _snap_route_to_pixels

        pts = [Point(206, 323.5), Point(244, 323.5), Point(244, 220), Point(204, 220), Point(775, 220.5), Point(813, 220.5)]
        out = _snap_route_to_pixels(pts)
        assert all(float(p.x).is_integer() and float(p.y).is_integer() for p in out)
        assert all(p.x == q.x or p.y == q.y for p, q in zip(out, out[1:], strict=False)), out

    def test_randomized_exact(self) -> None:
        import random

        from src.pyArchimate.view.layout.routing.segment_separation import _snap_route_to_pixels

        rng = random.Random(18)
        for _ in range(300):
            pts = [Point(rng.uniform(0, 900), rng.uniform(0, 900))]
            for k in range(rng.randint(1, 6)):
                last = pts[-1]
                jitter = rng.choice([0.0, 0.25, 0.5])
                step = rng.uniform(-200, 200)
                pts.append(Point(last.x + step, last.y + jitter) if k % 2 else Point(last.x + jitter, last.y + step))
            out = _snap_route_to_pixels(pts)
            assert all(p.x == q.x or p.y == q.y for p, q in zip(out, out[1:], strict=False)), (pts, out)


class TestDisplacementAvoidsNeighbours:
    """Feature 018 (post-T038): a displaced segment must not land on another route."""

    def test_does_not_land_on_third_route(self) -> None:
        # a and b share y=580 (x 410..740 / 650..1220); c already sits at y=590 (650..980).
        a = [Point(747, 563), Point(747, 580), Point(413, 580), Point(413, 548)]
        b = [Point(653, 563), Point(653, 580), Point(1227, 580), Point(1227, 553)]
        c = [Point(987, 548), Point(987, 590), Point(653, 590), Point(653, 548)]
        out = displace_collinear_segments([a, b, c], 10.0)
        ys = sorted({out[0][1].y, out[1][1].y, out[2][1].y})
        assert len(ys) == 3, f"segments still share a y: {[o[1].y for o in out]}"
        assert all(abs(p - q) >= 10.0 - 0.5 for p, q in zip(ys, ys[1:], strict=False)), ys


class TestTerminalRunSeparation:
    """Feature 018 (post-T038): routes arriving ALONG a node edge must not share the stub column."""

    def test_parallel_terminal_runs_pushed_outward(self) -> None:
        from src.pyArchimate.view.layout.routing.segment_separation import separate_terminal_runs
        from src.pyArchimate.view.layout.utils.geometry import Rectangle

        node = Rectangle(280, 520, 120, 55)  # right edge x = 400; stub column x = 413
        # route 1 arrives at (413, 548) coming down x=413; route 2 leaves (413, 563) going down x=413
        r1 = [Point(747, 563), Point(747, 590), Point(413, 590), Point(413, 548)]
        r2 = [Point(413, 563), Point(413, 600), Point(1227, 600), Point(1227, 553)]
        ends = {(0, -1): node, (1, 0): node}
        out = separate_terminal_runs([r1, r2], ends, 10.0)
        # anchors unchanged
        assert out[0][-1] == r1[-1] and out[1][0] == r2[0]
        # still orthogonal
        for w in out:
            assert all(p.x == q.x or p.y == q.y for p, q in zip(w, w[1:], strict=False)), w
        # the two vertical runs beside the node no longer share x
        def run_x(w, end):
            """x of the first vertical segment met walking from the anchor (at most 2 segments in)."""
            pts = w if end == 0 else list(reversed(w))
            for p, q in zip(pts[:3], pts[1:3], strict=False):
                if p.x == q.x and p.y != q.y:
                    return p.x
            return None

        xs = {run_x(out[0], -1), run_x(out[1], 0)}
        assert None not in xs and len(xs) == 2, out
        assert all(x is not None and x >= 400 for x in xs), "runs must be pushed AWAY from the node"


class TestShiftNeverBacktracks:
    """Feature 018: a displaced segment must not create a U-turn nor touch a node border."""

    def test_no_uturn_past_anchor(self) -> None:
        from src.pyArchimate.view.layout.utils.geometry import Rectangle

        tgt = Rectangle(500, 980, 120, 55)
        a = [Point(560, 113), Point(560, 110), Point(650, 110), Point(650, 940), Point(607, 940), Point(607, 942)]
        b = [Point(700, 900), Point(700, 940), Point(600, 940), Point(600, 930), Point(400, 930)]
        out = displace_collinear_segments([a, b], 20.0, obstacles=[tgt])
        route = out[0]
        for p, q, r in zip(route, route[1:], route[2:], strict=False):
            same_x = p.x == q.x == r.x
            same_y = p.y == q.y == r.y
            if same_x:
                assert (q.y - p.y) * (r.y - q.y) >= 0, route
            if same_y:
                assert (q.x - p.x) * (r.x - q.x) >= 0, route
        assert all(not (s.y == 980 and 500 <= s.x <= 620) for s in route[1:-1]), "touches target border"
