# Contract: LayoutConfig deprecated options and apply_layout result

**Feature**: 020-deprecate-layout-options | **Module**: `pyArchimate.view.layout`

## `LayoutConfig(..., algorithm=None, routing_style=None, ...)`

```python
from pyArchimate.view.layout import LayoutConfig

LayoutConfig()                                  # no warning; .algorithm is None, .routing_style is None
LayoutConfig(algorithm="hierarchical")          # 1 DeprecationWarning; .algorithm == "hierarchical"
LayoutConfig(algorithm="force_directed")        # 1 DeprecationWarning (explicit old default still warns)
LayoutConfig(routing_style="orthogonal")        # 1 DeprecationWarning
LayoutConfig(algorithm="hierarchical",
             routing_style="mixed_45")          # 2 DeprecationWarnings: algorithm, then routing_style
LayoutConfig(algorithm="spring")                # ValueError("Unknown algorithm: spring"), no warning
LayoutConfig(routing_style="diagonal")          # ValueError("Invalid routing_style: diagonal (must be 'orthogonal' or 'mixed_45')")
```

| Guarantee | Requirement |
|---|---|
| Category is `DeprecationWarning` | FR-001, FR-002 |
| Message starts with `LayoutConfig.algorithm is deprecated` / `LayoutConfig.routing_style is deprecated`, states the option is ignored, names `3.0.0` and the replacement | FR-003, SC-005 |
| `warning.filename` / `lineno` point at the caller's `LayoutConfig(...)` line | FR-004 |
| No warning when neither option is passed, or when passed as `None` | FR-005 |
| Invalid values raise the existing `ValueError`, before any warning | FR-006 |
| `dataclasses.replace(cfg, spacing=…)` warns only if `cfg` had an option set | spec edge case |

## `apply_layout(view, config=None) -> LayoutResult`

| Field | Value | Requirement |
|---|---|---|
| node positions, bendpoints | identical to 2.3.0 for every combination of the deprecated options | FR-007 |
| `algorithm_used` | `"auto_layout"` on every path | FR-008 |
| `quality_metrics["routing_style"]` | `"orthogonal"` | FR-009 |

## Standalone layouts (unchanged)

```python
from pyArchimate.view.layout import LayoutConfig
from pyArchimate.view.layout.algorithms import get_algorithm

result = get_algorithm("hierarchical")().apply(view, LayoutConfig(spacing=100))
# no DeprecationWarning; result.algorithm_used == "hierarchical"; connections are not routed
```

FR-010: `ForceDirectedLayout` and `HierarchicalLayout` keep their signatures and output and
emit no deprecation warning.

## Test-suite filter

`pyproject.toml` `[tool.pytest.ini_options] filterwarnings` turns this warning into an error:

```toml
filterwarnings = [
    "error:LayoutConfig\\.(algorithm|routing_style) is deprecated:DeprecationWarning",
]
```

Tests that check the warning wrap the call in `pytest.warns(DeprecationWarning, match=…)`.
