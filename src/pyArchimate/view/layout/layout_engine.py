"""Pure node-arrangement logic: layer classification, grid snapping, collision resolution."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from .routing.layer_constraints import ArchiMateLayer


def get_layer_priority(element_type: str) -> int:
    """Return layer priority (0=topmost) for an ArchiMate element type string."""
    if not element_type:
        return 6
    layer = ArchiMateLayer.from_archimate_type(element_type)
    order = layer.layer_order()
    # Remap ArchiMateLayer.OTHER (3) to priority 6 to leave room for physical/implementation
    return order if order < 3 else 6


def _place_node_vertical(
    nid: str,
    is_high: bool,
    col: int,
    current_row: int,
    occupied: set[tuple[int, int]],
    assignments: dict[str, tuple[int, int]],
    max_cols: int,
) -> tuple[int, int, int]:
    """Place one node in vertical mode; return (new_col, new_current_row, cell_row)."""
    if is_high:
        if col > 0:
            col += 1  # gap before high-degree node
        cell = _next_free_cell_row_major(col, current_row, occupied, max_cols)
        assignments[nid] = cell
        occupied.add(cell)
        occupied.add((cell[0] + 1, cell[1]))  # isolation pad on right
        col = cell[0] + 2
    else:
        cell = _next_free_cell_row_major(col, current_row, occupied, max_cols)
        assignments[nid] = cell
        occupied.add(cell)
        col = cell[0] + 1
    if col >= max_cols:
        col = 0
        current_row = cell[1] + 1
    return col, current_row, cell[1]


def _assign_vertical_band(
    layer_nodes: list[Any],
    current_row: int,
    occupied: set[tuple[int, int]],
    assignments: dict[str, tuple[int, int]],
    max_cols: int,
    _degrees: dict[str, int],
    high_degree_threshold: int,
) -> int:
    """Place one layer band vertically; return the next available row after this band."""
    col = 0
    band_max_row = current_row
    for node in layer_nodes:
        nid = node_id(node)
        is_high = _degrees.get(nid, 0) >= high_degree_threshold
        col, current_row, row = _place_node_vertical(nid, is_high, col, current_row, occupied, assignments, max_cols)
        band_max_row = max(band_max_row, row)
    return band_max_row + 2  # leave one empty row between layers


def _assign_horizontal_band(
    layer_nodes: list[Any],
    current_col: int,
    occupied: set[tuple[int, int]],
    assignments: dict[str, tuple[int, int]],
    max_cols: int,
) -> int:
    """Place one layer band horizontally; return the next available column after this band."""
    row = 0
    band_max_col = current_col
    for node in layer_nodes:
        nid = node_id(node)
        cell = _next_free_cell_col_major(current_col, row, occupied, max_cols)
        assignments[nid] = cell
        occupied.add(cell)
        row = cell[1] + 1
        if row >= max_cols:
            row = 0
            current_col = cell[0] + 1
        band_max_col = max(band_max_col, cell[0])
    return band_max_col + 2  # leave one empty column between layers


def assign_grid_cells(
    nodes: list[Any],
    layer_direction: str,
    max_cols: int = 8,
    node_degrees: dict[str, int] | None = None,
    high_degree_threshold: int = 5,
    edges: Sequence[tuple[str, str]] | None = None,
    passes: int = 0,
) -> dict[str, tuple[int, int]]:
    """Assign each node a (col, row) grid cell with collision-free row-major placement.

    Nodes are grouped by layer priority (ascending), then placed in rows within each layer band.
    High-degree nodes (degree >= high_degree_threshold) receive 1-cell isolation padding on
    each horizontal side within their row, reducing routing bottlenecks (RQ-06).

    Args:
        nodes: List of node objects with .uuid and .type attributes.
        layer_direction: "vertical" (layers stack top-to-bottom) or "horizontal" (left-to-right).
        max_cols: Maximum nodes per row within a layer band.
        node_degrees: Dict mapping node UUID to connection degree. None = no isolation.
        high_degree_threshold: Min degree to qualify for row isolation (default 5).
        edges: ``(source_uuid, target_uuid)`` pairs between the nodes, used by the ordering.
        passes: Crossing-aware ordering passes inside each band (feature 022). 0 (default), or no
            edges, keeps the input order: the placement before feature 022, exactly.

    Returns:
        Dict mapping node UUID to (col, row) cell coordinate.
    """
    bands = _group_bands(nodes)

    def place(band_orders: list[list[Any]]) -> dict[str, tuple[int, int]]:
        return _place_bands(band_orders, layer_direction, max_cols, node_degrees or {}, high_degree_threshold)

    if passes <= 0 or not edges:
        return place(bands)
    from .ordering import order_bands  # local import: ordering builds on this module's placement

    return order_bands(bands, edges, layer_direction, max_cols, place, passes)


def node_id(node: Any) -> str:
    """Identifier used for grid assignments: uuid, else id, else the object identity."""
    return getattr(node, "uuid", None) or getattr(node, "id", None) or str(id(node))


def _group_bands(nodes: list[Any]) -> list[list[Any]]:
    """Nodes grouped by layer priority (ascending), input order kept inside each band."""
    groups: dict[int, list[Any]] = {}
    for node in nodes:
        prio = get_layer_priority(getattr(node, "type", "") or "")
        groups.setdefault(prio, []).append(node)
    return [groups[prio] for prio in sorted(groups)]


def _place_bands(
    bands: list[list[Any]],
    layer_direction: str,
    max_cols: int,
    degrees: dict[str, int],
    high_degree_threshold: int,
) -> dict[str, tuple[int, int]]:
    """Place the bands, in the given order, one after the other."""
    assignments: dict[str, tuple[int, int]] = {}
    occupied: set[tuple[int, int]] = set()
    if layer_direction == "vertical":
        current_row = 0
        for band in bands:
            current_row = _assign_vertical_band(
                band, current_row, occupied, assignments, max_cols, degrees, high_degree_threshold
            )
    else:
        current_col = 0
        for band in bands:
            current_col = _assign_horizontal_band(band, current_col, occupied, assignments, max_cols)
    return assignments


def _next_free_cell_row_major(
    start_col: int,
    start_row: int,
    occupied: set[tuple[int, int]],
    max_cols: int,
) -> tuple[int, int]:
    """Find next free cell starting from (start_col, start_row), advancing row-major."""
    col, row = start_col % max_cols, start_row
    while True:
        cell = (col, row)
        if cell not in occupied:
            return cell
        col += 1
        if col >= max_cols:
            col = 0
            row += 1


def _next_free_cell_col_major(
    start_col: int,
    start_row: int,
    occupied: set[tuple[int, int]],
    max_rows: int,
) -> tuple[int, int]:
    """Find next free cell starting from (start_col, start_row), advancing column-major."""
    col, row = start_col, start_row % max_rows
    while True:
        cell = (col, row)
        if cell not in occupied:
            return cell
        row += 1
        if row >= max_rows:
            row = 0
            col += 1


def apply_node_positions(
    view: Any,
    cell_assignments: dict[str, tuple[int, int]],
    grid_size: float,
    margin: float,
) -> None:
    """Write (x, y) to each node from grid cell assignments.

    Only modifies x and y. Width and height are never changed (FR-006).

    A column (row) is one grid cell wide (tall) unless a node assigned to it is larger; it
    then grows to whole multiples of ``grid_size`` so the node plus ``_OVERSIZE_GAP`` fits and
    positions stay grid-aligned (feature 018: groups wider than a cell used to overlap).
    """
    placed = []
    for node in view.nodes:
        nid = node_id(node)
        cell = cell_assignments.get(nid)
        if cell is not None:
            placed.append((node, cell))
    col_x = _track_offsets([(c, float(getattr(n, "w", 0) or 0)) for n, (c, _r) in placed], grid_size, margin)
    row_y = _track_offsets([(r, float(getattr(n, "h", 0) or 0)) for n, (_c, r) in placed], grid_size, margin)
    for node, (col, row) in placed:
        node.x = int(col_x[col])
        node.y = int(row_y[row])


_OVERSIZE_GAP = 40.0  # px kept free after a node that is larger than one grid cell


def _track_offsets(spans: list[tuple[int, float]], grid_size: float, margin: float) -> dict[int, float]:
    """Start coordinate of every grid column/row index, widening tracks for oversized nodes."""
    if not spans:
        return {}
    need: dict[int, float] = {}
    for idx, size in spans:
        need[idx] = max(need.get(idx, 0.0), size)
    offsets: dict[int, float] = {}
    pos = margin
    for idx in range(min(need), max(need) + 1):
        offsets[idx] = pos
        size = need.get(idx, 0.0)
        cells = math.ceil((size + _OVERSIZE_GAP) / grid_size) if size + _OVERSIZE_GAP > grid_size else 1
        pos += cells * grid_size
    if min(need) > 0:  # keep the historical origin for tracks before the first used one
        offsets = {idx: off + min(need) * grid_size for idx, off in offsets.items()}
    return offsets
