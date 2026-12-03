"""Feature 019 acceptance gates: crossing reduction on the routing corpus.

The off-switch test proves ``RoutingConfig(reduce_crossings=False)`` reproduces the routes of
develop ``78bc9c1`` exactly (FR-012, SC-009), using the fingerprint frozen in T004.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[2]
BASELINE = REPO_ROOT / "tests" / "integration" / "data" / "routing_baseline_019.json"


def _fingerprint_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "routing_fingerprint", REPO_ROOT / "scripts" / "routing_fingerprint.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_off_switch_identical_to_baseline() -> None:
    fp = _fingerprint_module()
    prints, _ms = fp.fingerprint({"reduce_crossings": False})
    expected = json.loads(BASELINE.read_text())
    mismatches = sorted(k for k in expected.keys() | prints.keys() if expected.get(k) != prints.get(k))
    assert not mismatches, f"{len(mismatches)} case(s) differ from the pre-019 routes: {mismatches[:10]}"
