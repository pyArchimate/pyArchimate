"""Golden bridge fixtures conform to the published JSON Schema (feature 021, contracts/)."""

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from src.pyArchimate.bridge.protocol import PROTOCOL_VERSION

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "specs" / "021-jarchi-layout-bridge" / "contracts" / "bridge-protocol.schema.json"
FIXTURES = ROOT / "tests" / "fixtures" / "bridge"


def _schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _validator(definition: str) -> Draft202012Validator:
    schema = _schema()
    return Draft202012Validator({"$ref": f"#/$defs/{definition}", "$defs": schema["$defs"]})


def test_schema_is_valid_draft_2020_12():
    Draft202012Validator.check_schema(_schema())


def test_protocol_version_matches_schema_const():
    defs = _schema()["$defs"]
    assert defs["request"]["properties"]["protocol"]["const"] == PROTOCOL_VERSION
    assert defs["response"]["properties"]["protocol"]["const"] == PROTOCOL_VERSION


REQUESTS = sorted(FIXTURES.glob("*.request.json"))
RESPONSES = sorted(FIXTURES.glob("*.response.json"))


def test_fixtures_exist():
    assert REQUESTS, "no *.request.json golden fixtures"
    assert RESPONSES, "no *.response.json golden fixtures"


@pytest.mark.parametrize("path", REQUESTS, ids=lambda p: p.name)
def test_request_fixture_conforms(path):
    _validator("request").validate(json.loads(path.read_text(encoding="utf-8")))


@pytest.mark.parametrize("path", RESPONSES, ids=lambda p: p.name)
def test_response_fixture_conforms(path):
    _validator("response").validate(json.loads(path.read_text(encoding="utf-8")))
