# Data Model: Run pyArchimate Auto-Layout and Auto-Routing from Archi Scripts

**Feature**: 021-jarchi-layout-bridge | **Date**: 2026-12-06

All entities are JSON documents exchanged between the Archi script and
`python -m pyArchimate.bridge`. In Python they are frozen dataclasses in
`pyArchimate.bridge.protocol`, with `from_dict` validation and a `to_dict` method.
The normative wire format is in `contracts/bridge-protocol.schema.json`.

## BridgeRequest

| Field | Type | Rules |
|---|---|---|
| `protocol` | int | Required. Must equal `PROTOCOL_VERSION` (1). Otherwise the error code is `PROTOCOL_MISMATCH`. |
| `operation` | `"route"` \| `"layout"` | Required. |
| `settings` | Settings | Optional. Defaults apply per field. |
| `views` | list[ViewDescription] | Required, ≥ 1 item. View ids must be unique. |
| `client` | object | Optional, free-form (`script`, `jarchi`, `archi` versions); logged and not interpreted. |

## Settings

| Field | Type | Default | Rules | Maps to |
|---|---|---|---|---|
| `spacing` | number | 50 | > 0 | `LayoutConfig.spacing`. Accepted for compatibility but **not used** by `apply_layout` (research R-12): when sent, every view result gets a warning pointing to `grid_size` |
| `layer_direction` | `"vertical"` \| `"horizontal"` | `"vertical"` | enum | `LayoutConfig.layer_direction` |
| `grid_size` | number | 80 | > 0 | `LayoutConfig.grid_size`: the layout grid, which sets the space between nodes |
| `margin` | number | 20 | ≥ 0 | `LayoutConfig.margin` |
| `default_size` | `{width, height}` ints | `{120, 55}` | both > 0 | Size used for nodes whose `width`/`height` is `-1` (Archi's default figure size from the user's preferences, research R-3) |
| `routing` | object | `{}` | Keys limited to `node_clearance`, `min_segment_gap`, `min_turn_segment`, `reduce_crossings`, `crossing_penalty` | `RoutingConfig` fields of the same name |

- Unknown keys are rejected with `INVALID_SETTING` naming the key (spec Story 4, scenario 2).
- Values are validated by constructing `LayoutConfig` / `RoutingConfig`. Their `ValueError`
  message is passed through.

## ViewDescription

| Field | Type | Rules |
|---|---|---|
| `id` | string | Required; the Archi view id. |
| `name` | string | Used only in messages. |
| `nodes` | list[NodeDescription] | Parents appear before their children. A node whose `parent` is unknown → view error `INVALID_VIEW`. |
| `connections` | list[ConnectionDescription] | May be empty. |

**Ordering rules (research R-11)**: layout and routing results depend on order, so the
request must keep Archi's document order.

- `nodes`: depth-first pre-order of the view's children (a parent, then its children
  recursively, then the next sibling).
- `connections`: for each node in that same pre-order, its source connections in order.
  Connections whose source is a connection may be sent anywhere; the bridge does not route
  them.

## NodeDescription

| Field | Type | Rules |
|---|---|---|
| `id` | string | Required, unique in the view. |
| `kind` | `"element"` \| `"group"` \| `"note"` \| `"reference"` | Maps to the pyArchimate `node_type` values `Element`, `Container`, `Label`, `Model`. |
| `element_id` | string \| null | Required for `element`. |
| `element_type` | string \| null | ArchiMate type as jArchi names it (`business-actor`, …). Required for `element`. Converted to `ArchiType`; unknown type → `INVALID_VIEW`. |
| `name` | string | Optional. |
| `parent` | string \| null | Id of the parent node; `null` = the view. |
| `bounds` | `{x, y, width, height}` ints | Archi values: **relative to the parent**; `width`/`height` may be `-1`, replaced by `settings.default_size`. |

## ConnectionDescription

| Field | Type | Rules |
|---|---|---|
| `id` | string | Required, unique in the view. |
| `source`, `target` | string | Ids of the end objects; either may be a connection id. |
| `relationship_id` | string \| null | `null` for note/group connectors. |
| `relationship_type` | string \| null | jArchi type name (`serving-relationship`, …). |
| `bendpoints` | list[{startX, startY, endX, endY}] | Current Archi relative bendpoints (used only for "unchanged" checks). |

## BridgeResponse

| Field | Type | Rules |
|---|---|---|
| `protocol` | int | Always `PROTOCOL_VERSION`. |
| `pyarchimate_version` | string | `pyArchimate.__version__`. |
| `operation` | string | Echo of the request. |
| `status` | `"ok"` \| `"error"` | `"error"` only for request-level failures (bad JSON, protocol, settings). In that case `views` is empty. |
| `error` | Error \| null | `{code, message, details?}`. |
| `views` | list[ViewResult] | One per requested view, in request order. |

## ViewResult

| Field | Type | Rules |
|---|---|---|
| `id` | string | The view id. |
| `status` | `"updated"` \| `"unchanged"` \| `"skipped"` \| `"failed"` | See the state transitions below. |
| `reason` | string \| null | Required for `skipped` and `failed`. |
| `nodes` | list[{id, bounds}] | `layout` only: nodes whose bounds changed, with **parent-relative**, explicit `x, y, width, height`. Always empty for `route` (FR-005). |
| `connections` | list[{id, bendpoints}] | Connections whose path changed. `bendpoints` are Archi relative offsets, in order, ready for `addRelativeBendpoint`. |
| `skipped_connections` | list[{id, reason}] | Connections the bridge did not route (connector without relationship, connection-to-connection). |
| `warnings` | list[string] | From `LayoutResult.warnings` (fallback routes, etc.). |
| `metrics` | object | `elements_processed`, `connections_processed`, `layout_time_ms`, `crossings`; for a `failed` view, `error_code` (`INVALID_VIEW` or `LAYOUT_FAILED`). |

## Error codes

| Code | Level | Meaning |
|---|---|---|
| `BAD_REQUEST` | request | Not JSON, or a required field is missing. |
| `PROTOCOL_MISMATCH` | request | Unsupported `protocol`. `details` holds `supported`. |
| `INVALID_SETTING` | request | Unknown or invalid setting. `details` holds `setting`. |
| `INVALID_VIEW` | view | Inconsistent view description (unknown parent, unknown type, duplicate id). |
| `LAYOUT_FAILED` | view | `LayoutResult.success` is false, or an exception was raised. |
| `INTERNAL` | request | Unexpected exception. The traceback goes to stderr only. |

## State transitions (one view in one run)

```text
received ──validate──▶ invalid ──▶ failed (INVALID_VIEW)
   │
   └─▶ valid ──no nodes / (route ∧ no routable connection)──▶ skipped
          │
          └─▶ computed ──LayoutResult.success = false / exception──▶ failed (LAYOUT_FAILED)
                 │
                 ├─▶ no bounds or bendpoint differs from input ──▶ unchanged
                 └─▶ ≥ 1 difference ──▶ updated
```

**Script side**: only `updated` views are touched. The script applies a view's changes only
after it has checked that every id in the result exists in that view (FR-009). Otherwise
the view is reported as `failed` with the reason "result does not match view".

## Run report (script side, displayed only)

One line per view: `<view name>: updated (n nodes, m connections) | unchanged | skipped –
<reason> | failed – <reason>`. The warnings and the temp-file location follow when
`KEEP_TEMP_FILES` is set.
