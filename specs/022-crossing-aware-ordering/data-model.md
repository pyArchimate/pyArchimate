# Data Model: Crossing-Aware Node Ordering (022)

No file format change. Three in-memory entities change; one is new.

## LayoutConfig (`view/layout/core.py`) — changed

| Field | Type | Default | Validation (`__post_init__`) |
|---|---|---|---|
| `crossing_ordering` | `bool` | `True` | must be a `bool`, else `ValueError("crossing_ordering must be True or False")` |
| `ordering_passes` | `int` | `8` | `int`, not `bool`, `1 <= n <= 50`, else `ValueError("ordering_passes must be an integer from 1 to 50")` |

All other fields unchanged. `crossing_ordering=False` → `auto_layout` output identical to develop `c080dc2` (FR-006).

## Band order (`view/layout/ordering.py`) — new, internal

Not public API. One run per `assign_grid_cells` call with `passes > 0` and at least one edge.

- **Input**: nodes grouped into bands (ArchiMate layer priority, ascending), edges `(source_id, target_id)` between active nodes (self-loops and edges to unknown ids dropped), `layer_direction`, `max_cols`, degrees, threshold, `passes`.
- **Candidate**: a full order (concatenation of band orders) → placement via the unchanged band fillers → cells `{id: (col, row)}`.
- **Score**: straight-line crossings between cell centres, pairs sharing a node skipped.
- **Lifecycle**: candidate 0 = input order → sweep 1..n (top-down on odd sweeps, bottom-up on even ones; each band in turn reordered by the barycenter of its neighbours, own band included, from the positions left by the bands before it; wrap transform) → stop early when the score is 0 or a sweep changes nothing → return the cells of the lowest score; ties keep the earliest candidate. Deterministic: stable sorts, ids as tie-break, no randomness, no dict-order dependence beyond input order.

## CrossingSummary (`view/layout/routing/crossings.py`) — changed

Three fields appended after `records`, with defaults (positional construction unchanged):

| Field | Type | Default | Meaning |
|---|---|---|---|
| `bends` | `int` | `0` | direction changes summed over the view's connections (zero-length segments ignored) |
| `length` | `float` | `0.0` | Manhattan length of all resolved routes, px |
| `overlaps` | `int` | `0` | segment pairs of different connections on the same line sharing a positive length |

`format()` adds ` | bends=B length=L overlaps=O` (length rounded to whole px). Sums across views in `_sum_summaries`. Informational only: never affects `ok`, `passed`, `failed` (FR-014).

## Bridge Settings (`bridge/protocol.py`) — changed

| Key | JSON type | Default | Maps to |
|---|---|---|---|
| `crossing_ordering` | boolean | `true` | `LayoutConfig.crossing_ordering` |

Non-boolean → `INVALID_SETTING` "Invalid setting crossing_ordering: must be true or false". Protocol version stays `1`.
