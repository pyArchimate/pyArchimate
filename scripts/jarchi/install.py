#!/usr/bin/env python3
"""Install pyArchimate for Archi: a Python environment with pyArchimate, and the jArchi scripts.

Run it from the unzipped pyArchimate repository, with a Python 3.11 to 3.14::

    python3 scripts/jarchi/install.py          (macOS, Linux)
    py -3 scripts\\jarchi\\install.py          (Windows)

or run the stand-alone installer attached to each GitHub release, built from this file with
PyInstaller (``scripts/build_jarchi_installer.py``). Either way a Python 3.11 to 3.14 must be
installed: pyArchimate runs in it. When the installer itself does not run in such a Python
(the stand-alone build, or an older ``python3``), it looks for one and asks before using it.

It does three things, and asks for each path first, showing the default in brackets (press
Enter to keep it):

1. creates a Python environment (default ``~/.venvs/pyarchimate``) and installs pyArchimate
   in it, then checks that pyArchimate answers;
2. copies the two scripts into Archi's scripts folder (default: the folder set in jArchi's
   preferences, else ``~/Documents/Archi/scripts``), in a sub-folder ``pyArchimate``;
3. writes the path of that Python into ``pyarchimate-settings.js``. An existing settings
   file is kept: only its ``PYTHON`` line changes.

Run it again to update: the environment and the scripts are upgraded in place.
``--yes`` uses the defaults (or the paths given as options) without asking.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

MIN_PYTHON = (3, 11)
MAX_PYTHON = (3, 14)  # inclusive
PROTOCOL = 1
DEFAULT_PACKAGE = "pyArchimate>=2.5"
FOLDER_NAME = "pyArchimate"
SCRIPT_FILES = ("pyArchimate Auto-Route.ajs", "pyArchimate Auto-Layout.ajs", "README.md", "lib/bridge.js")
SETTINGS_FILE = "pyarchimate-settings.js"
FROZEN = bool(getattr(sys, "frozen", False))  # True in the PyInstaller build
PROBE = 'import sys; print(sys.version_info[0], sys.version_info[1], getattr(sys, "_base_executable", sys.executable))'
PYTHON_LINE = re.compile(r"^var PYTHON = .*;[ \t]*$", re.MULTILINE)
# jArchi stores a changed scripts folder in this Eclipse preference file of Archi's data folder.
JARCHI_PREFS = Path(".metadata/.plugins/org.eclipse.core.runtime/.settings/com.archimatetool.script.prefs")
JARCHI_PREF_KEY = "scriptsFolder"

Ask = Callable[[str, str], str]
Run = Callable[[Sequence[str]], str]
Out = Callable[[str], None]
Probe = Callable[[Sequence[str]], "str | None"]


class InstallError(Exception):
    """A step failed. The message says what went wrong and what to do."""


# ---------------------------------------------------------------------------------------
# Default paths


def python_supported(version: tuple[int, int]) -> bool:
    """True when ``version`` (major, minor) is a Python that pyArchimate supports."""
    return MIN_PYTHON <= version <= MAX_PYTHON


def bundle_dir() -> Path:
    """The folder holding the scripts to copy: next to install.py, or inside the PyInstaller build."""
    bundled = getattr(sys, "_MEIPASS", None)
    return Path(bundled) if bundled else Path(__file__).resolve().parent


def python_candidates(platform: str) -> list[list[str]]:
    """Commands that may start a Python 3.11 to 3.14, newest first, on ``platform``."""
    minors = range(MAX_PYTHON[1], MIN_PYTHON[1] - 1, -1)
    if platform.startswith("win"):
        return [["py", f"-3.{minor}"] for minor in minors] + [["python"]]
    candidates = [[f"python3.{minor}"] for minor in minors] + [["python3"]]
    if platform == "darwin":  # python.org and Homebrew, often missing from the PATH of a double-click
        candidates += [[f"/Library/Frameworks/Python.framework/Versions/3.{minor}/bin/python3"] for minor in minors]
        candidates += [["/opt/homebrew/bin/python3"], ["/usr/local/bin/python3"]]
    return candidates


def find_base_python(platform: str, probe: Probe) -> Path | None:
    """The first supported Python among ``python_candidates``, as its full path, or None."""
    for cmd in python_candidates(platform):
        parts = (probe(cmd) or "").strip().split(maxsplit=2)
        if len(parts) != 3 or not (parts[0].isdigit() and parts[1].isdigit()):
            continue
        if python_supported((int(parts[0]), int(parts[1]))):
            return Path(parts[2])
    return None


def default_venv(home: Path) -> Path:
    return home / ".venvs" / "pyarchimate"


def venv_python(venv: Path, platform: str) -> Path:
    """The interpreter of a virtual environment, on ``platform`` (``sys.platform``)."""
    if platform.startswith("win"):
        return venv / "Scripts" / "python.exe"
    return venv / "bin" / "python"


def archi_data_dir(platform: str, env: Mapping[str, str], home: Path) -> Path:
    """Archi's user data folder (where its preferences are kept)."""
    if platform == "darwin":
        return home / "Library" / "Application Support" / "Archi"
    if platform.startswith("win"):
        return Path(env.get("APPDATA", str(home / "AppData" / "Roaming"))) / "Archi"
    return home / ".archi"


def _unescape_pref(value: str) -> str:
    """Undo the Java properties escaping of a preference value (``C\\:\\\\Users`` -> ``C:\\Users``)."""
    return re.sub(r"\\(.)", r"\1", value.strip())


def scripts_folder_from_prefs(data_dir: Path) -> Path | None:
    """The scripts folder set in jArchi's preferences, or None when it was never changed."""
    prefs = data_dir / JARCHI_PREFS
    if not prefs.is_file():
        return None
    for line in prefs.read_text(encoding="utf-8", errors="replace").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == JARCHI_PREF_KEY and value.strip():
            return Path(_unescape_pref(value))
    return None


def default_scripts_dir(platform: str, env: Mapping[str, str], home: Path) -> Path:
    """jArchi's scripts folder: the one set in its preferences, else jArchi's own default."""
    from_prefs = scripts_folder_from_prefs(archi_data_dir(platform, env, home))
    return from_prefs or home / "Documents" / "Archi" / "scripts"


# ---------------------------------------------------------------------------------------
# Steps


def run_command(cmd: Sequence[str]) -> str:
    """Run ``cmd`` and return its standard output; raise InstallError when it fails."""
    try:
        done = subprocess.run(list(cmd), capture_output=True, text=True, check=False)
    except OSError as exc:
        raise InstallError(f"could not start {cmd[0]}: {exc}") from exc
    if done.returncode != 0:
        tail = "\n".join((done.stderr or done.stdout).strip().splitlines()[-15:])
        raise InstallError(f"this command failed:\n  {' '.join(cmd)}\n{tail}")
    return done.stdout


def probe_python(cmd: Sequence[str]) -> str | None:
    """Run ``PROBE`` with ``cmd``; None when the command does not exist or fails."""
    try:
        return run_command([*cmd, "-c", PROBE])
    except InstallError:
        return None


def setup_python(venv: Path, package: str, platform: str, run: Run, out: Out, base_python: Callable[[], Path]) -> Path:
    """Create the environment if needed, install or upgrade pyArchimate in it, return its Python.

    ``base_python`` gives the Python that creates the environment; it is called only when the
    environment does not exist yet.
    """
    python = venv_python(venv, platform)
    if python.exists():
        out(f"  Using the existing environment {venv}")
    else:
        base = base_python()
        out(f"  Creating the environment {venv} with {base}")
        run([str(base), "-m", "venv", str(venv)])
    out(f"  Installing {package} (this can take a minute)")
    run([str(python), "-m", "pip", "install", "--upgrade", "--disable-pip-version-check", package])
    return python


def check_bridge(python: Path, run: Run) -> str:
    """Check that ``python`` runs pyArchimate with the bridge protocol the scripts need."""
    output = run([str(python), "-m", "pyArchimate.bridge", "version"])
    try:
        info = json.loads(output)
    except ValueError as exc:
        raise InstallError(f"unexpected answer from pyArchimate: {output.strip()[:200]}") from exc
    if info.get("protocol") != PROTOCOL:
        raise InstallError(
            f"pyArchimate {info.get('pyarchimate_version')} speaks bridge protocol {info.get('protocol')};"
            f" the scripts need protocol {PROTOCOL} (pyArchimate >= 2.5.0)"
        )
    return str(info.get("pyarchimate_version", "?"))


def set_python(settings: str, python: Path) -> str:
    """Return ``settings`` (the text of pyarchimate-settings.js) with ``PYTHON`` set to ``python``."""
    line = f"var PYTHON = {json.dumps(str(python))};"  # a JSON string is a valid JS string literal
    if PYTHON_LINE.search(settings) is None:
        raise InstallError(f"no 'var PYTHON = ...;' line found in {SETTINGS_FILE}")
    return PYTHON_LINE.sub(lambda _match: line, settings, count=1)


def install_scripts(source: Path, target: Path, python: Path) -> str:
    """Copy the scripts from ``source`` into ``target`` and point the settings at ``python``.

    Returns ``"installed"`` for a new folder and ``"updated"`` when it already existed. An
    existing settings file keeps all its values except ``PYTHON``.
    """
    missing = [name for name in (*SCRIPT_FILES, SETTINGS_FILE) if not (source / name).is_file()]
    if missing:
        raise InstallError(f"files missing from {source}: {', '.join(missing)}")
    if target.is_symlink():
        raise InstallError(f"{target} is a link to {os.readlink(target)}; remove it, or choose another folder")
    if target.exists() and not target.is_dir():
        raise InstallError(f"{target} exists and is not a folder")
    state = "updated" if target.exists() else "installed"
    for name in SCRIPT_FILES:
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, target / name)
    settings = target / SETTINGS_FILE
    template = settings if settings.is_file() else source / SETTINGS_FILE
    settings.write_text(set_python(template.read_text(encoding="utf-8"), python), encoding="utf-8")
    return state


# ---------------------------------------------------------------------------------------
# Command line


def make_ask(assume_yes: bool) -> Ask:
    """A prompt that shows the default in brackets; Enter keeps it. ``--yes`` never asks."""

    def ask(question: str, default: str) -> str:
        if assume_yes or not sys.stdin.isatty():
            return default
        answer = input(f"{question}\n  [{default}]: ").strip()
        return answer or default

    return ask


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="install.py",
        description="Install pyArchimate and its jArchi scripts for Archi.",
    )
    parser.add_argument("--yes", "-y", action="store_true", help="use the defaults without asking")
    parser.add_argument("--venv", type=Path, help="folder of the Python environment to create or reuse")
    parser.add_argument(
        "--python",
        type=Path,
        help="use this Python, which already has pyArchimate, instead of creating an environment",
    )
    parser.add_argument("--base-python", type=Path, help="the Python 3.11 to 3.14 that creates the environment")
    parser.add_argument("--scripts-dir", type=Path, help="Archi's scripts folder (Preferences > Scripting)")
    parser.add_argument(
        "--package",
        default=DEFAULT_PACKAGE,
        help=f"what pip installs (default: {DEFAULT_PACKAGE!r}); a local folder or wheel also works",
    )
    return parser.parse_args(argv)


def _choose_base_python(args: argparse.Namespace, ask: Ask, probe: Probe, frozen: bool) -> Path:
    if args.base_python is not None:
        return Path(args.base_python).expanduser()
    if not frozen and python_supported((sys.version_info.major, sys.version_info.minor)):
        return Path(sys.executable)
    found = find_base_python(sys.platform, probe)
    answer = ask("Python 3.11 to 3.14 to create the environment with?", str(found) if found else "")
    if not answer:
        raise InstallError(
            "no Python 3.11 to 3.14 found. Install one from https://www.python.org/downloads/"
            " and run the installer again (or give its path with --base-python)"
        )
    return Path(answer).expanduser()


def _choose_python(args: argparse.Namespace, ask: Ask, run: Run, out: Out, probe: Probe, frozen: bool) -> Path:
    if args.python is not None:
        return Path(args.python).expanduser().absolute()
    default = args.venv or default_venv(Path.home())
    venv = Path(ask("Folder for pyArchimate's Python environment?", str(default))).expanduser().absolute()
    return setup_python(
        venv, args.package, sys.platform, run, out, lambda: _choose_base_python(args, ask, probe, frozen)
    )


def _choose_scripts_dir(args: argparse.Namespace, ask: Ask, out: Out) -> Path:
    default = args.scripts_dir or default_scripts_dir(sys.platform, os.environ, Path.home())
    scripts_dir = Path(ask("Archi's scripts folder (Preferences > Scripting)?", str(default))).expanduser()
    if scripts_dir.is_dir():
        return scripts_dir
    out(f"  {scripts_dir} does not exist. Is jArchi installed? Its folder is shown in Preferences > Scripting.")
    if not ask("Create it? (y/n)", "y").strip().lower().startswith("y"):
        raise InstallError("no scripts folder; run install.py again with the right one")
    scripts_dir.mkdir(parents=True)
    return scripts_dir


def main(
    argv: Sequence[str] | None = None,
    ask: Ask | None = None,
    run: Run = run_command,
    out: Out = print,
    probe: Probe = probe_python,
    frozen: bool = FROZEN,
) -> int:
    """Run the installer. Returns the exit code: 0 done, 1 failed, 130 cancelled."""
    args = parse_args(argv)
    ask = ask or make_ask(args.yes)
    try:
        out("1/3 pyArchimate")
        python = _choose_python(args, ask, run, out, probe, frozen)
        out(f"  pyArchimate {check_bridge(python, run)} works with {python}")
        out("2/3 Scripts")
        target = _choose_scripts_dir(args, ask, out) / FOLDER_NAME
        state = install_scripts(bundle_dir(), target, python)
        out(f"  Scripts {state} in {target}")
        out("3/3 Settings")
        out(f"  PYTHON set in {target / SETTINGS_FILE}")
    except InstallError as exc:
        out(f"Error: {exc}")
        return 1
    except (KeyboardInterrupt, EOFError):
        out("\nCancelled.")
        return 130
    out(
        "Done. In Archi, open the Scripts Manager (Window > Scripts Manager) and click Refresh:"
        " the pyArchimate folder shows Auto-Layout and Auto-Route."
    )
    return 0


def _run_and_wait() -> int:
    """Run ``main``; in the stand-alone build, keep a double-clicked window open at the end."""
    code = main()
    if FROZEN and sys.stdin.isatty() and not {"--yes", "-y"} & set(sys.argv[1:]):
        with contextlib.suppress(KeyboardInterrupt, EOFError):
            input("Press Enter to close this window.")
    return code


if __name__ == "__main__":
    sys.exit(_run_and_wait())
