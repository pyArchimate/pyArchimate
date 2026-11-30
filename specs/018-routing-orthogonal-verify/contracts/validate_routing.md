# Contract: `validate_routing`

Exported from `pyArchimate.view.layout` (next to `auto_layout` and `auto_route`).

```python
def validate_routing(
    target: View | str | os.PathLike,          # View, or a path to .archimate / .xml / .svg
    *,
    view_name: str | None = None,              # pick a view in a model file; default = all views
    anchor_model: Literal["projection", "orthogonal", "chopbox"] = "projection",  # orthogonal = Archi default
    config: RoutingConfig | None = None,       # source of corner_clearance_pct; default RoutingConfig()
    edge_range: tuple[float, float] | None = None,  # override; default derived (see below)
    ortho_tol: float = 0.5,                    # px
    edge_tol: float = 1.0,                     # px
    marker_len: float = 8.0,                   # px, SVG only
) -> RoutingReport: ...
```

Behaviour:
- Edge range: when `edge_range is None`, `p = max(config.corner_clearance_pct, MIN_EDGE_FRACTION)` with `MIN_EDGE_FRACTION = 0.05`, and the range is `[p, 1 - p]`, ends included. An explicit `edge_range` is clamped to `[0.05, 0.95]`, so it can never be wider than that.
- Never mutates its input.
- Raises `ValueError` for an unsupported extension, with the message `"validate_routing: unsupported file type '.png' (expected .archimate, .xml or .svg)"`.
- Raises `ValueError` when `edge_range` is not `0 <= lo < hi <= 1`.
- A connection with 0 bendpoints is checked as a straight centre-to-centre line, which is `diagonal` unless it is axis-aligned.
- Connections whose source or target is a connection or a junction get no `edge_fraction` checks. They are still checked for `diagonal`.

CLI (dev script): `poetry run python scripts/validate_routing.py <file> [--anchor-model {projection,orthogonal,chopbox}] [--corner-clearance-pct 0.20] [--range LO HI]`. It exits with `0` when every connection passes, `1` when there are violations, and `2` on a usage error.

`auto_route` additions:
- `RoutingConfig.strict_invariants: bool = False`. When True, `auto_route` asserts orthogonality after every post-processing stage and raises `RoutingInvariantError` naming the stage.
- `LayoutResult.warnings` keeps the `skipped connection` text, now followed by `"; orthogonal fallback applied"`.

Violations (feature 018, updated): `diagonal`, `edge_fraction`, `off_edge`, `bendpoint_inside_node`, `inconsistent_bendpoint`, `uturn` (doubling back on a line), `self_crossing` (a route crossing itself), and `hairpin` (two opposite legs joined by a segment shorter than `RoutingConfig.min_segment_gap`). All are evaluated on the route as drawn, line ends included.
