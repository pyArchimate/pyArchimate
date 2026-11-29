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

import pytest

from src.pyArchimate.view.layout import RoutingConfig, validate_routing

TUTORIAL = Path(__file__).resolve().parents[2] / "examples" / "tutorial_auto_layout_routing.py"
TUTORIAL_CONFIG = RoutingConfig(corner_clearance_pct=0.20, corner_clearance_min=10.0, node_clearance=0)
ROUTE_BUDGET_MS = 200.0  # constitution IV / FR-008
TIMING_RUNS = 5


def _load_tutorial() -> ModuleType:
    spec = importlib.util.spec_from_file_location("tutorial_auto_layout_routing", TUTORIAL)
    assert spec is not None and spec.loader is not None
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
def test_outputs_pass_validation(tutorial_outputs, kind: str, anchor_model: Literal["projection", "orthogonal"]) -> None:
    report = validate_routing(tutorial_outputs[kind], anchor_model=anchor_model, config=TUTORIAL_CONFIG)
    assert len(report.connections) == 20
    assert report.ok, report.format()


@pytest.mark.parametrize("pct", [0.20, 0.10])
def test_edge_range_from_config(tutorial_outputs, pct: float) -> None:
    """T032: endpoints stay inside [p, 1-p] for the tutorial (0.20) and default (0.10) configs."""
    report = validate_routing(tutorial_outputs["svg"], config=RoutingConfig(corner_clearance_pct=pct))
    assert not [v for c in report.connections for v in c.violations if v.kind == "edge_fraction"], report.format()


def test_auto_route_within_budget(tutorial_outputs) -> None:
    """FR-008: auto_route on the tutorial stays within 200 ms (median of 5 runs)."""
    module = tutorial_outputs["module"]
    timings = []
    for _ in range(TIMING_RUNS):
        with contextlib.redirect_stdout(io.StringIO()):
            _model, view = module.build_messy_model()  # type: ignore[attr-defined]
            module.run_auto_layout(view)  # type: ignore[attr-defined]
            start = time.perf_counter()
            module.run_auto_route(view)  # type: ignore[attr-defined]
        timings.append((time.perf_counter() - start) * 1000)
    assert statistics.median(timings) <= ROUTE_BUDGET_MS, f"auto_route median {statistics.median(timings):.0f} ms"
