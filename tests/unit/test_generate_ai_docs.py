"""Unit tests for scripts/generate_ai_docs.py (T003, T004, T010, T015)."""

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import generate_ai_docs as gen


class TestValidateMarkdownStructure:
    def test_all_sections_present(self):
        content = "\n".join(f"# {s}" for s in gen.REQUIRED_SECTIONS)
        assert gen.validate_markdown_structure(content) == []

    def test_returns_missing_sections(self):
        content = "# Summary\n\n# Overview\n"
        missing = gen.validate_markdown_structure(content)
        assert "Core Purpose" in missing
        assert "Summary" not in missing

    def test_fuzzy_match_on_verbose_headings(self):
        content = (
            "# Summary\n# Overview\n# Core Purpose\n"
            "# Conceptual Model (Metamodel Support)\n"
            "# Key Features & Functionality\n"
            "# Typical Use Cases\n# Strengths\n"
            "# Limitations (Important Context)\n# API Reference\n# Non-Conformances\n"
        )
        assert gen.validate_markdown_structure(content) == []

    def test_empty_content_returns_all_missing(self):
        assert len(gen.validate_markdown_structure("")) == len(gen.REQUIRED_SECTIONS)


class TestValidateMarkdownSyntax:
    @patch("generate_ai_docs.subprocess.run")
    def test_returns_true_on_clean_scan(self, mock_run: MagicMock) -> None:
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
        assert gen.validate_markdown_syntax("# Summary\n\nText.\n") is True

    @patch("generate_ai_docs.subprocess.run")
    def test_returns_false_on_lint_errors(self, mock_run: MagicMock) -> None:
        mock_run.return_value = MagicMock(returncode=1, stdout="", stderr="lint error")
        assert gen.validate_markdown_syntax("bad\tcontent") is False


class TestGetApiKey:
    def test_returns_key_when_set(self) -> None:
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test-123"}):
            assert gen.get_api_key() == "sk-test-123"

    def test_returns_empty_string_when_not_set(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        with patch.dict(os.environ, env, clear=True):
            assert gen.get_api_key() == ""


class TestRunClaude:
    @patch("generate_ai_docs.subprocess.run")
    def test_returns_stdout_on_success(self, mock_run: MagicMock) -> None:
        mock_run.return_value = MagicMock(returncode=0, stdout="# Summary\n", stderr="")
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "key"}):
            assert gen.run_claude("prompt") == "# Summary\n"

    @patch("generate_ai_docs.subprocess.run")
    def test_raises_on_nonzero_exit(self, mock_run: MagicMock) -> None:
        mock_run.return_value = MagicMock(returncode=1, stdout="", stderr="fail")
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "key"}):
            with pytest.raises(RuntimeError, match="claude exited"):
                gen.run_claude("prompt")

    @patch("generate_ai_docs.subprocess.run")
    def test_raises_on_empty_output(self, mock_run: MagicMock) -> None:
        mock_run.return_value = MagicMock(returncode=0, stdout="  ", stderr="")
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "key"}):
            with pytest.raises(RuntimeError, match="empty output"):
                gen.run_claude("prompt")


class TestGenerateAiMd:
    @patch("generate_ai_docs.validate_markdown_syntax", return_value=True)
    @patch("generate_ai_docs.run_claude")
    @patch("generate_ai_docs.build_context", return_value="ctx")
    def test_writes_file_on_success(
        self, mock_ctx: MagicMock, mock_claude: MagicMock, mock_syntax: MagicMock, tmp_path: Path
    ) -> None:
        content = "\n".join(f"# {s}" for s in gen.REQUIRED_SECTIONS)
        mock_claude.return_value = content
        with patch.object(gen, "AI_MD_PATH", tmp_path / "AI.md"):
            gen.generate_ai_md()
        assert (tmp_path / "AI.md").read_text() == content + "\n"

    @patch("generate_ai_docs.run_claude", side_effect=RuntimeError("fail"))
    @patch("generate_ai_docs.build_context", return_value="ctx")
    def test_exits_on_claude_failure(self, mock_ctx: MagicMock, mock_claude: MagicMock) -> None:
        with pytest.raises(SystemExit):
            gen.generate_ai_md()

    @patch("generate_ai_docs.validate_markdown_syntax", return_value=True)
    @patch("generate_ai_docs.run_claude", return_value="# Only Summary")
    @patch("generate_ai_docs.build_context", return_value="ctx")
    def test_does_not_write_on_missing_sections(
        self,
        mock_ctx: MagicMock,
        mock_claude: MagicMock,
        mock_syntax: MagicMock,
        tmp_path: Path,
    ) -> None:
        with patch.object(gen, "AI_MD_PATH", tmp_path / "AI.md"):
            with pytest.raises(SystemExit):
                gen.generate_ai_md()
        assert not (tmp_path / "AI.md").exists()

    @patch("generate_ai_docs.validate_markdown_syntax", return_value=False)
    @patch("generate_ai_docs.run_claude")
    @patch("generate_ai_docs.build_context", return_value="ctx")
    def test_does_not_write_on_syntax_failure(
        self,
        mock_ctx: MagicMock,
        mock_claude: MagicMock,
        mock_syntax: MagicMock,
        tmp_path: Path,
    ) -> None:
        mock_claude.return_value = "\n".join(f"# {s}" for s in gen.REQUIRED_SECTIONS)
        with patch.object(gen, "AI_MD_PATH", tmp_path / "AI.md"):
            with pytest.raises(SystemExit):
                gen.generate_ai_md()
        assert not (tmp_path / "AI.md").exists()


class TestIdempotency:
    """Verify structural idempotency guarantee (T010, US3-AC3)."""

    def test_validate_structure_is_deterministic(self) -> None:
        content = "\n".join(f"# {s}" for s in gen.REQUIRED_SECTIONS)
        assert gen.validate_markdown_structure(content) == []
        assert gen.validate_markdown_structure(content) == []

    def test_current_ai_md_passes_structural_validation(self) -> None:
        ai_md = gen.AI_MD_PATH.read_text(encoding="utf-8")
        missing = gen.validate_markdown_structure(ai_md)
        assert missing == [], f"AI.md missing sections: {missing}"


def _full(extra: str = "") -> str:
    """A valid AI.md: every required section as a ``##`` heading with a body line."""
    return "# AI.md\n\n" + "\n\n".join(f"## {name}\n\nAbout {name}.{extra}" for name in gen.REQUIRED_SECTIONS) + "\n"


class TestContext:
    def test_reads_rst_and_md_but_not_build_output(self, tmp_path: Path) -> None:
        docs = tmp_path / "docs"
        (docs / "guides").mkdir(parents=True)
        (docs / "build" / "html").mkdir(parents=True)
        (docs / "guides" / "jarchi.rst").write_text("jArchi guide")
        (docs / "tutorial.md").write_text("tutorial")
        (docs / "build" / "html" / "copy.rst").write_text("built copy")
        (docs / "conf.py").write_text("x = 1")
        (tmp_path / "README.md").write_text("readme")
        with patch.object(gen, "DOCS_DIR", docs), patch.object(gen, "REPO_ROOT", tmp_path):
            names = [f.relative_to(tmp_path).as_posix() for f in gen.context_files()]
            context = gen.build_context()
        assert names == ["docs/guides/jarchi.rst", "docs/tutorial.md", "README.md"]
        assert "## docs/guides/jarchi.rst\n\njArchi guide" in context
        assert "built copy" not in context

    def test_real_context_covers_the_rst_guides(self) -> None:
        names = {f.name for f in gen.context_files()}
        assert {"jarchi.rst", "getting-started.rst", "README.md", "CHANGELOG.md"} <= names


class TestPrompt:
    def test_update_prompt_carries_the_current_file(self) -> None:
        prompt = gen.build_prompt("DOCS", "CURRENT AI")
        assert prompt.startswith("Update the AI.md")
        assert "keep every section" in prompt
        assert prompt.index("CURRENT AI") < prompt.index("DOCS")

    def test_scratch_prompt_without_a_current_file(self) -> None:
        prompt = gen.build_prompt("DOCS", None)
        assert prompt.startswith("Generate a structured AI.md")
        assert "API Reference" in prompt


class TestStripWrapper:
    def test_removes_preamble_and_code_fence(self) -> None:
        assert gen.strip_wrapper("```markdown\n# Title\n\nBody\n```\n") == "# Title\n\nBody\n"
        assert gen.strip_wrapper("Here is the file:\n\n# Title\nBody") == "# Title\nBody\n"

    def test_leaves_a_clean_file_alone(self) -> None:
        assert gen.strip_wrapper("# Title\n\nBody\n") == "# Title\n\nBody\n"


class TestCheckUpdate:
    def test_accepts_a_growing_update(self) -> None:
        assert gen.check_update(_full(), _full(" More.\nAnd more.")) == []

    def test_refuses_a_dropped_section(self) -> None:
        new = _full().replace("## API Reference\n\nAbout API Reference.", "")
        assert any("API Reference" in p for p in gen.check_update(_full(), new))

    def test_refuses_shrinking_unless_allowed(self) -> None:
        current = _full("\n" + "\n".join(f"line {i}" for i in range(20)))
        assert any("lines" in p for p in gen.check_update(current, _full()))
        assert gen.check_update(current, _full(), allow_shrink=True) == []


class TestUpdateRun:
    @patch("generate_ai_docs.validate_markdown_syntax", return_value=True)
    @patch("generate_ai_docs.build_context", return_value="ctx")
    def test_keeps_the_file_when_the_update_loses_content(
        self, mock_ctx: MagicMock, mock_syntax: MagicMock, tmp_path: Path
    ) -> None:
        ai_md = tmp_path / "AI.md"
        current = _full("\n" + "\n".join(f"line {i}" for i in range(20)))
        ai_md.write_text(current)
        with patch.object(gen, "AI_MD_PATH", ai_md), patch.object(gen, "run_claude", return_value=_full()):
            with pytest.raises(SystemExit):
                gen.generate_ai_md()
        assert ai_md.read_text() == current

    @patch("generate_ai_docs.validate_markdown_syntax", return_value=True)
    @patch("generate_ai_docs.build_context", return_value="ctx")
    def test_sends_the_current_file_and_writes_the_update(
        self, mock_ctx: MagicMock, mock_syntax: MagicMock, tmp_path: Path
    ) -> None:
        ai_md = tmp_path / "AI.md"
        ai_md.write_text(_full())
        updated = _full(" Updated.")
        with patch.object(gen, "AI_MD_PATH", ai_md), patch.object(gen, "run_claude", return_value=updated) as claude:
            gen.generate_ai_md()
        assert "About Summary." in claude.call_args.args[0]
        assert ai_md.read_text() == updated

    @patch("generate_ai_docs.build_context", return_value="ctx")
    def test_timeout_leaves_the_file_alone(self, mock_ctx: MagicMock, tmp_path: Path) -> None:
        ai_md = tmp_path / "AI.md"
        ai_md.write_text(_full())
        timeout = subprocess.TimeoutExpired(["claude"], 1)
        with patch.object(gen, "AI_MD_PATH", ai_md), patch.object(gen, "run_claude", side_effect=timeout):
            with pytest.raises(SystemExit):
                gen.generate_ai_md()
        assert ai_md.read_text() == _full()


class TestRunClaudeStdin:
    @patch("generate_ai_docs.subprocess.run")
    def test_prompt_goes_through_stdin(self, mock_run: MagicMock) -> None:
        mock_run.return_value = MagicMock(returncode=0, stdout="# Summary\n", stderr="")
        gen.run_claude("a very long prompt")
        assert mock_run.call_args.args[0] == ["claude", "-p"]
        assert mock_run.call_args.kwargs["input"] == "a very long prompt"


class TestSyntaxCheckSettings:
    @patch("generate_ai_docs.subprocess.run")
    def test_line_length_rule_is_off_and_repo_settings_apply(self, mock_run: MagicMock) -> None:
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
        gen.validate_markdown_syntax("# Summary\n")
        cmd = mock_run.call_args.args[0]
        assert cmd[:3] == ["pymarkdown", "--disable-rules", "md013"]
        assert mock_run.call_args.kwargs["cwd"] == gen.REPO_ROOT

    def test_committed_ai_md_passes_the_syntax_check(self) -> None:
        assert gen.validate_markdown_syntax(gen.AI_MD_PATH.read_text(encoding="utf-8"))

    @patch("generate_ai_docs.validate_markdown_syntax", return_value=False)
    @patch("generate_ai_docs.build_context", return_value="ctx")
    def test_rejected_output_is_kept_for_inspection(
        self, mock_ctx: MagicMock, mock_syntax: MagicMock, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        output = _full()
        with patch.object(gen, "AI_MD_PATH", tmp_path / "AI.md"), patch.object(gen, "run_claude", return_value=output):
            with pytest.raises(SystemExit):
                gen.generate_ai_md()
        kept = Path(capsys.readouterr().err.split("The rejected output is in ")[1].splitlines()[0])
        assert kept.read_text() == output
        kept.unlink()
