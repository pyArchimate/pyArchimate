# Implementation Plan: Deprecate the Layout Algorithm and Routing Style Options

**Branch**: `020-deprecate-layout-options` | **Date**: 2026-12-03 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `specs/020-deprecate-layout-options/spec.md`

## Summary

`LayoutConfig.algorithm` and `LayoutConfig.routing_style` have had no effect on
`apply_layout` since features 013 and 018. This feature deprecates them without changing any
layout or routing output:

- both fields default to `None` ("not set"); setting either one, to any valid value, emits one
  `DeprecationWarning` attributed to the caller, naming removal in 3.0.0 and the replacement;
- invalid values are still rejected with the existing `ValueError`;
- `apply_layout` reports `algorithm_used="auto_layout"` and `quality_metrics["routing_style"]
  = "orthogonal"`, i.e. what actually ran;
- every use of the two options in the library's code, examples, docs and tests is removed,
  and a pytest `filterwarnings` entry turns any new use into an error;
- the API reference, user guide and `AI.md` carry deprecation notes; the force-directed and
  hierarchical classes stay documented as standalone layouts with their known limitations.

Design decisions are in [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.12 (`>=3.11,<3.15`)
**Primary Dependencies**: stdlib `warnings`, `dataclasses`; existing `pyArchimate.view.layout`
**Storage**: N/A (no file format change)
**Testing**: pytest (+ pytest-xdist, `-m "not slow"` locally; full suite in CI), behave
**Target Platform**: library, Linux / macOS / Windows (CI matrix)
**Project Type**: library
**Performance Goals**: no measurable change; one `None` check per field per `LayoutConfig`
**Constraints**: byte-identical layout and routing output (routing fingerprint
`tests/integration/data/routing_baseline_019.json` unchanged); no new dependency
**Scale/Scope**: 2 source files changed (`core.py`, `layout/__init__.py`); 13 test/example
files and 3 docs updated (inventory in research.md)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Assessment | Status |
|---|---|---|
| I. Code Quality | One small helper for the warning; no magic strings duplicated (messages as module constants) | Pass |
| II. Testing Standards (TDD) | Warning, no-warning, `replace`, `stacklevel`, validation and result tests written first and seen failing; existing suites prove unchanged output | Pass |
| III. UX Consistency | Standard `DeprecationWarning`, actionable message (what is ignored, removal version, what to do) | Pass |
| IV. Performance | Constant-time check at construction | Pass |
| V. Security | No input surface change; validation preserved | Pass |
| VI. State Management | Two explicit states per field (not set / set), fixed at construction (data-model.md) | Pass |
| VII. Integrity & Accuracy | Result now reports what ran instead of echoing an ignored request | Pass (improves) |
| VIII. Durability & Interoperability | No format change; deprecation before removal gives one minor release of notice; read-back change for unset fields documented | Pass with note |
| IX. Cross-Platform | Pure Python; CI matrix unchanged | Pass |

Post-design re-check (after Phase 1): unchanged, all pass. The only behaviour visible to
callers who do not set the options is `algorithm_used` (`"force_directed"` → `"auto_layout"`)
and reading an unset field (`"force_directed"`/`"orthogonal"` → `None`); both are required by
the spec (FR-008, edge case) and listed in the release notes.

## Project Structure

### Documentation (this feature)

```text
specs/020-deprecate-layout-options/
├── spec.md
├── plan.md              # this file
├── research.md          # decisions 1–7, call-site inventory
├── data-model.md        # LayoutConfig field states, apply_layout result values
├── quickstart.md        # manual verification steps
├── contracts/
│   └── layout-config-api.md
└── checklists/
    └── requirements.md
```

### Source Code (repository root)

```text
src/pyArchimate/view/layout/
├── core.py                      # LayoutConfig: None defaults, warning helper, docstring
└── __init__.py                  # apply_layout: algorithm_used, quality_metrics; docstring examples

tests/
├── unit/view/layout/
│   ├── test_config_deprecation.py   # NEW: warnings, no-warning, replace, stacklevel, validation
│   ├── test_config.py               # drop deprecated args; defaults now None
│   ├── test_core.py                 # idem
│   └── test_force_directed.py       # drop algorithm=
├── integration/
│   ├── test_apply_layout_reporting.py  # NEW: algorithm_used, routing_style metric, identical output
│   ├── test_config_integration.py, test_layout_round_trip.py, test_undo_layout.py,
│   │   test_tutorial_routing_validation.py, test_layout_api.py   # drop deprecated args
└── features/layout/
    ├── customize_layout.feature     # remove routing-style @wip scenarios and table rows
    ├── customize_layout_steps.py, auto_layout_steps.py

examples/smoke_test.py, examples/tutorial_auto_layout_routing.py
docs/features/layout.rst, AI.md, README.md (only if it mentions the options)
pyproject.toml                   # pytest filterwarnings entry
```

**Structure Decision**: single library project; changes stay inside `view/layout` plus
tests, examples and docs. No new module.

## Implementation Order

1. **Tests first (US1, US2)**: `test_config_deprecation.py` — warning per option, explicit
   default warns, none when unset, invalid raises without warning, `replace` behaviour,
   `filename` is the test file. Run: they fail.
2. **`LayoutConfig`**: `None` defaults, validation only when set, warning helper with
   `stacklevel=4`, docstring with `.. deprecated:: 2.4.0`. Unit tests pass.
3. **Remove deprecated usage** from tests, steps, feature file, examples and docstrings; add
   the `filterwarnings` entry; full fast suite passes with no stray warning.
4. **`apply_layout` reporting (US3)**: `test_apply_layout_reporting.py` first, then the three
   `algorithm_used` sites and the metric. Routing corpus and `-m slow` gates unchanged.
5. **Docs (US4)**: `docs/features/layout.rst` (option table, deprecation notes, "Algorithms"
   section with known limitations), `AI.md` option table and `algorithm_used` row, wiki
   `layout` topic refresh via `wiki-librarian` at PR time.
6. **Commit** as `feat(routing): deprecate LayoutConfig algorithm and routing_style`, body
   listing the deprecation, the `algorithm_used` change and the `None` read-back (feeds the
   2.4.0 changelog, FR-014).

## Complexity Tracking

No constitution violation to justify.
