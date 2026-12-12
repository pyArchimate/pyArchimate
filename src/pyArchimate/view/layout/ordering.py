"""Crossing-aware node ordering inside auto-layout's layer bands (feature 022).

``auto_layout`` places nodes by ArchiMate layer, one band per layer. Inside a band, nodes used
to keep their input order, so crossings forced by node positions stayed (routing cannot remove
them). Here each pass sweeps the bands top-down (then bottom-up on the next pass, alternating)
and reorders one band at a time by the barycenter of each node's neighbours (the mean main-axis
coordinate of the nodes it is connected to), using the positions left by the bands already
reordered. A band that wraps over several rows is also tried row by row, in two more chains of
sweeps. Each placement is scored by straight-line crossings between cell centres plus a small
penalty for each line that passes through another node's cell. The best placement wins; the
input order is candidate 0 and wins ties, so the result is never worse than the input on that
score.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from typing import Any

from .layout_engine import node_id

Cells = dict[str, tuple[int, int]]
Placer = Callable[[list[list[Any]]], Cells]
# Score = straight-line crossings + OBSTRUCTION_WEIGHT x lines through another node's cell. A node
# in the way forces the route around it, which straight-line crossings alone do not see (dense
# wrapped bands); below 1 so that one crossing still outweighs a few obstructions. 0.1 and 0.25
# measured the same on the corpus, 1 cost the tutorial 5 crossings.
OBSTRUCTION_WEIGHT = 0.25
# Chains of sweeps (wrapped bands only differ): rank along the row (wrap_order), rank row by row
# from the old positions, rank row by row each row from the rows just ranked. Each wins on some
# views; together 2 617 corpus crossings against 2 888 for ALONG alone.
ALONG, ROWS, ROWS_IN_TURN = 0, 1, 2
_INSET = 0.15  # part of a cell around its node left free for routes (fraction of a cell)


def obstructions(cells: Cells, edges: Sequence[tuple[str, str]]) -> int:
    """Number of (edge, node) pairs where the centre-to-centre line crosses the node's cell."""
    at = {c: n for n, c in cells.items()}
    count = 0
    for a, b in edges:
        if a == b or a not in cells or b not in cells:
            continue
        (x0, y0), (x1, y1) = cells[a], cells[b]
        p0 = (x0 + 0.5, y0 + 0.5)
        p1 = (x1 + 0.5, y1 + 0.5)
        for cx, cy in _cells_on_line(x0, y0, x1, y1):
            other = at.get((cx, cy))
            if other is not None and other not in (a, b) and _hits(p0, p1, cx, cy):
                count += 1
    return count


def _cells_on_line(x0: int, y0: int, x1: int, y1: int) -> list[tuple[int, int]]:
    """Cells the line between the centres of cells (x0, y0) and (x1, y1) may pass through.

    Column by column: within column ``cx`` the line spans the rows between its heights at the
    column's two sides (clamped to the end points), so the work is linear in the line length.
    """
    if x0 > x1:
        x0, y0, x1, y1 = x1, y1, x0, y0
    out: list[tuple[int, int]] = []
    for cx in range(x0, x1 + 1):
        if x0 == x1:
            lo, hi = sorted((y0, y1))
        else:
            ya = y0 + (y1 - y0) * (max(cx, x0 + 0.5) - (x0 + 0.5)) / (x1 - x0)
            yb = y0 + (y1 - y0) * (min(cx + 1, x1 + 0.5) - (x0 + 0.5)) / (x1 - x0)
            lo, hi = math.floor(min(ya, yb) + 0.5), math.floor(max(ya, yb) + 0.5)
        out.extend((cx, cy) for cy in range(lo, hi + 1))
    return out


def _hits(p0: tuple[float, float], p1: tuple[float, float], cx: int, cy: int) -> bool:
    """Liang-Barsky: does segment p0-p1 meet the inset box of cell (cx, cy)?"""
    lo_x, hi_x, lo_y, hi_y = cx + _INSET, cx + 1 - _INSET, cy + _INSET, cy + 1 - _INSET
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, p0[0] - lo_x), (dx, hi_x - p0[0]), (-dy, p0[1] - lo_y), (dy, hi_y - p0[1])):
        if p == 0:
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def score(cells: Cells, edges: Sequence[tuple[str, str]], best: float | None = None) -> float:
    """Placement score: straight-line crossings plus ``OBSTRUCTION_WEIGHT`` x obstructions.

    With ``best``, a placement whose crossings alone already exceed it is not scored further.
    """
    base = count_crossings(cells, edges, None if best is None else int(best))
    if best is not None and base > best:
        return base
    return base + OBSTRUCTION_WEIGHT * obstructions(cells, edges)


def count_crossings(cells: Cells, edges: Sequence[tuple[str, str]], best: int | None = None) -> int:
    """Straight-line crossings between cell centres, pairs sharing a node skipped.

    Same count as ``routing.crossings.straight_line_reference`` on the cell centres (the
    orientation test is translation invariant, so the integer cell coordinates are used
    directly: exact, and fast enough to score many candidates). Segments are swept by their
    vertical extent so only pairs overlapping on both axes are tested. With ``best``, counting
    stops as soon as the count exceeds it (the candidate has lost anyway).
    """
    segments = sorted(_segments(cells, edges))
    count = 0
    active: list[tuple[int, int, int, int, int, int, int, int, str, str]] = []
    current_y = None
    for seg in segments:
        y_lo = seg[0]
        if y_lo != current_y:  # rows are integers: prune once per row, not once per segment
            current_y = y_lo
            active = [t for t in active if t[1] >= y_lo]
        for t in active:
            if _crosses(seg, t):
                count += 1
                if best is not None and count > best:
                    return count
        active.append(seg)
    return count


def _crosses(
    seg: tuple[int, int, int, int, int, int, int, int, str, str],
    other: tuple[int, int, int, int, int, int, int, int, str, str],
) -> bool:
    """Whether segment ``seg`` crosses the already-active segment ``other`` (orientation test)."""
    _, _, x_lo, x_hi, px, py, qx, qy, a, b = seg
    if other[2] > x_hi or other[3] < x_lo or a in (other[8], other[9]) or b in (other[8], other[9]):
        return False
    rx, ry, sx, sy = other[4], other[5], other[6], other[7]
    dx, dy = qx - px, qy - py
    if (dx * (ry - py) - dy * (rx - px)) * (dx * (sy - py) - dy * (sx - px)) >= 0:
        return False
    ex, ey = sx - rx, sy - ry
    return (ex * (py - ry) - ey * (px - rx)) * (ex * (qy - ry) - ey * (qx - rx)) < 0


def _segments(
    cells: Cells, edges: Sequence[tuple[str, str]]
) -> list[tuple[int, int, int, int, int, int, int, int, str, str]]:
    out = []
    for a, b in edges:
        if a == b or a not in cells or b not in cells:
            continue
        (px, py), (qx, qy) = cells[a], cells[b]
        out.append((min(py, qy), max(py, qy), min(px, qx), max(px, qx), px, py, qx, qy, a, b))
    return out


def wrap_order(ranked: Sequence[Any], max_cols: int) -> list[Any]:
    """Placement order that puts rank along the band's main axis when the band wraps.

    Bands are filled ``max_cols`` per row (vertical direction: slot ``j`` lands in column
    ``j % max_cols``; horizontal direction is the transpose: slot ``j`` lands in row
    ``j % max_cols``). Slots are therefore handed out column by column, so rank ``i`` never sits
    left of rank ``i - 1`` across the wrapped rows. A band that fits on one row is unchanged.
    """
    k = len(ranked)
    if k <= max_cols:
        return list(ranked)
    slots = sorted(range(k), key=lambda j: (j % max_cols, j // max_cols))
    placed: list[Any] = [None] * k
    for item, slot in zip(ranked, slots, strict=True):
        placed[slot] = item
    return placed


def order_bands(
    bands: list[list[Any]],
    edges: Sequence[tuple[str, str]],
    layer_direction: str,
    max_cols: int,
    place: Placer,
    passes: int,
) -> Cells:
    """Cells of the best-scoring band order: the input order or a sweep of one of the chains.

    ``ALONG`` ranks every band along its main axis (``wrap_order`` when it wraps). When a band
    wraps over several rows, ``ROWS`` and ``ROWS_IN_TURN`` also run: they rank such a band row
    by row (``_rank_wrapped``), which suits bands whose connections stay inside the band. Each
    chain runs up to ``passes`` sweeps; every placement is scored with ``score``.
    """
    band_of = {node_id(n): i for i, band in enumerate(bands) for n in band}
    kept = [(a, b) for a, b in edges if a != b and a in band_of and b in band_of]
    best_cells = place(bands)
    if not kept:
        return best_cells
    neighbours = _neighbours(kept)
    axis = 0 if layer_direction == "vertical" else 1
    best = score(best_cells, kept)
    chains = (ALONG, ROWS, ROWS_IN_TURN) if _any_wraps(bands, best_cells, axis) else (ALONG,)
    for wrapped in chains:
        best, best_cells = _run_chain(bands, kept, neighbours, axis, max_cols, place, passes, wrapped, best, best_cells)
    return best_cells


def _any_wraps(bands: list[list[Any]], cells: Cells, axis: int) -> bool:
    """Whether any band spans more than one row, which is when the ``ROWS`` chains apply."""
    return any(_rows(b, cells, axis) > 1 for b in bands)


def _run_chain(
    bands: list[list[Any]],
    kept: list[tuple[str, str]],
    neighbours: dict[str, list[str]],
    axis: int,
    max_cols: int,
    place: Placer,
    passes: int,
    wrapped: int,
    best: float,
    best_cells: Cells,
) -> tuple[float, Cells]:
    """Run up to ``passes`` sweeps of one chain, returning the best (score, cells) seen so far."""
    order, cells = bands, place(bands)
    for sweep in range(passes):
        if best == 0:
            break
        new, cells = _sweep(order, cells, neighbours, axis, max_cols, place, sweep % 2 == 0, wrapped)
        if new == order and sweep > 0:  # neither direction changes anything any more
            break
        order = new
        value = score(cells, kept, best)
        if value < best:
            best, best_cells = value, cells
    return best, best_cells


def _sweep(
    order: list[list[Any]],
    cells: Cells,
    neighbours: dict[str, list[str]],
    axis: int,
    max_cols: int,
    place: Placer,
    downward: bool,
    wrapped: int = ALONG,
) -> tuple[list[list[Any]], Cells]:
    """One pass: reorder the bands one at a time (top-down or bottom-up), each from current positions."""
    new = list(order)
    indices = range(len(new)) if downward else range(len(new) - 1, -1, -1)
    for i in indices:
        band = new[i]
        rows = _rows(band, cells, axis) if wrapped != ALONG else 1
        if rows > 1:
            # Rows of max_cols even when padding leaves fewer per placed row: splitting by the
            # placed row count measured worse (corpus 2 679 vs 2 620 crossings, research R-11).
            ranked = _rank_wrapped(band, neighbours, cells, axis, max_cols, sequential=wrapped == ROWS_IN_TURN)
        else:
            ranked = wrap_order(_rank(band, neighbours, cells, axis), max_cols)
        if ranked != new[i]:
            new[i] = ranked
            cells = place(new)
    return new, cells


def _rows(band: list[Any], cells: Cells, axis: int) -> int:
    """Number of rows (columns in horizontal direction) the band occupies in ``cells``.

    Counted from the placement, not from ``len(band) > max_cols``: in the vertical direction
    high-degree nodes take padding cells, so a band of ``max_cols`` nodes or fewer can wrap.
    """
    return len({cells[node_id(n)][1 - axis] for n in band})


def _neighbours(edges: Sequence[tuple[str, str]]) -> dict[str, list[str]]:
    """Neighbours of every node, in every band (own band included: measured better, T019)."""
    out: dict[str, list[str]] = {}
    for a, b in edges:
        out.setdefault(a, []).append(b)
        out.setdefault(b, []).append(a)
    return out


def _rank_wrapped(
    band: list[Any], neighbours: dict[str, list[str]], cells: Cells, axis: int, per_row: int, sequential: bool = True
) -> list[Any]:
    """Placement order of a band that wraps over several rows: the rows act as sub-layers.

    Nodes are split into rows of ``per_row`` by the barycenter of their neighbours across the
    rows. The rows are then sorted one after the other by the barycenter along the row, each
    from the provisional positions given to the rows already sorted (sorting them all from the
    old positions would flip connected rows together). The band is filled row by row, so
    the result is the placement order as is.
    """
    cross = 1 - axis
    by_row = _rank(band, neighbours, cells, cross)
    first_row = min(cells[node_id(n)][cross] for n in band)
    current = dict(cells)
    out: list[Any] = []
    for r, start in enumerate(range(0, len(by_row), per_row)):
        row = _rank(by_row[start : start + per_row], neighbours, current if sequential else cells, axis)
        for k, node in enumerate(row):
            pos = [0, 0]
            pos[axis], pos[cross] = k, first_row + r
            current[node_id(node)] = (pos[0], pos[1])
        out.extend(row)
    return out


def _rank(band: list[Any], neighbours: dict[str, list[str]], cells: Cells, axis: int) -> list[Any]:
    """Band nodes sorted by neighbour barycenter, then own position, then input index (stable)."""

    def key(item: tuple[int, Any]) -> tuple[float, int, int]:
        index, node = item
        nid = node_id(node)
        own = cells[nid][axis]
        coords = [cells[m][axis] for m in neighbours.get(nid, ())]
        bary = math.fsum(coords) / len(coords) if coords else float(own)
        return bary, own, index

    return [node for _, node in sorted(enumerate(band), key=key)]
