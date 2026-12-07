"""Tests of ``scripts/build_jarchi_installer.py``, the PyInstaller build of the jArchi installer."""

from __future__ import annotations

import importlib.util
import os
import stat
import sys
import tarfile
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[3]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "build_jarchi_installer", ROOT / "scripts" / "build_jarchi_installer.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = _load()


@pytest.mark.parametrize(
    ("plat", "machine", "universal", "name"),
    [
        ("darwin", "arm64", True, "pyArchimate-jArchi-installer-macos-universal2"),
        ("darwin", "x86_64", False, "pyArchimate-jArchi-installer-macos-x86_64"),
        ("linux", "aarch64", False, "pyArchimate-jArchi-installer-linux-arm64"),
        ("win32", "AMD64", False, "pyArchimate-jArchi-installer-windows-x86_64"),
    ],
)
def test_asset_name(plat: str, machine: str, universal: bool, name: str) -> None:
    assert build.asset_name(plat, machine, universal) == name


def test_data_args_bundle_every_installed_file() -> None:
    args = build.data_args(ROOT / "scripts" / "jarchi")
    pairs = [
        value.rsplit(os.pathsep, 1) for flag, value in zip(args[::2], args[1::2], strict=True) if flag == "--add-data"
    ]
    assert len(pairs) == len(args) // 2
    bundled = {str(Path(dest) / Path(src).name) for src, dest in pairs}
    expected = {str(Path(name)) for name in (*build.install.SCRIPT_FILES, build.install.SETTINGS_FILE)}
    assert bundled == expected
    assert all(Path(src).is_file() for src, _dest in pairs)


def test_pyinstaller_command(tmp_path: Path) -> None:
    cmd = build.pyinstaller_command(tmp_path, universal=True)
    assert cmd[:3] == [sys.executable, "-m", "PyInstaller"]
    assert "--onefile" in cmd
    assert cmd[cmd.index("--target-arch") + 1] == "universal2"
    assert cmd[-1].endswith("install.py")
    assert "--target-arch" not in build.pyinstaller_command(tmp_path, universal=False)


@pytest.fixture
def binary(tmp_path: Path) -> Path:
    path: Path = tmp_path / "bin" / str(build.EXE)
    path.parent.mkdir()
    path.write_bytes(b"\x7fELF fake")
    return path


def test_package_macos_zip_keeps_executable_flag(binary: Path, tmp_path: Path) -> None:
    out = build.package(binary, tmp_path / "dist", "name", "darwin")
    assert out.name == "name.zip"
    with zipfile.ZipFile(out) as archive:
        info = archive.getinfo(build.EXE)
        assert stat.S_IMODE(info.external_attr >> 16) == 0o755
        assert archive.read(build.EXE) == b"\x7fELF fake"


def test_package_linux_tar(binary: Path, tmp_path: Path) -> None:
    binary.chmod(0o755)
    out = build.package(binary, tmp_path / "dist", "name", "linux")
    assert out.name == "name.tar.gz"
    with tarfile.open(out) as archive:
        assert archive.getnames() == [build.EXE]


def test_package_windows_exe(binary: Path, tmp_path: Path) -> None:
    out = build.package(binary, tmp_path / "dist", "name", "win32")
    assert out.name == "name.exe"
    assert out.read_bytes() == binary.read_bytes()


def test_is_universal2_without_lipo() -> None:
    assert build.is_universal2("/no/such/python") is False
