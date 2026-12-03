# Contract: Crossing Reduction & Crossing Metrics (019)

Public surface of `pyArchimate.view.layout`. Additive only: every 018 signature is unchanged (see `specs/018-routing-orthogonal-verify/contracts/validate_routing.md`).

## 1. `RoutingConfig.reduce_crossings`

```python
@dataclass
class RoutingConfig:
    ...
    reduce_crossings: bool = True
```

- `True` (default): edge fans are ordered, double crossings untangled (generalized), edge fans untangled after routing. Every change obeys FR-007 / FR-009 / FR-009a.
- `False`: `auto_route` output is bit-identical to develop `78bc9c1` for the same view and other settings (FR-012, SC-009).
- Deterministic in both modes (FR-010).

## 2. `RoutingReport.crossings`

```python
@dataclass(frozen=True)
class RoutingReport:
    source_kind: ...
    anchor_model: ...
    connections: tuple[ConnectionReport, ...]
    crossings: CrossingSummary | None = None   # NEW, last field, default keeps old constructors valid
```

`validate_routing(...)` always fills `crossings` (View, `.archimate`, `.xml`, `.svg`), computed from the same resolved points as the per-connection checks (so it follows `anchor_model`). It is informational: `ok`, `passed`, `failed` ignore it.

`RoutingReport.format()` appends one line:

```
  crossings: total=14 straight-line=2 excess=12 | double pairs=0 (avoidable 0) | near-edge=0 (avoidable 0)
```

## 3. `CrossingSummary` / `CrossingRecord`

Exported from `pyArchimate.view.layout` (added to `__all__`). Fields as in `data-model.md`. Invariants:

- `excess == total - straight_line_reference`
- `0 <= double_pairs_avoidable <= double_pairs`, `0 <= near_edge_avoidable <= near_edge`
- Records sorted by `(conn_a, conn_b)`; crossing points sorted; stable across runs.

## 4. `crossing_summary(target, *, view_name=None, anchor_model="projection") -> CrossingSummary`

Convenience wrapper: `validate_routing(target, ...).crossings`. Same inputs and errors as `validate_routing`.

## Errors

No new exceptions. Unsupported input → existing `ValueError` from `validate_routing`.

## Compatibility

- `segment_separation.count_crossings` stays (delegates to `routing/crossings.py`).
- No file-format change; `.archimate` / `.xml` output differs only in bendpoint values.
