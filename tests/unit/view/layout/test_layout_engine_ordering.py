"""Feature 022: assign_grid_cells keeps today's placement when ordering is off (T005)."""

from types import SimpleNamespace

import pytest

from src.pyArchimate.view.layout.layout_engine import assign_grid_cells

_TYPES = ["BusinessActor", "ApplicationComponent", "Node", "BusinessRole", "ApplicationService"]


def _nodes(count: int) -> list[SimpleNamespace]:
    return [SimpleNamespace(uuid=f"n{i}", type=_TYPES[i % len(_TYPES)]) for i in range(count)]


def _edges(count: int) -> list[tuple[str, str]]:
    return [(f"n{i}", f"n{(i * 7 + 3) % count}") for i in range(count) if i != (i * 7 + 3) % count]


@pytest.mark.parametrize("direction", ["vertical", "horizontal"])
@pytest.mark.parametrize("count", [1, 6, 23])
def test_zero_passes_is_identical(direction: str, count: int) -> None:
    nodes = _nodes(count)
    assert assign_grid_cells(nodes, direction) == assign_grid_cells(nodes, direction, edges=_edges(count), passes=0)


def test_zero_passes_identical_with_high_degree_nodes() -> None:
    nodes = _nodes(20)
    degrees = {"n0": 9, "n5": 6, "n7": 1}
    expected = assign_grid_cells(nodes, "vertical", node_degrees=degrees)
    assert assign_grid_cells(nodes, "vertical", node_degrees=degrees, edges=_edges(20), passes=0) == expected


def test_no_edges_is_identical_even_with_passes() -> None:
    nodes = _nodes(15)
    assert assign_grid_cells(nodes, "vertical") == assign_grid_cells(nodes, "vertical", edges=[], passes=8)
