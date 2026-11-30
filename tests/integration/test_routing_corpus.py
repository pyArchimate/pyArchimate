"""Feature 018 acceptance corpus (FR-010, SC-002a).

50 seeded random layered views + every view of examples/ecommerce.archimate, each run
through both pipelines (route-only, layout+route) and validated under both anchor models
(projection = SVG semantics, orthogonal = Archi default OrthogonalAnchor rendering), in memory and after an
.archimate / .xml round-trip.
"""

from __future__ import annotations

import time
from typing import Any, Literal

import pytest

from src.pyArchimate.view.layout import RoutingConfig, auto_route, validate_routing

from .routing_corpus import ecommerce_view, ecommerce_view_count, node_positions, random_view

RANDOM_COUNT = 50
PIPELINES = ("route", "layout+route")
ANCHOR_MODELS = ("projection", "orthogonal")

CASES = [f"random-{i:02d}" for i in range(RANDOM_COUNT)] + [f"ecommerce-{i}" for i in range(ecommerce_view_count())]


def _build(case: str) -> tuple[Any, Any]:
    kind, idx = case.rsplit("-", 1)
    return random_view(int(idx)) if kind == "random" else ecommerce_view(int(idx))


def _run(view: Any, pipeline: str, config: RoutingConfig) -> float:
    if pipeline == "layout+route":
        from src.pyArchimate.view.layout import LayoutConfig, auto_layout

        assert auto_layout(view, LayoutConfig()).success
    before = node_positions(view)
    start = time.perf_counter()
    result = auto_route(view, config)
    elapsed_ms = (time.perf_counter() - start) * 1000
    assert result.success, result.error_message
    assert node_positions(view) == before, "auto_route moved nodes with allow_node_move=False"
    return elapsed_ms


@pytest.mark.parametrize("pipeline", PIPELINES)
@pytest.mark.parametrize("case", CASES)
def test_corpus_case(case: str, pipeline: str, tmp_path) -> None:
    config = RoutingConfig(allow_node_move=False)
    model, view = _build(case)
    _run(view, pipeline, config)  # timings are tracked in plan.md Complexity Tracking (T041)

    anchor_model: Literal["projection", "orthogonal"]
    for anchor_model in ANCHOR_MODELS:  # type: ignore[assignment]
        report = validate_routing(view, anchor_model=anchor_model, config=config)
        assert report.ok, f"[{case} {pipeline} {anchor_model}]\n{report.format()}"

    for ext in (".archimate", ".xml"):
        path = tmp_path / f"{case}{ext}"
        model.write(str(path))
        for anchor_model in ANCHOR_MODELS:  # type: ignore[assignment]
            report = validate_routing(path, view_name=view.name, anchor_model=anchor_model, config=config)
            assert report.connections, f"no connections read back from {ext}"
            assert report.ok, f"[{case} {pipeline} {anchor_model} {ext}]\n{report.format()}"


DETOUR_LIMIT = 2.5  # max drawn length / Manhattan distance between the two line ends


@pytest.mark.parametrize("index", range(ecommerce_view_count()))
def test_ecommerce_route_only_no_detours(index: int) -> None:
    """Route-only on hand-drawn ecommerce views: no huge U-turns around the diagram, no loops.

    Notes/labels overlapping elements used to trap end points, forcing the outer-corridor
    fallback (routes 3-19x longer than needed); obstacles containing a connection's own end
    point are now passable for that connection.
    """
    from src.pyArchimate.view.layout.routing.validation import orthogonal_anchor
    from src.pyArchimate.view.layout.utils.geometry import Point as GPoint
    from src.pyArchimate.view.layout.utils.geometry import Rectangle

    _model, view = ecommerce_view(index)
    result = auto_route(view, RoutingConfig())
    assert not [w for w in result.warnings if "orthogonal fallback applied" in w], result.warnings
    nodes = {n.uuid: n for n in node_iter(view)}
    for conn in view.conns:
        src, tgt = nodes.get(conn._source), nodes.get(conn._target)
        if src is None or tgt is None or not conn.bendpoints:
            continue
        bps = [GPoint(p.x, p.y) for p in conn.bendpoints]
        start = orthogonal_anchor(Rectangle(src.x, src.y, src.w, src.h), bps[0])
        end = orthogonal_anchor(Rectangle(tgt.x, tgt.y, tgt.w, tgt.h), bps[-1])
        pts = [start, *bps, end]
        length = sum(abs(a.x - b.x) + abs(a.y - b.y) for a, b in zip(pts, pts[1:], strict=False))
        direct = max(abs(start.x - end.x) + abs(start.y - end.y), 1.0)
        assert length / direct <= DETOUR_LIMIT, f"{src.name} -> {tgt.name}: {length:.0f} px vs {direct:.0f} direct"


def node_iter(view: Any):
    stack = list(view.nodes)
    while stack:
        n = stack.pop()
        yield n
        stack.extend(n.nodes)
