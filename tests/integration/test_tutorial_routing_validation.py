"""Acceptance test for feature 018: the tutorial outputs pass validate_routing.

Regenerates ``examples/tutorial_auto_layout_routing.py`` into a temporary directory and
checks the SVG, ``.archimate`` and ``.xml`` outputs: every connection orthogonal, no
skipped connection, endpoints inside the configured edge range (SC-001, SC-002, FR-008).
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import statistics
import time
from pathlib import Path
from types import ModuleType
from typing import Literal

import coverage
import pytest

from src.pyArchimate.view.layout import RoutingConfig, validate_routing

TUTORIAL = Path(__file__).resolve().parents[2] / "examples" / "tutorial_auto_layout_routing.py"
# Same spacing rules the tutorial routes with (examples/tutorial_auto_layout_routing.py::routing_config,
# which the tutorial also validates with): the hairpin check uses min_segment_gap, so validating
# with the 20 px default would flag 10-20 px jogs the tutorial's own 10 px setting allows.
TUTORIAL_CONFIG = RoutingConfig(
    corner_clearance_pct=0.20, corner_clearance_min=10.0, node_clearance=0, min_segment_gap=10.0
)
ROUTE_BUDGET_MS = 200.0  # constitution IV / FR-008
TIMING_RUNS = 5


def _load_tutorial() -> ModuleType:
    spec = importlib.util.spec_from_file_location("tutorial_auto_layout_routing", TUTORIAL)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def tutorial_outputs(tmp_path_factory) -> dict[str, object]:
    module = _load_tutorial()
    out = tmp_path_factory.mktemp("tutorial018")
    module.HERE = out  # type: ignore[attr-defined]
    with contextlib.redirect_stdout(io.StringIO()) as log:
        module.main()  # type: ignore[attr-defined]
    return {
        "svg": out / "tutorial_03_after_routing.svg",
        "archimate": out / "tutorial_result.archimate",
        "xml": out / "tutorial_result.xml",
        "log": log.getvalue(),
        "module": module,
    }


def test_no_skipped_connections(tutorial_outputs) -> None:
    log = str(tutorial_outputs["log"])
    assert "skipped connection" not in log, log
    assert "[auto_route]  success=True" in log


@pytest.mark.parametrize(
    ("kind", "anchor_model"),
    [
        ("svg", "projection"),
        ("archimate", "projection"),
        ("xml", "projection"),
        ("archimate", "orthogonal"),
        ("xml", "orthogonal"),
    ],
)
def test_outputs_pass_validation(
    tutorial_outputs, kind: str, anchor_model: Literal["projection", "orthogonal"]
) -> None:
    report = validate_routing(tutorial_outputs[kind], anchor_model=anchor_model, config=TUTORIAL_CONFIG)
    assert len(report.connections) == 20
    assert report.ok, report.format()


@pytest.mark.parametrize("pct", [0.20, 0.10])
def test_edge_range_from_config(tutorial_outputs, pct: float) -> None:
    """T032: endpoints stay inside [p, 1-p] for the tutorial (0.20) and default (0.10) configs."""
    report = validate_routing(tutorial_outputs["svg"], config=RoutingConfig(corner_clearance_pct=pct))
    assert not [v for c in report.connections for v in c.violations if v.kind == "edge_fraction"], report.format()


@contextlib.contextmanager
def _coverage_paused():
    """Suspend any active ``coverage.py`` tracing for the duration of the block.

    Line/branch tracing instruments every call in ``src/``, which dominates the
    wall-clock time of a tight budget like this one — the default ``pytest``
    invocation runs with ``--cov=src`` (see ``pyproject.toml``), so without this
    the measured time reflects tracer overhead, not ``auto_route`` itself.
    """
    cov = coverage.Coverage.current()
    if cov is None:
        yield
        return
    cov.stop()
    try:
        yield
    finally:
        cov.start()


@pytest.mark.slow  # wall-clock budget: runs serially, never next to parallel workers
def test_auto_route_within_budget(tutorial_outputs) -> None:
    """FR-008: auto_route on the tutorial stays within 200 ms (median of 5 runs)."""
    module = tutorial_outputs["module"]
    timings = []
    for _ in range(TIMING_RUNS):
        with contextlib.redirect_stdout(io.StringIO()):
            _model, view = module.build_messy_model()  # type: ignore[attr-defined]
            module.run_auto_layout(view)  # type: ignore[attr-defined]
            with _coverage_paused():
                start = time.perf_counter()
                module.run_auto_route(view)  # type: ignore[attr-defined]
                elapsed_ms = (time.perf_counter() - start) * 1000
        timings.append(elapsed_ms)
    assert statistics.median(timings) <= ROUTE_BUDGET_MS, f"auto_route median {statistics.median(timings):.0f} ms"


def _exact_overlaps(view) -> list[str]:
    """Pairs of segments from different connections lying on the same line with overlapping range."""
    segs = [(c, a, b) for c in view.conns for a, b in zip(c.bendpoints, c.bendpoints[1:], strict=False)]
    found = []
    for i, (c1, a1, b1) in enumerate(segs):
        for c2, a2, b2 in segs[i + 1 :]:
            if c1 is c2:
                continue
            if a1.x == b1.x == a2.x == b2.x and a1.y != b1.y and a2.y != b2.y:
                lo, hi = max(min(a1.y, b1.y), min(a2.y, b2.y)), min(max(a1.y, b1.y), max(a2.y, b2.y))
            elif a1.y == b1.y == a2.y == b2.y and a1.x != b1.x and a2.x != b2.x:
                lo, hi = max(min(a1.x, b1.x), min(a2.x, b2.x)), min(max(a1.x, b1.x), max(a2.x, b2.x))
            else:
                continue
            if hi > lo:
                found.append(f"{c1.uuid[:8]}/{c2.uuid[:8]} at ({a1.x},{a1.y})")
    return found


@pytest.mark.parametrize("grid_size", [60.0, 120.0, 240.0])
def test_no_overlapping_parallel_segments(tutorial_outputs, grid_size: float) -> None:
    """Post-T038 finding: segments of different connections must never share a line (any grid)."""
    module = tutorial_outputs["module"]
    with contextlib.redirect_stdout(io.StringIO()):
        _model, view = module.build_messy_model()  # type: ignore[attr-defined]
        from pyArchimate.view.layout import LayoutConfig, auto_layout

        auto_layout(view, LayoutConfig(grid_size=grid_size, margin=40.0, layer_direction="vertical"))
        module.run_auto_route(view)  # type: ignore[attr-defined]
    assert _exact_overlaps(view) == []


@pytest.mark.parametrize("grid_size", [60.0, 80.0, 240.0])
def test_no_pair_of_connections_crosses_twice(tutorial_outputs, grid_size: float) -> None:
    """Two connections must not cross each other twice (e.g. App Server→Cache Service and
    DB Server→Database Service formed nested U shapes); resolve_double_crossings swaps them."""
    from src.pyArchimate.view.layout.routing.segment_separation import count_crossings

    module = tutorial_outputs["module"]
    with contextlib.redirect_stdout(io.StringIO()):
        _model, view = module.build_messy_model()  # type: ignore[attr-defined]
        from pyArchimate.view.layout import LayoutConfig, auto_layout

        auto_layout(view, LayoutConfig(grid_size=grid_size, margin=40.0, layer_direction="vertical"))
        module.run_auto_route(view)  # type: ignore[attr-defined]
    routes = [list(c.bendpoints) for c in view.conns]
    twice = [
        (i, j)
        for i in range(len(routes))
        for j in range(i + 1, len(routes))
        if count_crossings(routes[i], routes[j]) >= 2
    ]
    assert twice == []
