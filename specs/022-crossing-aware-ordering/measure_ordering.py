"""Crossing-aware node ordering (feature 022): corpus measurement, ordering on vs off.

Runs the layout + route pipeline on the 019 acceptance corpus (50 random + 5 ecommerce
views) and the tutorial, once with ``LayoutConfig(crossing_ordering=False)`` (today's layout)
and once with the ordering on, and prints for each run the totals of every ``CrossingSummary``
field, feature-018 violations and routing time. ``--per-view`` adds one line per view and the
better / equal / worse tally (FR-011, SC-007).

Run from the repo root:
    poetry run python specs/022-crossing-aware-ordering/measure_ordering.py [--per-view] [--only off|on]
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import importlib.util
import io
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "examples"))

_spec = importlib.util.spec_from_file_location(
    "baseline_crossings", REPO_ROOT / "specs" / "019-reduce-routing-crossings" / "baseline_crossings.py"
)
bc = importlib.util.module_from_spec(_spec)  # type: ignore[arg-type]
_spec.loader.exec_module(bc)  # type: ignore[union-attr]

from src.pyArchimate.view.layout import (  # noqa: E402
    CrossingSummary,
    LayoutConfig,
    RoutingConfig,
    auto_layout,
    auto_route,
    validate_routing,
)

ROUTING = RoutingConfig(allow_node_move=False, reduce_crossings=True)
EMPTY = CrossingSummary(0, 0, 0, 0, 0, 0, 0, ())
SHAPE_FIELDS = ("bends", "length", "overlaps")  # feature 022, US5


def fields() -> tuple[str, ...]:
    """Summary fields to report: the 019 crossing fields plus the route-shape metrics if present."""
    present = {f.name for f in dataclasses.fields(CrossingSummary)}
    return tuple(bc.FIELDS) + tuple(f for f in SHAPE_FIELDS if f in present)


def ordering_supported() -> bool:
    return "crossing_ordering" in {f.name for f in dataclasses.fields(LayoutConfig)}


def layout_config(ordering: bool) -> LayoutConfig:
    return LayoutConfig(crossing_ordering=ordering) if ordering_supported() else LayoutConfig()


@dataclass
class ViewResult:
    """Layout + route result of one corpus view."""

    case: str
    summary: CrossingSummary
    failed: int
    connections: int
    route_ms: float
    layout_ms: float = 0.0


def measure_view(case: str, build: Callable[[], Any], ordering: bool) -> ViewResult:
    """Lay out and route one corpus case, then validate it."""
    _model, view = build()
    with contextlib.redirect_stdout(io.StringIO()):
        start = time.perf_counter()
        auto_layout(view, layout_config(ordering))
        layout_ms = (time.perf_counter() - start) * 1000
        start = time.perf_counter()
        auto_route(view, ROUTING)
        ms = (time.perf_counter() - start) * 1000
    report = validate_routing(view, config=ROUTING)
    return ViewResult(case, report.crossings or EMPTY, report.failed, len(report.connections), ms, layout_ms)


def measure_corpus(ordering: bool, cases: Sequence[tuple[str, Callable[[], Any]]] | None = None) -> list[ViewResult]:
    return [measure_view(case, build, ordering) for case, build in (cases or bc.corpus_cases())]


def verdict(off: ViewResult, on: ViewResult) -> str:
    """``better`` / ``equal`` / ``worse``: routed crossings with the ordering on vs off."""
    delta = on.summary.total - off.summary.total
    return "better" if delta < 0 else "worse" if delta > 0 else "equal"


def tally(off: Sequence[ViewResult], on: Sequence[ViewResult]) -> dict[str, int]:
    counts = {"better": 0, "equal": 0, "worse": 0}
    for a, b in zip(off, on, strict=True):
        counts[verdict(a, b)] += 1
    return counts


def routed_views(ordering: bool = True) -> list[Any]:
    """Every corpus view laid out and routed (for validation timing)."""
    views = []
    for _case, build in bc.corpus_cases():
        _model, view = build()
        with contextlib.redirect_stdout(io.StringIO()):
            auto_layout(view, layout_config(ordering))
            auto_route(view, ROUTING)
        views.append(view)
    return views


def validation_ratio(views: Sequence[Any], trials: int = 5) -> tuple[float, float]:
    """Best-of-``trials`` corpus validation time (s) with the route-shape metrics and with them stubbed.

    SC-009: adding bends / length / overlaps must not slow validation by more than 10 %.
    """
    from unittest import mock

    from src.pyArchimate.view.layout.routing import validation

    def timed() -> float:
        start = time.perf_counter()
        for view in views:
            validate_routing(view, config=ROUTING)
        return time.perf_counter() - start

    with_metrics = min(timed() for _ in range(trials))
    with mock.patch.object(validation, "route_shape", return_value=(0, 0.0, 0)):
        without = min(timed() for _ in range(trials))
    return with_metrics, without


def tutorial_summary(ordering: bool) -> CrossingSummary:
    import tutorial_auto_layout_routing as tut  # pyright: ignore[reportMissingImports]  # on sys.path at run time

    extra = {"crossing_ordering": ordering} if ordering_supported() else {}
    with contextlib.redirect_stdout(io.StringIO()):
        _model, view = tut.build_messy_model()[:2]
        tut.run_auto_layout(view, **extra)
        config = tut.routing_config()
        auto_route(view, config)
    return validate_routing(view, config=config).crossings or EMPTY


def _fmt(value: float) -> str:
    return f"{value:.0f}" if isinstance(value, float) else str(value)


def print_run(label: str, results: Sequence[ViewResult], ordering: bool) -> None:
    names = fields()
    totals = {f: sum(getattr(r.summary, f) for r in results) for f in names}
    failed = sum(r.failed for r in results)
    conns = sum(r.connections for r in results)
    route_s = sum(r.route_ms for r in results) / 1000
    layout_s = sum(r.layout_ms for r in results) / 1000
    print(f"{label:4s} layout+route " + " ".join(f"{f}={_fmt(totals[f])}" for f in names))
    print(
        f"{'':4s} 018 violations: {failed} of {conns} connections failed; layout time={layout_s:.2f}s route time={route_s:.1f}s"
    )
    print(f"{'':4s} tutorial " + tutorial_summary(ordering).format())


def print_per_view(off: Sequence[ViewResult], on: Sequence[ViewResult]) -> None:
    rows = []
    for a, b in zip(off, on, strict=True):
        delta = b.summary.total - a.summary.total
        rows.append((delta, a.case))
        print(f"{a.case:14s} off={a.summary.total:5d} on={b.summary.total:5d} delta={delta:+5d} {verdict(a, b)}")
    counts = tally(off, on)
    worst = ", ".join(f"{case} ({d:+d})" for d, case in sorted(rows, reverse=True)[:3] if d > 0)
    print(f"views: better={counts['better']} equal={counts['equal']} worse={counts['worse']}; worst: {worst or '-'}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-view", action="store_true", help="print every view and the better/equal/worse tally")
    parser.add_argument("--only", choices=("off", "on"), help="run only one setting")
    parser.add_argument("--validation-timing", action="store_true", help="time validation with/without metrics")
    args = parser.parse_args()
    runs: dict[str, list[ViewResult]] = {}
    for label, ordering in (("off", False), ("on", True)):
        if args.only and args.only != label:
            continue
        if ordering and not ordering_supported():
            print("on   skipped: LayoutConfig has no crossing_ordering setting yet")
            continue
        start = time.perf_counter()
        runs[label] = measure_corpus(ordering)
        print_run(label, runs[label], ordering)
        print(f"{'':4s} wall={time.perf_counter() - start:.1f}s")
    if args.per_view and len(runs) == 2:
        print_per_view(runs["off"], runs["on"])
    if args.validation_timing:
        with_metrics, without = validation_ratio(routed_views())
        print(
            f"validation: {with_metrics:.2f}s with metrics, {without:.2f}s without, ratio {with_metrics / without:.3f}"
        )


if __name__ == "__main__":
    main()
