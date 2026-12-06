"""Self-test of the Python mirror of the jArchi collector (feature 021, T015)."""

import pytest

from tests.helpers.bridge_request import iter_nodes_preorder, to_request
from tests.integration.routing_corpus import ecommerce_views


@pytest.mark.parametrize(
    ("name", "model", "view"), list(ecommerce_views()), ids=lambda x: x if isinstance(x, str) else ""
)
def test_round_trips_counts_and_order(name, model, view):
    req = to_request(view, "route")
    v = req["views"][0]
    nodes = list(iter_nodes_preorder(view))
    assert [n["id"] for n in v["nodes"]] == [n.uuid for n in nodes]
    assert [c["id"] for c in v["connections"]] == [c.uuid for c in view.conns]
    seen: set[str] = set()
    for n in v["nodes"]:
        assert n["parent"] is None or n["parent"] in seen, "parents must precede children"
        seen.add(n["id"])
    for n, node in zip(v["nodes"], nodes, strict=True):
        if n["parent"] is None:
            assert (n["bounds"]["x"], n["bounds"]["y"]) == (node.x, node.y)
