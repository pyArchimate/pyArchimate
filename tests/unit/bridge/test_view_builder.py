"""ViewDescription -> in-memory pyArchimate view (feature 021, research R-6/R-11)."""

import json
from pathlib import Path

import pytest

from src.pyArchimate.bridge.protocol import BridgeRequest, Settings, ViewDescription
from src.pyArchimate.bridge.view_builder import InvalidViewError, build_view

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "bridge"


def _load(name: str) -> BridgeRequest:
    return BridgeRequest.from_dict(json.loads((FIXTURES / name).read_text(encoding="utf-8")))


def _view(nodes, connections=()) -> ViewDescription:
    return ViewDescription.from_dict(
        {"id": "v", "name": "v", "nodes": list(nodes), "connections": list(connections)}, "v"
    )


def _el(i, parent=None, b=(0, 0, 120, 55), etype="business-actor", eid=None):
    return {
        "id": i,
        "kind": "element",
        "element_id": eid or f"el-{i}",
        "element_type": etype,
        "name": i,
        "parent": parent,
        "bounds": dict(zip(("x", "y", "width", "height"), b, strict=True)),
    }


def test_nested_fixture_absolute_coordinates_and_kinds():
    req = _load("nested_layout.request.json")
    built = build_view(req.views[0], req.settings)
    nodes = built.model.nodes_dict
    group, a, b = nodes["dn-group"], nodes["dn-a"], nodes["dn-b"]
    assert (group.x, group.y) == (20, 20)
    assert (a.x, a.y) == (40, 50)  # parent + relative
    assert (b.x, b.y) == (220, 50)
    assert (b.w, b.h) == (140, 60)  # -1 -> settings.default_size
    assert a.parent is group
    assert group.cat == "Container"
    assert nodes["dn-note"].cat == "Label"
    assert nodes["dn-ref"].cat == "Model"
    assert a.cat == "Element"
    assert a.type == "BusinessRole"
    assert [n.uuid for n in built.view.nodes] == ["dn-group", "dn-c", "dn-note", "dn-ref"]


def test_minus_one_uses_factory_default_without_setting():
    built = build_view(_view([_el("n1", b=(0, 0, -1, -1))]), Settings())
    n = built.model.nodes_dict["n1"]
    assert (n.w, n.h) == (120, 55)


def test_relationships_and_connections_are_created():
    req = _load("nested_layout.request.json")
    built = build_view(req.views[0], req.settings)
    rel = built.model.rels_dict["rel-2"]
    assert rel.type == "Serving"
    assert [c.uuid for c in built.view.conns] == ["dc-1", "dc-2"]
    assert len(built.view.conns_dict["dc-2"].bendpoints) == 1


def test_connector_without_relationship_is_skipped():
    req = _load("nested_layout.request.json")
    built = build_view(req.views[0], req.settings)
    assert [(s.id, s.reason) for s in built.skipped] == [("dc-3", "no relationship")]


def test_connection_with_connection_source_is_skipped_and_target_connection_kept():
    nodes = [_el("n1"), _el("n2", b=(300, 0, 120, 55))]
    conns = [
        {
            "id": "c1",
            "source": "n1",
            "target": "n2",
            "relationship_id": "r1",
            "relationship_type": "serving-relationship",
        },
        {
            "id": "c2",
            "source": "n1",
            "target": "c1",
            "relationship_id": "r2",
            "relationship_type": "association-relationship",
        },
        {
            "id": "c3",
            "source": "c1",
            "target": "n2",
            "relationship_id": "r3",
            "relationship_type": "association-relationship",
        },
    ]
    built = build_view(_view(nodes, conns), Settings())
    assert "c2" in built.view.conns_dict  # reader loads target-is-connection (parity)
    assert "c3" not in built.view.conns_dict  # reader never sees source-is-connection
    assert {(s.id, s.reason) for s in built.skipped} == {
        ("c2", "attached to a connection"),
        ("c3", "attached to a connection"),
    }


def test_same_element_twice_creates_one_element():
    built = build_view(_view([_el("n1", eid="e"), _el("n2", eid="e", b=(300, 0, 120, 55))]), Settings())
    assert list(built.model.elems_dict) == ["e"]
    assert len(built.view.nodes) == 2


@pytest.mark.parametrize(
    ("nodes", "conns", "fragment"),
    [
        ([_el("n1"), _el("n1")], [], "duplicate"),
        ([_el("n2", parent="nope")], [], "parent"),
        ([_el("n2", parent="n3"), _el("n3")], [], "parent"),
        ([_el("n1", etype="no-such-type")], [], "no-such-type"),
        ([_el("n1", etype="serving-relationship")], [], "not an element"),
        ([{**_el("n1"), "element_id": None}], [], "element_id"),
        (
            [_el("n1")],
            [
                {
                    "id": "c",
                    "source": "n1",
                    "target": "zz",
                    "relationship_id": "r",
                    "relationship_type": "serving-relationship",
                }
            ],
            "zz",
        ),
        (
            [_el("n1")],
            [
                {
                    "id": "c",
                    "source": "n1",
                    "target": "n1",
                    "relationship_id": "r",
                    "relationship_type": "business-actor",
                }
            ],
            "relationship",
        ),
    ],
)
def test_invalid_views_raise(nodes, conns, fragment):
    view = _view(nodes, conns)
    settings = Settings()
    with pytest.raises(InvalidViewError, match=fragment):
        build_view(view, settings)
