"""Build a bridge request from a pyArchimate ``View`` (feature 021).

Python mirror of what ``scripts/jarchi/lib/bridge.js`` collects in Archi: nodes in Archi
document order (depth-first pre-order), parent-relative bounds, kebab-case jArchi type names,
connections in view order with their current Archi relative bendpoints. Used by the parity
tests to feed ``run_request`` exactly what the script would send.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from src.pyArchimate.bridge.type_names import to_jarchi
from src.pyArchimate.helpers.diagram import encode_bendpoint

KIND_OF_CAT = {"Element": "element", "Container": "group", "Label": "note", "Model": "reference"}


def iter_nodes_preorder(owner: Any) -> Iterator[Any]:
    """Nodes of a view (or node) in Archi document order: parent, then its children."""
    for node in owner.nodes:
        yield node
        yield from iter_nodes_preorder(node)


def node_to_dict(node: Any) -> dict[str, Any]:
    is_element = node.cat == "Element"
    parent = node.parent
    return {
        "id": node.uuid,
        "kind": KIND_OF_CAT[node.cat],
        "element_id": node.ref if is_element else None,
        "element_type": to_jarchi(node.type) if is_element and node.type else None,
        "name": str(node.name or node.label or "") if is_element else str(node.label or ""),
        "parent": parent.uuid if parent is not None and hasattr(parent, "cat") else None,
        "bounds": {"x": int(node.rx), "y": int(node.ry), "width": int(node.w), "height": int(node.h)},
    }


def connection_to_dict(conn: Any) -> dict[str, Any]:
    model = conn.model
    has_rel = conn.ref in model.rels_dict
    source, target = conn.source, conn.target
    nodes = model.nodes_dict
    can_encode = conn._source in nodes and conn._target in nodes
    return {
        "id": conn.uuid,
        "source": conn._source,
        "target": conn._target,
        "relationship_id": conn.ref if has_rel else None,
        "relationship_type": to_jarchi(conn.type) if has_rel and conn.type else None,
        "bendpoints": [encode_bendpoint(bp, source, target) for bp in conn.bendpoints] if can_encode else [],
    }


def view_to_dict(view: Any) -> dict[str, Any]:
    return {
        "id": view.uuid,
        "name": str(view.name or ""),
        "nodes": [node_to_dict(n) for n in iter_nodes_preorder(view)],
        "connections": [connection_to_dict(c) for c in view.conns],
    }


def to_request(views: Any, operation: str, settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Request for one view or a list of views."""
    view_list = views if isinstance(views, (list, tuple)) else [views]
    req: dict[str, Any] = {"protocol": 1, "operation": operation, "views": [view_to_dict(v) for v in view_list]}
    if settings is not None:
        req["settings"] = settings
    return req
