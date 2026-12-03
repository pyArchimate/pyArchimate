"""Feature 020: apply_layout reports what actually ran, whatever deprecated options are set."""

from typing import Any

import pytest

from src.pyArchimate import ArchiType
from src.pyArchimate.model import Model
from src.pyArchimate.view.layout import LayoutConfig, apply_layout


def _build_view() -> Any:
    """Small three-layer view: actor -> process -> component -> node, all connected."""
    model = Model("reporting")
    view = model.add(ArchiType.View, "V")
    actor = model.add(ArchiType.BusinessActor, "Actor")
    process = model.add(ArchiType.BusinessProcess, "Process")
    component = model.add(ArchiType.ApplicationComponent, "Component")
    device = model.add(ArchiType.Node, "Server")
    elements = [actor, process, component, device]
    nodes = [view.add(element, x=40 + 30 * i, y=40, w=120, h=55) for i, element in enumerate(elements)]
    pairs = [
        (ArchiType.Assignment, 0, 1),
        (ArchiType.Serving, 2, 1),
        (ArchiType.Realization, 3, 2),
    ]
    for rel_type, src, dst in pairs:
        rel = model.add_relationship(rel_type, source=elements[src], target=elements[dst])
        view.add_connection(ref=rel.uuid, source=nodes[src], target=nodes[dst])
    return view


def _geometry(view: Any) -> tuple[list[tuple[float, float, float, float]], list[list[tuple[float, float]]]]:
    """Node boxes and connection bendpoints, in view order."""
    boxes = [(node.x, node.y, node.w, node.h) for node in view.nodes]
    bends = [[(bp.x, bp.y) for bp in conn.get_all_bendpoints()] for conn in view.conns]
    return boxes, bends


def test_default_reports_auto_layout() -> None:
    """The result names the grid layout and orthogonal routing (FR-008, FR-009)."""
    result = apply_layout(_build_view())
    assert result.success
    assert result.algorithm_used == "auto_layout"
    assert result.quality_metrics["routing_style"] == "orthogonal"


def test_deprecated_options_do_not_change_output() -> None:
    """Setting the deprecated options changes neither positions nor routes (FR-007)."""
    plain_view = _build_view()
    legacy_view = _build_view()
    plain = apply_layout(plain_view, LayoutConfig())
    with pytest.warns(DeprecationWarning, match=r"LayoutConfig\.(algorithm|routing_style) is deprecated"):
        legacy_config = LayoutConfig(algorithm="hierarchical", routing_style="mixed_45")
    legacy = apply_layout(legacy_view, legacy_config)

    assert plain.success
    assert legacy.success
    assert _geometry(plain_view) == _geometry(legacy_view)
    assert plain.algorithm_used == legacy.algorithm_used == "auto_layout"
    assert legacy.quality_metrics["routing_style"] == "orthogonal"


class _GeometrylessView:
    """View whose nodes have no geometry: apply_layout returns early."""

    def __init__(self) -> None:
        self.id = "no-geometry"
        self.nodes = ["a", "b"]
        self.edges = ["e"]


def test_no_geometry_path_reports_auto_layout() -> None:
    """The early-return path reports the same algorithm name."""
    result = apply_layout(_GeometrylessView())
    assert result.success
    assert result.algorithm_used == "auto_layout"
