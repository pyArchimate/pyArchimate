#!/usr/bin/env python
"""
Tutorial: Auto-Layout and Auto-Routing with pyArchimate
========================================================

This tutorial demonstrates the two independent layout functions introduced
in feature 013-layout-routing-refactor:

    auto_layout(view, config)  -- arrange nodes by ArchiMate layer on a coarse grid
    auto_route(view, config)   -- reroute connections as obstacle-avoiding orthogonal paths

Steps:
  1. Build a messy ArchiMate model with a view (nodes at chaotic positions)
  2. Export the messy view as SVG  → messy.svg
  3. Apply auto_layout             → export as svg  → after_layout.svg
  4. Apply auto_route              → export as svg  → after_routing.svg
  5. Save the final model          → tutorial_result.archimate  +  tutorial_result.xml
  6. Verify the routes             → validate_routing on the view, .svg, .archimate and .xml

Verifying routes (feature 018):
    validate_routing(target, config=..., anchor_model=...) checks that every connection is
    orthogonal and attaches to each node edge within [p, 1-p] of its length, where
    p = max(corner_clearance_pct, 0.05). anchor_model="orthogonal" checks the .archimate file
    the way Archi renders it (its default OrthogonalAnchor). The same check is available from the command line:
        poetry run python scripts/validate_routing.py examples/tutorial_result.archimate
"""

import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Make sure the src package is importable when running from the temp/ folder
# ---------------------------------------------------------------------------
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from pyArchimate import ArchiType, Model  # noqa: E402
from pyArchimate.view.layout import (  # noqa: E402
    LayoutConfig,
    RoutingConfig,
    auto_layout,
    auto_route,
    validate_routing,
)

HERE = Path(__file__).resolve().parent


# ===========================================================================
# STEP 1 — Build a messy model
# ===========================================================================

def build_messy_model() -> tuple:
    """Create an ArchiMate model with elements scattered across the canvas.

    The model covers the classic three-layer stack:
        Business  →  Application  →  Technology

    Positions are intentionally chaotic so the layout improvement is visible.

    Returns:
        (model, view)
    """
    model = Model("Auto-Layout Tutorial")
    model.desc = (
        "Demonstrates auto_layout and auto_route.\n"
        "Elements start at chaotic positions; both functions clean them up."
    )

    # ------------------------------------------------------------------
    # Business layer elements
    # ------------------------------------------------------------------
    customer    = model.add(ArchiType.BusinessActor,   "Customer")
    sales_team  = model.add(ArchiType.BusinessActor,   "Sales Team")
    order_proc  = model.add(ArchiType.BusinessProcess, "Order Processing")
    fulfilment  = model.add(ArchiType.BusinessProcess, "Fulfilment")
    invoice_svc = model.add(ArchiType.BusinessService, "Invoice Service")

    # ------------------------------------------------------------------
    # Application layer elements
    # ------------------------------------------------------------------
    crm         = model.add(ArchiType.ApplicationComponent, "CRM")
    order_mgr   = model.add(ArchiType.ApplicationComponent, "Order Manager")
    billing     = model.add(ArchiType.ApplicationComponent, "Billing Engine")
    order_api   = model.add(ArchiType.ApplicationService,   "Order API")
    payment_api = model.add(ArchiType.ApplicationService,   "Payment API")
    order_db    = model.add(ArchiType.DataObject,           "Order DB")

    # ------------------------------------------------------------------
    # Technology layer elements
    # ------------------------------------------------------------------
    app_server  = model.add(ArchiType.Node,              "App Server")
    db_server   = model.add(ArchiType.Node,              "DB Server")
    cache       = model.add(ArchiType.Node,              "Cache")
    db_svc      = model.add(ArchiType.TechnologyService, "Database Service")
    cache_svc   = model.add(ArchiType.TechnologyService, "Cache Service")

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    rels = [
        (customer,    order_proc,  "Association"),
        (sales_team,  order_proc,  "Association"),
        (order_proc,  fulfilment,  "Triggering"),
        (order_proc,  invoice_svc, "Serving"),
        (order_proc,  order_api,   "Serving"),
        (fulfilment,  order_mgr,   "Serving"),
        (invoice_svc, billing,     "Serving"),
        (order_api,   crm,         "Serving"),
        (order_api,   order_mgr,   "Serving"),
        (payment_api, billing,     "Serving"),
        (crm,         order_db,    "Association"),
        (order_mgr,   order_db,    "Association"),
        (billing,     order_db,    "Association"),
        (crm,         app_server,  "Serving"),
        (order_mgr,   app_server,  "Serving"),
        (order_db,    db_server,   "Association"),
        (app_server,  db_svc,      "Association"),
        (db_server,   db_svc,      "Realization"),
        (cache,       cache_svc,   "Realization"),
        (app_server,  cache_svc,   "Association"),
    ]
    for src, tgt, rel_type in rels:
        model.add_relationship(source=src, target=tgt, rel_type=rel_type)

    # ------------------------------------------------------------------
    # View — nodes placed at intentionally messy positions
    # ------------------------------------------------------------------
    view = model.add(ArchiType.View, "Tutorial View")
    view.desc = "Messy initial layout, cleaned up by auto_layout then auto_route."

    # (element, x, y, w, h)  — scattered positions, mixed sizes
    placements = [
        (customer,    520, 380, 120, 55),
        (sales_team,   80, 450, 120, 55),
        (order_proc,  300,  30, 120, 55),
        (fulfilment,  650, 200, 120, 55),
        (invoice_svc,  40, 150, 120, 55),

        (crm,         430, 290, 120, 55),
        (order_mgr,   160, 320, 120, 55),
        (billing,     580,  80, 120, 55),
        (order_api,   260, 490, 120, 55),
        (payment_api,  80,  60, 120, 55),
        (order_db,    700, 380, 120, 55),

        (app_server,  350, 180, 120, 55),
        (db_server,   540, 460, 120, 55),
        (cache,       140, 230, 120, 55),
        (db_svc,      680,  50, 120, 55),
        (cache_svc,   390, 510, 120, 55),
    ]

    node_by_elem = {}
    for elem, x, y, w, h in placements:
        node = view.add(elem, x=x, y=y, w=w, h=h)
        node_by_elem[elem.uuid] = node

    # Add connections for all relationships whose both endpoints are in the view
    for rel in model.relationships:
        src_node = node_by_elem.get(rel.source.uuid)
        tgt_node = node_by_elem.get(rel.target.uuid)
        if src_node and tgt_node:
            view.add_connection(ref=rel, source=src_node, target=tgt_node)

    print(f"[model]  {len(model.elements)} elements, {len(model.relationships)} relationships")
    print(f"[view]   {len(view.nodes)} nodes, {len(view.conns)} connections")
    return model, view


# ===========================================================================
# STEP 2 — Export a view to SVG
# ===========================================================================

def export_svg(view, path: Path, label: str) -> None:
    """Export a view to SVG and print a summary line.

    Args:
        view:  pyArchimate View object
        path:  output SVG file path
        label: human label for console output
    """
    svg_str = view.to_svg(str(path))
    size_kb = path.stat().st_size / 1024
    print(f"[svg]    {label} → {path.name}  ({size_kb:.1f} KB, {len(svg_str)} chars)")


# ===========================================================================
# STEP 3 — Apply auto_layout
# ===========================================================================

def run_auto_layout(view) -> None:
    """Arrange nodes by ArchiMate layer on a coarse grid.

    auto_layout groups nodes by their ArchiMate layer and places them in
    ordered bands (Business → Application → Technology, top to bottom).
    Each node is snapped to a grid cell (default 240 px, updated in Phase 2B);
    collisions are resolved by advancing to the next free cell in row-major order.
    High-degree nodes (≥5 connections) are isolated to their own sub-row.

    Connection waypoints are NOT touched (SC-010).
    """
    config = LayoutConfig(
        algorithm="hierarchical",
        grid_size=60.0,        # tutorial choice (library default: 80); oversized nodes widen their track
        margin=40.0,            # canvas border
        layer_direction="vertical",  # Business on top
    )
    result = auto_layout(view, config)
    _print_result("auto_layout", result)


# ===========================================================================
# STEP 4 — Apply auto_route
# ===========================================================================

def run_auto_route(view) -> None:
    """Reroute connections as obstacle-avoiding orthogonal polylines.

    auto_route builds an obstacle map from all node bounding boxes, then
    routes each connection using obstacle-aware pathfinding:

    - Segments maintain 25px clearance zone around each node (FR-013).
    - Parallel collinear segments of different connections are displaced by
      at least min_segment_gap (default 20px, updated in Phase 2E).
    - Connection endpoints are spread across the middle portion of each node
      edge; corner zones (≥10 % of edge length, min 4 px) are avoided.
    - Multi-pass routing resolves node crossings and applies node displacement
      as last resort (when allow_node_move=True, default False for SC-010).
    - When no path exists, routing retries with node clearance relaxed to 0 and
      finally routes around all nodes; the result is always orthogonal and a
      warning is recorded (feature 018).
    - Routes start and end on the node border so Archi draws the same
      orthogonal stubs as the SVG export.

    Node positions are NOT touched (unless allow_node_move=True).
    """
    config = routing_config()
    # Note: default node_clearance=25 improves routing quality but requires larger
    # grid_size for dense layouts. This tutorial uses clearance=0 to route all
    # connections in the 16-node model.
    result = auto_route(view, config)
    _print_result("auto_route", result)


def routing_config() -> RoutingConfig:
    """Routing settings shared by Step 4 (auto_route) and Step 6 (validate_routing)."""
    return RoutingConfig(
        node_clearance=0,             # Dense tutorial → reduce from 25px default (FR-013)
        min_segment_gap=10.0,         # px gap between parallel segments (FR-015)
        corner_clearance_pct=0.20,    # 12 % of edge length as corner zone
        corner_clearance_min=10.0,     # never less than 5 px from corner
        max_node_displacement=10,
        allow_node_move=True,
        max_routing_passes=10,
    )


# ===========================================================================
# STEP 5 — Save model
# ===========================================================================

def save_model(model, base: Path) -> None:
    """Save the model in both Archi native (.archimate) and Open Exchange (.xml).

    model.write() auto-selects the writer from the file extension:
        .archimate  →  Archi ZIP format (archiWriter)
        .xml        →  Open Group Exchange XML (archimateWriter)
    """
    archimate_path = base.with_suffix(".archimate")
    xml_path       = base.with_suffix(".xml")

    model.write(str(archimate_path))
    model.write(str(xml_path))

    print(f"[save]   {archimate_path.name}  ({archimate_path.stat().st_size / 1024:.1f} KB)")
    print(f"[save]   {xml_path.name}  ({xml_path.stat().st_size / 1024:.1f} KB)")


# ===========================================================================
# STEP 6 — Verify the routes
# ===========================================================================

def verify_routes(view, base: Path, svg: Path) -> bool:
    """Validate the in-memory view and every saved output; return True when all pass.

    Model files store only bendpoints, so they are checked under both anchor models:
    "projection" (what the SVG shows) and "orthogonal" (what Archi renders by default).
    """
    config = routing_config()
    targets = [
        ("view", view, "projection"),
        (svg.name, svg, "projection"),
        (base.with_suffix(".archimate").name, base.with_suffix(".archimate"), "projection"),
        (base.with_suffix(".archimate").name, base.with_suffix(".archimate"), "orthogonal"),
        (base.with_suffix(".xml").name, base.with_suffix(".xml"), "projection"),
        (base.with_suffix(".xml").name, base.with_suffix(".xml"), "orthogonal"),
    ]
    all_ok = True
    for label, target, anchor_model in targets:
        report = validate_routing(target, config=config, anchor_model=anchor_model)
        status = "ok  " if report.ok else "FAIL"
        print(f"[verify] {status} {label:28s} {anchor_model:10s} {report.passed}/{len(report.connections)}")
        if not report.ok:
            print(report.format())
            all_ok = False
    return all_ok


# ===========================================================================
# Utility
# ===========================================================================

def _print_result(fn_name: str, result) -> None:
    """Print a one-line summary of a LayoutResult."""
    warn = f", {len(result.warnings)} warning(s)" if result.warnings else ""
    print(
        f"[{fn_name}]  success={result.success}"
        f"  nodes={result.elements_processed}"
        f"  conns={result.connections_processed}"
        f"  {result.layout_time_ms:.1f} ms{warn}"
    )
    for w in result.warnings:
        print(f"          ⚠  {w}")


# ===========================================================================
# Main
# ===========================================================================

def main() -> None:
    print("=" * 62)
    print("  pyArchimate — auto_layout + auto_route tutorial")
    print("=" * 62)

    # 1. Build messy model
    print("\n── Step 1: build messy model ──────────────────────────────")
    model, view = build_messy_model()

    # 2. Export the initial messy SVG
    print("\n── Step 2: export messy view ──────────────────────────────")
    export_svg(view, HERE / "tutorial_01_messy.svg", "messy")

    # 3. Auto-layout (node arrangement only)
    print("\n── Step 3: apply auto_layout ──────────────────────────────")
    run_auto_layout(view)
    export_svg(view, HERE / "tutorial_02_after_layout.svg", "after layout")

    # 4. Auto-route (connection routing only)
    print("\n── Step 4: apply auto_route ───────────────────────────────")
    run_auto_route(view)
    export_svg(view, HERE / "tutorial_03_after_routing.svg", "after routing")

    # 5. Save model
    print("\n── Step 5: save model ─────────────────────────────────────")
    save_model(model, HERE / "tutorial_result")

    # 6. Verify routes in memory and in every output file
    print("\n── Step 6: verify routes ──────────────────────────────────")
    if not verify_routes(view, HERE / "tutorial_result", HERE / "tutorial_03_after_routing.svg"):
        raise SystemExit("route verification failed")

    print("\n── Done ───────────────────────────────────────────────────")
    print("Output files in", HERE)
    for f in sorted(HERE.glob("tutorial_*")):
        print(f"  {f.name}")


if __name__ == "__main__":
    main()
