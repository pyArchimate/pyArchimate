#!/usr/bin/env python3
"""Build the stand-alone jArchi installer with PyInstaller (feature 021, FR-017).

The installer is ``scripts/jarchi/install.py``. This script freezes it into one executable,
with the jArchi scripts inside, so that Archi users can download a single file from the
GitHub release instead of the repository. Build on each OS, with the Python to bundle::

    python -m pip install "pyinstaller>=6.10"
    python scripts/build_jarchi_installer.py

The result is in ``dist/``, named for the OS and CPU it runs on:

- ``pyArchimate-jArchi-installer-macos-universal2.zip`` (``-x86_64`` or ``-arm64`` when the
  building Python is not universal2); a zip keeps the executable flag, a plain download
  does not;
- ``pyArchimate-jArchi-installer-linux-x86_64.tar.gz``;
- ``pyArchimate-jArchi-installer-windows-x86_64.exe``.

``--smoke`` then runs the built executable with ``--help``.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
JARCHI = ROOT / "scripts" / "jarchi"
EXE = "pyarchimate-jarchi-installer"
PREFIX = "pyArchimate-jArchi-installer"


def _load_installer() -> ModuleType:
    """``scripts/jarchi/install.py``, for the list of files to bundle."""
    spec = importlib.util.spec_from_file_location("jarchi_install", JARCHI / "install.py")
    if spec is None or spec.loader is None:
        raise ImportError(JARCHI / "install.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


install = _load_installer()

MACHINES = {"amd64": "x86_64", "x86_64": "x86_64", "x64": "x86_64", "arm64": "arm64", "aarch64": "arm64"}


def os_name(plat: str) -> str:
    if plat == "darwin":
        return "macos"
    if plat.startswith("win"):
        return "windows"
    return "linux"


def is_universal2(python: str) -> bool:
    """True when ``python`` (macOS) holds both x86_64 and arm64 code, as python.org builds do."""
    try:
        archs = subprocess.run(["lipo", "-archs", python], capture_output=True, text=True, check=False).stdout
    except OSError:
        return False
    return {"x86_64", "arm64"} <= set(archs.split())


def arch_name(plat: str, machine: str, universal: bool) -> str:
    if plat == "darwin" and universal:
        return "universal2"
    return MACHINES.get(machine.lower(), machine.lower())


def asset_name(plat: str, machine: str, universal: bool) -> str:
    """The release file name, without extension."""
    return f"{PREFIX}-{os_name(plat)}-{arch_name(plat, machine, universal)}"


def data_args(source: Path) -> list[str]:
    """``--add-data`` options that put the jArchi files at the root of the bundle."""
    args = []
    for name in (*install.SCRIPT_FILES, install.SETTINGS_FILE):
        dest = str(Path(name).parent)  # "." or "lib"
        args += ["--add-data", f"{source / name}{os.pathsep}{dest}"]
    return args


def pyinstaller_command(work: Path, universal: bool) -> list[str]:
    cmd = [sys.executable, "-m", "PyInstaller", "--onefile", "--console", "--clean", "--noconfirm"]
    cmd += ["--name", EXE, "--distpath", str(work / "dist"), "--workpath", str(work / "build")]
    cmd += ["--specpath", str(work), *data_args(JARCHI)]
    if universal:
        cmd += ["--target-arch", "universal2"]
    return [*cmd, str(JARCHI / "install.py")]


def _verify_binary(binary: Path) -> Path:
    """Resolve ``binary`` and confirm PyInstaller actually produced a file there."""
    source = binary.resolve(strict=True)
    if not source.is_file():
        raise ValueError(f"installer executable is not a file: {source}")
    return source


def package(binary: Path, dist: Path, name: str, plat: str) -> Path:
    """Put ``binary`` in the release file: zip (macOS), tar.gz (Linux) or the bare .exe (Windows)."""
    dist.mkdir(parents=True, exist_ok=True)
    source = _verify_binary(binary)
    if plat.startswith("win"):
        out = dist / f"{name}.exe"
        shutil.copyfile(source, out)
    elif plat == "darwin":
        out = dist / f"{name}.zip"
        info = zipfile.ZipInfo(EXE)
        info.external_attr = 0o100755 << 16  # regular file, rwxr-xr-x: Archive Utility keeps it
        info.compress_type = zipfile.ZIP_DEFLATED
        with zipfile.ZipFile(out, "w") as archive:
            archive.writestr(info, source.read_bytes())
    else:
        out = dist / f"{name}.tar.gz"
        with tarfile.open(out, "w:gz") as archive:
            archive.add(source, arcname=EXE)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the stand-alone jArchi installer.")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist", help="output folder (default: dist/)")
    parser.add_argument(
        "--work", type=Path, default=ROOT / "build" / "jarchi-installer", help="PyInstaller work folder"
    )
    parser.add_argument("--smoke", action="store_true", help="run the built executable with --help")
    args = parser.parse_args(argv)

    universal = sys.platform == "darwin" and is_universal2(sys.executable)
    subprocess.run(pyinstaller_command(args.work, universal), check=True, shell=False)
    binary = args.work / "dist" / (EXE + (".exe" if sys.platform.startswith("win") else ""))
    if args.smoke:
        smoke_binary = _verify_binary(binary)
        subprocess.run([str(smoke_binary), "--help"], check=True, stdout=subprocess.DEVNULL, shell=False)
    out = package(binary, args.dist, asset_name(sys.platform, platform.machine(), universal), sys.platform)
    print(f"Built {out} ({out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
