"""SVG export service for rendering pyArchimate views as SVG diagrams.

This module provides functionality to export views as self-contained SVG files
for visual inspection, automated testing, and sharing without requiring the
Archi desktop tool.
"""

import math
from typing import Any, cast
from xml.etree import ElementTree as ET

from .symbols.archimate_relationships import (
    _ARROW_FILLED,
    RelationshipStyleService,
)
from .symbols.archimate_symbols import ARCHIMATE_SYMBOLS
from .symbols.color_palette import get_element_color


def _resolve_fill_color(node: Any) -> str | None:
    """Resolve a node's fill color, preferring the full resolution chain when available.

    Real ``Node`` instances expose ``get_effective_fill_color()`` (research.md
    Decision 1). Test doubles that only set a plain ``fill_color`` attribute
    (no such method) fall back to that attribute directly, unchanged.
    """
    getter = getattr(node, "get_effective_fill_color", None)
    if callable(getter):
        return cast("str | None", getter())
    return cast("str | None", getattr(node, "fill_color", None))


class SVGExportService:
    """Service for exporting pyArchimate views as SVG diagrams."""

    # SVG render defaults
    SVG_MARGIN = 20  # pixels around the entire view
    TEXT_PADDING = 4  # pixels inside element rectangles
    ARROWHEAD_SIZE = 8  # size of arrowhead marker
    LABEL_PADDING = 2  # padding inside label background
    ENDPOINT_SPREAD_STEP = 12.0  # pixels between parallel connection anchors
    EDGE_CORNER_MARGIN = 12.0  # keep endpoint spread away from corners

    def __init__(self, show_stereotypes: bool = False) -> None:
        """Initialize SVG export service."""
        self.show_stereotypes = show_stereotypes
        self._endpoint_spreads: dict[tuple[str, str, int], tuple[float, float]] = {}

    def _sort_nodes_by_hierarchy(self, view: Any) -> list[Any]:
        """Sort nodes so that containing elements render before contained elements.

        This ensures proper z-order in SVG output where parent containers appear
        behind their child nodes. Uses depth-first traversal to visit parents
        before children.

        Args:
            view: View object containing nodes to sort

        Returns:
            List of nodes in proper rendering order (parents before children)
        """
        sorted_nodes: list[Any] = []
        visited: set[str] = set()

        def visit(node: Any) -> None:
            """Depth-first visit: render parent before children."""
            if node.uuid in visited:
                return
            visited.add(node.uuid)
            sorted_nodes.append(node)
            # Visit children in the order they appear in nodes_dict
            for child in node.nodes:
                visit(child)

        # Start from root nodes (those with View as parent)
        for root_node in view.nodes:
            visit(root_node)

        return sorted_nodes

    def _build_complete_nodes_dict(self, view: Any) -> dict[str, Any]:
        """Build a dictionary of all nodes including nested ones.

        This creates a flat dictionary mapping node UUIDs to node objects,
        including both root-level nodes and nodes nested within containers.
        This is needed for connection rendering to work with nested nodes.

        Args:
            view: View object to scan for nodes

        Returns:
            Dictionary mapping node UUID to node object
        """
        nodes_dict = dict(view.nodes_dict)  # Start with root-level nodes

        def add_nested_nodes(parent_node: Any) -> None:
            """Recursively add nested nodes from containers."""
            for child in parent_node.nodes:
                nodes_dict[child.uuid] = child
                # Recursively add grandchildren
                add_nested_nodes(child)

        # Add all nested nodes from root-level containers
        for root_node in view.nodes:
            add_nested_nodes(root_node)

        return nodes_dict

    def _is_containment_relationship(self, conn: Any, complete_nodes_dict: dict[str, Any]) -> bool:
        """Check if a connection represents a containment relationship.

        Containment relationships (Composition/Aggregation from container to child)
        are redundant with the visual containment shown by container boundaries
        and should be hidden from the SVG output.

        Args:
            conn: Connection to check
            complete_nodes_dict: Dictionary of all nodes

        Returns:
            True if this is a containment relationship, False otherwise
        """
        source_uuid = getattr(conn, "_source", None)
        target_uuid = getattr(conn, "_target", None)
        rel_type = getattr(conn, "type", "")

        if not source_uuid or not target_uuid:
            return False

        # Only Composition and Aggregation can represent containment
        if rel_type not in ("CompositionRelationship", "Composition", "AggregationRelationship", "Aggregation"):
            return False

        # Check if target is a child of source
        source_node = complete_nodes_dict.get(source_uuid)
        target_node = complete_nodes_dict.get(target_uuid)

        if not source_node or not target_node:
            return False

        # If target is in source's children, it's a containment relationship
        return target_node in getattr(source_node, "nodes", [])

    def _render_nodes_to_svg(
        self,
        svg: ET.Element,
        sorted_nodes: list[Any],
    ) -> dict[str, ET.Element]:
        svg_parents: dict[str, ET.Element] = {"root": svg}
        for node in sorted_nodes:
            parent_elem = svg
            for potential_parent in sorted_nodes:
                if node != potential_parent and node in getattr(potential_parent, "nodes", []):
                    parent_uuid = getattr(potential_parent, "uuid", None)
                    if parent_uuid in svg_parents:
                        parent_elem = svg_parents[parent_uuid]
                    break
            node_group = self._render_node_into(parent_elem, node)
            node_uuid = getattr(node, "uuid", None)
            if node_uuid:
                svg_parents[node_uuid] = node_group
        return svg_parents

    def to_svg(self, view: Any, filepath: str | None = None) -> str:
        """Export view to SVG string and optionally write to file.

        Args:
            view: View object to export
            filepath: Optional path to write SVG file to

        Returns:
            SVG string (valid XML with <svg> root)
        """
        # Calculate view bounds
        bounds = self._calculate_bounds(view)

        # Create SVG root element with proper bounds and 5% margin
        svg_min_x = bounds["min_x"]
        svg_min_y = bounds["min_y"]
        svg_width = bounds["max_x"] - svg_min_x
        svg_height = bounds["max_y"] - svg_min_y

        svg = ET.Element(
            "svg",
            {
                "xmlns": "http://www.w3.org/2000/svg",  # NOSONAR  W3C SVG namespace URI — not an HTTP connection, spec-mandated string
                "xmlns:xlink": "http://www.w3.org/1999/xlink",  # NOSONAR  W3C XLink namespace URI — not an HTTP connection, spec-mandated string
                "width": str(int(svg_width)),
                "height": str(int(svg_height)),
                "viewBox": f"{int(svg_min_x)} {int(svg_min_y)} {int(svg_width)} {int(svg_height)}",
            },
        )

        # Add defs block with arrowhead marker
        self._add_defs(svg)

        # Add white background rectangle
        self._add_background(svg, svg_width, svg_height, svg_min_x, svg_min_y)

        # Build complete nodes dictionary including nested nodes (for connection rendering)
        complete_nodes_dict = self._build_complete_nodes_dict(view)

        # Pre-compute per-connection endpoint offsets so repeated connections on a
        # shared node edge spread out instead of all landing on the same point.
        self._endpoint_spreads = self._compute_endpoint_spreads(view, complete_nodes_dict)

        # Render nodes on top, respecting containment hierarchy (parents before children)
        sorted_nodes = self._sort_nodes_by_hierarchy(view)

        self._render_nodes_to_svg(svg, sorted_nodes)

        # Render connections/relationships last (so they appear on top of nodes)
        relationship_service = RelationshipStyleService()
        for conn in view.conns:
            # Skip containment relationships (shown visually by container boundaries)
            if self._is_containment_relationship(conn, complete_nodes_dict):
                continue
            self._render_relationship(svg, conn, complete_nodes_dict, relationship_service)

        # Convert to string
        svg_string = ET.tostring(svg, encoding="unicode")

        # Write to file if filepath provided
        if filepath:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write('<?xml version="1.0" encoding="UTF-8"?>\n')
                f.write(svg_string)

        return svg_string

    def _calculate_bounds(self, view: Any) -> dict[str, float]:
        """Calculate the bounding box of all elements in the view.

        Includes nodes and connection waypoints to ensure full coverage.

        Args:
            view: View object

        Returns:
            Dictionary with min_x, min_y, max_x, max_y
        """
        bounds = {
            "min_x": float("inf"),
            "min_y": float("inf"),
            "max_x": 0.0,
            "max_y": 0.0,
        }

        nodes = getattr(view, "nodes", [])

        for node in nodes:
            x = float(getattr(node, "x", 0))
            y = float(getattr(node, "y", 0))
            w = float(getattr(node, "w", 120))
            h = float(getattr(node, "h", 55))

            bounds["min_x"] = min(bounds["min_x"], x)
            bounds["min_y"] = min(bounds["min_y"], y)
            bounds["max_x"] = max(bounds["max_x"], x + w)
            bounds["max_y"] = max(bounds["max_y"], y + h)

        # Include connection waypoints
        conns = getattr(view, "conns", [])
        for conn in conns:
            bendpoints = getattr(conn, "bendpoints", [])
            for bp in bendpoints:
                bp_x = float(getattr(bp, "x", 0))
                bp_y = float(getattr(bp, "y", 0))
                bounds["min_x"] = min(bounds["min_x"], bp_x)
                bounds["min_y"] = min(bounds["min_y"], bp_y)
                bounds["max_x"] = max(bounds["max_x"], bp_x)
                bounds["max_y"] = max(bounds["max_y"], bp_y)

        # Apply 5% safety margin
        if bounds["min_x"] != float("inf"):
            span_x = bounds["max_x"] - bounds["min_x"]
            span_y = bounds["max_y"] - bounds["min_y"]
            margin_x = span_x * 0.05
            margin_y = span_y * 0.05
            bounds["min_x"] -= margin_x
            bounds["min_y"] -= margin_y
            bounds["max_x"] += margin_x
            bounds["max_y"] += margin_y

        # Handle empty view
        if bounds["min_x"] == float("inf"):
            bounds["min_x"] = 0
            bounds["min_y"] = 0
            bounds["max_x"] = 100
            bounds["max_y"] = 100

        return bounds

    def _add_defs(self, svg: ET.Element) -> None:
        """Add SVG definitions (markers only - no symbol definitions).

        Args:
            svg: SVG root element
        """
        defs = ET.SubElement(svg, "defs")

        # Arrowhead marker (filled triangle) - for connections
        marker = ET.SubElement(
            defs,
            "marker",
            {
                "id": "arrowhead",
                "markerWidth": str(self.ARROWHEAD_SIZE),
                "markerHeight": str(self.ARROWHEAD_SIZE),
                "refX": str(self.ARROWHEAD_SIZE - 2),
                "refY": str(self.ARROWHEAD_SIZE // 2),
                "orient": "auto",
            },
        )

        # Triangle polygon for arrowhead
        ET.SubElement(
            marker,
            "polygon",
            {
                "points": f"0 0, {self.ARROWHEAD_SIZE} {self.ARROWHEAD_SIZE // 2}, 0 {self.ARROWHEAD_SIZE}",
                "fill": "black",
            },
        )

        # Relationship markers
        # Filled arrow (for serving, access write, etc.)
        # refX=8: tip (x=8) is the reference point, so it lands exactly at the
        # polyline's own endpoint (the element edge); the base (x=0) trails
        # backward along the incoming line, which is already outside the element.
        marker_filled = ET.SubElement(
            defs,
            "marker",
            {
                "id": "arrow-filled",
                "markerWidth": "8",
                "markerHeight": "8",
                "refX": "8",
                "refY": "4",
                "orient": "auto",
            },
        )
        ET.SubElement(
            marker_filled,
            "polygon",
            {
                "points": "0 0, 8 4, 0 8",
                "fill": "black",
            },
        )

        # Hollow arrow (for realization, etc.)
        # refX=8: tip at the element edge, base trailing outside it (see arrow-filled).
        marker_hollow = ET.SubElement(
            defs,
            "marker",
            {
                "id": "arrow-hollow",
                "markerWidth": "8",
                "markerHeight": "8",
                "refX": "8",
                "refY": "4",
                "orient": "auto",
            },
        )
        ET.SubElement(
            marker_hollow,
            "polygon",
            {
                "points": "0 0, 8 4, 0 8",
                "fill": "white",
                "stroke": "black",
                "stroke-width": "1",
            },
        )

        # Reversed arrow for start-side markers (e.g. Access Read).
        # Tip at x=0 → refX=0 keeps tip AT the element edge; body extends toward target.
        marker_start_arrow = ET.SubElement(
            defs,
            "marker",
            {
                "id": "arrow-start",
                "markerWidth": "8",
                "markerHeight": "8",
                "refX": "0",
                "refY": "4",
                "orient": "auto",
            },
        )
        ET.SubElement(
            marker_start_arrow,
            "polygon",
            {
                "points": "8 0, 0 4, 8 8",
                "fill": "black",
            },
        )

        # Diamond filled (for composition)
        # refX=8: right tip (x=8) at the adjusted start point; left tip (x=0) at element edge.
        # The polyline is offset forward by 8px so the line starts at the right tip.
        marker_diamond_filled = ET.SubElement(
            defs,
            "marker",
            {
                "id": "diamond-filled",
                "markerWidth": "8",
                "markerHeight": "8",
                "refX": "8",
                "refY": "4",
                "orient": "auto",
            },
        )
        ET.SubElement(
            marker_diamond_filled,
            "polygon",
            {
                "points": "4 0, 8 4, 4 8, 0 4",
                "fill": "black",
            },
        )

        # Diamond hollow (for aggregation)
        # refX=8 + white fill: right tip at adjusted start point, left tip at element edge;
        # white fill hides any line segment inside the diamond.
        marker_diamond_hollow = ET.SubElement(
            defs,
            "marker",
            {
                "id": "diamond-hollow",
                "markerWidth": "8",
                "markerHeight": "8",
                "refX": "8",
                "refY": "4",
                "orient": "auto",
            },
        )
        ET.SubElement(
            marker_diamond_hollow,
            "polygon",
            {
                "points": "4 0, 8 4, 4 8, 0 4",
                "fill": "white",
                "stroke": "black",
                "stroke-width": "1",
            },
        )

    def _add_background(
        self, svg: ET.Element, width: float, height: float, min_x: float = 0.0, min_y: float = 0.0
    ) -> None:
        """Add white background rectangle to SVG canvas.

        Args:
            svg: SVG root element
            width: SVG canvas width
            height: SVG canvas height
            min_x: left of the SVG canvas (view box), which may be negative
            min_y: top of the SVG canvas (view box), which may be negative
        """
        ET.SubElement(
            svg,
            "rect",
            {
                "x": str(int(min_x)),
                "y": str(int(min_y)),
                "width": str(int(width)),
                "height": str(int(height)),
                "fill": "white",
                "stroke": "none",
            },
        )

    def _scale_path(self, svg_path: str, x: float, y: float, w: float, h: float) -> str:
        """Scale SVG path from 150×75 reference frame to element bounds.

        Transforms path coordinates from the 150×75 reference space to (x, y, w, h):
        - x_new = x + x_ref * (w / 150.0)
        - y_new = y + y_ref * (h / 75.0)

        Args:
            svg_path: SVG path data
            x, y: Element position
            w, h: Element dimensions

        Returns:
            Scaled SVG path
        """
        return self._apply_path_transform(svg_path, x, y, w / 150.0, h / 75.0)

    def _translate_icon(self, icon_path: str, icon_viewbox: str, icon_ox: float, icon_oy: float) -> str:
        """Translate icon path from reference origin to canvas position.

        Args:
            icon_path: SVG path data
            icon_viewbox: Icon viewBox (e.g., "128 5 22 15")
            icon_ox, icon_oy: Canvas position for icon

        Returns:
            Translated SVG path
        """
        # Parse viewBox to get origin offset
        parts = icon_viewbox.split()
        min_x = float(parts[0])
        min_y = float(parts[1])
        # Calculate translation to move from reference origin to canvas position
        tx = icon_ox - min_x
        ty = icon_oy - min_y
        return self._apply_path_transform(icon_path, tx, ty, 1.0, 1.0)

    def _apply_path_transform(self, svg_path: str, tx: float, ty: float, sx: float, sy: float) -> str:
        """Apply transformation (translate + scale) to SVG path.

        Args:
            svg_path: SVG path data
            tx, ty: Translation offset
            sx, sy: Scale factors

        Returns:
            Transformed path
        """
        import re

        def transform_number(match: Any) -> str:
            """Transform a single coordinate."""
            x_str = match.group(1)
            y_str = match.group(2)
            x = float(x_str)
            y = float(y_str)
            x_new = tx + x * sx
            y_new = ty + y * sy
            # Format with minimal decimal places
            x_fmt = f"{x_new:.1f}".rstrip("0").rstrip(".")
            y_fmt = f"{y_new:.1f}".rstrip("0").rstrip(".")
            return f"{x_fmt} {y_fmt}"

        # Match coordinate pairs separated by whitespace or comma (SVG path spec)
        result = re.sub(
            r"(-?\d+(?:\.\d+)?)[ \t\n\r,]+(-?\d+(?:\.\d+)?)",  # NOSONAR literal \. makes groups non-overlapping; no polynomial backtracking
            transform_number,
            svg_path,
        )
        return result

    def _render_node(self, svg: ET.Element, node: Any) -> None:
        """Render a single node as an ArchiMate symbol with text.

        Args:
            svg: SVG root element
            node: Node to render
        """
        self._render_node_into(svg, node)

    def _render_junction(
        self, g: ET.Element, x: float, y: float, w: float, h: float, element_type: str, node: Any
    ) -> None:
        """Render Or/And junction as a circle (Or=white, And=black)."""
        is_or = element_type == "OrJunction"
        if not is_or and element_type == "Junction":
            ref_id = getattr(node, "_ref", None)
            model = getattr(node, "_model", None)
            if ref_id and model and hasattr(model, "elements"):
                elem = next((e for e in model.elements if getattr(e, "uuid", "") == ref_id), None)
                is_or = getattr(elem, "junction_type", None) == "or" if elem else False
        cx, cy, r = x + w / 2, y + h / 2, min(w, h) / 2
        ET.SubElement(
            g,
            "circle",
            {
                "cx": f"{cx:.1f}",
                "cy": f"{cy:.1f}",
                "r": f"{r:.1f}",
                "fill": "white" if is_or else "black",
                "stroke": "black",
                "stroke-width": "1",
            },
        )

    def _render_note(self, g: ET.Element, x: float, y: float, w: float, h: float, node: Any) -> None:
        """Render a Label/Note node as a folded-corner box (Archi's 'sticky note' convention).

        Notes have no ArchiMate type/profile, so they render as a plain light-yellow
        box with a dog-eared top-right corner and left-aligned text, rather than
        falling through to a generic element symbol.
        """
        corner = min(14.0, w * 0.2, h * 0.4)
        fill = _resolve_fill_color(node) or "#FFFFC0"
        body = (
            f"M {x:.1f} {y:.1f} "
            f"L {x + w - corner:.1f} {y:.1f} "
            f"L {x + w:.1f} {y + corner:.1f} "
            f"L {x + w:.1f} {y + h:.1f} "
            f"L {x:.1f} {y + h:.1f} Z"
        )
        fold = f"M {x + w - corner:.1f} {y:.1f} L {x + w - corner:.1f} {y + corner:.1f} L {x + w:.1f} {y + corner:.1f}"
        ET.SubElement(g, "path", {"d": body, "fill": fill, "stroke": "black", "stroke-width": "1"})
        ET.SubElement(g, "path", {"d": fold, "fill": "none", "stroke": "black", "stroke-width": "1"})
        text = getattr(node, "label", "") or ""
        if text:
            self._render_wrapped_text(g, text, x + 6, y + 14, w - 12, is_centered=False)

    def _render_grouping(self, g: ET.Element, x: float, y: float, w: float, h: float, node: Any) -> None:
        """Render Grouping as dashed L-shaped border with label in top-left tab."""
        _raw = getattr(node, "name", None)
        name = _raw if _raw is not None else getattr(node, "label", "") or ""
        tab_w = w * 0.75
        lines = self._word_wrap_text(name, tab_w - 10) if name else []
        tab_h = min(max(15.0, len(lines) * 11 + 6), h * 0.4)
        tx, ty = x + tab_w, y + tab_h
        body = (
            f"M {tx:.1f} {ty:.1f} L {tx:.1f} {y:.1f} L {x:.1f} {y:.1f} "
            f"L {x:.1f} {ty:.1f} L {x + w:.1f} {ty:.1f} L {x + w:.1f} {y + h:.1f} "
            f"L {x:.1f} {y + h:.1f} L {x:.1f} {ty:.1f}"
        )
        ET.SubElement(
            g, "path", {"d": body, "fill": "none", "stroke": "black", "stroke-width": "1", "stroke-dasharray": "4,3"}
        )
        if name:
            self._render_wrapped_text(g, name, x + 5, y + tab_h / 2, tab_w - 10, is_centered=False)

    def _render_element_body(
        self, g: ET.Element, x: float, y: float, w: float, h: float, color: str, symbol_def: Any
    ) -> None:
        """Render the filled body and border for a regular element (rect, rect_header, or path)."""
        body_type = symbol_def.body_type
        if body_type == "rect":
            ET.SubElement(
                g,
                "rect",
                {
                    "x": str(int(x)),
                    "y": str(int(y)),
                    "width": str(int(w)),
                    "height": str(int(h)),
                    "fill": color,
                    "stroke": "none",
                },
            )
            ET.SubElement(
                g,
                "rect",
                {
                    "x": str(int(x)),
                    "y": str(int(y)),
                    "width": str(int(w)),
                    "height": str(int(h)),
                    "fill": "none",
                    "stroke": "black",
                    "stroke-width": "1",
                },
            )
        elif body_type == "rect_header":
            header_y = y + h * (15.0 / 75.0)
            ET.SubElement(
                g,
                "rect",
                {
                    "x": str(int(x)),
                    "y": str(int(y)),
                    "width": str(int(w)),
                    "height": str(int(h)),
                    "fill": color,
                    "stroke": "none",
                },
            )
            ET.SubElement(
                g,
                "rect",
                {
                    "x": str(int(x)),
                    "y": str(int(y)),
                    "width": str(int(w)),
                    "height": str(int(h)),
                    "fill": "none",
                    "stroke": "black",
                    "stroke-width": "1",
                },
            )
            ET.SubElement(
                g,
                "line",
                {
                    "x1": str(int(x)),
                    "y1": f"{header_y:.1f}",
                    "x2": str(int(x + w)),
                    "y2": f"{header_y:.1f}",
                    "stroke": "black",
                    "stroke-width": "1",
                },
            )
        else:
            scaled_body = self._scale_path(symbol_def.svg_path, x, y, w, h)
            ET.SubElement(g, "path", {"d": scaled_body, "fill": color, "stroke": "none"})
            ET.SubElement(g, "path", {"d": scaled_body, "fill": "none", "stroke": "black", "stroke-width": "1"})

    def _render_element_icon(self, g: ET.Element, x: float, y: float, w: float, h: float, symbol_def: Any) -> None:
        """Render the fixed-size icon in the top-right corner if the element is large enough."""
        _ICON_W = 22  # noqa: N806
        _ICON_H = 20  # noqa: N806
        if symbol_def.icon_path and symbol_def.icon_viewbox and w >= _ICON_W + 8 and h >= _ICON_H + 8:
            ICON_MARGIN = 4  # noqa: N806
            icon_ox = x + w - _ICON_W - ICON_MARGIN
            icon_oy = y + ICON_MARGIN
            translated = self._translate_icon(symbol_def.icon_path, symbol_def.icon_viewbox, icon_ox, icon_oy)
            ET.SubElement(g, "path", {"d": translated, "fill": "none", "stroke": "black", "stroke-width": "1"})

    def _render_node_into(self, parent: ET.Element, node: Any) -> ET.Element:
        """Render a single node as flat inline SVG with stacked layers.

        Renders each element as:
        1. Filled shape (rect or path)
        2. Stroked border
        3. Icon (fixed-size line-art) if available
        4. Text label

        Args:
            parent: Parent SVG element to render into
            node: Node to render

        Returns:
            The SVG group element for this node (for nested children)
        """
        x = float(getattr(node, "x", 0))
        y = float(getattr(node, "y", 0))
        w = float(getattr(node, "w", 120))
        h = float(getattr(node, "h", 55))
        element_type = getattr(node, "type", "BusinessActor")
        element_id = getattr(node, "uuid", None)

        g = ET.SubElement(parent, "g", {"class": "node"})

        if getattr(node, "cat", None) == "Label":
            self._render_note(g, x, y, w, h, node)
            return g

        if element_type in ("OrJunction", "AndJunction", "Junction"):
            self._render_junction(g, x, y, w, h, element_type, node)
            return g

        if element_type == "Grouping":
            self._render_grouping(g, x, y, w, h, node)
            return g

        # "Container" is Archi's visual group (DiagramModelGroup): no concept, so no type.
        if element_type == "Group" or getattr(node, "cat", None) == "Container":
            color = _resolve_fill_color(node) or "#d9d9d9"
            ET.SubElement(
                g,
                "rect",
                {
                    "x": str(int(x)),
                    "y": str(int(y)),
                    "width": str(int(w)),
                    "height": str(int(h)),
                    "fill": color,
                    "stroke": "black",
                    "stroke-width": "1",
                },
            )
            self._render_topleft_text(g, node, x, y, w)
            return g

        symbol_def = ARCHIMATE_SYMBOLS.get(element_type) or ARCHIMATE_SYMBOLS["BusinessActor"]
        color = _resolve_fill_color(node) or get_element_color(element_type, element_id)

        self._render_element_body(g, x, y, w, h, color, symbol_def)
        self._render_element_icon(g, x, y, w, h, symbol_def)

        has_children = len(getattr(node, "nodes", [])) > 0
        _raw_name = getattr(node, "name", None)
        element_name = _raw_name if _raw_name is not None else getattr(node, "label", "") or ""
        if element_name:
            if has_children:
                self._render_topleft_text(g, node, x, y, w)
            else:
                self._render_wrapped_text(g, element_name, x + w / 2, y + h / 2, w - 8, is_centered=True)

        self._maybe_render_stereotype(g, node, x, y, w)

        return g

    def _maybe_render_stereotype(self, parent: ET.Element, node: Any, x: float, y: float, w: float) -> None:
        concept = getattr(node, "concept", None)
        profile = concept.profile_name if concept is not None else None
        if not profile:
            return
        if not self.show_stereotypes:
            # FR-015-FR-017 (research.md Decision 3): label by default only when
            # the stereotype's name doesn't just restate the element's own type.
            elem_type = getattr(concept, "type", None) or ""
            if profile.lower() == elem_type.lower():
                return
        self._render_stereotype(parent, profile, x, y, w)

    def _render_stereotype(self, parent: ET.Element, profile: str, x: float, y: float, w: float) -> None:
        """Render a stereotype label «profile» above the element name."""
        ET.SubElement(
            parent,
            "text",
            {
                "x": str(x + w / 2),
                "y": str(y + 12),
                "text-anchor": "middle",
                "font-size": "9",
                "font-style": "italic",
                "class": "stereotype",
            },
        ).text = f"«{profile}»"

    def _render_topleft_text(self, parent: ET.Element, node: Any, x: float, y: float, w: float) -> None:
        """Render text label at top-left for Grouping/Group elements.

        Args:
            parent: Parent SVG element
            node: Node with name or label
            x, y: Element position
            w: Element width
        """
        _raw = getattr(node, "name", None)
        name = _raw if _raw is not None else getattr(node, "label", "") or ""
        if name:
            self._render_wrapped_text(parent, name, x + 5, y + 14, w - 10, is_centered=False)

    def _render_wrapped_text(
        self,
        parent: ET.Element,
        text: str,
        text_x: float,
        text_y: float,
        max_width: float,
        is_centered: bool = True,
    ) -> None:
        """Render text with automatic word wrapping.

        Args:
            parent: Parent SVG element
            text: Text to render
            text_x: X coordinate of text position
            text_y: Y coordinate of text position
            max_width: Maximum width for text
            is_centered: If True, text is centered at (text_x, text_y); if False, positioned at top-left
        """
        # Word wrap the text
        lines = self._word_wrap_text(text, max_width)

        # Calculate vertical positioning
        line_height = 11  # pixels
        if is_centered:
            total_height = len(lines) * line_height
            start_y = text_y - total_height / 2
            anchor = "middle"
            x_pos = text_x
            y_pos = start_y + line_height / 2
        else:
            # For top-left aligned text
            start_y = text_y
            anchor = "start"
            x_pos = text_x
            y_pos = start_y + line_height / 2

        # Create text element
        text_elem = ET.SubElement(
            parent,
            "text",
            {
                "x": str(int(x_pos)),
                "y": str(int(y_pos)),
                "text-anchor": anchor,
                "font-family": "Arial, sans-serif",
                "font-size": "10",
                "fill": "black",
            },
        )

        # Add lines as tspan elements
        for i, line in enumerate(lines):
            if i == 0:
                text_elem.text = line
            else:
                tspan = ET.SubElement(
                    text_elem,
                    "tspan",
                    {
                        "x": str(int(x_pos)),
                        "dy": str(line_height),
                    },
                )
                tspan.text = line

    def _word_wrap_text(self, text: str, max_width: float) -> list[str]:
        """Word wrap text to fit within max_width, keeping its line breaks.

        Args:
            text: Text to wrap
            max_width: Maximum width in pixels

        Returns:
            List of text lines
        """
        if "\n" in text:
            return [line for paragraph in text.splitlines() for line in self._word_wrap_text(paragraph, max_width)]

        # Estimate characters per line (rough: ~6 pixels per character)
        chars_per_line = max(1, int(max_width / 6))

        words = text.split()
        lines: list[str] = []
        current_line: list[str] = []

        for word in words:
            # Check if adding this word would exceed the limit
            test_line = " ".join(current_line + [word])
            if len(test_line) <= chars_per_line:
                current_line.append(word)
            else:
                if current_line:
                    lines.append(" ".join(current_line))
                current_line = [word]

        if current_line:
            lines.append(" ".join(current_line))

        return lines if lines else [text]

    @staticmethod
    def _render_triangle_marker(
        svg: ET.Element,
        ex: float,
        ey: float,
        dx: float,
        dy: float,
        marker_size: int,
        marker_type: str,
        color: str,
    ) -> None:
        perp_x = -dy
        perp_y = dx
        p1 = (ex + dx * marker_size, ey + dy * marker_size)
        p2 = (
            ex - perp_x * marker_size / 2 - dx * marker_size / 3,
            ey - perp_y * marker_size / 2 - dy * marker_size / 3,
        )
        p3 = (
            ex + perp_x * marker_size / 2 - dx * marker_size / 3,
            ey + perp_y * marker_size / 2 - dy * marker_size / 3,
        )
        points_str = f"{p1[0]},{p1[1]} {p2[0]},{p2[1]} {p3[0]},{p3[1]}"
        fill = color if marker_type == "filled" else "none"
        stroke = "none" if marker_type == "filled" else color
        stroke_width = "1" if marker_type == "filled" else "1.5"
        ET.SubElement(
            svg,
            "polygon",
            {
                "points": points_str,
                "fill": fill,
                "stroke": stroke,
                "stroke-width": stroke_width,
                "stroke-linejoin": "miter",
            },
        )

    @staticmethod
    def _render_diamond_marker(
        svg: ET.Element,
        ex: float,
        ey: float,
        dx: float,
        dy: float,
        color: str,
    ) -> None:
        size = 8
        p1 = (ex + dx * size, ey + dy * size)
        p2 = (ex - dy * size, ey + dx * size)
        p3 = (ex - dx * size, ey - dy * size)
        p4 = (ex + dy * size, ey - dx * size)
        points_str = f"{p1[0]},{p1[1]} {p2[0]},{p2[1]} {p3[0]},{p3[1]} {p4[0]},{p4[1]}"
        ET.SubElement(
            svg,
            "polygon",
            {
                "points": points_str,
                "fill": color,
                "stroke": "none",
                "stroke-width": "1",
                "stroke-linejoin": "miter",
            },
        )

    def _apply_access_markers(self, conn: Any, attrs: dict[str, str]) -> None:
        """Set marker attrs for Access relationship based on access_type."""
        at = getattr(conn, "access_type", None) or getattr(conn, "_access_type", None)
        if at is not None and hasattr(at, "value"):
            at = at.value
        if at == "Read":
            attrs["marker-start"] = "url(#arrow-start)"
        elif at == "Write":
            attrs["marker-end"] = _ARROW_FILLED
        elif at == "ReadWrite":
            attrs["marker-start"] = "url(#arrow-start)"
            attrs["marker-end"] = _ARROW_FILLED
        # undefined → no markers

    def _apply_marker_attrs(self, rel_type: str, conn: Any, style: Any, attrs: dict[str, str]) -> None:
        """Set marker-start / marker-end on polyline attrs based on relationship semantics."""
        if rel_type in ("Access", "AccessRelationship"):
            self._apply_access_markers(conn, attrs)
        elif rel_type in ("Association", "AssociationRelationship"):
            directed = getattr(conn, "is_directed", None) or getattr(conn, "_is_directed", None)
            if str(directed).lower() == "true":
                attrs["marker-end"] = _ARROW_FILLED
        elif rel_type in ("CompositionRelationship", "Composition", "AggregationRelationship", "Aggregation"):
            if style.marker_start:
                attrs["marker-start"] = style.marker_start
        else:
            if style.marker_start:
                attrs["marker-start"] = style.marker_start
            if style.marker_end:
                attrs["marker-end"] = style.marker_end

    def _offset_points_for_markers(
        self,
        points: list[tuple[float, float]],
        polyline_attrs: dict[str, str],
    ) -> list[tuple[float, float]]:
        """Offset polyline endpoints so markers sit fully outside the line.

        diamond start (refX=8): push P0 forward by marker_offset so line
        begins at diamond's far tip; element-side tip stays at element edge.
        arrow-filled / arrow-hollow end markers are refX=8 (tip-anchored), so
        the polyline's own endpoint already lands on the element edge — no
        corresponding retreat is needed there.
        """
        marker_offset = 8  # canvas px — markerWidth × strokeWidth(1)
        pts = list(points)
        if len(pts) < 2:
            return pts
        mstart = polyline_attrs.get("marker-start", "")
        if "diamond" in mstart:
            p0, p1 = pts[0], pts[1]
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            d = math.hypot(dx, dy)
            if d > marker_offset:
                ux, uy = dx / d, dy / d
                pts[0] = (p0[0] + ux * marker_offset, p0[1] + uy * marker_offset)
        return pts

    def _render_marker_shape(
        self,
        svg: ET.Element,
        endpoint: tuple[float, float],
        direction_from: tuple[float, float],
        marker_type: str,
        color: str,
        position: str,
    ) -> None:
        """Render a marker shape (arrow or diamond) at a polyline endpoint.

        Args:
            svg: SVG root element
            endpoint: (x, y) position of the marker
            direction_from: (x, y) of the point before endpoint (for direction)
            marker_type: Type of marker ('filled', 'hollow', 'diamond')
            color: Color of the marker
            position: 'start' or 'end' (affects direction)
        """
        ex, ey = endpoint
        dx = direction_from[0] - ex
        dy = direction_from[1] - ey

        dist = math.sqrt(dx * dx + dy * dy)
        if dist < 0.1:
            return

        dx /= dist
        dy /= dist

        if position == "end":
            dx = -dx
            dy = -dy

        marker_size = 12
        if marker_type in ("filled", "hollow"):
            self._render_triangle_marker(svg, ex, ey, dx, dy, marker_size, marker_type, color)
        elif marker_type == "diamond":
            self._render_diamond_marker(svg, ex, ey, dx, dy, color)

    @staticmethod
    def _lookup_rel_style(
        rel_type: str,
        relationship_service: RelationshipStyleService,
    ) -> Any:
        style = relationship_service.get_style(rel_type)
        if not style and "Relationship" in rel_type:
            style = relationship_service.get_style(rel_type.replace("Relationship", ""))
        return style

    def _resolve_connection_nodes(
        self,
        conn: Any,
        nodes_dict: dict[str, Any],
    ) -> tuple[Any, Any] | None:
        """Return (source_node, target_node) or None when either UUID/node is missing."""
        source_uuid = getattr(conn, "_source", None)
        target_uuid = getattr(conn, "_target", None)
        if not source_uuid or not target_uuid:
            return None
        source_node = nodes_dict.get(source_uuid)
        target_node = nodes_dict.get(target_uuid)
        if not source_node or not target_node:
            return None
        return source_node, target_node

    def _build_relationship_label(self, rel_type: str, conn: Any) -> str:
        """Return label text: the relationship name, or its short type name when it has no name, with the
        influence_strength appended for Influence relationships."""
        label = getattr(conn, "name", None) or self._get_short_type_name(rel_type)
        if rel_type in ("Influence", "InfluenceRelationship"):
            strength = getattr(conn, "influence_strength", None) or getattr(conn, "_influence_strength", None)
            if strength:
                return f"{label} ({strength})"
        return label

    def _render_relationship(
        self,
        svg: ET.Element,
        conn: Any,
        nodes_dict: dict[str, Any],
        relationship_service: RelationshipStyleService,
    ) -> None:
        """Render a single relationship with ArchiMate styling."""
        endpoints = self._resolve_connection_nodes(conn, nodes_dict)
        if endpoints is None:
            return
        source_node, target_node = endpoints

        bendpoints = getattr(conn, "bendpoints", [])
        source_spread, target_spread = self._connection_spreads(conn)
        points = self._get_clipped_polyline_points(source_node, target_node, bendpoints, source_spread, target_spread)
        if len(points) < 2:
            return

        # _type_override allows test steps to inject a display type name without
        # changing the underlying model relationship type (e.g., "ServesRelationship").
        rel_type: str = getattr(conn, "_type_override", None) or getattr(conn, "type", None) or "Association"
        relationship_style = self._lookup_rel_style(rel_type, relationship_service)
        if not relationship_style:
            self._render_connection(svg, conn, nodes_dict)
            return

        # Check both stroke_color and line_color (Connection stores as line_color)
        stroke_color = (
            getattr(conn, "stroke_color", None) or getattr(conn, "line_color", None) or relationship_style.stroke_color
        )
        stroke_width = getattr(conn, "stroke_width", None) or relationship_style.stroke_width
        stroke_dasharray = getattr(conn, "stroke_style", None) or relationship_style.stroke_dasharray

        polyline_attrs: dict[str, str] = {
            "points": "",
            "fill": "none",
            "stroke": stroke_color,
            "stroke-width": str(stroke_width),
            "opacity": "0.8",
        }
        if stroke_dasharray:
            polyline_attrs["stroke-dasharray"] = stroke_dasharray

        self._apply_marker_attrs(rel_type, conn, relationship_style, polyline_attrs)
        pts = self._offset_points_for_markers(points, polyline_attrs)
        polyline_attrs["points"] = " ".join(f"{round(p[0])},{round(p[1])}" for p in pts)
        ET.SubElement(svg, "polyline", polyline_attrs)

        label_text = self._build_relationship_label(rel_type, conn)
        if label_text:
            self._render_connection_label(svg, points, label_text)

    def _render_connection(
        self,
        svg: ET.Element,
        conn: Any,
        nodes_dict: dict[str, Any],
    ) -> None:
        """Render a single connection as a polyline with optional label.

        Args:
            svg: SVG root element
            conn: Connection to render
            nodes_dict: Dictionary of nodes by uuid
        """
        source_uuid = getattr(conn, "_source", None)
        target_uuid = getattr(conn, "_target", None)

        if not source_uuid or not target_uuid:
            return

        source_node = nodes_dict.get(source_uuid)
        target_node = nodes_dict.get(target_uuid)

        if not source_node or not target_node:
            return

        bendpoints = getattr(conn, "bendpoints", [])
        source_spread, target_spread = self._connection_spreads(conn)
        points = self._get_clipped_polyline_points(source_node, target_node, bendpoints, source_spread, target_spread)

        if len(points) < 2:
            return

        # Render polyline
        points_str = " ".join(f"{int(p[0])},{int(p[1])}" for p in points)
        ET.SubElement(
            svg,
            "polyline",
            {
                "points": points_str,
                "fill": "none",
                "stroke": "black",
                "stroke-width": "1",
                "marker-end": "url(#arrowhead)",
            },
        )

        # Render connection label
        rel_type = getattr(conn, "type", "Relationship")
        label_text = self._build_relationship_label(rel_type, conn)

        if label_text and len(points) >= 2:
            self._render_connection_label(svg, points, label_text)

    def _connection_spreads(self, conn: Any) -> tuple[tuple[float, float], tuple[float, float]]:
        """Look up the pre-computed source/target endpoint offsets for a connection."""
        source_uuid = str(getattr(conn, "_source", "") or "")
        target_uuid = str(getattr(conn, "_target", "") or "")
        source_spread = self._endpoint_spreads.get((source_uuid, "src", id(conn)), (0.0, 0.0))
        target_spread = self._endpoint_spreads.get((target_uuid, "tgt", id(conn)), (0.0, 0.0))
        return source_spread, target_spread

    def _get_clipped_polyline_points(
        self,
        source_node: Any,
        target_node: Any,
        bendpoints: list[Any],
        source_spread: tuple[float, float] = (0.0, 0.0),
        target_spread: tuple[float, float] = (0.0, 0.0),
    ) -> list[tuple[float, float]]:
        """Get polyline points clipped at node boundary edges.

        When bendpoints are stored, they are used as-is from the model: the
        source clip point is computed toward the first bendpoint, the target
        clip point toward the last. When there are no stored bendpoints, the
        connection is routed orthogonally between the preferred exit/entry
        sides of the two nodes, optionally spread along a shared edge so that
        repeated connections do not all land on the same point.

        Args:
            source_node: Source node
            target_node: Target node
            bendpoints: Stored intermediate waypoints (absolute view coordinates)
            source_spread: Offset to apply along the source node's chosen edge
            target_spread: Offset to apply along the target node's chosen edge

        Returns:
            List of (x, y) tuples: [source_clip, *bendpoints, target_clip]
        """
        source_bounds = self._get_node_bounds(source_node)
        target_bounds = self._get_node_bounds(target_node)

        if not bendpoints:
            sx = float(getattr(source_node, "x", 0)) + float(getattr(source_node, "w", 120)) / 2
            sy = float(getattr(source_node, "y", 0)) + float(getattr(source_node, "h", 55)) / 2
            tx = float(getattr(target_node, "x", 0)) + float(getattr(target_node, "w", 120)) / 2
            ty = float(getattr(target_node, "y", 0)) + float(getattr(target_node, "h", 55)) / 2

            # Pick the exit/entry side that matches the straight-line direction between
            # the two nodes (not the geometric line/rectangle intersection, which can
            # exit through an unexpected edge when a node's aspect ratio is skewed), then
            # connect the two boundary anchors with an axis-aligned (orthogonal) path.
            source_side = self._preferred_boundary_side(source_bounds, (tx, ty), exit_from=True)
            target_side = self._preferred_boundary_side(target_bounds, (sx, sy), exit_from=True)
            start = self._boundary_anchor(source_bounds, source_side, source_spread)
            end = self._boundary_anchor(target_bounds, target_side, target_spread)

            full_points = [start, self._boundary_stub(start, source_side), end]
            target_orientation = "horizontal" if target_side in ("left", "right") else "vertical"
            source_orientation = "horizontal" if source_side in ("top", "bottom") else "vertical"
            return self._orthogonalize_polyline_points(
                full_points,
                target_orientation=target_orientation,
                source_orientation=source_orientation,
            )

        first_bp = (float(getattr(bendpoints[0], "x", 0)), float(getattr(bendpoints[0], "y", 0)))
        last_bp = (float(getattr(bendpoints[-1], "x", 0)), float(getattr(bendpoints[-1], "y", 0)))

        # Use orthogonal clip: Archi stores bendpoints as corners of axis-aligned (L-shaped)
        # segments.  When the first bendpoint exits the source on one axis only, the
        # connection leaves the element perpendicularly — at the same coordinate on the
        # other axis — not along the diagonal centre→bendpoint line.
        start = self._orthogonal_clip(source_bounds, first_bp)
        end = self._orthogonal_clip(target_bounds, last_bp)
        middle = [(float(getattr(bp, "x", 0)), float(getattr(bp, "y", 0))) for bp in bendpoints]

        return [start] + middle + [end]

    @staticmethod
    def _choose_corner(
        prev: tuple[float, float],
        cur: tuple[float, float],
        idx: int,
        last_idx: int,
        target_orientation: str,
        source_orientation: str,
    ) -> tuple[float, float]:
        if idx == last_idx:
            return (prev[0], cur[1]) if target_orientation == "horizontal" else (cur[0], prev[1])
        if idx == 0:
            return (prev[0], cur[1]) if source_orientation == "horizontal" else (cur[0], prev[1])
        if abs(cur[0] - prev[0]) >= abs(cur[1] - prev[1]):
            return (cur[0], prev[1])
        return (prev[0], cur[1])

    def _orthogonalize_polyline_points(
        self,
        points: list[tuple[float, float]],
        target_orientation: str = "vertical",
        source_orientation: str = "vertical",
    ) -> list[tuple[float, float]]:
        """Insert corners so each segment is axis-aligned.

        The SVG export should use only horizontal and vertical segments.
        Existing bendpoints are preserved, but diagonal segments are split
        into L-shaped turns.
        """
        if len(points) < 2:
            return points

        last_idx = len(points) - 2
        orthogonal: list[tuple[float, float]] = [points[0]]
        for idx, (prev, cur) in enumerate(zip(points, points[1:], strict=False)):
            if prev[0] == cur[0] or prev[1] == cur[1]:
                orthogonal.append(cur)
                continue
            corner = self._choose_corner(prev, cur, idx, last_idx, target_orientation, source_orientation)
            if orthogonal[-1] != corner:
                orthogonal.append(corner)
            orthogonal.append(cur)

        return orthogonal

    @staticmethod
    def _boundary_side(
        bounds: tuple[float, float, float, float],
        point: tuple[float, float],
    ) -> str | None:
        """Return which rectangle edge a point lies on."""
        x1, y1, x2, y2 = bounds
        px, py = point
        if abs(py - y1) < 0.01:
            return "top"
        if abs(py - y2) < 0.01:
            return "bottom"
        if abs(px - x1) < 0.01:
            return "left"
        if abs(px - x2) < 0.01:
            return "right"
        return None

    @staticmethod
    def _boundary_stub(
        point: tuple[float, float],
        side: str,
        length: float = 8.0,
    ) -> tuple[float, float]:
        """Create a short orthogonal stub away from a boundary edge."""
        x, y = point
        if side == "top":
            return x, y - length
        if side == "bottom":
            return x, y + length
        if side == "left":
            return x - length, y
        if side == "right":
            return x + length, y
        return point

    def _boundary_anchor(
        self,
        bounds: tuple[float, float, float, float],
        side: str,
        spread: tuple[float, float],
    ) -> tuple[float, float]:
        """Place an anchor on the requested edge, clamped away from corners."""
        x1, y1, x2, y2 = bounds
        if side in ("left", "right"):
            # Clamp the margin itself so it never exceeds half the edge span —
            # otherwise, on a node shorter/narrower than 2*EDGE_CORNER_MARGIN,
            # `y1 + margin` would exceed `y2 - margin` and max(...) would pick
            # the lower bound, placing the anchor outside the node.
            margin = min(self.EDGE_CORNER_MARGIN, (y2 - y1) / 2.0)
            axis_value = (y1 + y2) / 2.0 + spread[1]
            y = max(y1 + margin, min(y2 - margin, axis_value))
            x = x1 if side == "left" else x2
            return x, y

        margin = min(self.EDGE_CORNER_MARGIN, (x2 - x1) / 2.0)
        axis_value = (x1 + x2) / 2.0 + spread[0]
        x = max(x1 + margin, min(x2 - margin, axis_value))
        y = y1 if side == "top" else y2
        return x, y

    @staticmethod
    def _preferred_boundary_side(
        bounds: tuple[float, float, float, float],
        other_point: tuple[float, float],
        exit_from: bool = True,
    ) -> str:
        """Pick the edge side that best matches the connection direction."""
        x1, y1, x2, y2 = bounds
        cx = (x1 + x2) / 2.0
        cy = (y1 + y2) / 2.0
        ox, oy = other_point
        dx = ox - cx
        dy = oy - cy

        if abs(dx) >= abs(dy):
            if dx >= 0:
                return "right" if exit_from else "left"
            return "left" if exit_from else "right"

        if dy >= 0:
            return "bottom" if exit_from else "top"
        return "top" if exit_from else "bottom"

    @staticmethod
    def _infer_boundary_orientation(
        bounds: tuple[float, float, float, float],
        point: tuple[float, float],
        exit_from: bool = False,
    ) -> str:
        """Infer whether a boundary point lies on a horizontal or vertical edge."""
        x1, y1, x2, y2 = bounds
        px, py = point
        if abs(px - x1) < 0.01 or abs(px - x2) < 0.01:
            return "horizontal"
        if abs(py - y1) < 0.01 or abs(py - y2) < 0.01:
            return "vertical"
        return "vertical" if exit_from else "horizontal"

    @staticmethod
    def _edge_t(
        f_main: float,
        f_cross: float,
        d_main: float,
        d_cross: float,
        edge: float,
        cross_lo: float,
        cross_hi: float,
    ) -> tuple[float, float] | None:
        """Parametric t for line hitting axis-aligned edge; returns (t, cross_coord) or None."""
        if abs(d_main) <= 0.01:
            return None
        t = (edge - f_main) / d_main
        if not (0 < t < 1.0):
            return None
        cross = f_cross + t * d_cross
        if cross_lo <= cross <= cross_hi:
            return t, cross
        return None

    @staticmethod
    def _exit_x_edge(wx: float, wy: float, x1: float, y1: float, x2: float, y2: float) -> tuple[float, float]:
        """Exit at left or right edge; y clamped to element height."""
        return (x1 if wx < x1 else x2), max(y1, min(y2, wy))

    @staticmethod
    def _exit_y_edge(wx: float, wy: float, x1: float, y1: float, x2: float, y2: float) -> tuple[float, float]:
        """Exit at top or bottom edge; x clamped to element width."""
        return max(x1, min(x2, wx)), (y1 if wy < y1 else y2)

    @staticmethod
    def _orthogonal_clip(
        bounds: tuple[float, float, float, float],
        waypoint: tuple[float, float],
    ) -> tuple[float, float]:
        """Compute the element boundary exit point for an orthogonal (axis-aligned) connection.

        Archi stores bendpoints as corners of L-shaped segments.  The connection
        leaves the element perpendicularly on whichever axis the waypoint is outside:

        - outside x only → exit left/right edge at waypoint.y
        - outside y only → exit top/bottom edge at waypoint.x
        - corner (outside both) → exit on the axis with the larger absolute overshoot
        - inside element → fall back to centre → waypoint clip
        """
        x1, y1, x2, y2 = bounds
        wx, wy = waypoint
        outside_x = wx < x1 or wx > x2
        outside_y = wy < y1 or wy > y2

        if outside_x and outside_y:
            # Corner: choose axis with larger overshoot
            dx_out = min(abs(wx - x1), abs(wx - x2))
            dy_out = min(abs(wy - y1), abs(wy - y2))
            outside_x = dx_out >= dy_out  # reuse flag: True → exit x-axis edge

        if outside_x:
            return SVGExportService._exit_x_edge(wx, wy, x1, y1, x2, y2)
        if outside_y:
            return SVGExportService._exit_y_edge(wx, wy, x1, y1, x2, y2)

        # Waypoint inside element — clip centre → waypoint line
        cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        return SVGExportService._clip_point_to_boundary(bounds, (cx, cy), waypoint)

    @staticmethod
    def _clip_point_to_boundary(
        bounds: tuple[float, float, float, float],
        from_point: tuple[float, float],
        to_point: tuple[float, float],
    ) -> tuple[float, float]:
        """Find the boundary intersection point of a line segment with a rectangle.

        Returns the point where the line from from_point toward to_point exits the rectangle.
        Uses simple intersection tests with all four edges.
        """
        x1, y1, x2, y2 = bounds
        fx, fy = from_point
        tx, ty = to_point
        dx = tx - fx
        dy = ty - fy

        if abs(dx) < 0.01 and abs(dy) < 0.01:
            return from_point

        min_t = 1.0
        result = to_point

        hit = SVGExportService._edge_t(fx, fy, dx, dy, x2, y1, y2)
        if hit and hit[0] < min_t:
            min_t, result = hit[0], (x2, hit[1])

        hit = SVGExportService._edge_t(fx, fy, dx, dy, x1, y1, y2)
        if hit and hit[0] < min_t:
            min_t, result = hit[0], (x1, hit[1])

        hit = SVGExportService._edge_t(fy, fx, dy, dx, y2, x1, x2)
        if hit and hit[0] < min_t:
            min_t, result = hit[0], (hit[1], y2)

        hit = SVGExportService._edge_t(fy, fx, dy, dx, y1, x1, x2)
        if hit and hit[0] < min_t:
            result = (hit[1], y1)

        return result

    def _spread_source_connections(
        self,
        node_uuid: str,
        node: Any,
        conns: list[Any],
        nodes_dict: dict[str, Any],
        endpoint_spreads: dict[tuple[str, str, int], tuple[float, float]],
    ) -> None:
        src_conns = [c for c in conns if getattr(c, "_source", None) == node_uuid]
        if len(src_conns) <= 1:
            return
        src_conns_sorted = sorted(
            src_conns,
            key=lambda c, _node=node: float(  # type: ignore[misc]
                getattr(nodes_dict.get(getattr(c, "_target", None) or ""), "cx", getattr(_node, "cx", 0))
            ),
        )
        for i, conn in enumerate(src_conns_sorted):
            target_node = nodes_dict.get(getattr(conn, "_target", None) or "")
            if not target_node:
                continue
            dy = float(getattr(target_node, "cy", 0)) - float(getattr(node, "cy", 0))
            dx = float(getattr(target_node, "cx", 0)) - float(getattr(node, "cx", 0))
            spread_val = self._distributed_spread(
                i,
                len(src_conns_sorted),
                float(getattr(node, "w", 120)) if abs(dy) > abs(dx) else float(getattr(node, "h", 55)),
            )
            if abs(dy) > abs(dx):
                spread_x, spread_y = spread_val, 0.0
            else:
                spread_x, spread_y = 0.0, spread_val
            endpoint_spreads[(node_uuid, "src", id(conn))] = (spread_x, spread_y)

    def _spread_target_connections(
        self,
        node_uuid: str,
        node: Any,
        conns: list[Any],
        nodes_dict: dict[str, Any],
        endpoint_spreads: dict[tuple[str, str, int], tuple[float, float]],
    ) -> None:
        tgt_conns = [c for c in conns if getattr(c, "_target", None) == node_uuid]
        if len(tgt_conns) <= 1:
            return
        tgt_conns_sorted = sorted(
            tgt_conns,
            key=lambda c, _node=node: float(  # type: ignore[misc]
                getattr(nodes_dict.get(getattr(c, "_source", None) or ""), "cx", getattr(_node, "cx", 0))
            ),
        )
        for i, conn in enumerate(tgt_conns_sorted):
            source_node = nodes_dict.get(getattr(conn, "_source", None) or "")
            if not source_node:
                continue
            dy = float(getattr(node, "cy", 0)) - float(getattr(source_node, "cy", 0))
            dx = float(getattr(node, "cx", 0)) - float(getattr(source_node, "cx", 0))
            spread_val = self._distributed_spread(
                i,
                len(tgt_conns_sorted),
                float(getattr(node, "w", 120)) if abs(dy) > abs(dx) else float(getattr(node, "h", 55)),
            )
            if abs(dy) > abs(dx):
                spread_x, spread_y = spread_val, 0.0
            else:
                spread_x, spread_y = 0.0, spread_val
            endpoint_spreads[(node_uuid, "tgt", id(conn))] = (spread_x, spread_y)

    def _compute_endpoint_spreads(
        self,
        view: Any,
        nodes_dict: dict[Any, Any] | None = None,
    ) -> dict[tuple[str, str, int], tuple[float, float]]:
        """Compute temporary source/target offsets for repeated connections.

        The calculation mirrors the layout layer's spreading logic, but it is
        kept local to SVG export so the model itself is not mutated.
        """
        endpoint_spreads: dict[tuple[str, str, int], tuple[float, float]] = {}
        if nodes_dict is None:
            nodes_dict = self._build_complete_nodes_dict(view)
        conns = getattr(view, "conns", [])
        for node_uuid, node in nodes_dict.items():
            self._spread_source_connections(node_uuid, node, conns, nodes_dict, endpoint_spreads)
            self._spread_target_connections(node_uuid, node, conns, nodes_dict, endpoint_spreads)
        return endpoint_spreads

    def _distributed_spread(self, index: int, count: int, edge_span: float) -> float:
        """Return a centered spread value constrained to the middle of an edge."""
        if count <= 1:
            return 0.0

        usable_span = max(0.0, edge_span - 2 * self.EDGE_CORNER_MARGIN)
        if usable_span <= 0.0:
            return 0.0

        step = min(self.ENDPOINT_SPREAD_STEP, usable_span / max(1, count - 1))
        total_span = step * (count - 1)
        return -total_span / 2.0 + index * step

    def _get_node_bounds(self, node: Any) -> tuple[float, float, float, float]:
        """Get node bounds using symbol bounding box when available.

        For symbol-based rendering, this uses the symbol's bounding box coordinates
        scaled to the node's width and height. For compatibility, falls back to
        simple rectangle bounds if symbol not found.

        Args:
            node: Node object

        Returns:
            Tuple of (x, y, x+w, y+h) representing the symbol's boundary
        """
        x = float(getattr(node, "x", 0))
        y = float(getattr(node, "y", 0))
        w = float(getattr(node, "w", 120))
        h = float(getattr(node, "h", 55))
        element_type = getattr(node, "type", "BusinessActor")

        # Get symbol definition to use its bounding box
        symbol_def = ARCHIMATE_SYMBOLS.get(element_type)
        if not symbol_def:
            # Fallback: use rectangle bounds
            return (x, y, x + w, y + h)

        # Scale symbol bounding box to node dimensions
        sym_x, sym_y, sym_w, sym_h = symbol_def.bounding_box
        # ViewBox is typically 0 0 100 100
        vb_parts = symbol_def.viewBox.split()
        vb_w = float(vb_parts[2]) if len(vb_parts) > 2 else 100.0
        vb_h = float(vb_parts[3]) if len(vb_parts) > 3 else 100.0

        # Scale from viewBox coordinates to node coordinates
        scale_x = w / vb_w if vb_w > 0 else 1.0
        scale_y = h / vb_h if vb_h > 0 else 1.0

        # Transform symbol bounds to node coordinate space
        bounds_x1 = x + sym_x * scale_x
        bounds_y1 = y + sym_y * scale_y
        bounds_x2 = x + (sym_x + sym_w) * scale_x
        bounds_y2 = y + (sym_y + sym_h) * scale_y

        return (bounds_x1, bounds_y1, bounds_x2, bounds_y2)

    @staticmethod
    def _check_edge_intersection(
        p1_main: float,
        p1_cross: float,
        dp_main: float,
        dp_cross: float,
        edge_main: float,
        cross_lo: float,
        cross_hi: float,
    ) -> tuple[float, float, float] | None:
        """Check if parametric line intersects an axis-aligned edge. Returns (t, coord_main, coord_cross) or None."""
        if dp_main == 0:
            return None
        t = (edge_main - p1_main) / dp_main
        if not (0 <= t <= 1):
            return None
        cross = p1_cross + t * dp_cross
        if not (cross_lo <= cross <= cross_hi):
            return None
        return t, edge_main, cross

    def _clip_line_at_rectangle(
        self,
        p1: tuple[float, float],
        p2: tuple[float, float],
        bounds: tuple[float, float, float, float],
        exit_from: bool = True,
    ) -> tuple[float, float]:
        """Clip a line segment at rectangle edge.

        Args:
            p1: Start point
            p2: End point
            bounds: Rectangle bounds (x1, y1, x2, y2)
            exit_from: If True, clip where exiting; if False, clip where entering

        Returns:
            Clipped point on rectangle edge
        """
        x1, y1, x2, y2 = bounds
        px1, py1 = p1
        px2, py2 = p2

        if px1 == px2 and py1 == py2:
            return (px1, py1)

        dx = px2 - px1
        dy = py2 - py1

        best_t: float | None = None
        best_point = (px1, py1) if exit_from else (px2, py2)

        def _update(hit: tuple[float, float, float] | None, swap_coords: bool) -> None:
            nonlocal best_t, best_point
            if hit is None:
                return
            t, main, cross = hit
            if best_t is None or (exit_from and t > best_t) or (not exit_from and t < best_t):
                best_t = t
                best_point = (main, cross) if not swap_coords else (cross, main)

        # Top edge (y = y1): main=y, cross=x
        _update(self._check_edge_intersection(py1, px1, dy, dx, y1, x1, x2), swap_coords=True)
        # Bottom edge (y = y2)
        _update(self._check_edge_intersection(py1, px1, dy, dx, y2, x1, x2), swap_coords=True)
        # Left edge (x = x1): main=x, cross=y
        _update(self._check_edge_intersection(px1, py1, dx, dy, x1, y1, y2), swap_coords=False)
        # Right edge (x = x2)
        _update(self._check_edge_intersection(px1, py1, dx, dy, x2, y1, y2), swap_coords=False)

        return best_point

    def _render_connection_label(
        self,
        svg: ET.Element,
        points: list[tuple[float, float]],
        label_text: str,
    ) -> None:
        """Render a connection label on the longest segment.

        Args:
            svg: SVG root element
            points: Polyline points
            label_text: Label text to render
        """
        # Find longest segment
        longest_segment_idx = self._find_longest_segment(points)
        if longest_segment_idx is None:
            return

        # Get segment midpoint
        p1 = points[longest_segment_idx]
        p2 = points[longest_segment_idx + 1]
        mid_x = (p1[0] + p2[0]) / 2
        mid_y = (p1[1] + p2[1]) / 2

        # Create group for label
        g = ET.SubElement(svg, "g", {"class": "connection-label"})

        # Background rectangle
        text_width = len(label_text) * 6  # estimate
        text_height = 12
        bg_x = mid_x - text_width / 2
        bg_y = mid_y - text_height / 2

        ET.SubElement(
            g,
            "rect",
            {
                "x": str(int(bg_x)),
                "y": str(int(bg_y)),
                "width": str(int(text_width)),
                "height": str(int(text_height)),
                "fill": "white",
                "stroke": "none",
            },
        )

        # Label text
        text_elem = ET.SubElement(
            g,
            "text",
            {
                "x": str(int(mid_x)),
                "y": str(int(mid_y + text_height / 3)),
                "text-anchor": "middle",
                "font-family": "Arial, sans-serif",
                "font-size": "9",
                "fill": "black",
            },
        )
        text_elem.text = label_text

    def _find_longest_segment(self, points: list[tuple[float, float]]) -> int | None:
        """Find the index of the longest segment in a polyline.

        Args:
            points: List of (x, y) points

        Returns:
            Index of the first point of the longest segment
        """
        if len(points) < 2:
            return None

        max_length: float = 0.0
        max_idx = 0

        for i in range(len(points) - 1):
            p1 = points[i]
            p2 = points[i + 1]
            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            length = math.sqrt(dx * dx + dy * dy)

            if length > max_length:
                max_length = length
                max_idx = i

        return max_idx if max_length > 0 else 0

    def _get_short_type_name(self, rel_type: str) -> str:
        """Get short relationship type name (strip trailing "Relationship").

        Args:
            rel_type: Full relationship type name

        Returns:
            Short type name
        """
        # conn.type returns an ArchiType enum; extract its value string
        if hasattr(rel_type, "value"):
            rel_type = rel_type.value
        rel_type = str(rel_type)
        # Strip "ArchiType." enum prefix if present (e.g. "ArchiType.Influence")
        if rel_type.startswith("ArchiType."):
            rel_type = rel_type[len("ArchiType.") :]
        if rel_type.endswith("Relationship"):
            return rel_type[: -len("Relationship")]
        return rel_type
