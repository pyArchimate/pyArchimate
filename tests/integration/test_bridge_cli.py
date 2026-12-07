"""`python -m pyArchimate.bridge` command line (feature 021, contracts/cli.md)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from tests.helpers.subprocess_env import src_env

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "bridge"
SCHEMA = json.loads((ROOT / "specs/021-jarchi-layout-bridge/contracts/bridge-protocol.schema.json").read_text())


def bridge(*args: str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pyArchimate.bridge", *args],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
        env=src_env(),
    )


def validate(definition: str, doc: dict) -> None:
    Draft202012Validator({"$ref": f"#/$defs/{definition}", "$defs": SCHEMA["$defs"]}).validate(doc)


def test_version() -> None:
    proc = bridge("version")
    assert proc.returncode == 0, proc.stderr
    doc = json.loads(proc.stdout)
    assert doc["protocol"] == 1
    assert doc["operations"] == ["route", "layout"]
    assert isinstance(doc["pyarchimate_version"], str)


def test_run_from_file_stdout_is_only_json() -> None:
    proc = bridge("run", "--in", str(FIXTURES / "minimal_route.request.json"))
    assert proc.returncode == 0, proc.stderr
    doc = json.loads(proc.stdout)  # fails if anything else was printed
    validate("response", doc)
    assert doc["status"] == "ok"
    assert doc["views"][0]["status"] in ("updated", "unchanged")


def test_run_from_stdin() -> None:
    proc = bridge("run", stdin=(FIXTURES / "minimal_route.request.json").read_text(encoding="utf-8"))
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["status"] == "ok"


def test_run_to_out_file(tmp_path: Path) -> None:
    out = tmp_path / "resp.json"
    proc = bridge("run", "--in", str(FIXTURES / "nested_layout.request.json"), "--out", str(out))
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == ""
    validate("response", json.loads(out.read_text(encoding="utf-8")))


@pytest.mark.parametrize(
    ("payload", "code"),
    [("not json", "BAD_REQUEST"), ('{"protocol": 2, "operation": "route", "views": []}', "PROTOCOL_MISMATCH")],
)
def test_request_errors_exit_2(payload: str, code: str) -> None:
    proc = bridge("run", stdin=payload)
    assert proc.returncode == 2
    doc = json.loads(proc.stdout)
    validate("response", doc)
    assert doc["status"] == "error"
    assert doc["error"]["code"] == code


def test_missing_input_file_exits_2(tmp_path: Path) -> None:
    proc = bridge("run", "--in", str(tmp_path / "nope.json"))
    assert proc.returncode == 2
    assert json.loads(proc.stdout)["error"]["code"] == "BAD_REQUEST"


@pytest.mark.parametrize("args", [("explode",), ("run", "--bogus"), ()])
def test_usage_errors_exit_64(args: tuple[str, ...]) -> None:
    proc = bridge(*args)
    assert proc.returncode == 64
    assert proc.stdout == ""
