"""Tests for scripts/validate_routing.py (feature 018, US3 / T042)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from src.pyArchimate import ArchiType, Model
from src.pyArchimate.view import Point as ViewPoint

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "validate_routing.py"


def _write_model(tmp_path: Path, diagonal: bool, name: str = "m.archimate") -> Path:
    model = Model("cli")
    a = model.add(ArchiType.ApplicationComponent, "A")
    b = model.add(ArchiType.ApplicationComponent, "B")
    rel = model.add_relationship(source=a, target=b, rel_type="Serving")
    view = model.add(ArchiType.View, "V")
    na = view.add(a, x=40, y=40, w=120, h=55)
    nb = view.add(b, x=400, y=300, w=120, h=55)
    conn = view.add_connection(ref=rel, source=na, target=nb)
    if not diagonal:
        # orthogonal L-route on whole pixels, starting/ending on the node borders
        conn.add_bendpoint(ViewPoint(160, 68), ViewPoint(460, 68), ViewPoint(460, 300))
    path = tmp_path / name
    model.write(str(path))
    return path


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)


def test_good_file_exits_zero(tmp_path) -> None:
    res = _run(str(_write_model(tmp_path, diagonal=False)))
    assert res.returncode == 0, res.stdout + res.stderr
    assert "1/1 pass" in res.stdout


def test_diagonal_exits_one(tmp_path) -> None:
    res = _run(str(_write_model(tmp_path, diagonal=True)))
    assert res.returncode == 1
    assert "diagonal" in res.stdout


def test_multiple_files_worst_exit_code(tmp_path) -> None:
    good = _write_model(tmp_path, diagonal=False, name="good.archimate")
    bad = _write_model(tmp_path, diagonal=True, name="bad.archimate")
    assert _run(str(good), str(bad)).returncode == 1


@pytest.mark.parametrize(
    "args",
    [
        ["does-not-exist.archimate"],
        ["--range", "0.6", "0.4", "PLACEHOLDER"],
        ["--anchor-model", "nope", "PLACEHOLDER"],
        ["image.png"],
    ],
)
def test_usage_errors_exit_two(tmp_path, args: list[str]) -> None:
    good = str(_write_model(tmp_path, diagonal=False))
    if args == ["image.png"]:
        png = tmp_path / "image.png"
        png.write_bytes(b"\x89PNG")
        args = [str(png)]
    res = _run(*[good if a == "PLACEHOLDER" else a for a in args])
    assert res.returncode == 2, res.stdout + res.stderr


def test_chopbox_and_corner_clearance_honoured(tmp_path) -> None:
    path = _write_model(tmp_path, diagonal=False)
    # endpoint on A's right edge at y=68 → (68-40)/55 = 50.9 %: passes 0.20, passes chopbox (on border)
    assert _run("--anchor-model", "chopbox", "--corner-clearance-pct", "0.20", str(path)).returncode == 0
    # an explicit range that excludes 50 % must fail
    assert _run("--range", "0.6", "0.9", str(path)).returncode == 1


def test_output_includes_crossing_summary(tmp_path) -> None:
    """Feature 019: the report ends with the crossings line (total / straight-line / excess)."""
    res = _run(str(_write_model(tmp_path, diagonal=False)))
    assert "crossings: total=0 straight-line=0 excess=0" in res.stdout
