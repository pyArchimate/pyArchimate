# Quickstart: Verify routing (018)

```bash
# 1. Regenerate the tutorial outputs
poetry run python examples/tutorial_auto_layout_routing.py

# 2. Verify every output (expected: 20/20 pass, exit code 0)
poetry run python scripts/validate_routing.py examples/tutorial_03_after_routing.svg
poetry run python scripts/validate_routing.py examples/tutorial_result.archimate
poetry run python scripts/validate_routing.py examples/tutorial_result.xml
poetry run python scripts/validate_routing.py examples/tutorial_result.archimate --anchor-model orthogonal
```

```python
from pyArchimate.view.layout import auto_route, validate_routing, RoutingConfig

result = auto_route(view, RoutingConfig(strict_invariants=True))
report = validate_routing(view)
assert report.ok, report.format()
```

Tests:

```bash
poetry run pytest tests/unit/layout/test_routing_validation.py \
                  tests/integration/test_tutorial_svg_requirements.py \
                  tests/integration/test_tutorial_routing_validation.py -q
```

Manual check (P3): open `examples/tutorial_result.archimate` in Archi. Confirm that every stub is horizontal or vertical and that arrowheads point into the target edge.
