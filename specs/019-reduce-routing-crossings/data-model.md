# Data Model: Reduce Connection Crossings (019)

All entities are in-memory, immutable (frozen dataclasses) unless noted. Coordinates are absolute view pixels (`Point`, `Rectangle` from `view/layout/utils/geometry.py`).

## EdgeFan (internal, `routing/edge_fans.py`)

| Field | Type | Notes |
|---|---|---|
| `node_id` | `str` | node uuid |
| `edge` | `Literal["left","right","top","bottom"]` | from `_exit_edge` / `_terminal_edge` |
| `members` | `tuple[FanMember, ...]` | ≥ 2 to be processed |

**FanMember**: `route_index: int`, `end: Literal[0, -1]` (source or target end), `anchor: Point`, `turn: Literal[-1, 0, 1]` (toward low end of edge, straight, toward high end), `turn_depth: float` (stub length before first turn), `corridor_coord: float | None` (normal coordinate of the next parallel segment).

Rules:
- Target order = all `turn=-1` (depth ascending from low end), then `turn=0`, then `turn=+1` (depth descending toward high end). Ties → `route_index`.
- Anchor position multiset and first-turn coordinate multiset are preserved (permutation only).

## CrossingRecord (public, `routing/crossings.py`)

| Field | Type | Notes |
|---|---|---|
| `conn_a`, `conn_b` | `str` | connection ids, `conn_a < conn_b` |
| `points` | `tuple[tuple[float, float], ...]` | distinct crossing points, rounded 0.1 px, sorted |
| `kind` | `Literal["single","double","near_edge"]` | `double` if ≥ 2 points; `near_edge` if a single point lies in first/last two segments of both at a shared node; a double pair may also have near-edge points (counted in both) |
| `avoidable` | `bool \| None` | enclosed-loop rule; `None` for `single` (not classified) |

## CrossingSummary (public, on `RoutingReport.crossings`)

| Field | Type |
|---|---|
| `total` | `int` — distinct crossing points over all pairs |
| `straight_line_reference` | `int` |
| `excess` | `int` — `total − straight_line_reference` (may be negative) |
| `double_pairs`, `double_pairs_avoidable` | `int` |
| `near_edge`, `near_edge_avoidable` | `int` |
| `records` | `tuple[CrossingRecord, ...]` — only `double` and `near_edge` records (singles are counted, not listed) |

Informational only: never turns `RoutingReport.ok` False (FR-008).

## RouteSnapshot (internal, guard reference)

`routes: tuple[tuple[Point, ...], ...]`, `lengths: tuple[float, ...]`, `bends: tuple[int, ...]` — taken once when crossing reduction starts. Used by `CrossingGuard` for FR-007 budgets.

## CrossingGuard (internal)

Holds `snapshot`, `RectGrid` of obstacles, end rects, `RoutingConfig`. Method `accept(routes, changed: dict[int, list[Point]]) -> bool` applies R-5 checks; caller commits only on True.

## RoutingConfig (extended, public)

| New field | Type | Default | Validation |
|---|---|---|---|
| `reduce_crossings` | `bool` | `True` | none |

## Lifecycle of a route during `auto_route` (with `reduce_crossings=True`)

```
anchors ordered (R-2) → A* route → conflict passes → post-process/cleanup
  → displace_collinear → separate_terminal_runs
  → [snapshot taken] → resolve_double_crossings (generalized, R-4, guarded)
  → untangle_edge_fans (R-3, guarded) → _finalize_route → _reroute_defective → bendpoints
```
With `reduce_crossings=False`: identical to 018 (no ordering key, 018 double-crossing resolution, no fan stage).
