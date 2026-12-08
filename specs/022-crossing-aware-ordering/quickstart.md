# Quickstart: verify feature 022

```bash
# 1. Unit + integration
poetry run pytest tests/unit/view/layout/test_ordering.py tests/unit/view/layout/test_route_metrics.py -q
poetry run pytest tests/integration/test_crossing_ordering.py tests/integration/test_routing_corpus.py tests/integration/test_crossing_reduction.py -q

# 2. Corpus measurement (on vs off, per view, route-shape metrics)
poetry run python specs/022-crossing-aware-ordering/measure_ordering.py --per-view
#   expect: total <= 4216, straight-line <= 3770, 0 feature-018 violations, worse views listed

# 3. Time budgets
poetry run pytest -m slow tests/unit/view/layout/test_auto_layout.py tests/unit/view/layout/test_auto_route.py -q

# 4. Quality gates
poetry run ruff check . && poetry run pyright && poetry run mypy src
```

Python:

```python
from pyArchimate.view.layout import LayoutConfig, apply_layout, crossing_summary
apply_layout(view)                                   # ordering on
apply_layout(view, LayoutConfig(crossing_ordering=False))   # today's layout
print(crossing_summary(view).format())               # includes bends / length / overlaps
```

Bridge: `{"operation": "layout", "settings": {"crossing_ordering": false}, ...}`.
