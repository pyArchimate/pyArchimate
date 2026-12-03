# Data Model: Deprecate the Layout Algorithm and Routing Style Options

**Feature**: 020-deprecate-layout-options | **Date**: 2026-12-03

## LayoutConfig (changed)

`src/pyArchimate/view/layout/core.py`. Only the two deprecated fields change; every other
field, default and validation rule is unchanged.

| Field | Before | After | Validation | Effect |
|---|---|---|---|---|
| `algorithm` | `str = "force_directed"` | `str \| None = None` | when not `None`: must be `"force_directed"` or `"hierarchical"`, else `ValueError("Unknown algorithm: …")` | none; `None` = not set |
| `routing_style` | `str = "orthogonal"` | `str \| None = None` | when not `None`: must be `"orthogonal"` or `"mixed_45"`, else `ValueError("Invalid routing_style: … (must be 'orthogonal' or 'mixed_45')")` | none; `None` = not set |

### Construction rules

1. Validation of all fields runs as today; an invalid deprecated value raises before any
   warning.
2. For each deprecated field whose value is not `None`, emit one `DeprecationWarning`
   attributed to the caller (research Decision 2). Order: `algorithm`, then `routing_style`.
3. No field is rewritten; the instance keeps the values it was given.

### States

A deprecated field has two states, fixed at construction:

| State | Value | Warning at construction |
|---|---|---|
| not set | `None` | none |
| set | a valid string | one `DeprecationWarning` |

`dataclasses.replace` re-runs construction with the current values, so a copy warns again
only if the original had the option set.

## LayoutResult from `apply_layout` (changed values only)

`src/pyArchimate/view/layout/__init__.py`, function `apply_layout`.

| Field | Before | After |
|---|---|---|
| `algorithm_used` | `config.algorithm` (echo of the request) | `"auto_layout"` on every path (success, nodes without geometry, exception) |
| `quality_metrics["routing_style"]` | `config.routing_style` | `"orthogonal"` (constant; key kept until 3.0.0) |

All other result fields are unchanged. `auto_layout`, `auto_route`, `apply_format` and
`undo_layout` results are unchanged.

## Unchanged entities

- `RoutingConfig`, `NodeMove`, `RoutingInvariantError`.
- `ForceDirectedLayout`, `HierarchicalLayout`: accept a `LayoutConfig`, read neither
  deprecated field, report their own `algorithm_used`.

## Removal in 3.0.0 (for reference, not part of this feature)

Delete both fields, their validation and warnings, and the `routing_style` key of
`apply_layout`'s `quality_metrics`.
