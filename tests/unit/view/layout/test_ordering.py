"""Feature 022: crossing-aware node ordering inside layer bands (T012, T013)."""

from __future__ import annotations

import random
from types import SimpleNamespace

import pytest

from src.pyArchimate.view.layout.layout_engine import assign_grid_cells
from src.pyArchimate.view.layout.ordering import _rank_wrapped, count_crossings, obstructions, score, wrap_order
from src.pyArchimate.view.layout.routing.crossings import straight_line_reference

BUSINESS, APPLICATION, TECHNOLOGY = "BusinessActor", "ApplicationComponent", "Node"


def _node(uuid: str, kind: str) -> SimpleNamespace:
    return SimpleNamespace(uuid=uuid, type=kind)


def _reversed_two_layers(k: int) -> tuple[list[SimpleNamespace], list[tuple[str, str]]]:
    """A1..Ak above Bk..B1 with Ai-Bi: the input order makes every pair of edges cross."""
    tops = [_node(f"A{i}", BUSINESS) for i in range(1, k + 1)]
    bottoms = [_node(f"B{i}", APPLICATION) for i in range(k, 0, -1)]
    return tops + bottoms, [(f"A{i}", f"B{i}") for i in range(1, k + 1)]


def _random_graph(seed: int) -> tuple[list[SimpleNamespace], list[tuple[str, str]]]:
    rng = random.Random(seed)
    kinds = (BUSINESS, APPLICATION, TECHNOLOGY)
    nodes = [_node(f"n{i}", kinds[rng.randrange(3)]) for i in range(rng.randint(6, 30))]
    edges = []
    for _ in range(int(len(nodes) * 1.3)):
        a, b = rng.sample(nodes, 2)
        edges.append((a.uuid, b.uuid))
    return nodes, edges


def _score(cells: dict[str, tuple[int, int]], edges: list[tuple[str, str]]) -> int:
    return count_crossings(cells, edges)


@pytest.mark.parametrize("direction", ["vertical", "horizontal"])
def test_reversed_two_layers_untangled(direction: str) -> None:
    nodes, edges = _reversed_two_layers(3)
    before = assign_grid_cells(nodes, direction)
    after = assign_grid_cells(nodes, direction, edges=edges, passes=8)
    assert _score(before, edges) == 3
    assert _score(after, edges) == 0
    band_axis = 1 if direction == "vertical" else 0  # the axis on which bands are stacked
    for node in nodes:
        assert after[node.uuid][band_axis] == before[node.uuid][band_axis], "node stays in its band"


def test_wrapped_band_keeps_rank_across_rows() -> None:
    nodes, edges = _reversed_two_layers(12)
    before = assign_grid_cells(nodes, "vertical", max_cols=8)
    after = assign_grid_cells(nodes, "vertical", max_cols=8, edges=edges, passes=8)
    assert _score(after, edges) < _score(before, edges)
    assert _score(after, edges) * 2 <= _score(before, edges)


@pytest.mark.parametrize("seed", range(20))
@pytest.mark.parametrize("max_cols", [8, 3])  # 3: most bands wrap, so the row-by-row chain runs too
def test_never_worse_than_input_order(seed: int, max_cols: int) -> None:
    nodes, edges = _random_graph(22 * 100 + seed)
    for direction in ("vertical", "horizontal"):
        before = assign_grid_cells(nodes, direction, max_cols=max_cols)
        after = assign_grid_cells(nodes, direction, max_cols=max_cols, edges=edges, passes=8)
        assert score(after, edges) <= score(before, edges)


def test_deterministic_and_independent_of_edge_order() -> None:
    nodes, edges = _random_graph(2207)
    first = assign_grid_cells(nodes, "vertical", edges=edges, passes=8)
    assert assign_grid_cells(nodes, "vertical", edges=edges, passes=8) == first
    shuffled = list(edges)
    random.Random(1).shuffle(shuffled)
    assert assign_grid_cells(nodes, "vertical", edges=shuffled, passes=8) == first


def test_single_node_and_unconnected_band_keep_input_order() -> None:
    nodes = [_node("solo", BUSINESS)] + [_node(f"t{i}", TECHNOLOGY) for i in range(4)]
    edges = [("solo", "t2")]
    after = assign_grid_cells(nodes, "vertical", edges=edges, passes=8)
    assert after == assign_grid_cells(nodes, "vertical")


def test_self_loops_and_unknown_ids_are_ignored() -> None:
    nodes, edges = _reversed_two_layers(3)
    noisy = [*edges, ("A1", "A1"), ("A2", "ghost"), ("ghost", "B1")]
    assert assign_grid_cells(nodes, "vertical", edges=noisy, passes=8) == assign_grid_cells(
        nodes, "vertical", edges=edges, passes=8
    )


def test_high_degree_node_keeps_isolation_gap() -> None:
    tops = [_node(f"A{i}", BUSINESS) for i in range(4)]
    hub = _node("hub", APPLICATION)
    others = [_node(f"B{i}", APPLICATION) for i in range(3)]
    nodes = tops + others + [hub]
    edges = [(t.uuid, "hub") for t in tops] + [("hub", "B0"), ("A3", "B0"), ("A0", "B2")]
    degrees = {"hub": 5}
    cells = assign_grid_cells(nodes, "vertical", node_degrees=degrees, edges=edges, passes=8)
    col, row = cells["hub"]
    assert (col + 1, row) not in set(cells.values()), "the cell right of a high-degree node stays free"


def test_ties_keep_input_order() -> None:
    nodes = [_node("A1", BUSINESS), _node("A2", BUSINESS), _node("B1", APPLICATION), _node("B2", APPLICATION)]
    edges = [("A1", "B1"), ("A2", "B2")]  # already crossing-free: any reorder only ties
    assert assign_grid_cells(nodes, "vertical", edges=edges, passes=8) == assign_grid_cells(nodes, "vertical")


# --------------------------------------------------------------------------- score (T013)


def _reference(cells: dict[str, tuple[int, int]], edges: list[tuple[str, str]]) -> int:
    from src.pyArchimate.view.layout.utils.geometry import Point as P

    lines = [
        (P(cells[a][0] + 0.5, cells[a][1] + 0.5), P(cells[b][0] + 0.5, cells[b][1] + 0.5), a, b)
        for a, b in edges
        if a in cells and b in cells and a != b
    ]
    return straight_line_reference(lines)


@pytest.mark.parametrize("seed", range(20))
def test_count_matches_straight_line_reference(seed: int) -> None:
    nodes, edges = _random_graph(seed)
    for direction in ("vertical", "horizontal"):
        cells = assign_grid_cells(nodes, direction)
        assert count_crossings(cells, edges) == _reference(cells, edges)


def test_count_aborts_above_best() -> None:
    nodes, edges = _reversed_two_layers(6)
    cells = assign_grid_cells(nodes, "vertical")
    exact = count_crossings(cells, edges)
    assert exact == 15
    assert count_crossings(cells, edges, best=4) > 4
    assert count_crossings(cells, edges, best=exact) == exact
    assert count_crossings(cells, edges, best=100) == exact


def test_count_skips_pairs_sharing_a_node() -> None:
    cells = {"a": (0, 0), "b": (2, 2), "c": (2, 0), "d": (0, 2)}
    assert count_crossings(cells, [("a", "b"), ("c", "d")]) == 1
    assert count_crossings(cells, [("a", "b"), ("a", "c"), ("b", "c")]) == 0


# --------------------------------------------------------------------------- wrap transform (R-04)


def test_wrap_order_short_band_unchanged() -> None:
    assert wrap_order(list("abcde"), 8) == list("abcde")


def test_wrap_order_column_major_rank() -> None:
    ranked = [f"r{i}" for i in range(12)]
    placed = wrap_order(ranked, 8)  # 2 rows: rank i goes to column i // 2
    cols = {name: idx % 8 for idx, name in enumerate(placed)}
    assert [cols[f"r{i}"] for i in range(12)] == sorted(cols[f"r{i}"] for i in range(12))
    assert sorted(placed) == sorted(ranked)


def test_count_skips_self_loops_and_unknown_ids_directly() -> None:
    cells = {"a": (0, 0), "b": (1, 1), "c": (1, 0), "d": (0, 1)}
    assert count_crossings(cells, [("a", "b"), ("c", "d"), ("a", "a"), ("a", "zz")]) == 1


def test_order_bands_without_usable_edges_keeps_input() -> None:
    from src.pyArchimate.view.layout.ordering import order_bands

    bands = [["x", "y"]]

    def place(orders: list[list[str]]) -> dict[str, tuple[int, int]]:
        return {n: (i, 0) for band in orders for i, n in enumerate(band)}

    assert order_bands(bands, [("x", "x"), ("x", "zz")], "vertical", 8, place, 8) == {"x": (0, 0), "y": (1, 0)}


# ---------------------------------------------------------------------------
# Wrapped bands ranked row by row, and the obstruction term of the score
# ---------------------------------------------------------------------------


def test_obstruction_counts_nodes_on_the_line_only() -> None:
    cells = {"a": (0, 0), "m": (1, 0), "b": (2, 0), "c": (0, 1), "d": (2, 2)}
    assert obstructions(cells, [("a", "b")]) == 1  # m sits between a and b
    assert obstructions(cells, [("a", "c")]) == 0  # neighbours: nothing in between
    assert obstructions(cells, [("c", "d")]) == 0  # the diagonal passes cell (1, 1) area, no node there
    assert obstructions(cells, [("a", "a"), ("a", "zz")]) == 0


def test_obstruction_ignores_a_line_through_the_free_margin() -> None:
    # Line from (0.5, 0.5) to (2.5, 0.95): at x = 1.5 it is at y = 0.725 -> inside m's inset box;
    # move m one row down and the line only grazes the top margin of its cell.
    cells = {"a": (0, 0), "b": (2, 0), "m": (1, 1)}
    assert obstructions(cells, [("a", "b")]) == 0


def test_score_adds_weighted_obstructions_and_aborts_on_crossings() -> None:
    from src.pyArchimate.view.layout import ordering

    cells = {"a": (0, 0), "m": (1, 0), "b": (2, 0)}
    assert score(cells, [("a", "b")]) == ordering.OBSTRUCTION_WEIGHT
    crossing = {"a": (0, 0), "b": (1, 1), "c": (1, 0), "d": (0, 1)}
    assert score(crossing, [("a", "b"), ("c", "d")], best=0) == 1  # aborted: crossings alone exceed best


def test_rank_wrapped_splits_rows_by_cross_axis_then_sorts_each_row() -> None:
    band = [_node(n, APPLICATION) for n in "abcd"]
    cells = {
        "a": (0, 0),
        "b": (1, 0),
        "c": (0, 1),
        "d": (1, 1),
        "ta": (1, 5),
        "tb": (0, 5),
        "tc": (5, -5),
        "td": (4, -5),
    }
    neighbours = {"a": ["ta"], "b": ["tb"], "c": ["tc"], "d": ["td"]}
    ranked = _rank_wrapped(band, neighbours, cells, axis=0, per_row=2)
    # c, d pulled to the top row (targets above), a, b to the bottom; each row sorted by x
    assert [n.uuid for n in ranked] == ["d", "c", "b", "a"]


def test_band_with_inner_connections_uses_rows() -> None:
    """One wrapped band whose connections pair nodes from different rows: ranking it row by row
    lines each pair up (chain 2), which ranking along the row alone cannot do."""
    nodes = [_node(f"n{i}", APPLICATION) for i in range(8)]
    edges = [("n0", "n7"), ("n1", "n6"), ("n2", "n5"), ("n3", "n4")]  # rows n0..n3 / n4..n7, reversed
    before = assign_grid_cells(nodes, "vertical", max_cols=4)
    after = assign_grid_cells(nodes, "vertical", max_cols=4, edges=edges, passes=8)
    assert count_crossings(before, edges) > 0
    assert count_crossings(after, edges) == 0


def test_rank_wrapped_from_old_positions_sorts_every_row_independently() -> None:
    band = [_node(n, APPLICATION) for n in "abcd"]
    cells = {"a": (0, 0), "b": (1, 0), "c": (0, 1), "d": (1, 1), "x": (0, 9), "y": (1, -9)}
    neighbours = {"a": ["x"], "b": ["y"], "c": ["y"], "d": ["x"]}
    # rows by cross-axis barycenter: b, c (pulled up) then a, d; inside a row ties keep own x order
    assert [n.uuid for n in _rank_wrapped(band, neighbours, cells, 0, 2, sequential=False)] == ["c", "b", "a", "d"]


def test_cells_on_line_cover_steep_and_vertical_lines() -> None:
    from src.pyArchimate.view.layout.ordering import _cells_on_line

    assert _cells_on_line(0, 0, 0, 3) == [(0, 0), (0, 1), (0, 2), (0, 3)]
    assert _cells_on_line(2, 0, 0, 0) == [(0, 0), (1, 0), (2, 0)]
    steep = _cells_on_line(0, 0, 1, 4)
    assert {(0, 0), (1, 4), (0, 2), (1, 2)} <= set(steep)


def test_hits_parallel_line_outside_the_box() -> None:
    from src.pyArchimate.view.layout.ordering import _hits

    assert not _hits((0.5, 0.05), (2.5, 0.05), 1, 0)  # horizontal, inside the cell's free margin
    assert _hits((0.5, 0.5), (2.5, 0.5), 1, 0)


def test_band_wrapped_by_high_degree_padding_gets_row_chains(monkeypatch: pytest.MonkeyPatch) -> None:
    """A band of max_cols nodes or fewer still wraps when high-degree nodes take padding cells;
    wrap detection must look at the placed rows, not at the node count."""
    from src.pyArchimate.view.layout import ordering

    nodes = [_node(f"n{i}", APPLICATION) for i in range(4)]
    edges = [("n0", "n3"), ("n1", "n2"), ("n0", "n1"), ("n2", "n3")]
    degrees = {"n0": 9, "n3": 9}  # two isolated nodes: 4 nodes need 2 rows of 4 columns
    seen: list[int] = []
    real = ordering._sweep

    def spy(*args, **kwargs):  # type: ignore[no-untyped-def]
        seen.append(args[7] if len(args) > 7 else kwargs.get("wrapped", ordering.ALONG))
        return real(*args, **kwargs)

    monkeypatch.setattr(ordering, "_sweep", spy)
    cells = assign_grid_cells(nodes, "vertical", max_cols=4, node_degrees=degrees, edges=edges, passes=2)
    assert len({row for _, row in cells.values()}) > 1, "the band wraps"
    assert ordering.ROWS in seen
    assert ordering.ROWS_IN_TURN in seen
