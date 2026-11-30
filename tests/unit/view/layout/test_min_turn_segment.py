"""Tests for geometry utilities including _enforce_min_turn_segment (FR-024, SC-012).

Verify that segments following 90° bends are enforced to minimum length,
except the terminal arrival segment.
"""

import pytest

from src.pyArchimate.view.layout.routing.segment_separation import _enforce_min_turn_segment
from src.pyArchimate.view.layout.utils.geometry import Point


class TestEnforceMinTurnSegment40px:
    """Default min_turn_segment is 40px per FR-024."""

    def test_l_shape_short_post_turn_extended_to_40px(self) -> None:
        """L-shape with short middle post-turn segment extended to 40px.

        Path: (0,0) → (100,0) [horizontal 100px]
                    → (100,30) [vertical 30px—short post-turn, NOT terminal]
                    → (150,30) [horizontal—terminal, not extended]

        Feature 018: the only way to extend is to move the fixed arrival point, so the
        extension is skipped and the path is returned unchanged.
        """
        waypoints = [
            Point(0, 0),
            Point(100, 0),
            Point(100, 30),  # First L-turn post-turn — 30px, should extend to 40px
            Point(150, 30),  # Terminal segment — should NOT be extended even if short
        ]

        result = _enforce_min_turn_segment(waypoints, min_len=40)

        # Feature 018 (RC-2): extending p2→p3 would require moving the fixed target
        # anchor (150,30) to keep p3→p4 horizontal; moving p3 alone created a diagonal
        # (100,40)→(150,30). The extension is therefore skipped: path stays orthogonal.
        assert result == waypoints, f"Extension must be skipped when it would tilt the arrival, got {result}"

    def test_conforming_path_unchanged(self) -> None:
        """Path with post-turn segment ≥ 40px unchanged."""
        waypoints = [
            Point(0, 0),
            Point(100, 0),
            Point(100, 50),  # 50px post-turn — already good
        ]

        result = _enforce_min_turn_segment(waypoints, min_len=40)

        # Should be unchanged
        assert result == waypoints, "Conforming path should remain unchanged"

    def test_consecutive_l_turns_first_enforced(self) -> None:
        """First L-turn enforced, second (terminal) L-turn NOT enforced.

        Path: (0,0) → (100,0) → (100,30) → (200,30) → (200,50)
        First L-turn post-turn: 30px (short—should extend)
        Second L-turn: terminal (should NOT extend even if short)

        After enforce: (0,0) → (100,0) → (100,40) → (200,40) → (200,50)
        (feature 018: the horizontal segment moves as a whole, so it stays orthogonal)
        """
        waypoints = [
            Point(0, 0),
            Point(100, 0),
            Point(100, 30),  # First post-turn — 30px, should extend to 40px
            Point(200, 30),  # Intermediate
            Point(200, 50),  # Terminal L-turn — do NOT extend
        ]

        result = _enforce_min_turn_segment(waypoints, min_len=40)

        # First L-turn: extends y=30 → y=40 at point 2
        assert result[2] == Point(100, 40), f"First post-turn should extend to 40px, got {result[2]}"
        # Intermediate point moves with p3 so (100,40)→(200,40) stays horizontal (RC-2)
        assert result[3] == Point(200, 40), f"Intermediate point must shift with p3, got {result[3]}"
        # Terminal segment: unchanged (do not extend short final segment)
        assert result[4] == Point(200, 50), f"Terminal segment should remain at 50, got {result[4]}"

    def test_terminal_arrival_segment_not_extended(self) -> None:
        """Terminal arrival segment (last segment) is NOT extended.

        Path: (0,0) → (100,0) → (100,30) [terminal—10px post-turn but do NOT extend]

        After enforce: (0,0) → (100,0) → (100,30) [unchanged]
        """
        waypoints = [
            Point(0, 0),
            Point(100, 0),
            Point(100, 30),  # Last segment — skip enforcement even if < 40px
        ]

        result = _enforce_min_turn_segment(waypoints, min_len=40)

        # Terminal segment should NOT be extended
        assert result[2] == Point(100, 30), f"Terminal segment should NOT be extended; got {result[2]}"

    def test_single_segment_path_is_noop(self) -> None:
        """Single-segment path (no bends) is no-op."""
        waypoints = [
            Point(0, 0),
            Point(100, 0),  # Only one segment — no post-turn to enforce
        ]

        result = _enforce_min_turn_segment(waypoints, min_len=40)

        # Should be unchanged (no bends)
        assert result == waypoints, "Single segment path should be unchanged"


class TestEnforceMinTurnSegmentCustom:
    """Custom min_turn_segment values are honored."""

    def test_custom_20px_floor_not_40px(self) -> None:
        """Custom min_turn_segment=20 enforces 20px, not 40px (for non-terminal L-turns).

        Path: (0,0) → (100,0) → (100,15) → (200,15) → (200,80)
        First L-turn post-turn: 15px (should extend to 20px with min_len=20)

        With min_turn_segment=20:
        Expected: (0,0) → (100,0) → (100,20) → (200,20) → (200,80) [20px floor, not 40px]
        """
        waypoints = [
            Point(0, 0),
            Point(100, 0),
            Point(100, 15),  # 15px post-turn — should extend to 20px
            Point(200, 15),  # Intermediate — shifts with p3 to stay orthogonal (feature 018)
            Point(200, 80),  # Terminal anchor — never moved
        ]

        result = _enforce_min_turn_segment(waypoints, min_len=20)

        # Should extend to 20px (not 40px) — respects custom min_len
        assert result[2] == Point(100, 20), f"With min_len=20, should extend to 20px; got {result[2]}"
        assert result[3] == Point(200, 20), f"Intermediate point must shift with p3; got {result[3]}"
        assert result[4] == Point(200, 80), f"Terminal anchor must remain unchanged; got {result[4]}"


# ---------------------------------------------------------------------------
# Feature 018 / T017 — extension must never introduce diagonal segments (RC-2)
# ---------------------------------------------------------------------------

_REGRESSION_JOGS = [
    [(413, 68), (413, 80), (410, 80), (410, 83), (747, 83)],
    [(747, 563), (650, 563), (650, 590), (413, 590), (413, 548)],
    [(987, 548), (987, 580), (750, 580), (750, 548), (653, 548)],
    [(413, 563), (510, 563), (510, 600), (1210, 600), (1210, 542), (1227, 542)],
    [(653, 563), (653, 570), (730, 570), (730, 590), (1200, 590), (1200, 553), (1227, 553)],
    [(1227, 563), (1227, 560), (1230, 560), (1230, 990), (413, 990), (413, 1012)],
    [(413, 1043), (413, 1070), (730, 1070), (730, 1043), (747, 1043)],
]


def _diagonals(pts: list[Point]) -> list[int]:
    return [i for i in range(len(pts) - 1) if abs(pts[i].x - pts[i + 1].x) > 0.5 and abs(pts[i].y - pts[i + 1].y) > 0.5]


def _random_orthogonal(rng) -> list[Point]:
    pts = [Point(float(rng.randrange(0, 1000)), float(rng.randrange(0, 1000)))]
    horizontal = rng.random() < 0.5
    for _ in range(rng.randint(2, 8)):
        step = float(rng.choice([-1, 1]) * rng.randint(1, 120))
        last = pts[-1]
        pts.append(Point(last.x + step, last.y) if horizontal else Point(last.x, last.y + step))
        horizontal = not horizontal
    return pts


class TestMinTurnNeverCreatesDiagonals:
    @pytest.mark.parametrize("jog", _REGRESSION_JOGS)
    def test_regression_jogs(self, jog) -> None:
        out = _enforce_min_turn_segment([Point(float(x), float(y)) for x, y in jog], 40)
        assert _diagonals(out) == [], out

    @pytest.mark.parametrize("jog", _REGRESSION_JOGS)
    def test_endpoints_preserved(self, jog) -> None:
        pts = [Point(float(x), float(y)) for x, y in jog]
        out = _enforce_min_turn_segment(pts, 40)
        assert (out[0], out[-1]) == (pts[0], pts[-1])

    def test_randomized_orthogonal_polylines(self) -> None:
        import random

        rng = random.Random(18)
        for _ in range(500):
            pts = _random_orthogonal(rng)
            out = _enforce_min_turn_segment(pts, 40)
            assert _diagonals(out) == [], (pts, out)
            assert (out[0], out[-1]) == (pts[0], pts[-1])


class TestMinTurnBackwardShift:
    """Feature 018: when the target anchor blocks forward extension, lengthen backwards."""

    def test_v_then_h_shifts_previous_vertical_away(self) -> None:
        pts = [Point(413, 68), Point(740, 68), Point(740, 28), Point(747, 28), Point(747, 88)]
        out = _enforce_min_turn_segment(pts, 40)
        assert out == [Point(413, 68), Point(707, 68), Point(707, 28), Point(747, 28), Point(747, 88)]

    def test_h_then_v_shifts_previous_horizontal_away(self) -> None:
        pts = [Point(173, 1048), Point(173, 1080), Point(970, 1080), Point(970, 1048), Point(987, 1048)]
        out = _enforce_min_turn_segment(pts, 40)
        assert out[2] == Point(970, 1088)
        assert out[1] == Point(173, 1088)
        assert (out[0], out[-1]) == (pts[0], pts[-1])

    def test_backward_shift_skipped_when_it_hits_obstacle(self) -> None:
        from src.pyArchimate.view.layout.utils.geometry import Rectangle

        pts = [Point(173, 1048), Point(173, 1080), Point(970, 1080), Point(970, 1048), Point(987, 1048)]
        blocker = Rectangle(500, 1084, 50, 80)  # covers every candidate shift (1088, 1108, 1128)
        out = _enforce_min_turn_segment(pts, 40, obstacles=[blocker])
        assert out == pts

    def test_backward_shift_steps_past_obstacle(self) -> None:
        from src.pyArchimate.view.layout.utils.geometry import Rectangle

        pts = [Point(173, 1048), Point(173, 1080), Point(970, 1080), Point(970, 1048), Point(987, 1048)]
        blocker = Rectangle(500, 1084, 50, 20)  # blocks the minimal shift to y=1088 only
        out = _enforce_min_turn_segment(pts, 40, obstacles=[blocker])
        assert out[1] == Point(173, 1108)
        assert out[2] == Point(970, 1108)

    def test_is_blocked_callback_rejects_shift(self) -> None:
        pts = [Point(173, 1048), Point(173, 1080), Point(970, 1080), Point(970, 1048), Point(987, 1048)]
        assert _enforce_min_turn_segment(pts, 40, is_blocked=lambda segs: True) == pts

    def test_start_anchor_never_moves(self) -> None:
        pts = [Point(0, 0), Point(100, 0), Point(100, 30), Point(150, 30)]
        assert _enforce_min_turn_segment(pts, 40) == pts
