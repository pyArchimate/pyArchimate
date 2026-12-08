"""Crossing-aware node ordering inside auto-layout's layer bands (feature 022).

``auto_layout`` places nodes by ArchiMate layer, one band per layer. Inside a band, nodes used
to keep their input order, so crossings forced by node positions stayed (routing cannot remove
them). Here each pass sweeps the bands top-down (then bottom-up on the next pass, alternating)
and reorders one band at a time by the barycenter of each node's neighbours (the mean main-axis
coordinate of the nodes it is connected to), using the positions left by the bands already
reordered. After each pass the placement is scored by straight-line crossings between cell
centres. The best placement wins; the input
order is candidate 0 and wins ties, so the result is never worse than the input on that score.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from typing import Any

from .layout_engine import node_id
from .routing.crossings import _proper_intersection
from .utils.geometry import Point

Cells = dict[str, tuple[int, int]]
Placer = Callable[[list[list[Any]]], Cells]


def count_crossings(cells: Cells, edges: Sequence[tuple[str, str]], best: int | None = None) -> int:
    """Straight-line crossings between cell centres, pairs sharing a node skipped.

    Same count as ``routing.crossings.straight_line_reference`` on the cell centres. Segments are
    swept by their vertical extent so only pairs overlapping on both axes are tested. With
    ``best``, counting stops as soon as the count exceeds it (the candidate has lost anyway).
    """
    segments = sorted(_segments(cells, edges), key=lambda s: (s[0], s[1]))
    count = 0
    active: list[tuple[float, float, float, float, Point, Point, str, str]] = []
    for seg in segments:
        y_lo, _, x_lo, x_hi, p, q, a, b = seg
        active = [t for t in active if t[1] >= y_lo]
        for t in active:
            if t[2] > x_hi or t[3] < x_lo or a in (t[6], t[7]) or b in (t[6], t[7]):
                continue
            if _proper_intersection(p, q, t[4], t[5]):
                count += 1
                if best is not None and count > best:
                    return count
        active.append(seg)
    return count


def _segments(
    cells: Cells, edges: Sequence[tuple[str, str]]
) -> list[tuple[float, float, float, float, Point, Point, str, str]]:
    out = []
    for a, b in edges:
        if a == b or a not in cells or b not in cells:
            continue
        p = Point(cells[a][0] + 0.5, cells[a][1] + 0.5)
        q = Point(cells[b][0] + 0.5, cells[b][1] + 0.5)
        out.append((min(p.y, q.y), max(p.y, q.y), min(p.x, q.x), max(p.x, q.x), p, q, a, b))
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
    """Cells of the best-scoring band order among the input order and ``passes`` barycenter passes."""
    band_of = {node_id(n): i for i, band in enumerate(bands) for n in band}
    kept = [(a, b) for a, b in edges if a != b and a in band_of and b in band_of]
    best_cells = place(bands)
    if not kept:
        return best_cells
    neighbours = _neighbours(kept)
    axis = 0 if layer_direction == "vertical" else 1
    best = count_crossings(best_cells, kept)
    order, cells = bands, best_cells
    for sweep in range(passes):
        if best == 0:
            break
        new, cells = _sweep(order, cells, neighbours, axis, max_cols, place, downward=sweep % 2 == 0)
        if new == order and sweep > 0:  # neither direction changes anything any more
            break
        order = new
        score = count_crossings(cells, kept, best)
        if score < best:
            best, best_cells = score, cells
    return best_cells


def _sweep(
    order: list[list[Any]],
    cells: Cells,
    neighbours: dict[str, list[str]],
    axis: int,
    max_cols: int,
    place: Placer,
    downward: bool,
) -> tuple[list[list[Any]], Cells]:
    """One pass: reorder the bands one at a time (top-down or bottom-up), each from current positions."""
    new = list(order)
    indices = range(len(new)) if downward else range(len(new) - 1, -1, -1)
    for i in indices:
        ranked = wrap_order(_rank(new[i], neighbours, cells, axis), max_cols)
        if ranked != new[i]:
            new[i] = ranked
            cells = place(new)
    return new, cells


def _neighbours(edges: Sequence[tuple[str, str]]) -> dict[str, list[str]]:
    """Neighbours of every node, in every band (own band included: measured better, T019)."""
    out: dict[str, list[str]] = {}
    for a, b in edges:
        out.setdefault(a, []).append(b)
        out.setdefault(b, []).append(a)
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
