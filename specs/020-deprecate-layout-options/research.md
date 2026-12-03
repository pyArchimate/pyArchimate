# Research: Deprecate the Layout Algorithm and Routing Style Options

**Feature**: 020-deprecate-layout-options | **Date**: 2026-12-03

No item in the Technical Context was left open. The decisions below settle how the spec's
requirements map onto the existing `LayoutConfig` dataclass
(`src/pyArchimate/view/layout/core.py:33-111`) and `apply_layout`
(`src/pyArchimate/view/layout/__init__.py:1804-1890`).

## Decision 1 — Detect "explicitly set" with a `None` default

**Decision**: Change both fields to `str | None = None`. `None` means "not set". In
`__post_init__`, a non-`None` value is validated as before (same `ValueError` text) and
triggers the deprecation warning; `None` is left as `None`.

**Rationale**:

- FR-001/FR-002 require a warning even when the caller passes the old default value
  (`"force_directed"`, `"orthogonal"`), so comparing with the default cannot work; the field
  must carry "not set" as a distinct value.
- `dataclasses.replace(config, spacing=…)` re-passes every init field. With a `None` default
  an unset option is re-passed as `None` and does not warn (spec edge case "configuration is
  copied"); an option the caller did set warns again, which is correct because the copy still
  carries it.
- No library code reads the two fields except `apply_layout`, which stops reading them
  (Decision 4). The force-directed and hierarchical classes never read them (checked:
  `grep config.algorithm|config.routing_style src/pyArchimate/view/layout/algorithms` → none).

**Consequence**: reading `config.algorithm` on a configuration that did not set it now
returns `None` instead of `"force_directed"` (same for `routing_style`). An explicitly set
value still reads back unchanged. This is recorded in the release notes and in the API
reference; the spec's "reads back keeps working" edge case is satisfied for set values.

**Alternatives considered**:

- *Keep the string default, compare with it*: cannot warn on an explicit default (FR-001).
- *Private sentinel object as default, replaced by the old default in `__post_init__`*:
  keeps read-back identical, but `dataclasses.replace` then re-passes the filled-in string and
  emits a spurious warning for callers who never set the option.
- *Custom `__init__` / `InitVar` plus property*: dataclass fields and properties of the same
  name clash; far more code for the same result.

## Decision 2 — Warning category, text and `stacklevel`

**Decision**: `warnings.warn(message, DeprecationWarning, stacklevel=4)`, one call per option
set, emitted from a small helper called by `__post_init__`. Messages:

- `LayoutConfig.algorithm is deprecated and ignored: apply_layout always runs the
  layer-ordered grid layout (auto_layout + auto_route). It will be removed in pyArchimate
  3.0.0. To use another layout, call ForceDirectedLayout or HierarchicalLayout from
  pyArchimate.view.layout.algorithms directly.`
- `LayoutConfig.routing_style is deprecated and ignored: routing is always orthogonal. It
  will be removed in pyArchimate 3.0.0. Remove the argument.`

**Rationale**:

- `DeprecationWarning` is the standard category for API deprecations aimed at developers; it
  is shown by pytest and when triggered from `__main__`, and hidden by default inside other
  imported modules, which matches library conventions.
- The warning must point at the line that calls `LayoutConfig(...)` (FR-004). Counting from
  the `warnings.warn` call: helper (1) → `__post_init__` (2) → generated `__init__` (3) →
  caller (4), so a helper called from `__post_init__` uses `stacklevel=4`. A unit test asserts
  `warning.filename` is the test file, which pins the value (US1 scenario 5).
- The message alone states what to change (SC-005).

**Alternatives considered**: `FutureWarning` (aimed at end users of applications, always
shown; too loud for a library option), `PendingDeprecationWarning` (removal is already
scheduled, so it understates the status).

## Decision 3 — Validation stays as is

**Decision**: Explicit values are validated with the existing sets and messages
(`Unknown algorithm: …`, `Invalid routing_style: …`) before warning. Invalid values raise
`ValueError` with no warning.

**Rationale**: FR-006 requires the same error; raising first avoids a warning followed by an
error for the same argument.

## Decision 4 — What `apply_layout` reports

**Decision**:

- `LayoutResult.algorithm_used` becomes `"auto_layout"` on every `apply_layout` path (normal,
  the "nodes without geometry" early return, and the exception path).
- `quality_metrics["routing_style"]` is always `"orthogonal"`, the style that actually runs.

**Rationale**: FR-008 requires reporting what ran. `"auto_layout"` is the value `auto_layout`
already reports for the same placement (`src/pyArchimate/view/layout/__init__.py:73,103,114`)
and is already listed in `AI.md` among the documented `algorithm_used` values, so no new
vocabulary is introduced. Reporting `"orthogonal"` keeps the metric's key and type (FR-009)
and stays true now that `routing_style` may be `None`.

**Alternatives considered**: a new value `"grid"` (new vocabulary for one call site);
`"auto_layout+auto_route"` (accurate but breaks the single-name convention of the field).

## Decision 5 — Removal version and release notes

**Decision**: Deprecated in the next minor release (2.4.0, from `2.3.0` in `pyproject.toml`),
removed in 3.0.0. The release notes come from Conventional Commits through commitizen
(`cz bump` writes `CHANGELOG.md`), so the implementation commit is a `feat(routing): …`
commit whose body lists the deprecation, the `algorithm_used` change and the `None` read-back.
The GitHub release notes for 2.4.0 repeat it (FR-014).

**Rationale**: semantic versioning; the project already generates its changelog from commit
messages (`how_to_build.md` §release a new version).

## Decision 6 — Keep the library free of deprecated usage

**Decision**:

- Remove every `algorithm=` / `routing_style=` argument from `src/` docstrings, `examples/`,
  `docs/`, `AI.md` and tests, except the tests that assert the warning (FR-011).
- Add a pytest `filterwarnings` entry that turns this specific warning into an error:
  `error:LayoutConfig\.(algorithm|routing_style) is deprecated:DeprecationWarning`. Tests that
  check the warning use `pytest.warns`, which overrides the filter. This enforces SC-003 in
  every future run.
- The `@wip` BDD scenarios that set `routing_style` (`tests/features/layout/customize_layout.feature`
  "Apply orthogonal routing style", "Apply mixed-45 routing style") are deleted with their
  steps; the "Combine multiple customization options" table drops the `algorithm` and
  `routing_style` rows.

**Rationale**: the library must not trip its own warning; the filter makes a regression fail
loudly instead of adding noise.

## Decision 7 — Out of scope, confirmed

- `routing/orthogonal.py::generate_polyline(routing_style=…)` keeps its own parameter: it is a
  separate legacy helper, not `LayoutConfig`.
- `auto_layout`, `auto_route`, `apply_format`, `undo_layout` are unchanged.
- The force-directed and hierarchical classes are unchanged and emit no warning
  (they accept a `LayoutConfig` and read neither field).

## Call-site inventory (to update)

| File | Sites |
|---|---|
| `src/pyArchimate/view/layout/core.py` | fields, docstring, `__post_init__` |
| `src/pyArchimate/view/layout/__init__.py` | `apply_layout` (3× `algorithm_used`, metric), docstring examples at 1824 and 2010 |
| `examples/smoke_test.py`, `examples/tutorial_auto_layout_routing.py` | 1 each |
| `tests/unit/view/layout/test_config.py` | 16 |
| `tests/unit/view/layout/test_core.py` | 7 |
| `tests/unit/view/layout/test_force_directed.py` | 1 |
| `tests/integration/test_config_integration.py` | 9 |
| `tests/integration/test_layout_round_trip.py` | 7 |
| `tests/integration/test_undo_layout.py` | 5 |
| `tests/integration/test_tutorial_routing_validation.py` | 2 |
| `tests/integration/test_layout_api.py` | 1 |
| `tests/features/layout/*` | feature 3, steps 4 |
| `docs/features/layout.rst`, `AI.md`, `README.md` | option tables and prose |
