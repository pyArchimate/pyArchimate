"""Acceptance corpus for feature 018 (FR-010).

* ``random_layered_views`` — seeded random layered views (8–40 nodes, ~1.3 connections
  per node) with scattered, non-overlapping node positions.
* ``ecommerce_views`` — every view of ``examples/ecommerce.archimate``.
* ``run_pipeline`` — the two pipelines from the clarifications: ``"route"`` (auto_route
  on existing positions) and ``"layout+route"`` (auto_layout then auto_route).
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Literal

from src.pyArchimate import ArchiType, Model
from src.pyArchimate.view.layout import LayoutConfig, LayoutResult, RoutingConfig, auto_layout, auto_route

REPO_ROOT = Path(__file__).resolve().parents[2]
ECOMMERCE = REPO_ROOT / "examples" / "ecommerce.archimate"

NODE_W, NODE_H = 120, 55
CONNS_PER_NODE = 1.3
DEFAULT_SEED = 18

# Same element types as examples/tutorial_auto_layout_routing.py, grouped by layer (top → bottom).
LAYER_TYPES: list[list[Any]] = [
    [ArchiType.BusinessActor, ArchiType.BusinessProcess, ArchiType.BusinessService],
    [ArchiType.ApplicationComponent, ArchiType.ApplicationService, ArchiType.DataObject],
    [ArchiType.Node, ArchiType.TechnologyService],
]

Pipeline = Literal["route", "layout+route"]


def _scatter(rng: random.Random, count: int, gap: float) -> list[tuple[int, int]]:
    """Return ``count`` non-overlapping top-left positions with at least ``gap`` px between boxes."""
    side = int((count**0.5 + 1) * (NODE_W + gap) * 1.6)
    placed: list[tuple[int, int]] = []
    while len(placed) < count:
        x, y = rng.randrange(40, side), rng.randrange(40, side)
        if all(
            x + NODE_W + gap <= px or px + NODE_W + gap <= x or y + NODE_H + gap <= py or py + NODE_H + gap <= y
            for px, py in placed
        ):
            placed.append((x, y))
    return placed


def _random_view(rng: random.Random, index: int, gap: float) -> tuple[Any, Any]:
    n_nodes = rng.randint(8, 40)
    model = Model(f"random-{index:02d}")
    elems = []
    for i in range(n_nodes):
        layer = i % len(LAYER_TYPES)
        elems.append((layer, model.add(rng.choice(LAYER_TYPES[layer]), f"N{i:02d}")))
    view = model.add(ArchiType.View, f"random-{index:02d}")
    nodes = {}
    for (_, elem), (x, y) in zip(elems, _scatter(rng, n_nodes, gap), strict=True):
        nodes[elem.uuid] = view.add(elem, x=x, y=y, w=NODE_W, h=NODE_H)
    pairs: set[tuple[int, int]] = set()
    target = int(n_nodes * CONNS_PER_NODE)
    while len(pairs) < target:
        a, b = rng.sample(range(n_nodes), 2)
        if (a, b) in pairs or (b, a) in pairs:
            continue
        pairs.add((a, b))
        src, tgt = elems[a][1], elems[b][1]
        rel = model.add_relationship(source=src, target=tgt, rel_type="Association")
        view.add_connection(ref=rel, source=nodes[src.uuid], target=nodes[tgt.uuid])
    return model, view


def random_view(index: int, seed: int = DEFAULT_SEED, gap: float | None = None) -> tuple[Any, Any]:
    """Rebuild random view ``index`` on its own (each view has an independent seeded RNG)."""
    min_gap = 2 * RoutingConfig().min_segment_gap if gap is None else gap
    return _random_view(random.Random(seed * 1000 + index), index, min_gap)


def random_layered_views(
    seed: int = DEFAULT_SEED, count: int = 50, gap: float | None = None
) -> Iterator[tuple[str, Any, Any]]:
    """Yield ``(case_id, model, view)`` for ``count`` seeded random layered views."""
    for i in range(count):
        model, view = random_view(i, seed, gap)
        yield f"random-{i:02d}", model, view


def ecommerce_view(index: int) -> tuple[Any, Any]:
    """Fresh model and its ``index``-th view from examples/ecommerce.archimate."""
    model = _read_ecommerce()
    return model, list(model.views)[index]


def ecommerce_view_count() -> int:
    return len(list(_read_ecommerce().views))


def ecommerce_views() -> Iterator[tuple[str, Any, Any]]:
    """Yield ``(case_id, model, view)`` for every view of examples/ecommerce.archimate (fresh model each)."""
    names = [v.name for v in _read_ecommerce().views]
    for idx, name in enumerate(names):
        model = _read_ecommerce()
        view = next(v for v in model.views if v.name == name)
        yield f"ecommerce-{idx}", model, view


def _read_ecommerce() -> Any:
    model = Model("ecommerce")
    model.read(str(ECOMMERCE))
    return model


def run_pipeline(view: Any, kind: Pipeline, config: RoutingConfig) -> LayoutResult:
    """Run one of the two acceptance pipelines and return the auto_route result."""
    if kind == "layout+route":
        result = auto_layout(view, LayoutConfig())
        if not result.success:
            raise AssertionError(f"auto_layout failed: {result.error_message}")
    return auto_route(view, config)


def node_positions(view: Any) -> dict[str, tuple[float, float, float, float]]:
    """Absolute (x, y, w, h) of every node in the view, nested nodes included."""
    out: dict[str, tuple[float, float, float, float]] = {}
    stack = list(view.nodes)
    while stack:
        n = stack.pop()
        out[n.uuid] = (float(n.x), float(n.y), float(n.w), float(n.h))
        stack.extend(n.nodes)
    return out
