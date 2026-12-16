# pyArchimate package

[![License](https://img.shields.io/badge/license-GPL--3.0-blue.svg)](LICENSE)
[![Python Version](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![PyPI](https://img.shields.io/pypi/v/pyArchimate.svg)](https://pypi.org/project/pyArchimate/)
[![codecov](https://codecov.io/gh/pyArchimate/pyArchimate/graph/badge.svg?token=H7728VH5TG)](https://codecov.io/gh/pyArchimate/pyArchimate)
[![test](https://github.com/pyArchimate/pyArchimate/actions/workflows/ci.yml/badge.svg)](https://github.com/pyArchimate/pyArchimate/actions/workflows/ci.yml)
[![Release](https://github.com/pyArchimate/pyArchimate/actions/workflows/release.yml/badge.svg?branch=v2.6.4)](https://github.com/pyArchimate/pyArchimate/actions/workflows/release.yml)

[![Quality Gate](https://sonarcloud.io/api/project_badges/measure?project=pyArchimate_pyArchimate&metric=alert_status)](https://sonarcloud.io/project/overview?id=pyArchimate_pyArchimate)
[![Bugs](https://sonarcloud.io/api/project_badges/measure?project=pyArchimate_pyArchimate&metric=bugs)](https://sonarcloud.io/project/overview?id=pyArchimate_pyArchimate)
[![Security Rating](https://sonarcloud.io/api/project_badges/measure?project=pyArchimate_pyArchimate&metric=security_rating)](https://sonarcloud.io/project/overview?id=pyArchimate_pyArchimate)
[![Maintainability](https://sonarcloud.io/api/project_badges/measure?project=pyArchimate_pyArchimate&metric=sqale_rating)](https://sonarcloud.io/project/overview?id=pyArchimate_pyArchimate)
[![Docs](https://img.shields.io/readthedocs/pyarchimate/master)](https://pyarchimate.readthedocs.io)

Documentation: [readthedocs.org](https://pyarchimate.readthedocs.io)

pyArchimate is a Python library for programmatically reading, writing, and manipulating [Open Group ArchiMate](https://www.opengroup.org/xsd/archimate/) enterprise architecture models. It has no GUI — it is purely a file I/O and object model library designed for batch and scripting use.

## Core concepts

| Object | What it represents |
|---|---|
| `Model` | Top-level container for everything |
| `Element` | An architectural concept (business process, application, server, capability…) |
| `Relationship` | A typed link between two elements (Association, Realization, Composition, Flow…) |
| `View` | A diagram — a named subset of elements/relationships laid out visually |
| `Node` | The visual box representing an element inside a view |
| `Connection` | The visual arrow representing a relationship inside a view |

Elements span the full ArchiMate 3 layer stack: **Strategy, Motivation, Business, Application, Technology, Physical, and Implementation**.

## Supported formats

| Format | Read | Write |
|---|---|---|
| ArchiMate Open Exchange XML | yes | yes |
| Archi tool format (.archimate) | yes | yes |
| CSV | — | yes |

## Key operations

- **Read / Write / Merge** — load one or more files and save to any supported format
- **Create & modify** — add elements, relationships, and views via the API without touching a file
- **Filter** — extract subsets of elements, relationships, or views by custom predicates
- **Style** — set colours, coordinates, dimensions, and text layout on nodes
- **Validate** — check for broken references and invalid connections
- **Auto-Layout and Auto-Route** — place view elements on a layer-ordered grid and route connections orthogonally, then verify the routes (standalone force-directed and hierarchical layout classes also available)
- **Auto-Format** — standardize element sizes, fonts, and alignment per ArchiMate conventions
- **SVG Export** — render views as self-contained SVG with ArchiMate symbols and standard colors

## Auto-Layout, Auto-Route and Auto-Format

### Quick Start

```python
from pyArchimate import Model
from pyArchimate.view.layout import apply_format, apply_layout, validate_routing

# Load a model and pick a view
model = Model("demo")
model.read("architecture.archimate")
view = model.views[0]

# Lay out on the layer-ordered grid, then route connections orthogonally
result = apply_layout(view)

# Check every route (orthogonal, attached inside the edge range, Archi-faithful)
report = validate_routing(view)

# Or apply formatting only (without repositioning)
apply_format(view)

# Export as SVG and save the model
view.to_svg(filepath="diagram.svg")
model.write("laid_out.archimate")
```

### Features

- **Grid layout in ArchiMate layer order**: `auto_layout` places nodes on a coarse grid, Business → Application → Technology, and orders the nodes inside each layer so fewer connections cross (`crossing_ordering`)
- **Orthogonal connection routing**: `auto_route` draws obstacle-avoiding routes, spreads connection ends along node edges, reduces crossings, and keeps routes Archi-faithful; `validate_routing` checks them
- **Standalone layout classes**: force-directed and hierarchical layouts in `pyArchimate.view.layout.algorithms`, called directly (`apply_layout` always uses the grid layout)
- **SVG export**: Self-contained SVG with all 30+ ArchiMate element types and standard colors
- **Undo/rollback**: Revert layout changes with `undo_layout(view)`
- **Configuration**: `LayoutConfig` (grid size, layer direction, exclusions) and `RoutingConfig` (clearance, gaps, crossing reduction)

### Performance

| Operation | Typical time |
|-----------|--------------|
| `auto_route`, tutorial view (16 nodes) | < 200 ms |
| `auto_route`, 500 nodes / 1 000 connections | about 17 s |
| Hierarchical algorithm class, 500 elements | < 1 s |
| Force-directed algorithm class, 500 elements | < 5 s |

### Learn More

- [Layout and routing user guide](docs/features/layout.rst) — configuration, standalone layout classes, verifying routes
- [Tutorial](docs/tutorial/tutorial.md) — auto-layout and routing walkthrough
- **Use from Archi (jArchi)**: run auto-layout and auto-route on the views open in Archi,
  without writing Python: [getting started](docs/guides/jarchi-getting-started.rst),
  [guide](docs/guides/jarchi.rst), scripts in [`scripts/jarchi/`](scripts/jarchi/)

## Limitations

- No GUI, no diagram renderer
- Not designed for interactive or real-time use — batch/scripting oriented

## Documentation

- [AI.md](AI.md) — machine-readable reference for AI-assisted tooling and developer onboarding
- [Tutorial](docs/tutorial/tutorial.md) — step-by-step guide for new users with runnable code examples

## ArchiMate v3.x Compliance

pyArchimate now supports ArchiMate 3.x specification compliance with the following features:

### Supported Features

- ✅ **BusinessInteraction elements**: Full support for creating, importing, and exporting BusinessInteraction elements
- ✅ **Influence strength metadata**: Complete round-trip preservation of influence relationship strength (both `.archimate` and OpenGroup formats)
- ✅ **Relationship documentation**: Full preservation of relationship documentation/description text during import and export

### Known Gaps

See [Gap Analysis Documentation](specs/006-archi-tool-compliance/ArchiToolGap.md) for detailed analysis of specification alignment and areas for future enhancement (P2/P3).

## Metamodel

![](docs/metaModel.png)
