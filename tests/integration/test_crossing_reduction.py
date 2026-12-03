"""Feature 019 acceptance gates: crossing reduction on the routing corpus.

The off-switch test proves ``RoutingConfig(reduce_crossings=False)`` reproduces the routes of
develop ``78bc9c1`` exactly (FR-012, SC-009), using the fingerprint frozen in T004.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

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


def test_off_switch_identical_to_baseline() -> None:
    fp = _fingerprint_module()
    prints, _ms = fp.fingerprint({"reduce_crossings": False})
    expected = json.loads(BASELINE.read_text())
    mismatches = sorted(k for k in expected.keys() | prints.keys() if expected.get(k) != prints.get(k))
    assert not mismatches, f"{len(mismatches)} case(s) differ from the pre-019 routes: {mismatches[:10]}"


# ---------------------------------------------------------------------------
# SC-001: excess crossings (total minus the straight-line reference) at least halved
# ---------------------------------------------------------------------------

# Baseline excess per pipeline, measured with the validator metric on the pre-019 routes
# (spec.md "Baseline"): 1 077 route-only, 1 072 layout + route.
_EXCESS_TARGET = {"route": 538, "layout+route": 536}


def _corpus_excess(pipeline: str) -> int:
    import contextlib
    import io

    from src.pyArchimate.view.layout import LayoutConfig, RoutingConfig, auto_layout, auto_route, crossing_summary
    from tests.integration.routing_corpus import ecommerce_view, ecommerce_view_count, random_view

    config = RoutingConfig(allow_node_move=False)
    builders = [lambda i=i: random_view(i) for i in range(50)]
    builders += [lambda i=i: ecommerce_view(i) for i in range(ecommerce_view_count())]
    excess = 0
    for build in builders:
        _model, view = build()
        with contextlib.redirect_stdout(io.StringIO()):
            if pipeline == "layout+route":
                auto_layout(view, LayoutConfig())
            auto_route(view, config)
        excess += crossing_summary(view, config=config).excess
    return excess


def test_excess_crossings_halved_route_only() -> None:
    assert _corpus_excess("route") <= _EXCESS_TARGET["route"]


def test_excess_crossings_halved_layout_and_route() -> None:
    assert _corpus_excess("layout+route") <= _EXCESS_TARGET["layout+route"]
