# Tasks: Deprecate the Layout Algorithm and Routing Style Options

**Input**: Design documents from `specs/020-deprecate-layout-options/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/layout-config-api.md, quickstart.md

**Tests**: Included. The constitution (principle II) requires TDD: write each test task,
run it, see it fail, then implement.

**Organization**: One phase per user story, in spec priority order. Paths are relative to
the repository root. Run fast tests with
`poetry run pytest <paths> -n auto -m "not slow" -q`; the full suite with
`poetry run pytest -q`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1–US4 from spec.md

---

## Phase 1: Setup

**Purpose**: Confirm the starting point so "output unchanged" can be proven later.

- [X] T001 Record the baseline: run `poetry run pytest -q` (full suite, including `-m slow`) on
  branch `020-deprecate-layout-options` and save the pass count and the routing fingerprint
  check result (`tests/integration/test_crossing_reduction.py`, baseline
  `tests/integration/data/routing_baseline_019.json`) in the PR notes; do not change any file

---

## Phase 2: Foundational

**Purpose**: Shared test helper and warning-message constants used by every story.

- [X] T002 In `src/pyArchimate/view/layout/core.py`, add two module-level constants after the
  imports: `_ALGORITHM_DEPRECATED` and `_ROUTING_STYLE_DEPRECATED`, holding the exact messages
  from research.md Decision 2 (each starts with `LayoutConfig.algorithm is deprecated` /
  `LayoutConfig.routing_style is deprecated`, says the option is ignored, names
  `pyArchimate 3.0.0`, and gives the replacement). Add `import warnings`. No behaviour change
  yet
- [X] T003 Create `tests/unit/view/layout/test_config_deprecation.py` with the imports
  (`dataclasses`, `warnings`, `pytest`, `from src.pyArchimate.view.layout.core import
  LayoutConfig`) and a module docstring naming feature 020; no tests yet

**Checkpoint**: constants and empty test module exist; suite still green.

---

## Phase 3: User Story 1 — Callers who set the options are warned (Priority: P1) 🎯 MVP

**Goal**: Setting `algorithm` or `routing_style` emits one `DeprecationWarning` per option,
attributed to the caller.

**Independent Test**: `poetry run pytest tests/unit/view/layout/test_config_deprecation.py -q`.

### Tests for User Story 1 (write first, see them fail)

- [X] T004 [US1] In `tests/unit/view/layout/test_config_deprecation.py`, add
  `test_algorithm_warns` parametrised over `"force_directed"` and `"hierarchical"`:
  `with pytest.warns(DeprecationWarning, match=r"LayoutConfig\.algorithm is deprecated")`
  and assert the message contains `3.0.0` and `ForceDirectedLayout` (FR-001, FR-003)
- [X] T005 [US1] Same file: `test_routing_style_warns` parametrised over `"orthogonal"` and
  `"mixed_45"`, matching `LayoutConfig\.routing_style is deprecated` and `3.0.0` (FR-002, FR-003)
- [X] T006 [US1] Same file: `test_both_options_warn_twice_in_order` — record with
  `warnings.catch_warnings(record=True)` + `warnings.simplefilter("always")`, assert exactly two
  `DeprecationWarning`s, first about `algorithm`, second about `routing_style` (US1 scenario 3)
- [X] T007 [US1] Same file: `test_warning_points_at_caller` — assert
  `record[0].filename == __file__` for `LayoutConfig(algorithm="hierarchical")` (FR-004,
  research Decision 2)
- [X] T008 [US1] Same file: `test_explicit_value_reads_back` — `LayoutConfig(algorithm=
  "hierarchical").algorithm == "hierarchical"` and same for `routing_style="mixed_45"`, inside
  `pytest.warns`
- [X] T009 [US1] Same file: `test_replace_rewarns_only_when_set` — `dataclasses.replace(
  LayoutConfig(), spacing=60)` emits no warning; `dataclasses.replace(cfg_with_algorithm,
  spacing=60)` emits one (spec edge case, data-model "States")
- [X] T010 [US1] Run `poetry run pytest tests/unit/view/layout/test_config_deprecation.py -q`
  and confirm T004–T009 fail for the right reason (no warning emitted)

### Implementation for User Story 1

- [X] T011 [US1] In `src/pyArchimate/view/layout/core.py`, change the fields to
  `algorithm: str | None = None` and `routing_style: str | None = None` (keep their positions
  in the dataclass)
- [X] T012 [US1] Same file: add a private method `_warn_deprecated_options(self) -> None` that
  calls `warnings.warn(_ALGORITHM_DEPRECATED, DeprecationWarning, stacklevel=4)` when
  `self.algorithm is not None`, then the same for `routing_style`; adjust `stacklevel` until
  T007 passes
- [X] T013 [US1] Same file, `__post_init__`: validate `algorithm` only when not `None`
  (`Unknown algorithm: …`, unchanged text) and `routing_style` only when not `None`
  (unchanged text); call `self._warn_deprecated_options()` at the end, after all validation
- [X] T014 [US1] Same file: update the `LayoutConfig` docstring — mark both options
  "Deprecated since 2.4.0, ignored, removed in 3.0.0" with a `.. deprecated:: 2.4.0` block
  naming the replacement (FR-012)
- [X] T015 [US1] Run the T010 command; all tests in `test_config_deprecation.py` pass

**Checkpoint**: warnings work; other suites may now fail on default read-back (fixed in US2).

---

## Phase 4: User Story 2 — Callers who do not set the options see no change (Priority: P1)

**Goal**: No warning without the options, same validation errors, identical layout and
routing output; the library itself never sets the options.

**Independent Test**: full fast suite passes with the `filterwarnings` guard active, and the
`slow` corpus gates pass unchanged.

### Tests for User Story 2 (write first, see them fail)

- [X] T016 [US2] In `tests/unit/view/layout/test_config_deprecation.py`, add
  `test_no_warning_when_unset` (`warnings.simplefilter("error")` around `LayoutConfig()` and
  `LayoutConfig(algorithm=None, routing_style=None)`; also asserts both fields are `None`)
  (FR-005)
- [X] T017 [US2] Same file: `test_invalid_values_raise_without_warning` — `LayoutConfig(
  algorithm="spring")` raises `ValueError` matching `Unknown algorithm`, and
  `LayoutConfig(routing_style="diagonal")` raises matching `Invalid routing_style`, with no
  warning recorded (FR-006, research Decision 3)
- [X] T018 [US2] In `pyproject.toml` `[tool.pytest.ini_options]`, add
  `filterwarnings = ["error:LayoutConfig\\.(algorithm|routing_style) is deprecated:DeprecationWarning"]`
  (research Decision 6). Run the fast suite and list every failing test: these are the call
  sites T019–T028 fix

### Implementation for User Story 2

- [X] T019 [P] [US2] `tests/unit/view/layout/test_config.py`: in `test_default_config` assert
  `config.algorithm is None` and `config.routing_style is None`; delete
  `test_algorithm_force_directed`, `test_algorithm_hierarchical`,
  `test_routing_style_orthogonal`, `test_routing_style_mixed_45` (covered by
  `test_config_deprecation.py`); keep `test_invalid_algorithm` / `test_invalid_routing_style`;
  in the combined-config test (around line 186) drop the `algorithm=` and `routing_style=`
  arguments and their asserts
- [X] T020 [P] [US2] `tests/unit/view/layout/test_core.py`: default asserts (lines 11, 16)
  become `is None`; drop `algorithm="hierarchical"` and its assert (lines 22, 28); keep the
  two validation tests (lines 53, 64) unchanged
- [X] T021 [P] [US2] `tests/unit/view/layout/test_force_directed.py:132`: use
  `LayoutConfig(spacing=100)`; keep the `algorithm_used == "force_directed"` assert (the class
  still reports its own name, FR-010)
- [X] T022 [P] [US2] `tests/integration/test_config_integration.py`: remove
  `algorithm="force_directed"` from lines 124, 148, 269, 282; delete class
  `TestRoutingStyle` (lines 286–313); drop `algorithm=` and `routing_style=` from the combined
  config (lines 335, 340)
- [X] T023 [P] [US2] `tests/integration/test_layout_round_trip.py`: replace every
  `LayoutConfig(algorithm=…)` (lines 61, 307, 329, 349, 370, 389, 411) with `LayoutConfig()`
- [X] T024 [P] [US2] `tests/integration/test_undo_layout.py`: replace every
  `LayoutConfig(algorithm="force_directed")` (lines 62, 80, 97, 117, 135) with
  `LayoutConfig()`
- [X] T025 [P] [US2] `tests/integration/test_tutorial_routing_validation.py:150,168`: drop
  `algorithm="hierarchical", ` from both `LayoutConfig(...)` calls
- [X] T026 [P] [US2] `tests/features/layout/customize_layout.feature`: delete the `@wip`
  scenarios "Apply orthogonal routing style" and "Apply mixed-45 routing style"; remove the
  `algorithm` and `routing_style` rows from the "Combine multiple customization options"
  table. In `tests/features/layout/customize_layout_steps.py` delete the
  `@when('I apply layout with routing_style="{style}"')` step (around line 216) and any step
  used only by the deleted scenarios; leave the `quality_metrics` assert at line 366 as is
- [X] T027 [P] [US2] `tests/features/layout/auto_layout_steps.py:147`: use `LayoutConfig()`
- [X] T028 [P] [US2] `examples/smoke_test.py:31` → `apply_layout(v, LayoutConfig())`;
  `examples/tutorial_auto_layout_routing.py:203` drop `algorithm="hierarchical",`; in
  `src/pyArchimate/view/layout/__init__.py` docstrings (around lines 1824 and 2010) drop the
  `algorithm=` arguments from the examples (FR-011)
- [X] T029 [US2] Run `poetry run pytest -n auto -m "not slow" -q` and `poetry run behave`:
  all pass, no deprecation warning outside `test_config_deprecation.py`
- [X] T030 [US2] Run `poetry run pytest -m slow -q`: crossing-reduction and performance gates
  pass and the routing fingerprint matches `tests/integration/data/routing_baseline_019.json`
  (FR-007, SC-002)

**Checkpoint**: US1 + US2 complete — the MVP. Default callers see no change; explicit callers
are warned.

---

## Phase 5: User Story 3 — The result reports what actually ran (Priority: P2)

**Goal**: `apply_layout` reports `algorithm_used="auto_layout"` and
`quality_metrics["routing_style"] == "orthogonal"`.

**Independent Test**: `poetry run pytest tests/integration/test_apply_layout_reporting.py -q`.

### Tests for User Story 3 (write first, see them fail)

- [X] T031 [US3] Create `tests/integration/test_apply_layout_reporting.py`: build a small
  model with `Model`, `ArchiType.View` and 3 connected elements (pattern from
  `docs/tutorial/tutorial.md`); `test_default_reports_auto_layout` asserts
  `apply_layout(view).algorithm_used == "auto_layout"` and
  `result.quality_metrics["routing_style"] == "orthogonal"` (FR-008, FR-009)
- [X] T032 [US3] Same file: `test_deprecated_options_do_not_change_output` — lay out two
  copies of the same view, one with `LayoutConfig()` and one with
  `LayoutConfig(algorithm="hierarchical", routing_style="mixed_45")` inside `pytest.warns`;
  assert identical node `(x, y, w, h)` and connection bendpoints, and both report
  `"auto_layout"` (FR-007, US2 scenario 2)
- [X] T033 [US3] Same file: `test_no_geometry_path_reports_auto_layout` — a view whose nodes
  lack geometry attributes (mock objects as in `tests/integration/test_layout_api.py`) returns
  `algorithm_used == "auto_layout"`
- [X] T034 [US3] Run the file; T031–T033 fail on `algorithm_used`

### Implementation for User Story 3

- [X] T035 [US3] In `src/pyArchimate/view/layout/__init__.py` `apply_layout`, replace the three
  `algorithm_used=config.algorithm` (no-geometry return, success return, exception return)
  with `algorithm_used="auto_layout"`, and `"routing_style": config.routing_style` with
  `"routing_style": "orthogonal"`; update the function docstring to say what is reported
- [X] T036 [US3] `tests/integration/test_layout_api.py`: line 33 expect `"auto_layout"`; line 42
  use `LayoutConfig(spacing=75.0)` and line 46 expect `"auto_layout"`
- [X] T037 [US3] Run `poetry run pytest tests/integration/test_apply_layout_reporting.py
  tests/integration/test_layout_api.py -q`: all pass

**Checkpoint**: US1–US3 complete.

---

## Phase 6: User Story 4 — Documentation tells the truth (Priority: P2)

**Goal**: every doc describes both options as deprecated, with version and replacement, and
shows the standalone layouts with their limitations.

**Independent Test**: quickstart.md §4 `grep` shows only deprecation notes; Sphinx builds
with no new warning.

- [X] T038 [P] [US4] `docs/features/layout.rst`: in the config block (around line 143) remove
  `algorithm=` and `routing_style=` lines; add a "Deprecated options" subsection with
  `.. deprecated:: 2.4.0` for each (ignored, removed in 3.0.0, replacement); in the
  "Algorithms" section (around line 47) state that `apply_layout` always runs the grid layout,
  show `get_algorithm("hierarchical")().apply(view, LayoutConfig(spacing=100))`, and list the
  known limitations from spec.md Context (fail on notes/groups; force-directed overlaps; no
  routing — call `auto_route` afterwards); fix the `routing_style` mention around line 258
  (done; also corrected `docs/tutorial/tutorial.md` §23, which described `auto_layout` as
  force-directed)
- [X] T039 [P] [US4] `AI.md`: option table rows for `algorithm` (line ~582) and
  `routing_style` (line ~587) → "Deprecated since 2.4.0, ignored, removed in 3.0.0; default
  `None`"; `algorithm_used` row (line ~651): `apply_layout` reports `"auto_layout"`
- [X] T040 [P] [US4] `README.md` layout section (FR-015, SC-006): rename the heading
  `## Auto-Layout and Auto-Format (BETA)` to `## Auto-Layout, Auto-Route and Auto-Format` and
  delete the `⚠️ **Status**: BETA …` line; rewrite the Quick Start (lines 58–76) against the
  real API — `load_view`/`save_view` do not exist: load with `Model` + `model.read(...)`, pick
  a view from `model.views`, call `apply_layout(view)` (or `auto_layout` then `auto_route`),
  `validate_routing(view)`, `view.to_svg(filepath=...)`, `model.write(...)`, copying the
  calls from `docs/features/layout.rst` §Quickstart; line 48 "Key operations" and line 82
  "Algorithm classes" say the force-directed and hierarchical classes are standalone and not
  selected through `apply_layout`; line 85 "Configuration" lists no deprecated option;
  replace the "Learn More" links to `specs/011-view-auto-layout/*` with
  `docs/features/layout.rst` and the routing verification section; check the Performance
  table against `docs/features/layout.rst`
- [X] T041 [US4] Save the new README Quick Start as a script in the scratchpad, point it at
  `examples/ecommerce.archimate`, and run it with `poetry run python`; it must finish
  without error (SC-006). Do not commit the script
- [X] T042 [US4] Run `scripts/build_docs.sh`: no new Sphinx warning; the `LayoutConfig`
  autodoc page shows both deprecation notes (done: build clean; `view.layout` has no autodoc
  page, so the deprecation notes live in `docs/features/layout.rst` §Deprecated options)
- [X] T043 [US4] Run the quickstart.md §4 `grep`; only deprecation notes and the legacy
  `routing/orthogonal.py::generate_polyline` helper remain (SC-004)

**Checkpoint**: all four stories complete.

---

## Phase 7: Polish & Cross-Cutting

- [X] T044 Run `poetry run ruff check src tests`, `poetry run pyright src tests`,
  `poetry run mypy src`; fix any typing fallout from `str | None` fields
- [X] T045 Run every quickstart.md step (1–5) and confirm the expected output
- [X] T046 Update spec status in `specs/020-deprecate-layout-options/spec.md` to
  "Implemented" and tick these tasks
- [X] T047 Commit as `feat(routing): deprecate LayoutConfig algorithm and routing_style` with a
  body listing: the deprecation and removal in 3.0.0, `algorithm_used="auto_layout"`, unset
  options reading back as `None`, and the pytest `filterwarnings` guard (FR-014); then run
  `pr-preflight` (refreshes the `layout` wiki topic)

---

## Dependencies & Execution Order

- **Setup (T001)** → **Foundational (T002–T003)** → **US1 (T004–T015)** → **US2
  (T016–T030)** → **US3 (T031–T037)** and **US4 (T038–T043)** → **Polish (T044–T047)**.
- US2 depends on US1: changing the defaults to `None` (T011) is what makes the existing
  tests need updating.
- US3 and US4 are independent of each other and can start once US2's checkpoint passes.
- Within each story: test tasks → run-and-fail task → implementation → run-and-pass task.

### Parallel opportunities

- US2: T019–T028 touch different files and can run in parallel once T018 lists the failures.
- US4: T038, T039, T040 in parallel; T041 after T040.
- US3 and US4 phases in parallel.

```text
# US2 example — after T018:
T019 test_config.py | T020 test_core.py | T022 test_config_integration.py | T023 test_layout_round_trip.py
T024 test_undo_layout.py | T025 test_tutorial_routing_validation.py | T026 BDD files | T028 examples + docstrings
```

## Implementation Strategy

- **MVP = US1 + US2** (both P1): warnings plus unchanged behaviour for everyone else. This is
  shippable on its own.
- Then US3 (honest result) and US4 (docs), then polish and one feature commit.
- Prove output is unchanged twice: fast suite after US2 (T029) and the `slow` corpus gates
  (T030).
