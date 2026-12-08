"""Tests of the jArchi installer, ``scripts/jarchi/install.py`` (feature 021, FR-017)."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[3]
JARCHI = ROOT / "scripts" / "jarchi"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("jarchi_install", JARCHI / "install.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


install = _load()
VERSION_JSON = json.dumps({"pyarchimate_version": "2.5.0", "protocol": 1, "operations": ["route", "layout"]})


class FakeRun:
    """Records commands; answers the bridge version check, creates the venv Python."""

    def __init__(self, version_json: str = VERSION_JSON) -> None:
        self.calls: list[list[str]] = []
        self.version_json = version_json

    def __call__(self, cmd: Sequence[str]) -> str:
        self.calls.append(list(cmd))
        if cmd[1:3] == ["-m", "venv"]:
            python = install.venv_python(Path(cmd[3]), sys.platform)
            python.parent.mkdir(parents=True)
            python.touch()
        if cmd[-2:] == ["pyArchimate.bridge", "version"]:
            return self.version_json
        return ""


def answers(mapping: dict[str, str]) -> Callable[[str, str], str]:
    """An ``ask`` that answers by question prefix and keeps the default otherwise."""

    def ask(question: str, default: str) -> str:
        for prefix, answer in mapping.items():
            if question.startswith(prefix):
                return answer
        return default

    return ask


# --- default paths --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("version", "ok"),
    [((3, 9), False), ((3, 10), False), ((3, 11), True), ((3, 14), True), ((3, 15), False)],
)
def test_python_supported(version: tuple[int, int], ok: bool) -> None:
    assert install.python_supported(version) is ok


def test_venv_python_per_platform() -> None:
    venv = Path("/v")
    assert install.venv_python(venv, "darwin") == venv / "bin" / "python"
    assert install.venv_python(venv, "linux") == venv / "bin" / "python"
    assert install.venv_python(venv, "win32") == venv / "Scripts" / "python.exe"


def test_archi_data_dir_per_platform(tmp_path: Path) -> None:
    home = tmp_path
    assert install.archi_data_dir("darwin", {}, home) == home / "Library" / "Application Support" / "Archi"
    assert install.archi_data_dir("linux", {}, home) == home / ".archi"
    assert (
        install.archi_data_dir("win32", {"APPDATA": str(tmp_path / "Roaming")}, home) == tmp_path / "Roaming" / "Archi"
    )


def test_default_scripts_dir_is_jarchi_default(tmp_path: Path) -> None:
    assert install.default_scripts_dir("linux", {}, tmp_path) == tmp_path / "Documents" / "Archi" / "scripts"


def test_default_scripts_dir_reads_jarchi_preferences(tmp_path: Path) -> None:
    prefs = install.archi_data_dir("win32", {"APPDATA": str(tmp_path)}, tmp_path) / install.JARCHI_PREFS
    prefs.parent.mkdir(parents=True)
    prefs.write_text("eclipse.preferences.version=1\nscriptsFolder=D\\:\\\\Work\\\\scripts\n", encoding="utf-8")

    found = install.default_scripts_dir("win32", {"APPDATA": str(tmp_path)}, tmp_path)

    assert str(found) == "D:\\Work\\scripts"


# --- settings and scripts -------------------------------------------------------------


def test_set_python_keeps_other_settings_and_escapes_backslashes() -> None:
    template = (JARCHI / "pyarchimate-settings.js").read_text(encoding="utf-8")
    edited = template.replace("var GRID_SIZE = 80;", "var GRID_SIZE = 120;")

    result = install.set_python(edited, Path("C:\\Users\\me\\.venvs\\pyarchimate\\Scripts\\python.exe"))

    assert 'var PYTHON = "C:\\\\Users\\\\me\\\\.venvs\\\\pyarchimate\\\\Scripts\\\\python.exe";' in result
    assert "var GRID_SIZE = 120;" in result
    changed = [i for i, (a, b) in enumerate(zip(edited.splitlines(), result.splitlines(), strict=True)) if a != b]
    assert len(changed) == 1
    assert result.splitlines()[changed[0]].startswith("var PYTHON = ")


def test_set_python_without_python_line_fails() -> None:
    with pytest.raises(install.InstallError, match="PYTHON"):
        install.set_python("var GRID_SIZE = 80;\n", Path("/p"))


def test_install_scripts_new_folder(tmp_path: Path) -> None:
    target = tmp_path / "scripts" / "pyArchimate"

    python = tmp_path / "py" / "python"
    state = install.install_scripts(JARCHI, target, python)

    assert state == "installed"
    for name in install.SCRIPT_FILES:
        assert (target / name).read_bytes() == (JARCHI / name).read_bytes()
    assert f"var PYTHON = {json.dumps(str(python))};" in (target / install.SETTINGS_FILE).read_text(encoding="utf-8")
    assert not (target / "install.py").exists()
    assert not (target / "spike").exists()


def test_install_scripts_update_keeps_user_settings(tmp_path: Path) -> None:
    target = tmp_path / "pyArchimate"
    install.install_scripts(JARCHI, target, Path("/old/python"))
    settings = target / install.SETTINGS_FILE
    settings.write_text(settings.read_text(encoding="utf-8").replace("var GRID_SIZE = 80;", "var GRID_SIZE = 150;"))
    (target / "lib" / "bridge.js").write_text("// stale", encoding="utf-8")

    new_python = tmp_path / "new" / "python"
    state = install.install_scripts(JARCHI, target, new_python)

    text = settings.read_text(encoding="utf-8")
    assert state == "updated"
    assert "var GRID_SIZE = 150;" in text
    assert f"var PYTHON = {json.dumps(str(new_python))};" in text
    assert (target / "lib" / "bridge.js").read_bytes() == (JARCHI / "lib" / "bridge.js").read_bytes()


@pytest.mark.skipif(sys.platform.startswith("win"), reason="symlinks need extra rights on Windows")
def test_install_scripts_refuses_a_link(tmp_path: Path) -> None:
    target = tmp_path / "pyArchimate"
    os.symlink(JARCHI, target)

    with pytest.raises(install.InstallError, match="is a link"):
        install.install_scripts(JARCHI, target, Path("/p"))


def test_install_scripts_missing_source_files(tmp_path: Path) -> None:
    with pytest.raises(install.InstallError, match="files missing"):
        install.install_scripts(tmp_path, tmp_path / "out", Path("/p"))


def test_check_bridge_rejects_other_protocol() -> None:
    old = json.dumps({"pyarchimate_version": "2.4.1", "protocol": 0})
    run = FakeRun(old)
    with pytest.raises(install.InstallError, match="protocol 1"):
        install.check_bridge(Path("/p"), run)


def test_check_bridge_rejects_garbage() -> None:
    run = FakeRun("Traceback ...")
    with pytest.raises(install.InstallError, match="unexpected answer"):
        install.check_bridge(Path("/p"), run)


def test_run_command_reports_failure() -> None:
    with pytest.raises(install.InstallError, match="this command failed"):
        install.run_command([sys.executable, "-c", "import sys; sys.exit('boom')"])
    assert install.run_command([sys.executable, "-c", "print('hi')"]).strip() == "hi"


def test_run_command_missing_program() -> None:
    with pytest.raises(install.InstallError, match="could not start"):
        install.run_command(["/no/such/program"])


# --- whole run ------------------------------------------------------------------------


def test_main_creates_venv_and_installs(tmp_path: Path) -> None:
    run, lines = FakeRun(), list[str]()
    venv, scripts = tmp_path / "venv", tmp_path / "scripts"
    scripts.mkdir()
    ask = answers({"Folder for": str(venv), "Archi's scripts": str(scripts)})

    code = install.main(["--package", "/src/pyArchimate"], ask=ask, run=run, out=lines.append)

    python = install.venv_python(venv, sys.platform)
    assert code == 0, lines
    assert run.calls[0] == [sys.executable, "-m", "venv", str(venv)]
    assert run.calls[1][:4] == [str(python), "-m", "pip", "install"]
    assert run.calls[1][-1] == "/src/pyArchimate"
    assert json.dumps(str(python)) in (scripts / "pyArchimate" / install.SETTINGS_FILE).read_text(encoding="utf-8")
    assert any("Refresh" in line for line in lines)


def test_main_reuses_existing_venv(tmp_path: Path) -> None:
    venv = tmp_path / "venv"
    python = install.venv_python(venv, sys.platform)
    python.parent.mkdir(parents=True)
    python.touch()
    run = FakeRun()

    code = install.main(["--yes", "--venv", str(venv), "--scripts-dir", str(tmp_path)], run=run, out=lambda _s: None)

    assert code == 0
    assert all(call[1:3] != ["-m", "venv"] for call in run.calls)


def test_main_with_existing_python_skips_pip(tmp_path: Path) -> None:
    run = FakeRun()

    code = install.main(
        ["--yes", "--python", "/opt/py/bin/python", "--scripts-dir", str(tmp_path)], run=run, out=lambda _s: None
    )

    assert code == 0
    assert run.calls == [[str(Path("/opt/py/bin/python").absolute()), "-m", "pyArchimate.bridge", "version"]]


def test_main_creates_missing_scripts_dir_when_confirmed(tmp_path: Path) -> None:
    scripts = tmp_path / "new" / "scripts"

    code = install.main(["--yes", "--python", "/p", "--scripts-dir", str(scripts)], run=FakeRun(), out=lambda _s: None)

    assert code == 0
    assert (scripts / "pyArchimate" / install.SETTINGS_FILE).is_file()


def test_main_stops_when_scripts_dir_creation_declined(tmp_path: Path) -> None:
    lines: list[str] = []
    scripts = tmp_path / "missing"

    code = install.main(
        ["--python", "/p", "--scripts-dir", str(scripts)],
        ask=answers({"Create it": "n"}),
        run=FakeRun(),
        out=lines.append,
    )

    assert code == 1
    assert not scripts.exists()
    assert lines[-1].startswith("Error: no scripts folder")


def test_main_reports_step_failure(tmp_path: Path) -> None:
    lines: list[str] = []

    def failing(cmd: Sequence[str]) -> str:
        raise install.InstallError("pip broke")

    code = install.main(["--yes", "--venv", str(tmp_path / "v")], run=failing, out=lines.append)

    assert code == 1
    assert lines[-1] == "Error: pip broke"


def test_main_cancelled() -> None:
    def cancel(question: str, default: str) -> str:
        raise KeyboardInterrupt

    assert install.main([], ask=cancel, run=FakeRun(), out=lambda _s: None) == 130


def _probe(answers_by_cmd: dict[str, str]) -> Callable[[Sequence[str]], str | None]:
    def probe(cmd: Sequence[str]) -> str | None:
        return answers_by_cmd.get(" ".join(cmd))

    return probe


def test_python_candidates_per_platform() -> None:
    assert install.python_candidates("win32")[0] == ["py", "-3.14"]
    assert install.python_candidates("win32")[-1] == ["python"]
    assert install.python_candidates("linux")[:2] == [["python3.14"], ["python3.13"]]
    assert ["/Library/Frameworks/Python.framework/Versions/3.12/bin/python3"] in install.python_candidates("darwin")
    assert all(cmd[0] != "/opt/homebrew/bin/python3" for cmd in install.python_candidates("linux"))


def test_find_base_python_skips_old_and_broken_pythons() -> None:
    probe = _probe(
        {
            "python3.14": "garbage",
            "python3.12": "3 12 /usr/local/bin/python 3.12",
            "python3": "3 9 /usr/bin/python3",
        }
    )
    assert install.find_base_python("linux", probe) == Path("/usr/local/bin/python 3.12")
    assert install.find_base_python("linux", _probe({"python3": "3 9 /usr/bin/python3"})) is None


def test_main_frozen_creates_venv_with_found_python(tmp_path: Path) -> None:
    run, venv = FakeRun(), tmp_path / "venv"
    probe = _probe({"python3.13": "3 13 /found/python3.13", "py -3.13": "3 13 C:\\Py313\\python.exe"})

    code = install.main(
        ["--yes", "--venv", str(venv), "--scripts-dir", str(tmp_path)],
        run=run,
        out=lambda _line: None,
        probe=probe,
        frozen=True,
    )

    assert code == 0
    assert run.calls[0][1:] == ["-m", "venv", str(venv)]
    assert run.calls[0][0] in {"/found/python3.13", "C:\\Py313\\python.exe"}


def test_main_frozen_without_python_explains(tmp_path: Path) -> None:
    lines: list[str] = []

    code = install.main(
        ["--yes", "--venv", str(tmp_path / "v"), "--scripts-dir", str(tmp_path)],
        run=FakeRun(),
        out=lines.append,
        probe=lambda _cmd: None,
        frozen=True,
    )

    assert code == 1
    assert "no Python 3.11 to 3.14 found" in lines[-1]
    assert "https://www.python.org/downloads/" in lines[-1]


def test_main_base_python_option_wins(tmp_path: Path) -> None:
    run = FakeRun()

    code = install.main(
        ["--yes", "--venv", str(tmp_path / "v"), "--scripts-dir", str(tmp_path), "--base-python", "/my/python"],
        run=run,
        out=lambda _line: None,
        probe=lambda _cmd: None,
        frozen=True,
    )

    assert code == 0
    assert run.calls[0][0] == str(Path("/my/python"))


def test_bundle_dir_inside_pyinstaller_build(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    assert install.bundle_dir() == JARCHI
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert install.bundle_dir() == tmp_path


def test_probe_python_runs_the_probe() -> None:
    answer = install.probe_python([sys.executable])
    assert answer is not None
    assert answer.split(maxsplit=2)[:2] == [str(sys.version_info[0]), str(sys.version_info[1])]
    assert install.probe_python(["/no/such/python"]) is None


def test_make_ask_uses_default_without_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _prompt: "")
    assert install.make_ask(False)("Q?", "dflt") == "dflt"
    monkeypatch.setattr("builtins.input", lambda _prompt: "  other ")
    assert install.make_ask(False)("Q?", "dflt") == "other"
    assert install.make_ask(True)("Q?", "dflt") == "dflt"


def test_crossing_ordering_setting_in_template_and_defaulted_by_lib(tmp_path: Path) -> None:
    """Feature 022: a fresh install offers CROSSING_ORDERING; an older settings file without it
    keeps working because lib/bridge.js defaults the missing variable to true."""
    target = tmp_path / "pyArchimate"
    install.install_scripts(JARCHI, target, Path("/usr/bin/python3"))
    assert "var CROSSING_ORDERING = true;" in (target / install.SETTINGS_FILE).read_text(encoding="utf-8")
    lib = (JARCHI / "lib" / "bridge.js").read_text(encoding="utf-8")
    assert 'CROSSING_ORDERING: typeof CROSSING_ORDERING === "undefined" ? true : CROSSING_ORDERING' in lib
    assert "crossing_ordering: s.CROSSING_ORDERING" in lib
