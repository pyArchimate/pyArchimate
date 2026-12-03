# Quickstart: Verify feature 020

**Feature**: 020-deprecate-layout-options

## 1. The warning

```bash
poetry run python -W default::DeprecationWarning -c "
from pyArchimate.view.layout import LayoutConfig
LayoutConfig(algorithm='hierarchical', routing_style='orthogonal')
LayoutConfig()  # silent
"
```

Expected: two `DeprecationWarning` lines pointing at `<string>:3`, one for `algorithm`, one
for `routing_style`, each naming 3.0.0; nothing for line 4.

## 2. Output unchanged

```bash
poetry run pytest tests/integration/test_routing_corpus.py tests/integration/test_layout_round_trip.py -n auto -q
poetry run pytest -m slow -q          # corpus and performance gates, including crossing reduction
```

Expected: all pass with no change to the stored routing fingerprint
(`tests/integration/data/routing_baseline_019.json`, feature 019).

## 3. Result reports what ran

```bash
poetry run python -c "
from pyArchimate import Model, ArchiType
from pyArchimate.view.layout import apply_layout
m = Model('q'); v = m.add(ArchiType.View, 'v')
r = apply_layout(v)
print(r.algorithm_used, r.quality_metrics.get('routing_style'))
"
```

Expected: `auto_layout orthogonal` (today: `force_directed orthogonal`).

## 4. The library does not trip its own warning

```bash
poetry run pytest -q                 # the filterwarnings entry turns any stray use into an error
grep -rnE "algorithm=|routing_style=" src examples docs/features docs/tutorial AI.md README.md
```

Expected: tests pass; `grep` finds only the deprecation notes in `docs/features/layout.rst`
and `AI.md`, and the legacy `generate_polyline(routing_style=…)` helper in
`src/pyArchimate/view/layout/routing/orthogonal.py`.

## 5. Docs

```bash
scripts/build_docs.sh
```

Expected: the `LayoutConfig` page shows `.. deprecated:: 2.4.0` notes for both options.
