#!/usr/bin/env python3
"""Generate or regenerate AI.md using the claude code CLI.

Run: python scripts/generate_ai_docs.py [--allow-shrink]
Prerequisites: claude CLI in PATH, ANTHROPIC_API_KEY set in environment.
See scripts/README.md for full usage instructions (FR-008).

When AI.md exists it is *updated*, not rewritten: claude gets the current file with the
documentation and must keep every section. The result is refused when it drops a ``##``
section of the current file or shrinks it by more than 10 % (``--allow-shrink`` lifts
the size check only).
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NoReturn

REPO_ROOT = Path(__file__).resolve().parent.parent
AI_MD_PATH = REPO_ROOT / "AI.md"
DOCS_DIR = REPO_ROOT / "docs"
CLAUDE_TIMEOUT = 900  # seconds; an update of the whole file takes several minutes

# docs/ is mostly reStructuredText; build output and assets are skipped.
CONTEXT_SUFFIXES = (".md", ".rst")
CONTEXT_SKIP_DIRS = {"build", "_build", "_static", "_templates"}
# Repository files outside docs/ that the documentation only includes by reference.
EXTRA_CONTEXT = ("README.md", "CHANGELOG.md")
MIN_KEPT_RATIO = 0.9  # refuse an update that loses more than 10 % of the lines

_NOT_MODIFIED = "AI.md was NOT modified."

REQUIRED_SECTIONS = [
    "Summary",
    "Overview",
    "Core Purpose",
    "Conceptual Model",
    "Features",
    "Use Cases",
    "Strengths",
    "Limitations",
    "API Reference",
    "Non-Conformances",
]


def get_api_key() -> str:
    """Return ANTHROPIC_API_KEY from environment if set, else empty string.

    Not required when running inside an authenticated Claude Code session —
    the claude CLI uses its own stored credentials in that case.
    """
    return os.environ.get("ANTHROPIC_API_KEY", "")


def context_files() -> list[Path]:
    """The documentation claude reads: docs/ (.md and .rst, no build output) + README, CHANGELOG."""
    files: list[Path] = []
    if DOCS_DIR.exists():
        for path in sorted(DOCS_DIR.rglob("*")):
            rel = path.relative_to(DOCS_DIR)
            if path.is_file() and path.suffix in CONTEXT_SUFFIXES and not CONTEXT_SKIP_DIRS & set(rel.parts[:-1]):
                files.append(path)
    files.extend(REPO_ROOT / name for name in EXTRA_CONTEXT if (REPO_ROOT / name).is_file())
    return files


def build_context() -> str:
    """Collect the documentation as one context string for claude (T006)."""
    parts = [
        f"## {path.relative_to(REPO_ROOT).as_posix()}\n\n{path.read_text(encoding='utf-8')}" for path in context_files()
    ]
    return "\n\n---\n\n".join(parts) if parts else "(No documentation found in docs/.)"


def build_prompt(context: str, current: str | None) -> str:
    """The prompt: update the current AI.md when there is one, else write it from scratch."""
    sections = ", ".join(REQUIRED_SECTIONS)
    rules = (
        "Output only the complete Markdown file: no preamble, no closing remark, no code fence "
        "around it. No conversational language, filler phrases, or first-person narrative. "
    )
    if current is None:
        return (
            "Generate a structured AI.md file for the pyArchimate Python library. "
            f"It MUST contain these headings: {sections}. {rules}"
            f"Base content strictly on this documentation:\n\n{context}"
        )
    return (
        "Update the AI.md file of the pyArchimate Python library so it matches the documentation "
        "below. This is an edit, not a rewrite: keep every section and heading, in the same "
        "order, and keep every fact the documentation does not contradict (the API Reference "
        "included). Add what the documentation describes and AI.md lacks (new features, "
        "modules, options, limitations), correct what it contradicts, and remove only what it "
        f"shows is gone. The file MUST keep these headings: {sections}. {rules}"
        f"\n\n# Current AI.md\n\n{current}\n\n# Documentation\n\n{context}"
    )


def strip_wrapper(content: str) -> str:
    """Drop text before the first heading and a code fence wrapped around the whole file."""
    lines = content.strip().splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
    start = next((i for i, line in enumerate(lines) if line.startswith("#")), 0)
    return "\n".join(lines[start:]).strip() + "\n"


def check_update(current: str, new: str, allow_shrink: bool = False) -> list[str]:
    """Problems that make ``new`` lose content of ``current``: dropped ``##`` sections, shrinkage."""
    problems: list[str] = []
    new_headings = {h.strip().lower() for h in re.findall(r"^##\s+(.+)$", new, re.MULTILINE)}
    dropped = [
        h.strip() for h in re.findall(r"^##\s+(.+)$", current, re.MULTILINE) if h.strip().lower() not in new_headings
    ]
    if dropped:
        problems.append(f"sections dropped: {dropped}")
    old_n, new_n = len(current.splitlines()), len(new.splitlines())
    if not allow_shrink and new_n < MIN_KEPT_RATIO * old_n:
        problems.append(
            f"output has {new_n} lines, current AI.md {old_n} (more than 10 % lost; --allow-shrink to accept)"
        )
    return problems


def validate_markdown_structure(content: str) -> list[str]:
    """Return list of missing required section names (FR-012)."""
    headers = re.findall(r"^#{1,3}\s+(.+)$", content, re.MULTILINE)
    headers_lower = [h.strip().lower() for h in headers]
    return [s for s in REQUIRED_SECTIONS if not any(s.lower() in h for h in headers_lower)]


def validate_markdown_syntax(content: str) -> bool:
    """Run pymarkdownlnt scan on content; return True if no errors (FR-012).

    Uses the repository's settings (``[tool.pymarkdown]`` in pyproject.toml) except MD013:
    AI.md has long lines by nature (API signatures, tables), as the committed file shows.
    Lint errors are printed to stderr.
    """
    with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(content)
        tmp_path = f.name
    try:
        result = subprocess.run(
            ["pymarkdown", "--disable-rules", "md013", "scan", tmp_path],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
        )
        if result.returncode != 0:
            print((result.stdout + result.stderr).strip().replace(tmp_path, "AI.md (generated)"), file=sys.stderr)
        return result.returncode == 0
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def _reject(message: str, content: str) -> NoReturn:
    """Report a rejected output, keep it in a temp file for inspection, and exit 1."""
    with tempfile.NamedTemporaryFile(
        mode="w", prefix="AI.rejected-", suffix=".md", delete=False, encoding="utf-8"
    ) as f:
        f.write(content)
    print(f"ERROR: {message}", file=sys.stderr)
    print(f"The rejected output is in {f.name}", file=sys.stderr)
    print(_NOT_MODIFIED, file=sys.stderr)
    sys.exit(1)


def run_claude(prompt: str) -> str:
    """Invoke claude CLI with prompt; raise RuntimeError on failure (FR-007)."""
    env = {**os.environ}
    key = get_api_key()
    if key:
        env["ANTHROPIC_API_KEY"] = key
    # The prompt goes through stdin: with the whole documentation it is far too long for argv.
    result = subprocess.run(
        ["claude", "-p"],
        input=prompt,
        capture_output=True,
        text=True,
        env=env,
        timeout=CLAUDE_TIMEOUT,
    )
    if result.returncode != 0:
        raise RuntimeError(f"claude exited {result.returncode}: {result.stderr.strip()}")
    if not result.stdout.strip():
        raise RuntimeError("claude returned empty output")
    return result.stdout


def generate_ai_md(allow_shrink: bool = False) -> None:
    """Orchestrate generation: build context → call claude → validate → write (FR-007, FR-012)."""
    current = AI_MD_PATH.read_text(encoding="utf-8") if AI_MD_PATH.exists() else None
    prompt = build_prompt(build_context(), current)

    print(f"Invoking claude to {'update' if current else 'generate'} AI.md (can take several minutes)...")
    try:
        content = strip_wrapper(run_claude(prompt))
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"ERROR: Generation failed — {exc}", file=sys.stderr)
        print(_NOT_MODIFIED, file=sys.stderr)
        sys.exit(1)

    missing = validate_markdown_structure(content)
    if missing:
        _reject(f"Output missing required sections: {missing}", content)

    if current is not None:
        problems = check_update(current, content, allow_shrink)
        if problems:
            _reject(f"Update would lose content — {'; '.join(problems)}", content)

    if not validate_markdown_syntax(content):
        _reject("Output failed Markdown syntax validation (see the lint errors above).", content)

    AI_MD_PATH.write_text(content, encoding="utf-8")
    print(f"✓ AI.md updated at {AI_MD_PATH}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Update AI.md from docs/ with the claude CLI.")
    parser.add_argument(
        "--allow-shrink",
        action="store_true",
        help="accept an output more than 10 %% shorter than the current AI.md (sections must still be kept)",
    )
    generate_ai_md(allow_shrink=parser.parse_args(argv).allow_shrink)


if __name__ == "__main__":
    main()
