"""Laid-out / routed view -> ViewResult (feature 021)."""

import json
from pathlib import Path

from lxml import etree

from src.pyArchimate.bridge.protocol import STATUS_UNCHANGED, STATUS_UPDATED, BridgeRequest, Settings
from src.pyArchimate.bridge.result_extractor import extract
from src.pyArchimate.bridge.view_builder import build_view
from src.pyArchimate.view import Point
from src.pyArchimate.view.layout import LayoutResult, auto_route
from src.pyArchimate.writers.archiWriter import _write_connection
from tests.helpers.bridge_request import to_request

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "bridge"


def _req(name: str) -> BridgeRequest:
    return BridgeRequest.from_dict(json.loads((FIXTURES / name).read_text(encoding="utf-8")))


def _ok(**kw) -> LayoutResult:
    base = {"elements_processed": 0, "connections_processed": 0, "layout_time_ms": 0.0}
    return LayoutResult(success=True, view_id="v", algorithm_used="auto_route", **{**base, **kw})


def _writer_offsets(conn) -> list[dict[str, int]]:
    parent = etree.Element("child")
    _write_connection(parent, conn, etree.QName("http://www.w3.org/2001/XMLSchema-instance", "type"))
    return [{str(k): int(v) for k, v in bp.attrib.items()} for bp in parent.iter("bendpoint")]


def test_route_returns_no_nodes_and_writer_identical_bendpoints():
    req = _req("minimal_route.request.json")
    desc = req.views[0]
    built = build_view(desc, req.settings)
    result = auto_route(built.view)
    vr = extract(built, desc, "route", result)
    assert vr.nodes == []
    assert vr.status == STATUS_UPDATED
    conn = built.view.conns_dict["dc-1"]
    assert [b.to_dict() for b in vr.connections[0].bendpoints] == _writer_offsets(conn)


def test_unchanged_connection_is_omitted_and_status_unchanged():
    req = _req("minimal_route.request.json")
    built = build_view(req.views[0], req.settings)
    auto_route(built.view)
    # feed the routed view back: nothing differs any more
    again = BridgeRequest.from_dict(to_request(built.view, "route"))
    built2 = build_view(again.views[0], Settings())
    vr = extract(built2, again.views[0], "route", _ok())
    assert vr.connections == []
    assert vr.status == STATUS_UNCHANGED


def test_changed_bendpoints_are_reported():
    req = _req("minimal_route.request.json")
    built = build_view(req.views[0], req.settings)
    built.view.conns_dict["dc-1"].add_bendpoint(Point(100, 268))
    vr = extract(built, req.views[0], "route", _ok())
    assert [c.id for c in vr.connections] == ["dc-1"]


def test_layout_reports_parent_relative_explicit_bounds_parent_first():
    req = _req("nested_layout.request.json")
    desc = req.views[0]
    built = build_view(desc, req.settings)
    nodes = built.model.nodes_dict
    nodes["dn-group"].x += 100  # moves children too
    nodes["dn-c"].y += 30
    vr = extract(built, desc, "layout", _ok())
    by_id = {n.id: n.bounds for n in vr.nodes}
    assert list(by_id)[:1] == ["dn-group"]
    assert by_id["dn-group"].to_dict() == {"x": 120, "y": 20, "width": 400, "height": 200}
    assert by_id["dn-c"].to_dict() == {"x": 30, "y": 70, "width": 120, "height": 55}
    assert "dn-a" not in by_id  # parent-relative position unchanged
    assert all(b.width > 0 and b.height > 0 for b in by_id.values())


def test_minus_one_node_unchanged_unless_moved():
    req = _req("nested_layout.request.json")
    built = build_view(req.views[0], req.settings)
    assert "dn-b" not in {n.id for n in extract(built, req.views[0], "layout", _ok()).nodes}
    built.model.nodes_dict["dn-b"].x += 10
    moved = {n.id: n.bounds for n in extract(built, req.views[0], "layout", _ok()).nodes}
    assert moved["dn-b"].to_dict() == {"x": 210, "y": 30, "width": 140, "height": 60}


def test_warnings_metrics_and_skipped_are_copied():
    req = _req("nested_layout.request.json")
    built = build_view(req.views[0], req.settings)
    res = _ok(warnings=["w1"], elements_processed=6, connections_processed=2, layout_time_ms=1.5)
    vr = extract(built, req.views[0], "route", res)
    assert vr.warnings == ["w1"]
    assert vr.metrics["elements_processed"] == 6
    assert vr.metrics["connections_processed"] == 2
    assert [s.id for s in vr.skipped_connections] == ["dc-3"]
