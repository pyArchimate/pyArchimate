"""Bridge results equal pyArchimate's own layout/routing (feature 021, FR-005/FR-007/FR-008).

The bridge never mutates the view it is given a request for, so each test first runs the
bridge on ``to_request(view)`` and then runs the direct function on the same view.
"""

from __future__ import annotations

from typing import Any

import pytest

from src.pyArchimate.bridge import run_request
from src.pyArchimate.helpers.diagram import decode_bendpoint, encode_bendpoint
from src.pyArchimate.view import Point
from src.pyArchimate.view.layout import RoutingConfig, auto_route, validate_routing
from tests.helpers.bridge_request import to_request

from .routing_corpus import ecommerce_view, ecommerce_view_count, random_view

QUICK_RANDOM = 12  # every test run; the full 50 run under -m slow
CASES = [f"random-{i:02d}" for i in range(QUICK_RANDOM)] + [f"ecommerce-{i}" for i in range(ecommerce_view_count())]
SLOW_CASES = [pytest.param(f"random-{i:02d}", marks=pytest.mark.slow) for i in range(QUICK_RANDOM, 50)]


def build(case: str) -> tuple[Any, Any]:
    kind, idx = case.rsplit("-", 1)
    return random_view(int(idx)) if kind == "random" else ecommerce_view(int(idx))


def routable(view: Any) -> list[Any]:
    nodes = view.model.nodes_dict
    return [c for c in view.conns if c._source in nodes and c._target in nodes]


def offsets(conn: Any) -> list[dict[str, int]]:
    return [encode_bendpoint(bp, conn.source, conn.target) for bp in conn.bendpoints]


def bounds(view: Any) -> dict[str, tuple[int, int, int, int]]:
    return {n.uuid: (n.x, n.y, n.w, n.h) for n in view.model.nodes_dict.values() if n.view is view}


def apply_routes(view: Any, view_result: dict[str, Any]) -> None:
    """Apply a ViewResult's bendpoints the way lib/bridge.js does (delete all, add in order)."""
    for item in view_result["connections"]:
        conn = view.conns_dict[item["id"]]
        conn.remove_all_bendpoints()
        for bp in item["bendpoints"]:
            x, y = decode_bendpoint(bp, conn.source, conn.target)
            conn.add_bendpoint(Point(x, y))


def assert_only_known_ids(request: dict[str, Any], view_result: dict[str, Any]) -> None:
    """FR-007: results only reference request ids and carry only geometry."""
    req_view = request["views"][0]
    node_ids = {n["id"] for n in req_view["nodes"]}
    conn_ids = {c["id"] for c in req_view["connections"]}
    assert {n["id"] for n in view_result["nodes"]} <= node_ids
    assert {c["id"] for c in view_result["connections"]} <= conn_ids
    assert all(set(n) == {"id", "bounds"} for n in view_result["nodes"])
    assert all(set(c) == {"id", "bendpoints"} for c in view_result["connections"])


def check_route_parity(case: str) -> None:
    _model, view = build(case)
    request = to_request(view, "route")
    sent = {c["id"]: c["bendpoints"] for c in request["views"][0]["connections"]}
    response = run_request(request)
    assert response["status"] == "ok", response["error"]
    vr = response["views"][0]
    assert vr["status"] in ("updated", "unchanged"), vr["reason"]
    assert vr["nodes"] == []  # FR-005 / SC-002
    assert_only_known_ids(request, vr)

    before = bounds(view)
    assert auto_route(view, RoutingConfig()).success
    assert bounds(view) == before
    got = {c["id"]: c["bendpoints"] for c in vr["connections"]}
    for conn in routable(view):
        assert offsets(conn) == got.get(conn.uuid, sent[conn.uuid]), f"{case}: {conn.uuid} differs"  # SC-003

    report = validate_routing(view, anchor_model="orthogonal")
    assert report.ok, report.format()


@pytest.mark.parametrize("case", CASES + SLOW_CASES)
def test_route_parity(case: str) -> None:
    check_route_parity(case)


@pytest.mark.parametrize("case", CASES)
def test_route_idempotent(case: str) -> None:
    """Spec US1 scenario 3: routing again what the bridge returned changes nothing."""
    _model, view = build(case)
    first = run_request(to_request(view, "route"))["views"][0]
    apply_routes(view, first)
    second = run_request(to_request(view, "route"))["views"][0]
    assert second["status"] == "unchanged", f"{case}: {len(second['connections'])} connection(s) moved again"
    assert second["connections"] == []


def test_archi_saved_parity(request: pytest.FixtureRequest) -> None:
    """quickstart §6.2: an Archi-saved file after Auto-Route equals direct auto_route on the original."""
    saved = request.config.getoption("--archi-saved")
    original = request.config.getoption("--original")
    if not saved or not original:
        pytest.skip("needs --archi-saved and --original (manual acceptance)")
    from src.pyArchimate import Model

    direct, archi = Model("original"), Model("archi")
    direct.read(original)
    archi.read(saved)
    archi_views = {v.uuid: v for v in archi.views}
    for view in direct.views:
        auto_route(view, RoutingConfig())
        other = archi_views[view.uuid]
        for conn in routable(view):
            assert offsets(conn) == offsets(other.conns_dict[conn.uuid]), f"{view.name}: {conn.uuid}"


# --------------------------------------------------------------------------- US2: layout


def _rects_overlap(a: Any, b: Any) -> bool:
    return a.x < b.x + b.w and b.x < a.x + a.w and a.y < b.y + b.h and b.y < a.y + a.h


def sibling_overlaps(owner: Any) -> list[tuple[str, str]]:
    """Overlapping sibling pairs, recursively; notes, groups and references count as nodes."""
    kids = list(owner.nodes)
    pairs = [(a.uuid, b.uuid) for i, a in enumerate(kids) for b in kids[i + 1 :] if _rects_overlap(a, b)]
    for kid in kids:
        pairs += sibling_overlaps(kid)
    return pairs


def children_outside(owner: Any) -> list[str]:
    out = []
    for kid in owner.nodes:
        if hasattr(owner, "cat") and not (
            owner.x <= kid.x
            and owner.y <= kid.y
            and kid.x + kid.w <= owner.x + owner.w
            and kid.y + kid.h <= owner.y + owner.h
        ):
            out.append(kid.uuid)
        out += children_outside(kid)
    return out


def apply_bounds(view: Any, view_result: dict[str, Any]) -> None:
    """Apply a ViewResult's bounds the way lib/bridge.js does (parent-first, parent-relative)."""
    nodes = view.model.nodes_dict
    for item in view_result["nodes"]:
        node, b = nodes[item["id"]], item["bounds"]
        node.w, node.h = b["width"], b["height"]
        node.rx, node.ry = b["x"], b["y"]


def rel_bounds(view: Any) -> dict[str, tuple[int, int, int, int]]:
    from tests.helpers.bridge_request import iter_nodes_preorder

    return {n.uuid: (int(n.rx), int(n.ry), int(n.w), int(n.h)) for n in iter_nodes_preorder(view)}


@pytest.mark.parametrize("case", CASES)
def test_layout_parity(case: str) -> None:
    from src.pyArchimate.view.layout import LayoutConfig, apply_layout

    _model, view = build(case)
    request = to_request(view, "layout")
    sent_conns = {c["id"]: c["bendpoints"] for c in request["views"][0]["connections"]}
    sent_nodes = {n["id"]: tuple(n["bounds"].values()) for n in request["views"][0]["nodes"]}
    vr = run_request(request)["views"][0]
    assert vr["status"] in ("updated", "unchanged"), vr["reason"]
    assert_only_known_ids(request, vr)

    assert apply_layout(view, LayoutConfig()).success
    got_nodes = {n["id"]: tuple(n["bounds"].values()) for n in vr["nodes"]}
    for node_id, direct in rel_bounds(view).items():
        assert direct == got_nodes.get(node_id, sent_nodes[node_id]), f"{case}: node {node_id}"
    got_conns = {c["id"]: c["bendpoints"] for c in vr["connections"]}
    for conn in routable(view):
        assert offsets(conn) == got_conns.get(conn.uuid, sent_conns[conn.uuid]), f"{case}: {conn.uuid}"
    assert sibling_overlaps(view) == []  # SC-004
    assert children_outside(view) == []


def test_layout_nested_fixture_keeps_everything_and_has_no_overlap() -> None:
    import json
    from pathlib import Path

    from src.pyArchimate.bridge.protocol import BridgeRequest
    from src.pyArchimate.bridge.view_builder import build_view

    raw = json.loads((Path(__file__).resolve().parents[1] / "fixtures/bridge/nested_layout.request.json").read_text())
    vr = run_request(raw)["views"][0]
    assert vr["status"] == "updated", vr["reason"]
    desc = BridgeRequest.from_dict(raw)
    built = build_view(desc.views[0], desc.settings)
    view = built.view
    apply_bounds(view, vr)
    assert set(rel_bounds(view)) == {n["id"] for n in raw["views"][0]["nodes"]}  # notes, groups, refs kept
    assert sibling_overlaps(view) == []
    assert children_outside(view) == []


# --------------------------------------------------------------------------- US4: settings


def _min_sibling_gap(view: Any) -> float:
    kids = list(view.nodes)
    gaps = []
    for i, a in enumerate(kids):
        for b in kids[i + 1 :]:
            dx = max(b.x - (a.x + a.w), a.x - (b.x + b.w), 0)
            dy = max(b.y - (a.y + a.h), a.y - (b.y + b.h), 0)
            gaps.append(max(dx, dy))
    return min(gaps)


def _bounds_by_name(view: Any) -> dict[str, tuple[int, int, int, int]]:
    return {n.name: (n.x, n.y, n.w, n.h) for n in view.nodes}


def _laid_out(case: str, settings: dict[str, Any]) -> Any:
    _model, view = build(case)
    vr = run_request(to_request(view, "layout", settings))["views"][0]
    apply_bounds(view, vr)
    return view


def test_grid_size_setting_changes_gaps() -> None:
    # apply_layout places nodes on a grid: the gap between nodes is set by grid_size (spacing is
    # not read by apply_layout; research.md R-12, decision: expose grid_size).
    assert _min_sibling_gap(_laid_out("random-03", {"grid_size": 120})) > _min_sibling_gap(
        _laid_out("random-03", {"grid_size": 80})
    )


def test_horizontal_direction_matches_direct() -> None:
    from src.pyArchimate.view.layout import LayoutConfig, apply_layout

    _m, direct = build("random-04")
    assert apply_layout(direct, LayoutConfig(layer_direction="horizontal")).success
    bridged = _laid_out("random-04", {"layer_direction": "horizontal"})
    # random_view draws fresh ids on every build: compare by element name
    assert _bounds_by_name(bridged) == _bounds_by_name(direct)


def test_routing_setting_matches_direct() -> None:
    _m, view = build("random-05")
    request = to_request(view, "route", {"routing": {"reduce_crossings": False, "node_clearance": 15}})
    sent = {c["id"]: c["bendpoints"] for c in request["views"][0]["connections"]}
    got = {c["id"]: c["bendpoints"] for c in run_request(request)["views"][0]["connections"]}
    assert auto_route(view, RoutingConfig(reduce_crossings=False, node_clearance=15)).success
    for conn in routable(view):
        assert offsets(conn) == got.get(conn.uuid, sent[conn.uuid])


def test_layout_with_routing_settings_warns() -> None:
    _m, view = build("random-06")
    vr = run_request(to_request(view, "layout", {"routing": {"node_clearance": 10}}))["views"][0]
    assert any("routing settings are not used by layout" in w for w in vr["warnings"])


def test_spacing_is_reported_as_unused() -> None:
    _m, view = build("random-07")
    vr = run_request(to_request(view, "layout", {"spacing": 120}))["views"][0]
    assert any("spacing is not used" in w for w in vr["warnings"])
    _m, view = build("random-07")
    vr = run_request(to_request(view, "layout", {"grid_size": 120}))["views"][0]
    assert not any("spacing" in w for w in vr["warnings"])
