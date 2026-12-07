#!/usr/bin/env python
"""Write ``getting-started.archimate``, the example model of the jArchi getting-started guide.

The model is an online shop (same vocabulary as ``examples/ecommerce.archimate``) with two views:

* "1 – Tidy my connections": nodes placed by hand on three layers, connections drawn as
  straight diagonal lines that cross each other and pass behind boxes. Auto-Route example.
* "2 – Arrange this mess": the same elements piled up near the top-left corner, with a note
  and a group. Auto-Layout example.

Every id is fixed and nothing is random, so running the script again gives the same file.

Run from the repository root::

    poetry run python examples/jarchi/make_getting_started_model.py
"""

from __future__ import annotations

import re
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "src"))

from pyArchimate import Model  # noqa: E402

OUTPUT = HERE / "getting-started.archimate"
VIEW_ROUTE = "1 – Tidy my connections"
VIEW_LAYOUT = "2 – Arrange this mess"

# key: (ArchiMate type, name)
ELEMENTS: dict[str, tuple[str, str]] = {
    "customer": ("BusinessActor", "Customer"),
    "place-order": ("BusinessProcess", "Place Order"),
    "handle-order": ("BusinessProcess", "Handle Order"),
    "deliver": ("BusinessProcess", "Deliver Order"),
    "web-shop": ("ApplicationComponent", "Web Shop"),
    "mobile-app": ("ApplicationComponent", "Mobile App"),
    "order-mgmt": ("ApplicationComponent", "Order Management"),
    "payment": ("ApplicationService", "Payment Service"),
    "inventory": ("ApplicationComponent", "Inventory"),
    "db-server": ("Node", "Database Server"),
    "pay-gateway": ("Node", "Payment Gateway"),
    "web-server": ("Node", "Web Server"),
    "app-server": ("Node", "Application Server"),
}

# (key, type, source, target)
RELATIONSHIPS: list[tuple[str, str, str, str]] = [
    ("r01", "Assignment", "customer", "place-order"),
    ("r02", "Triggering", "place-order", "handle-order"),
    ("r03", "Triggering", "handle-order", "deliver"),
    ("r04", "Serving", "web-shop", "customer"),
    ("r05", "Serving", "mobile-app", "customer"),
    ("r06", "Serving", "web-shop", "place-order"),
    ("r07", "Serving", "order-mgmt", "handle-order"),
    ("r08", "Serving", "payment", "place-order"),
    ("r09", "Flow", "web-shop", "order-mgmt"),
    ("r10", "Flow", "mobile-app", "order-mgmt"),
    ("r11", "Serving", "inventory", "order-mgmt"),
    ("r12", "Serving", "inventory", "deliver"),
    ("r13", "Serving", "web-server", "web-shop"),
    ("r14", "Serving", "web-server", "mobile-app"),
    ("r15", "Serving", "app-server", "order-mgmt"),
    ("r16", "Serving", "db-server", "inventory"),
    ("r17", "Serving", "db-server", "order-mgmt"),
    ("r18", "Serving", "pay-gateway", "payment"),
    ("r19", "Serving", "deliver", "customer"),
]

GROUP_NAME = "Sales Channels"
GROUPED = ("web-shop", "mobile-app")

# View 1: tidy placement on three rows; the technology row is in an order that makes the
# straight connections cross. (x, y) are absolute.
ROUTE_POSITIONS: dict[str, tuple[int, int]] = {
    "customer": (60, 40),
    "place-order": (340, 40),
    "handle-order": (620, 40),
    "deliver": (900, 40),
    "web-shop": (60, 280),
    "mobile-app": (260, 280),
    "order-mgmt": (520, 260),
    "payment": (760, 260),
    "inventory": (1000, 260),
    "db-server": (60, 500),
    "pay-gateway": (340, 500),
    "web-server": (620, 500),
    "app-server": (900, 500),
}
ROUTE_GROUP = (30, 230, 390, 130)  # x, y, w, h

NOTE_TEXT = "Run pyArchimate Auto-Layout on this view."


def _el_id(key: str) -> str:
    return f"id-gs-el-{key}"


def _pile(index: int) -> tuple[int, int]:
    """A fixed, overlapping position near the top-left corner."""
    return 30 + (index * 47) % 190, 40 + (index * 29) % 130


def _connect(view: Any, nodes: dict[str, Any], prefix: str) -> None:
    for key, _type, source, target in RELATIONSHIPS:
        view.add_connection(
            ref=f"id-gs-rel-{key}", source=nodes[source], target=nodes[target], uuid=f"id-gs-{prefix}-c-{key}"
        )


def _route_view(model: Any) -> None:
    view = model.add(concept_type="View", name=VIEW_ROUTE, uuid="id-gs-view-route")
    gx, gy, gw, gh = ROUTE_GROUP
    group = view.add(x=gx, y=gy, w=gw, h=gh, uuid="id-gs-v1-group", node_type="Container", label=GROUP_NAME)
    nodes: dict[str, Any] = {}
    for key in ELEMENTS:
        x, y = ROUTE_POSITIONS[key]
        owner = group if key in GROUPED else view
        nodes[key] = owner.add(ref=_el_id(key), x=x, y=y, uuid=f"id-gs-v1-n-{key}")
    _connect(view, nodes, "v1")


def _layout_view(model: Any) -> None:
    view = model.add(concept_type="View", name=VIEW_LAYOUT, uuid="id-gs-view-layout")
    view.add(x=230, y=20, w=220, h=60, uuid="id-gs-v2-note", node_type="Label", label=NOTE_TEXT)
    group = view.add(x=60, y=90, w=330, h=110, uuid="id-gs-v2-group", node_type="Container", label=GROUP_NAME)
    nodes: dict[str, Any] = {}
    for key in GROUPED:
        x = 80 if key == "web-shop" else 240  # Auto-Layout keeps nested elements where they are
        nodes[key] = group.add(ref=_el_id(key), x=x, y=120, uuid=f"id-gs-v2-n-{key}")
    for index, key in enumerate(k for k in ELEMENTS if k not in GROUPED):
        x, y = _pile(index)
        nodes[key] = view.add(ref=_el_id(key), x=x, y=y, uuid=f"id-gs-v2-n-{key}")
    _connect(view, nodes, "v2")


def build_model() -> Any:
    """Return the getting-started model (not written)."""
    model = Model("pyArchimate for Archi – getting started", uuid="id-gs-model")
    for key, (archi_type, name) in ELEMENTS.items():
        model.add(concept_type=archi_type, name=name, uuid=_el_id(key))
    for key, rel_type, source, target in RELATIONSHIPS:
        model.add_relationship(rel_type=rel_type, source=_el_id(source), target=_el_id(target), uuid=f"id-gs-rel-{key}")
    _route_view(model)
    _layout_view(model)
    return model


def _fixed_folder_id(match: re.Match[str]) -> str:
    return f'<folder name="{match.group(1)}" id="id-gs-folder-{match.group(2)}" type="{match.group(2)}"'


def write_reproducible(model: Any, path: Path) -> None:
    """Write ``model`` so the bytes depend on the model only.

    The writer gives Archi's top folders random ids and stores a zip entry with the current
    time; replace both with fixed values.
    """
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "model.archimate"
        model.write(str(raw))
        with zipfile.ZipFile(raw) as archive:
            xml = archive.read("model.xml").decode("utf-8")
    xml = re.sub(r'<folder name="([^"]+)" id="[^"]+" type="([^"]+)"', _fixed_folder_id, xml)
    entry = zipfile.ZipInfo("model.xml", date_time=(2026, 1, 1, 0, 0, 0))
    entry.compress_type = zipfile.ZIP_DEFLATED
    entry.create_system = 3  # the zip header records the OS; fix it so Windows writes the same bytes
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(entry, xml)


def main() -> None:
    write_reproducible(build_model(), OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    main()
