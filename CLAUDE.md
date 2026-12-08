# pyArchimate Development Guidelines

Auto-generated from all feature plans. Last updated: 2026-12-08

## Active Technologies
- Python 3.12 + Poetry, lxml, ruff, pyright, mypy, pytest, behave, pysonar (002-sonarqube-remediation)
- N/A (library — file I/O only) (002-sonarqube-remediation)
- Python 3.11+ (pyproject.toml `requires-python = ">=3.11,<3.15"`); ruff targets 3.12 + `subprocess` (stdlib) for `claude code` CLI invocation; `pymarkdownlnt` for Markdown validation; `lxml` (already in project); `pytest` for tutorial verification (003-ai-documentation)
- File I/O only — no database. Outputs: `AI.md` (root), `docs/tutorial.md`, `scripts/README.md` (003-ai-documentation)
- Python 3.11+ (per pyproject.toml) + `zipfile` (stdlib), `lxml` (existing), `pathlib` (stdlib) (007-fix-ouput-file-format-issues)
- File I/O only (local filesystem) (007-fix-ouput-file-format-issues)
- Python 3.11+ (per pyproject.toml `requires-python = ">=3.11,<3.15"`) + lxml (ArchiMate XML parsing), existing pyArchimate view model, poetry (package manager) (011-view-auto-layout)
- File I/O only (views are persisted as XML files within .archimate archives) (011-view-auto-layout)
- Python 3.12 + lxml, xml.etree.ElementTree (stdlib), pyArchimate view model (012-enhance-svg-view)
- File I/O only (SVG output, `.archimate`/`.xml` round-trip) (012-enhance-svg-view)
- Python 3.12 + lxml (XML I/O), existing pyArchimate view model (`src/pyArchimate/`) (013-layout-routing-refactor)
- File I/O only — `.archimate` archives (zip+XML) (013-layout-routing-refactor)
- Python 3.12 (`>=3.11,<3.15`) + lxml (XML/SVG parsing), stdlib `zipfile`, `heapq`; existing `pyArchimate.view.layout` (018-routing-orthogonal-verify)
- File I/O only (`.archimate` zip+XML, `.xml` exchange, `.svg`) (018-routing-orthogonal-verify)
- Python 3.12 (`>=3.11,<3.15`) + lxml (existing, file validation only), stdlib `heapq`, `hashlib` (fingerprint); existing `pyArchimate.view.layout` routing stack (019-reduce-routing-crossings)
- N/A (file I/O only: `.archimate`, `.xml`, `.svg`; one JSON fixture with the baseline fingerprint) (019-reduce-routing-crossings)
- Python 3.12 (`>=3.11,<3.15`) + stdlib `warnings`, `dataclasses`; existing `pyArchimate.view.layout` (020-deprecate-layout-options)
- N/A (no file format change) (020-deprecate-layout-options)
- Python 3.12 (`>=3.11,<3.15`) + stdlib `json`, `argparse`; existing `pyArchimate.view.layout`; JavaScript (GraalJS, jArchi >= 1.12) for `scripts/jarchi/` (021-jarchi-layout-bridge)
- N/A (temp request/response JSON files only; no file format change) (021-jarchi-layout-bridge)
- Python 3.12 (`>=3.11,<3.15`) + stdlib only; existing `pyArchimate.view.layout` (layout engine, routing crossings/validation) and `pyArchimate.bridge`; JavaScript (GraalJS, jArchi >= 1.12) for one setting in `scripts/jarchi/` (022-crossing-aware-ordering)
- N/A (no file format change; one JSON fixture with the layout position fingerprint) (022-crossing-aware-ordering)

- **Language & Package Manager**: Python 3.11+ with Poetry
- **XML Processing**: lxml (for .archimate and OpenGroup exchange format parsing)
- **YAML**: oyaml (for configuration and metadata)
- **Image Handling**: pillow (for diagram export)
- **Testing**: pytest (unit/integration), behave (BDD acceptance tests)
- **Code Quality**: ruff (linting/formatting), mypy/pyright (type checking)
- **Compliance**: pysonar (code quality auditing)

## Current Feature: ArchiMate v3.x Specification Compliance (004)

**Focus**: Close three critical P1 gaps:
1. Enable BusinessInteraction element creation (currently commented out in ARCHI_CATEGORY)
2. Fix influence strength round-trip metadata preservation (field name inconsistency: `modifier` vs `influenceStrength`)
3. Preserve relationship documentation during import/export

**Key Files Affected**:
- `src/pyArchimate/checker_rules.yml` (enable BusinessInteraction category)
- `src/pyArchimate/readers/archimateReader.py` (normalize field names on read)
- `src/pyArchimate/writers/archiWriter.py`, `archimateWriter.py` (use canonical field names)
- `src/pyArchimate/readers/_archireader_helpers.py` (fix documentation extraction bug)
- `src/pyArchimate/relationship.py` (document metadata fields)

**Test Strategy**: Unit + integration round-trip tests + BDD acceptance scenarios (behave)

## Project Structure

```text
src/pyArchimate/          # Core library
tests/                    # Test suite
├── unit/               # Unit tests
├── integration/        # Integration tests (round-trip fidelity)
└── features/          # BDD feature files and steps
specs/                   # Feature specifications
└── 004-archimate-spec-compliance/  # Current feature documentation
```

## Recent Changes
- 022-crossing-aware-ordering: crossing-aware node ordering in `auto_layout` (`LayoutConfig.crossing_ordering`, `ordering_passes`), route-shape metrics in `CrossingSummary`, bridge setting `crossing_ordering`
- 021-jarchi-layout-bridge: Added `pyArchimate.bridge` (JSON protocol v1, `python -m pyArchimate.bridge`) + jArchi scripts in `scripts/jarchi/`
- 020-deprecate-layout-options: Added Python 3.12 (`>=3.11,<3.15`) + stdlib `warnings`, `dataclasses`; existing `pyArchimate.view.layout`

<!-- MANUAL ADDITIONS START -->

## Repo Skills

Skills under `.claude/skills/` auto-trigger from their own descriptions, but
these project-specific pairings matter enough to call out explicitly:

- **Any PlantUML diagram** (sequence/class/component/deployment/etc.,
  including `docs/diagrams/*.puml`): use `diagram-plantuml`.
- **Writing a commit message**: use `commit-message` to check it against
  Conventional Commits + this repo's scopes/commitizen config before running
  `git commit`.
- **Before opening a PR**: run `pr-preflight` (refreshes docs/wiki/diagrams,
  autofixes, confirms quality/security/commit gates, opens as draft, watches
  CI).
- **After a PR merges**: run `pr-wrapup` to close out the issue and clean up
  the worktree/branches.
- **Building or refreshing `wiki/`**: use `wiki-librarian`; it calls
  `wiki-editor` automatically — don't invoke `wiki-editor` standalone unless
  only polishing existing pages without a rebuild.

<!-- MANUAL ADDITIONS END -->

<!-- SPECKIT START -->
For additional context about technologies to be used, project structure,
shell commands, and other important information, read the current plan
at `specs/022-crossing-aware-ordering/plan.md`.
<!-- SPECKIT END -->
