"""Crossing metrics over the routing acceptance corpus (feature 019).

Uses the validator metric (``crossing_summary``) on every corpus view under both pipelines,
plus the tutorial, and prints per-pipeline totals.

Run from the repo root:
    poetry run python specs/019-reduce-routing-crossings/baseline_crossings.py [--off] [--per-view]

``--off`` routes with ``RoutingConfig(reduce_crossings=False)`` (the pre-019 baseline routes).
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import io
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "examples"))

from src.pyArchimate.view.layout import (  # noqa: E402
    CrossingSummary,
    LayoutConfig,
    RoutingConfig,
    auto_layout,
    auto_route,
    crossing_summary,
)
from tests.integration.routing_corpus import ecommerce_view, ecommerce_view_count, random_view  # noqa: E402

FIELDS = (
    "total",
    "straight_line_reference",
    "excess",
    "double_pairs",
    "double_pairs_avoidable",
    "near_edge",
    "near_edge_avoidable",
)
PIPELINES = ("route", "layout+route")


def corpus_cases() -> list[tuple[str, object]]:
    """``(case_id, builder)`` for the 50 random views and every ecommerce view."""
    cases: list[tuple[str, object]] = [(f"random-{i:02d}", lambda i=i: random_view(i)) for i in range(50)]
    return cases + [(f"ecommerce-{i}", lambda i=i: ecommerce_view(i)) for i in range(ecommerce_view_count())]


def measure_case(build, pipeline: str, config: RoutingConfig) -> tuple[CrossingSummary, float]:
    """Route one corpus case and return its crossing summary and auto_route time (ms)."""
    _model, view = build()
    with contextlib.redirect_stdout(io.StringIO()):
        if pipeline == "layout+route":
            auto_layout(view, LayoutConfig())
        start = time.perf_counter()
        auto_route(view, config)
        ms = (time.perf_counter() - start) * 1000
    return crossing_summary(view, config=config), ms


def measure_tutorial(reduce: bool) -> CrossingSummary:
    """Crossing summary of the tutorial view after layout + route with the tutorial settings."""
    import tutorial_auto_layout_routing as tut  # pyright: ignore[reportMissingImports]  # on sys.path at run time

    with contextlib.redirect_stdout(io.StringIO()):
        _model, view = tut.build_messy_model()[:2]
        tut.run_auto_layout(view)
        config = dataclasses.replace(tut.routing_config(), reduce_crossings=reduce)
        auto_route(view, config)
    return crossing_summary(view, config=config)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--off", action="store_true", help="route with reduce_crossings=False")
    parser.add_argument("--per-view", action="store_true", help="print every view")
    args = parser.parse_args()
    config = RoutingConfig(allow_node_move=False, reduce_crossings=not args.off)
    for pipeline in PIPELINES:
        totals = dict.fromkeys(FIELDS, 0)
        elapsed = 0.0
        for case, build in corpus_cases():
            summary, ms = measure_case(build, pipeline, config)
            elapsed += ms
            for f in FIELDS:
                totals[f] += getattr(summary, f)
            if args.per_view:
                print(f"{case:14s} {pipeline:13s} " + " ".join(f"{getattr(summary, f):5d}" for f in FIELDS))
        print(f"{pipeline:13s} " + " ".join(f"{f}={totals[f]}" for f in FIELDS) + f" time={elapsed / 1000:.1f}s")
    print("tutorial      " + measure_tutorial(not args.off).format())


if __name__ == "__main__":
    main()
