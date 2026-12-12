"""Feature 022 acceptance gates: crossing-aware node ordering in auto_layout.

The off-switch test proves ``LayoutConfig(crossing_ordering=False)`` reproduces the node
positions of develop ``c080dc2`` exactly (FR-006, SC-005), using the fingerprint frozen in T001.
"""

from __future__ import annotations

import contextlib
import functools
import importlib.util
import io
import json
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
LAYOUT_BASELINE = REPO_ROOT / "tests" / "integration" / "data" / "layout_baseline_022.json"


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses in the module resolve their own module by name
    spec.loader.exec_module(module)
    return module


def test_off_switch_identical_to_baseline() -> None:
    fp = _load("layout_fingerprint", REPO_ROOT / "scripts" / "layout_fingerprint.py")
    assert fp.check(LAYOUT_BASELINE, {"crossing_ordering": False}) == []


# ---------------------------------------------------------------------------
# Corpus gates: one shared run, ordering off and on alternating case by case so machine-speed
# drift hits both timings alike. Feature-018 rules with ordering on (in memory, after
# .archimate/.xml round-trip, both anchor models) are checked by test_routing_corpus.py, whose
# layout+route pipeline uses the default LayoutConfig (ordering on).
# ---------------------------------------------------------------------------

BASELINE_TOTAL = 4960  # develop c080dc2, ordering off (spec baseline table)
BASELINE_STRAIGHT = 4436
BASELINE_TUTORIAL_STRAIGHT = 2


@functools.cache
def _measure() -> ModuleType:
    return _load("measure_ordering", REPO_ROOT / "specs" / "022-crossing-aware-ordering" / "measure_ordering.py")


@functools.cache
def _corpus() -> tuple[list[Any], list[Any]]:
    mo = _measure()
    off, on = [], []
    for case, build in mo.bc.corpus_cases():
        off.append(mo.measure_view(case, build, False))
        on.append(mo.measure_view(case, build, True))
    return off, on


def _total(results: list[Any], name: str) -> int:
    return sum(getattr(r.summary, name) for r in results)


@pytest.mark.slow
def test_total_crossings_at_least_15pct_lower() -> None:  # SC-001
    _off, on = _corpus()
    assert _total(on, "total") <= int(BASELINE_TOTAL * 0.85)


@pytest.mark.slow
def test_straight_line_reference_at_least_15pct_lower() -> None:  # SC-002
    _off, on = _corpus()
    assert _total(on, "straight_line_reference") <= int(BASELINE_STRAIGHT * 0.85)


@pytest.mark.slow
def test_off_run_matches_baseline_and_no_violations() -> None:  # SC-003 (in memory), SC-005
    off, on = _corpus()
    # Ordering off keeps the pre-022 layout exactly (test_off_switch_identical_to_baseline); the
    # routing stage added by feature 022 (separate_overlapping_ends) may only remove crossings.
    assert _total(off, "total") <= BASELINE_TOTAL
    assert sum(r.failed for r in off + on) == 0


@pytest.mark.slow
def test_corpus_layout_route_time() -> None:  # SC-004
    off, on = _corpus()
    seconds = [sum(r.layout_ms + r.route_ms for r in run) / 1000 for run in (off, on)]
    assert seconds[1] <= 1.10 * seconds[0], f"{seconds[1]:.1f} s with ordering vs {seconds[0]:.1f} s without"


@pytest.mark.slow
def test_per_view_report_counts() -> None:  # SC-007
    mo = _measure()
    off, on = _corpus()
    counts = mo.tally(off, on)
    assert sum(counts.values()) == len(off)
    for a, b in zip(off, on, strict=True):
        delta = b.summary.total - a.summary.total
        assert mo.verdict(a, b) == ("better" if delta < 0 else "worse" if delta > 0 else "equal")


def test_tutorial_straight_line_not_worse() -> None:  # SC-006 (relaxed 2026-12-08)
    summary = _measure().tutorial_summary(True)
    assert summary.straight_line_reference <= BASELINE_TUTORIAL_STRAIGHT
    assert summary.double_pairs == 0


@pytest.mark.slow
def test_tutorial_routing_time_with_ordering(monkeypatch: pytest.MonkeyPatch) -> None:  # SC-004
    monkeypatch.syspath_prepend(str(REPO_ROOT / "examples"))
    import tutorial_auto_layout_routing as tut  # pyright: ignore[reportMissingImports]

    from src.pyArchimate.view.layout import auto_route
    from tests.unit.view.layout.test_auto_route import _coverage_paused

    timings = []
    for _ in range(3):
        with contextlib.redirect_stdout(io.StringIO()):
            _model, view = tut.build_messy_model()[:2]
            tut.run_auto_layout(view)
            with _coverage_paused():
                start = time.perf_counter()
                auto_route(view, tut.routing_config())
                timings.append((time.perf_counter() - start) * 1000)
    assert min(timings) <= 200.0, f"tutorial routing took {[round(t) for t in timings]} ms (limit 200 ms)"


# ---------------------------------------------------------------------------
# FR-010: only x/y of active top-level nodes change
# ---------------------------------------------------------------------------


def test_layout_keeps_sizes_and_excluded_nodes() -> None:
    from src.pyArchimate.view.layout import LayoutConfig, auto_layout
    from tests.integration.routing_corpus import ecommerce_view

    _model, view = ecommerce_view(0)
    excluded = [view.nodes[0].uuid, view.nodes[3].uuid]
    before = {n.uuid: (n.x, n.y, n.w, n.h) for n in view.nodes}
    with contextlib.redirect_stdout(io.StringIO()):
        assert auto_layout(view, LayoutConfig(excluded_element_ids=excluded)).success  # type: ignore[arg-type]
    for node in view.nodes:
        assert before[node.uuid][2:] == (node.w, node.h)
    for uuid in excluded:
        node = next(n for n in view.nodes if n.uuid == uuid)
        assert before[uuid][:2] == (node.x, node.y)
    placed = [n for n in view.nodes if n.uuid not in excluded]
    for i, a in enumerate(placed):
        for b in placed[i + 1 :]:
            assert not (a.x < b.x + b.w and b.x < a.x + a.w and a.y < b.y + b.h and b.y < a.y + a.h)


def test_nested_children_keep_their_relative_positions() -> None:
    from src.pyArchimate.bridge.protocol import BridgeRequest
    from src.pyArchimate.bridge.view_builder import build_view
    from src.pyArchimate.view.layout import LayoutConfig, auto_layout

    raw = json.loads((REPO_ROOT / "tests" / "fixtures" / "bridge" / "nested_layout.request.json").read_text())

    def children(ordering: bool) -> dict[str, tuple[float, float]]:
        desc = BridgeRequest.from_dict(raw)
        view = build_view(desc.views[0], desc.settings).view
        assert auto_layout(view, LayoutConfig(crossing_ordering=ordering)).success
        out: dict[str, tuple[float, float]] = {}
        stack = list(view.nodes)
        while stack:
            node = stack.pop()
            for kid in node.nodes:
                out[kid.name or kid.uuid] = (kid.rx, kid.ry)
                stack.append(kid)
        return out

    off = children(False)
    assert off, "fixture has nested children"
    assert children(True) == off


@pytest.mark.slow
def test_validation_time_with_metrics() -> None:  # SC-009
    mo = _measure()
    with_metrics, without = mo.validation_ratio(mo.routed_views())
    assert with_metrics <= 1.10 * without, f"{with_metrics:.2f} s with metrics vs {without:.2f} s without"


def test_single_wrapped_layer_view_improves() -> None:
    """ecommerce view 1 (Application Cooperation): 34 nodes in one layer, wrapped over 5 rows.
    Ranking along the row alone found nothing better than the input order (61 routed
    crossings); ranking the rows as sub-layers brings it to 21."""
    from src.pyArchimate.view.layout import LayoutConfig, RoutingConfig, auto_layout, auto_route, crossing_summary
    from tests.integration.routing_corpus import ecommerce_view

    totals = {}
    for ordering in (False, True):
        _model, view = ecommerce_view(1)
        with contextlib.redirect_stdout(io.StringIO()):
            auto_layout(view, LayoutConfig(crossing_ordering=ordering))
            auto_route(view, RoutingConfig())
        totals[ordering] = crossing_summary(view).total
    assert totals[True] <= 30 < totals[False]
