# Quickstart: Crossing Reduction (019)

## Use

```python
from pyArchimate import Model
from pyArchimate.view.layout import RoutingConfig, auto_route, validate_routing

model = Model("demo"); model.read("examples/ecommerce.archimate")
view = list(model.views)[2]

auto_route(view, RoutingConfig())                       # crossing reduction on (default)
print(validate_routing(view).crossings)                 # total / straight-line / excess / double / near-edge

auto_route(view, RoutingConfig(reduce_crossings=False)) # 018 behaviour, identical output
```

Saved files work too: `validate_routing("out.archimate", view_name="...").format()` ends with the crossings line.

## Verify the feature

```bash
# 1. Baseline fingerprint (once, BEFORE implementation, on develop 78bc9c1 code)
poetry run python scripts/routing_fingerprint.py --write tests/integration/data/routing_baseline_019.json

# 2. Unit tests: metrics, avoidability rule, fan ordering, guard
poetry run pytest tests/unit/test_routing_crossings.py tests/unit/test_edge_fans.py -q

# 3. Acceptance gates: 018 corpus (unchanged) + 019 crossing gates + off-switch identity
poetry run pytest tests/integration/test_routing_corpus.py tests/integration/test_crossing_reduction.py -q

# 4. Baseline/after numbers (prints totals per pipeline)
poetry run python specs/019-reduce-routing-crossings/baseline_crossings.py

# 5. Regenerate tutorial + ecommerce outputs, eyeball fans (SC-008)
poetry run python examples/tutorial_auto_layout_routing.py
```

Expected after implementation (SC-001…SC-004): excess ≤ 538 (route-only) / ≤ 536 (layout+route); avoidable double pairs = 0; avoidable near-edge = 0; tutorial total ≤ 7.
