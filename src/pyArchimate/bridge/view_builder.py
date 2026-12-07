"""Rebuild a pyArchimate view from a bridge ``ViewDescription`` (feature 021, research R-6/R-11).

The view is built the way ``archiReader`` builds one from an ``.archimate`` file, so layout
and routing see the same inputs (FR-008):

* nodes are added in request order, which is Archi's document order (parent first), with the
  original diagram-object ids;
* coordinates are made absolute by adding the parent's position, as ``_parse_node_attributes``
  does; ``-1`` sizes take ``settings.default_size``;
* connections are added in request order; connectors without a relationship are dropped, and
  so are connections whose *source* is a connection (Archi stores those inside the source
  connection, where the reader never looks). Connections whose *target* is a connection are
  loaded, as the reader does, but are not routed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, cast

from ..helpers.diagram import decode_bendpoint
from ..model import Model
from ..view import Point, View
from .protocol import NODE_KINDS, ConnectionDescription, NodeDescription, Settings, SkippedConnection, ViewDescription
from .type_names import from_jarchi, is_relationship

REASON_NO_RELATIONSHIP = "no relationship"
REASON_ON_CONNECTION = "attached to a connection"


class InvalidViewError(ValueError):
    """The view description is inconsistent; the view is reported ``failed`` (INVALID_VIEW)."""


@dataclass
class BuiltView:
    """An in-memory model holding exactly one view, plus the connections left out of routing."""

    model: Model
    view: View
    default_size: tuple[int, int]
    skipped: list[SkippedConnection] = field(default_factory=list)


def build_view(desc: ViewDescription, settings: Settings) -> BuiltView:
    """Build the in-memory model and view for ``desc``; raise ``InvalidViewError`` on bad input."""
    _check_unique_ids(desc)
    model = Model(f"bridge:{desc.id}")
    view = cast(View, model.add(concept_type="View", name=desc.name or desc.id, uuid=desc.id))
    for node in desc.nodes:
        _add_node(model, view, node, settings)
    built = BuiltView(model, view, settings.default_size)
    node_ids = {n.id for n in desc.nodes}
    conn_ids = {c.id for c in desc.connections}
    for conn in desc.connections:
        _add_connection(built, conn, node_ids, conn_ids)
    return built


def _check_unique_ids(desc: ViewDescription) -> None:
    seen: set[str] = set()
    for item_id in [n.id for n in desc.nodes] + [c.id for c in desc.connections]:
        if item_id in seen:
            raise InvalidViewError(f"duplicate id {item_id!r} in view {desc.name or desc.id!r}")
        seen.add(item_id)


# --------------------------------------------------------------------------- nodes


def _element_type(node: NodeDescription) -> str:
    if not node.element_id or not node.element_type:
        raise InvalidViewError(f"element node {node.id!r} needs element_id and element_type")
    try:
        archi_type = from_jarchi(node.element_type)
    except ValueError as exc:
        raise InvalidViewError(f"node {node.id!r}: {exc}") from None
    if is_relationship(archi_type):
        raise InvalidViewError(f"node {node.id!r}: {node.element_type!r} is not an element type")
    return archi_type


def _ensure_element(model: Model, node: NodeDescription) -> str:
    archi_type = _element_type(node)
    assert node.element_id is not None  # checked by _element_type
    if node.element_id not in model.elems_dict:
        model.add(concept_type=archi_type, name=node.name, uuid=node.element_id)
    return node.element_id


def _parent_of(model: Model, view: View, node: NodeDescription) -> Any:
    if node.parent is None:
        return view
    parent = model.nodes_dict.get(node.parent)
    if parent is None or parent.view is not view:
        raise InvalidViewError(f"node {node.id!r}: parent {node.parent!r} not found before it")
    return parent


def _add_node(model: Model, view: View, node: NodeDescription, settings: Settings) -> None:
    parent = _parent_of(model, view, node)
    node_type = NODE_KINDS[node.kind]
    ref = _ensure_element(model, node) if node.kind == "element" else None
    label = node.name or None if node.kind == "group" else None
    created = parent.add(ref=ref, uuid=node.id, node_type=node_type, label=label)
    if node.kind == "note":
        created.label = node.name or None
    # Same order and arithmetic as archiReader._parse_node_attributes.
    parent_x = parent.x if parent is not view else 0
    parent_y = parent.y if parent is not view else 0
    width, height = settings.default_size
    b = node.bounds
    created.x = b.x + parent_x
    created.y = b.y + parent_y
    created.w = width if b.width == -1 else b.width
    created.h = height if b.height == -1 else b.height


# --------------------------------------------------------------------------- connections


def _relationship_type(conn: ConnectionDescription) -> str:
    try:
        archi_type = from_jarchi(conn.relationship_type or "")
    except ValueError as exc:
        raise InvalidViewError(f"connection {conn.id!r}: {exc}") from None
    if not is_relationship(archi_type):
        raise InvalidViewError(f"connection {conn.id!r}: {conn.relationship_type!r} is not a relationship type")
    return archi_type


def _concept_of(built: BuiltView, item_id: str) -> Any:
    node = built.model.nodes_dict.get(item_id)
    if node is not None:
        return node.concept
    conn = built.model.conns_dict.get(item_id)
    return built.model.rels_dict.get(conn.ref) if conn is not None else None


def _ensure_relationship(built: BuiltView, conn: ConnectionDescription) -> str:
    rel_type = _relationship_type(conn)
    assert conn.relationship_id is not None
    if conn.relationship_id not in built.model.rels_dict:
        source, target = _concept_of(built, conn.source), _concept_of(built, conn.target)
        if source is None or target is None:
            raise InvalidViewError(f"connection {conn.id!r}: relationship ends must be ArchiMate concepts")
        built.model.add_relationship(rel_type=rel_type, source=source, target=target, uuid=conn.relationship_id)
    return conn.relationship_id


def _add_connection(built: BuiltView, conn: ConnectionDescription, node_ids: set[str], conn_ids: set[str]) -> None:
    for end in (conn.source, conn.target):
        if end not in node_ids and end not in conn_ids:
            raise InvalidViewError(f"connection {conn.id!r}: unknown end {end!r}")
    if conn.relationship_id is None:
        built.skipped.append(SkippedConnection(conn.id, REASON_NO_RELATIONSHIP))
        return
    if conn.source in conn_ids:
        built.skipped.append(SkippedConnection(conn.id, REASON_ON_CONNECTION))
        return
    if conn.target in conn_ids and conn.target not in built.view.conns_dict:
        built.skipped.append(SkippedConnection(conn.id, REASON_ON_CONNECTION))
        return
    rel_id = _ensure_relationship(built, conn)
    created = built.view.add_connection(ref=rel_id, source=conn.source, target=conn.target, uuid=conn.id)
    if conn.target in conn_ids:
        built.skipped.append(SkippedConnection(conn.id, REASON_ON_CONNECTION))
        return
    source, target = built.model.nodes_dict[conn.source], built.model.nodes_dict[conn.target]
    for bp in conn.bendpoints:
        x, y = decode_bendpoint(bp.to_dict(), source, target)
        created.add_bendpoint(Point(x, y))
