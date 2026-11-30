# Data Model: Routing Validation (018)

All entities are frozen dataclasses in `src/pyArchimate/view/layout/routing/validation.py`.

## EdgeHit
| Field | Type | Notes |
|---|---|---|
| `node_name` | `str` | display name, or uuid if the name is missing |
| `edge` | `Literal["left","right","top","bottom"]` | |
| `fraction` | `float` | 0 at the top or left corner, 1 at the bottom or right corner |

Validation: `fraction` must be in `[lo, hi]`, derived as `[p, 1-p]` with `p = max(corner_clearance_pct, 0.05)`, so it is never wider than `[0.05, 0.95]`.

## Violation
| Field | Type | Notes |
|---|---|---|
| `kind` | `Literal["diagonal","edge_fraction","off_edge","bendpoint_inside_node","unroutable","inconsistent_bendpoint","uturn","self_crossing","hairpin"]` | |
| `segment_index` | `int \| None` | for `diagonal` |
| `role` | `Literal["start","end"] \| None` | for endpoint checks |
| `detail` | `str` | readable message, coordinates rounded to 0.1 px |

## ConnectionReport
| Field | Type | Notes |
|---|---|---|
| `conn_id` | `str` | |
| `source` / `target` | `str` | node names |
| `points` | `tuple[Point, ...]` | absolute, endpoints included |
| `start` / `end` | `EdgeHit \| None` | |
| `violations` | `tuple[Violation, ...]` | |
| `ok` | `bool` (property) | True when `violations` is empty |

## RoutingReport
| Field | Type | Notes |
|---|---|---|
| `source_kind` | `Literal["view","archimate","xml","svg"]` | |
| `anchor_model` | `Literal["projection","orthogonal","chopbox"]` | |
| `connections` | `tuple[ConnectionReport, ...]` | |
| `passed` / `failed` | `int` (properties) | |
| `ok` | `bool` | True when `failed == 0` |
| `format()` | `-> str` | per-connection table in the same layout as the scratch verifier output |

No state transitions: reports are immutable snapshots.
