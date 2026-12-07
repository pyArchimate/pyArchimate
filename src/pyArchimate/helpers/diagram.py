"""Diagram helper wrappers exposed as module-level utilities."""

from __future__ import annotations

import math
from collections.abc import Generator
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..view import Node, View


def get_or_create_node(owner, *args, **kwargs):
    """Delegate node creation to Model/View helper methods."""
    return owner.get_or_create_node(*args, **kwargs)


def get_or_create_connection(owner, *args, **kwargs):
    """Delegate connection creation to View helper methods."""
    return owner.get_or_create_connection(*args, **kwargs)


def _iter_nodes(node_owner: View | Node) -> Generator[Node, None, None]:
    for node in node_owner.nodes:
        yield node
        yield from _iter_nodes(node)


def _apply_style_dict(node: Node, style: dict[str, str]) -> None:
    if "fill_color" in style:
        node.fill_color = style["fill_color"]
    if "line_color" in style:
        node.line_color = style["line_color"]
    if "font_color" in style:
        node.font_color = style["font_color"]


def apply_profile_styles(view: View, mapping: dict[str, str | dict[str, str]]) -> None:
    """Apply fill colours to view nodes based on their element's profile name.

    Walks all nodes recursively, including nodes nested inside other nodes.
    *mapping* keys are profile names; values are either a hex colour string
    (applied to ``fill_color``) or a dict with any of ``fill_color``,
    ``line_color``, ``font_color`` keys.
    """
    for node in _iter_nodes(view):
        profile = node.concept.profile_name if node.concept else None
        if profile not in mapping:
            continue
        value = mapping[profile]
        if isinstance(value, str):
            node.fill_color = value
        else:
            _apply_style_dict(node, value)


__all__ = ["get_or_create_node", "get_or_create_connection", "apply_profile_styles"]


# --- Archi bendpoint geometry (shared by archiReader, archiWriter and the jArchi bridge) ---
#
# Archi stores a bendpoint as integer offsets from the source and target "reference points":
# the integer centre ``x + w // 2``, ``y + h // 2`` (draw2d ``Rectangle.getCenter``), which
# differs from the exact centre by 0.5 px for odd sizes (feature 018). ``startX/startY`` are
# measured from the source, ``endX/endY`` from the target; both encode the same point.


def reference_point(node: Any) -> tuple[float, float]:
    """Point Archi measures bendpoint offsets from: integer node centre, else ``(cx, cy)``.

    A connection end can itself be a connection (no centre): it falls back to ``(0, 0)``,
    as archiWriter always did, instead of raising.
    """
    ref = getattr(node, "archi_reference_point", None)
    if isinstance(ref, tuple):
        return float(ref[0]), float(ref[1])
    return float(getattr(node, "cx", 0.0)), float(getattr(node, "cy", 0.0))


def round_offset(value: float) -> int:
    """Round a centre-relative bendpoint offset half AWAY from zero (feature 018, R-4).

    Offsets are measured from Archi's integer reference point, so whole-pixel routes give
    integer offsets and are stored exactly. For fractional inputs the rounding is symmetric
    about the node centre (never biased towards its interior).
    """
    magnitude = math.floor(abs(value) + 0.5)
    return int(magnitude if value >= 0 else -magnitude)


def encode_bendpoint(point: Any, source: Any, target: Any) -> dict[str, int]:
    """Absolute bendpoint ``point`` (``.x``/``.y``) -> Archi ``{startX, startY, endX, endY}``."""
    sx, sy = reference_point(source)
    tx, ty = reference_point(target)
    return {
        "startX": round_offset(point.x - sx),
        "startY": round_offset(point.y - sy),
        "endX": round_offset(point.x - tx),
        "endY": round_offset(point.y - ty),
    }


def _axis(attrs: Any, end_key: str, start_key: str, end_ref: float, start_ref: float) -> float:
    if attrs.get(end_key) is not None:
        return int(attrs.get(end_key)) + end_ref
    if attrs.get(start_key) is not None:
        return int(attrs.get(start_key)) + start_ref
    return start_ref  # offset 0 -> at the source centre


def decode_bendpoint(attrs: Any, source: Any, target: Any) -> tuple[float, float]:
    """Archi bendpoint attributes (anything with ``.get``) -> absolute ``(x, y)``.

    ``endX``/``endY`` take precedence over ``startX``/``startY``; a missing offset means 0,
    i.e. the bendpoint sits at the source centre on that axis.
    """
    sx, sy = reference_point(source)
    tx, ty = reference_point(target)
    return _axis(attrs, "endX", "startX", tx, sx), _axis(attrs, "endY", "startY", ty, sy)
