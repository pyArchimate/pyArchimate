#!/usr/bin/env python
"""Render the illustrations of the jArchi getting-started guide (feature 021, T044).

Writes five SVG files into ``docs/_static/jarchi/`` from ``getting-started.archimate``:

* ``01-route-before.svg`` / ``02-route-after.svg``: view 1, before and after ``auto_route``;
* ``03-layout-before.svg`` / ``04-layout-after.svg``: view 2, before and after ``apply_layout``;
* ``05-layout-grid-120.svg``: view 2 after ``apply_layout`` with ``grid_size=120``.

The Archi scripts give the same result as these direct calls (bridge parity tests).

Run from the repository root::

    poetry run python examples/jarchi/render_getting_started.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "src"))

from pyArchimate import Model  # noqa: E402
from pyArchimate.view.layout import LayoutConfig, apply_layout, auto_route  # noqa: E402
from pyArchimate.view.layout.export import SVGExportService  # noqa: E402

MODEL_FILE = HERE / "getting-started.archimate"
OUT_DIR = ROOT / "docs" / "_static" / "jarchi"
VIEW_ROUTE = "1 – Tidy my connections"
VIEW_LAYOUT = "2 – Arrange this mess"


class ArchiLikeExport(SVGExportService):
    """Draw a connection without bendpoints as Archi does: one straight line between the boxes.

    pyArchimate's SVG export draws such connections with right angles; the "before" images
    must show what the user sees in Archi.
    """

    def _get_clipped_polyline_points(
        self, source_node: Any, target_node: Any, bendpoints: list[Any], *spreads: Any
    ) -> list[tuple[float, float]]:
        if bendpoints:
            return super()._get_clipped_polyline_points(source_node, target_node, bendpoints, *spreads)
        source, target = self._get_node_bounds(source_node), self._get_node_bounds(target_node)
        sc = ((source[0] + source[2]) / 2, (source[1] + source[3]) / 2)
        tc = ((target[0] + target[2]) / 2, (target[1] + target[3]) / 2)
        return [self._clip_point_to_boundary(source, sc, tc), self._clip_point_to_boundary(target, tc, sc)]


def _view(name: str) -> Any:
    model = Model("getting-started")
    model.read(str(MODEL_FILE))
    return next(v for v in model.views if v.name == name)


def _save(view: Any, file_name: str) -> None:
    path = OUT_DIR / file_name
    ArchiLikeExport().to_svg(view, str(path))
    print(path.relative_to(ROOT))


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    view = _view(VIEW_ROUTE)
    _save(view, "01-route-before.svg")
    auto_route(view)
    _save(view, "02-route-after.svg")

    view = _view(VIEW_LAYOUT)
    _save(view, "03-layout-before.svg")
    apply_layout(view)
    _save(view, "04-layout-after.svg")

    view = _view(VIEW_LAYOUT)
    apply_layout(view, LayoutConfig(grid_size=120))
    _save(view, "05-layout-grid-120.svg")


if __name__ == "__main__":
    main()
