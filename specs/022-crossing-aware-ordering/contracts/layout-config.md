# Contract: LayoutConfig ordering settings and auto_layout behaviour

```python
from pyArchimate.view.layout import LayoutConfig, apply_layout, auto_layout

LayoutConfig()                                   # crossing_ordering=True, ordering_passes=8
LayoutConfig(crossing_ordering=False)            # today's layout, bit for bit
LayoutConfig(ordering_passes=3)                  # fewer passes, faster on huge views
LayoutConfig(ordering_passes=0)                  # ValueError: ordering_passes must be an integer from 1 to 50
LayoutConfig(crossing_ordering="yes")            # ValueError: crossing_ordering must be True or False
```

Guarantees of `auto_layout(view, config)` / `apply_layout(view, config)`:

1. Bands stay in ArchiMate layer order; a node never changes band.
2. Only `x`, `y` of active (non-excluded) top-level nodes change; `w`, `h` never.
3. The straight-line crossing count of the result is never higher than with the input order.
4. Same view + same config → same positions.
5. `crossing_ordering=False` → positions identical to develop `c080dc2`.
6. `LayoutResult` fields unchanged (no new field).

`assign_grid_cells(nodes, layer_direction, max_cols=8, node_degrees=None, high_degree_threshold=5, edges=None, passes=0)`: the two new keyword parameters default to today's behaviour.
