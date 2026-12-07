"""The jArchi getting-started guide's example model, images and commands work (feature 021, T042).

Covers ``examples/jarchi/`` (model + scripts) and ``docs/guides/jarchi-getting-started.rst``.
"""

from __future__ import annotations

import re
import shlex
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest

from src.pyArchimate import Model
from src.pyArchimate.bridge import run_request
from src.pyArchimate.view.layout import validate_routing
from tests.helpers.bridge_request import to_request
from tests.helpers.subprocess_env import src_env

from .test_bridge_parity import apply_routes, children_outside, sibling_overlaps

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples" / "jarchi"
MODEL_FILE = EXAMPLES / "getting-started.archimate"
GENERATOR = EXAMPLES / "make_getting_started_model.py"
PAGE = ROOT / "docs" / "guides" / "jarchi-getting-started.rst"
VIEW_ROUTE = "1 – Tidy my connections"
VIEW_LAYOUT = "2 – Arrange this mess"


def load_views() -> dict[str, Any]:
    model = Model("getting-started")
    model.read(str(MODEL_FILE))
    return {view.name: view for view in model.views}


def _segment_hits_box(p: tuple[float, float], q: tuple[float, float], node: Any) -> bool:
    """Liang-Barsky: does segment p-q pass through the inside of ``node``'s box?"""
    t0, t1 = 0.0, 1.0
    dx, dy = q[0] - p[0], q[1] - p[1]
    for edge_p, edge_q in (
        (-dx, p[0] - node.x),
        (dx, node.x + node.w - p[0]),
        (-dy, p[1] - node.y),
        (dy, node.y + node.h - p[1]),
    ):
        if edge_p == 0:
            if edge_q <= 0:
                return False
            continue
        t = edge_q / edge_p
        if edge_p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 >= t1:
            return False
    return True


def straight_lines_through_boxes(view: Any) -> int:
    """Connections whose straight centre-to-centre line crosses an element box other than its ends."""
    boxes = [n for n in view.model.nodes_dict.values() if n.view is view and n.concept is not None]
    hits = 0
    for conn in view.conns:
        src, tgt = conn.source, conn.target
        p = (src.x + src.w / 2, src.y + src.h / 2)
        q = (tgt.x + tgt.w / 2, tgt.y + tgt.h / 2)
        if any(_segment_hits_box(p, q, n) for n in boxes if n is not src and n is not tgt):
            hits += 1
    return hits


# --------------------------------------------------------------------------- example model


def test_model_has_the_two_example_views() -> None:
    assert sorted(load_views()) == [VIEW_ROUTE, VIEW_LAYOUT]


def test_generator_reproduces_the_committed_file(tmp_path: Path) -> None:
    out = tmp_path / "out.archimate"
    script = (
        "import runpy, pathlib, sys;"
        f"ns = runpy.run_path({str(GENERATOR)!r}, run_name='lib');"
        "ns['write_reproducible'](ns['build_model'](), pathlib.Path(sys.argv[1]))"
    )
    subprocess.run([sys.executable, "-c", script, str(out)], check=True, cwd=ROOT)
    # Compare what is inside the zip, not its compressed bytes: zlib builds differ (Python 3.14
    # on Windows compresses the same XML differently).
    assert _zip_entries(out) == _zip_entries(MODEL_FILE), "run make_getting_started_model.py and commit the result"


def _zip_entries(path: Path) -> list[tuple[str, tuple[int, ...], bytes]]:
    with zipfile.ZipFile(path) as archive:
        return [(info.filename, info.date_time, archive.read(info)) for info in archive.infolist()]


def test_view_1_auto_route_goes_around_the_boxes() -> None:
    view = load_views()[VIEW_ROUTE]
    assert all(not c.bendpoints for c in view.conns), "view 1 starts with straight lines"
    assert straight_lines_through_boxes(view) >= 3, "the example must show lines passing through boxes"
    before = {n.uuid: (n.x, n.y, n.w, n.h) for n in view.model.nodes_dict.values() if n.view is view}

    result = run_request(to_request(view, "route"))["views"][0]

    assert result["status"] == "updated"
    assert result["nodes"] == []
    assert len(result["connections"]) == len(view.conns)
    assert result["warnings"] == [], "the showcase run should print no warning"
    apply_routes(view, result)
    report = validate_routing(view)
    assert report.ok, report.format()
    assert before == {n.uuid: (n.x, n.y, n.w, n.h) for n in view.model.nodes_dict.values() if n.view is view}


def test_view_2_auto_layout_removes_overlaps_and_keeps_the_group() -> None:
    view = load_views()[VIEW_LAYOUT]
    assert len(sibling_overlaps(view)) >= 5, "the example must start as a pile of overlapping boxes"
    request = to_request(view, "layout")

    result = run_request(request)["views"][0]

    assert result["status"] == "updated"
    laid_out = load_views()[VIEW_LAYOUT]
    from src.pyArchimate.view.layout import apply_layout

    apply_layout(laid_out)
    assert sibling_overlaps(laid_out) == []
    assert children_outside(laid_out) == []
    kinds = {n["kind"] for n in request["views"][0]["nodes"]}
    assert {"note", "group", "element"} <= kinds
    moved = {n["id"] for n in result["nodes"]}
    assert moved, "layout must move nodes"


# --------------------------------------------------------------------------- guide page


def _page() -> str:
    if not PAGE.exists():
        pytest.fail(f"{PAGE.relative_to(ROOT)} is missing (task T045)")
    return PAGE.read_text(encoding="utf-8")


def test_page_targets_exist() -> None:
    text = _page()
    targets = re.findall(r"^\s*\.\. (?:image|figure|literalinclude):: (\S+)", text, re.MULTILINE)
    targets += re.findall(r":download:`[^`<]*<([^>]+)>`", text)
    targets += re.findall(r":download:`([^`<]+)`", text)
    assert targets, "the page should show images and offer the example model for download"
    missing = [t for t in targets if not (PAGE.parent / t).resolve().exists()]
    assert missing == []


def _bridge_commands(text: str) -> list[list[str]]:
    commands = []
    for block in re.findall(r"\.\. code-block:: console\n\n((?:(?:   .*)?\n)+)", text):
        for line in block.splitlines():
            line = line.strip()
            if line.startswith("$ ") and "-m pyArchimate.bridge" in line:
                argv = shlex.split(line[2:])
                commands.append([sys.executable] + argv[argv.index("-m") :])
    return commands


def test_page_bridge_commands_run() -> None:
    commands = _bridge_commands(_page())
    assert commands, "the page should show the 'python -m pyArchimate.bridge version' check"
    for argv in commands:
        done = subprocess.run(argv, capture_output=True, text=True, cwd=ROOT, check=False, env=src_env())
        assert done.returncode == 0, (argv, done.stderr)


def test_page_installer_commands_point_to_the_installer() -> None:
    text = _page()
    paths = re.findall(r"(scripts[/\\]jarchi[/\\]install\.py)", text)
    assert len(paths) >= 2, "the page should show the installer command for macOS/Linux and Windows"
    assert (ROOT / "scripts" / "jarchi" / "install.py").is_file()
