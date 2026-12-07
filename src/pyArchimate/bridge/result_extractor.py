"""Turn a laid-out or routed view into an Archi-ready ``ViewResult`` (feature 021).

Bendpoints are encoded with the same helper as ``archiWriter`` (``encode_bendpoint``), so the
offsets the script applies are the ones pyArchimate would write to an ``.archimate`` file.
Node bounds are parent-relative with explicit sizes, parents before children, and are only
reported for ``layout`` (auto-route never moves a node, FR-005). Anything equal to what the
script sent is left out, so applying the result changes only what pyArchimate changed.
"""

from __future__ import annotations

from typing import Any

from ..helpers.diagram import encode_bendpoint
from ..view.layout.core import LayoutResult
from .protocol import (
    STATUS_UNCHANGED,
    STATUS_UPDATED,
    Bendpoint,
    Bounds,
    ConnectionResult,
    NodeResult,
    ViewDescription,
    ViewResult,
)
from .view_builder import BuiltView


def _node_results(built: BuiltView, desc: ViewDescription) -> list[NodeResult]:
    nodes = built.model.nodes_dict
    width, height = built.default_size
    results = []
    for item in desc.nodes:  # request order is parent-first
        node = nodes[item.id]
        new = Bounds(int(node.rx), int(node.ry), int(node.w), int(node.h))
        b = item.bounds
        old = Bounds(b.x, b.y, width if b.width == -1 else b.width, height if b.height == -1 else b.height)
        if new != old:
            results.append(NodeResult(item.id, new))
    return results


def _connection_results(built: BuiltView, desc: ViewDescription) -> list[ConnectionResult]:
    skipped = {s.id for s in built.skipped}
    results = []
    for item in desc.connections:
        if item.id in skipped:
            continue
        conn = built.view.conns_dict[item.id]
        new = tuple(Bendpoint.from_offsets(encode_bendpoint(bp, conn.source, conn.target)) for bp in conn.bendpoints)
        if new != item.bendpoints:
            results.append(ConnectionResult(item.id, new))
    return results


def _metrics(result: LayoutResult) -> dict[str, Any]:
    metrics: dict[str, Any] = {
        "elements_processed": result.elements_processed,
        "connections_processed": result.connections_processed,
        "layout_time_ms": round(float(result.layout_time_ms), 1),
    }
    crossings = result.quality_metrics.get("crossings", result.quality_metrics.get("crossing_count"))
    if crossings is not None:
        metrics["crossings"] = crossings
    return metrics


def extract(
    built: BuiltView,
    desc: ViewDescription,
    operation: str,
    result: LayoutResult,
) -> ViewResult:
    """Compare the processed view with ``desc`` and return only what changed."""
    nodes = _node_results(built, desc) if operation == "layout" else []
    connections = _connection_results(built, desc)
    return ViewResult(
        id=desc.id,
        status=STATUS_UPDATED if nodes or connections else STATUS_UNCHANGED,
        nodes=nodes,
        connections=connections,
        skipped_connections=list(built.skipped),
        warnings=list(result.warnings),
        metrics=_metrics(result),
    )
