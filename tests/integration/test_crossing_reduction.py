"""Feature 019 acceptance gates: crossing reduction on the routing corpus.

The off-switch test proves ``RoutingConfig(reduce_crossings=False)`` reproduces the routes of
develop ``78bc9c1`` exactly (FR-012, SC-009), using the fingerprint frozen in T004.

Every corpus gate reads one shared run (``_corpus_run``): each case is routed once with the
feature off and once with it on, under both pipelines. The off run gives the fingerprint and
the reference time; the on run gives the crossing metrics, the per-route change budgets and
the time with the feature on.
"""

from __future__ import annotations

import contextlib
import functools
import importlib.util
import io
import json
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

import pytest

import src.pyArchimate.view.layout as layout_pkg
from src.pyArchimate.view.layout import LayoutConfig, RoutingConfig, auto_layout, auto_route, crossing_summary
from src.pyArchimate.view.layout.routing.crossing_guard import route_bends, route_length
from src.pyArchimate.view.layout.routing.edge_fans import with_edge_points
from src.pyArchimate.view.layout.routing.segment_separation import _seg_pair_close
from src.pyArchimate.view.layout.routing.validation import diagonal_segments
from src.pyArchimate.view.layout.utils.geometry import Point
from tests.integration.routing_corpus import ecommerce_view, ecommerce_view_count, random_view

# Corpus-wide gates take minutes; the pre-push hook skips them, CI runs them.
pytestmark = pytest.mark.slow

REPO_ROOT = Path(__file__).resolve().parents[2]
BASELINE = REPO_ROOT / "tests" / "integration" / "data" / "routing_baseline_019.json"


def _fingerprint_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "routing_fingerprint", REPO_ROOT / "scripts" / "routing_fingerprint.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_PIPELINES = ("route", "layout+route")
_METRICS = ("excess", "double_pairs_avoidable", "near_edge_avoidable")


def _cases() -> list[tuple[str, Callable[[], Any]]]:
    cases: list[tuple[str, Callable[[], Any]]] = [(f"random-{i:02d}", lambda i=i: random_view(i)) for i in range(50)]
    cases += [(f"ecommerce-{i}", lambda i=i: ecommerce_view(i)) for i in range(ecommerce_view_count())]
    return cases


@dataclass
class _CorpusRun:
    """What the corpus gates read, from one pass over the corpus."""

    prints: dict[str, str] = field(default_factory=dict)  # "case|pipeline" -> digest, feature off
    metrics: dict[str, dict[str, int]] = field(
        default_factory=lambda: {p: dict.fromkeys(_METRICS, 0) for p in _PIPELINES}
    )
    breaches: dict[str, list[str]] = field(default_factory=lambda: {p: [] for p in _PIPELINES})
    seconds: dict[bool, float] = field(default_factory=lambda: {False: 0.0, True: 0.0})


@functools.cache
def _corpus_run() -> _CorpusRun:
    """Route every case with the feature off, then on, and collect what every gate needs.

    Off and on alternate case by case, so machine-speed drift during the run (other load,
    thermal throttling) hits both time totals alike. The budget check wraps the crossing
    reduction stage of the on run; its own time is subtracted from the on total.
    """
    fp = _fingerprint_module()
    run = _CorpusRun()
    real = layout_pkg._reduce_crossings
    pipeline = _PIPELINES[0]
    check_seconds = 0.0

    def checked(routes: list[list[Point]], conn_refs: list[Any], nodes: dict[str, Any], *a: Any, **k: Any) -> Any:
        nonlocal check_seconds
        before = [list(r) for r in routes]
        out = real(routes, conn_refs, nodes, *a, **k)
        start = time.perf_counter()
        run.breaches[pipeline] += _budget_breaches(before, out, conn_refs, nodes)
        check_seconds += time.perf_counter() - start
        return out

    with mock.patch.object(layout_pkg, "_reduce_crossings", checked):
        for case, build in _cases():
            for pipeline in _PIPELINES:
                for reduce in (False, True):
                    config = RoutingConfig(allow_node_move=False, reduce_crossings=reduce)
                    _model, view = build()
                    with contextlib.redirect_stdout(io.StringIO()):
                        if pipeline == "layout+route":
                            # 019 gates measure routing on the pre-022 layout (feature 022 adds ordering)
                            auto_layout(view, LayoutConfig(crossing_ordering=False))
                        check_seconds = 0.0
                        start = time.perf_counter()
                        auto_route(view, config)
                        run.seconds[reduce] += time.perf_counter() - start - check_seconds
                    if reduce:
                        summary = crossing_summary(view, config=config)
                        for key in _METRICS:
                            run.metrics[pipeline][key] += getattr(summary, key)
                    else:
                        run.prints[f"{case}|{pipeline}"] = fp._digest(view)
    run.prints["tutorial|layout+route"] = fp._tutorial({"reduce_crossings": False})[0]
    return run


def test_off_switch_identical_to_baseline() -> None:
    prints = _corpus_run().prints
    expected = json.loads(BASELINE.read_text())
    mismatches = sorted(k for k in expected.keys() | prints.keys() if expected.get(k) != prints.get(k))
    assert not mismatches, f"{len(mismatches)} case(s) differ from the pre-019 routes: {mismatches[:10]}"


# ---------------------------------------------------------------------------
# SC-001 / SC-002 / SC-003: crossing metrics on the corpus against the pre-019 baseline
# ---------------------------------------------------------------------------

# Baselines measured with the validator metric on the pre-019 routes (spec.md "Baseline").
# SC-001: excess crossings (total minus the straight-line reference) at least halved.
# SC-002 / SC-003 (relaxed on 2026-12-03 from "zero"): fewer avoidable double-crossing
# pairs and near-edge crossings than the baseline.
_BASELINE = {
    "route": {"excess": 1077, "double_pairs_avoidable": 385, "near_edge_avoidable": 105},
    "layout+route": {"excess": 1072, "double_pairs_avoidable": 292, "near_edge_avoidable": 135},
}


@pytest.mark.parametrize("pipeline", ["route", "layout+route"])
def test_excess_crossings_halved(pipeline: str) -> None:
    assert _corpus_run().metrics[pipeline]["excess"] <= _BASELINE[pipeline]["excess"] // 2


@pytest.mark.parametrize("pipeline", ["route", "layout+route"])
@pytest.mark.parametrize("metric", ["double_pairs_avoidable", "near_edge_avoidable"])
def test_fewer_avoidable_crossings(pipeline: str, metric: str) -> None:
    assert _corpus_run().metrics[pipeline][metric] < _BASELINE[pipeline][metric]


def test_tutorial_has_no_double_or_near_edge_crossing() -> None:
    spec = importlib.util.spec_from_file_location(
        "baseline_crossings", REPO_ROOT / "specs" / "019-reduce-routing-crossings" / "baseline_crossings.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    import tutorial_auto_layout_routing as tut  # pyright: ignore[reportMissingImports]  # examples/ on sys.path

    # 019 gates measure routing on the pre-022 layout (feature 022 adds crossing-aware ordering).
    pre_022 = functools.partial(tut.run_auto_layout, crossing_ordering=False)
    with mock.patch.object(tut, "run_auto_layout", pre_022):
        summary = module.measure_tutorial(True)
        assert summary.double_pairs == 0
        assert summary.near_edge == 0
        assert summary.total < module.measure_tutorial(False).total


# ---------------------------------------------------------------------------
# SC-007 / SC-007a: every route changed by crossing reduction stays within its budget,
# and the stage never adds a diagonal (T035: the strict-invariant check of the 019 stage)
# ---------------------------------------------------------------------------
#
# Measured at the stage boundary, on the routes as drawn (edge stubs included): the input of
# ``_reduce_crossings`` is the route "before crossing reduction". The anchor order (R-2) is an
# input to routing, not a change of an existing route, so it has no per-route reference.
# (``strict_invariants=True`` over the whole pipeline is not usable here: some 018 stages
# leave transient diagonals that later stages repair, with the feature on or off.)


def _close_pairs(routes: Sequence[Sequence[Point]], changed: set[int], gap: float) -> int:
    """Parallel segment pairs closer than ``gap`` between two routes, one of them in ``changed``.

    Pairs of two unchanged routes are the same before and after, so they are left out.
    """
    count = 0
    for ci in changed:
        mine = list(zip(routes[ci], routes[ci][1:], strict=False))
        for k, other in enumerate(routes):
            if k == ci or (k in changed and k < ci):  # each pair of changed routes once
                continue
            for a, b in mine:
                for c, d in zip(other, other[1:], strict=False):
                    if a != b and c != d and _seg_pair_close(a, b, c, d, gap):
                        count += 1
    return count


def _short_turns(route: Sequence[Point], min_turn: float) -> int:
    """Interior segments (after a turn) shorter than ``min_turn``."""
    segs = list(zip(route, route[1:], strict=False))[1:-1]
    return sum(1 for a, b in segs if a != b and abs(b.x - a.x) + abs(b.y - a.y) < min_turn)


def _budget_breaches(
    before_routes: list[list[Point]], out: list[list[Point]], conn_refs: list[Any], nodes: dict[str, Any]
) -> list[str]:
    """Budget breaches of one ``_reduce_crossings`` call, comparing its input and output routes."""
    config = RoutingConfig(allow_node_move=False)
    breaches: list[str] = []
    ends = layout_pkg._end_rects(conn_refs, nodes)
    before, _ = with_edge_points(before_routes, ends)
    after, _ = with_edge_points(out, ends)
    for ci, (old, new) in enumerate(zip(before, after, strict=True)):
        if old == new:
            continue
        if diagonal_segments(new) and not diagonal_segments(old):
            breaches.append(f"route {ci}: new diagonal segment")
        if route_length(new) > 1.10 * route_length(old) + 0.5:
            breaches.append(f"route {ci}: length {route_length(old):.0f} -> {route_length(new):.0f}")
        if route_bends(new) > route_bends(old) + 1:
            breaches.append(f"route {ci}: bends {route_bends(old)} -> {route_bends(new)}")
        if _short_turns(new, config.min_turn_segment) > _short_turns(old, config.min_turn_segment):
            breaches.append(f"route {ci}: new short post-turn segment")
    changed = {ci for ci, (old, new) in enumerate(zip(before, after, strict=True)) if old != new}
    gap = config.min_segment_gap
    if _close_pairs(after, changed, gap) > _close_pairs(before, changed, gap):
        breaches.append(
            f"view: parallel-gap violations {_close_pairs(before, changed, gap)} -> {_close_pairs(after, changed, gap)}"
        )
    return breaches


@pytest.mark.parametrize("pipeline", ["route", "layout+route"])
def test_change_budgets(pipeline: str) -> None:
    breaches = _corpus_run().breaches[pipeline]
    assert not breaches, breaches[:10]


# ---------------------------------------------------------------------------
# SC-006: routing time with the feature on stays within 1.25 x the time with it off
# ---------------------------------------------------------------------------


def test_routing_time_budget() -> None:
    times = _corpus_run().seconds
    assert times[True] <= 1.25 * times[False], (
        f"{times[True]:.1f} s with crossing reduction vs {times[False]:.1f} s without"
    )
