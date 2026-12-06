"""Several views in one request are processed independently (feature 021, US3)."""

import copy
import json
from pathlib import Path

from src.pyArchimate.bridge import run_request

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "bridge"


def _minimal() -> dict:
    return json.loads((FIXTURES / "minimal_route.request.json").read_text(encoding="utf-8"))


def _three_views() -> dict:
    req = _minimal()
    good = req["views"][0]
    empty = {"id": "view-empty", "name": "Empty", "nodes": [], "connections": []}
    broken = copy.deepcopy(good)
    broken["id"] = "view-broken"
    broken["nodes"][1]["parent"] = "no-such-parent"
    req["views"] = [good, empty, broken]
    return req


def test_statuses_in_request_order():
    resp = run_request(_three_views())
    assert resp["status"] == "ok"
    views = resp["views"]
    assert [v["id"] for v in views] == ["view-1", "view-empty", "view-broken"]
    assert views[0]["status"] in ("updated", "unchanged")
    assert (views[1]["status"], views[1]["reason"]) == ("skipped", "view is empty")
    assert views[2]["status"] == "failed"
    assert views[2]["metrics"]["error_code"] == "INVALID_VIEW"
    assert "no-such-parent" in views[2]["reason"]


def test_good_view_result_independent_of_neighbours():
    alone = run_request(_minimal())["views"][0]
    together = run_request(_three_views())["views"][0]
    assert together["connections"] == alone["connections"]
    assert together["status"] == alone["status"]


def test_duplicate_view_ids_rejected():
    req = _minimal()
    req["views"].append(copy.deepcopy(req["views"][0]))
    resp = run_request(req)
    assert resp["status"] == "error"
    assert resp["error"]["code"] == "BAD_REQUEST"


def test_route_view_without_connections_is_skipped():
    req = _minimal()
    req["views"][0]["connections"] = []
    view = run_request(req)["views"][0]
    assert (view["status"], view["reason"]) == ("skipped", "no connection to route")


def test_layout_failure_is_isolated(monkeypatch):
    import src.pyArchimate.bridge as bridge

    calls = {"n": 0}
    real = bridge.auto_route

    def flaky(view, config=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("boom")
        return real(view, config)

    monkeypatch.setattr(bridge, "auto_route", flaky)
    req = _minimal()
    second = copy.deepcopy(req["views"][0])
    second["id"] = "view-2"
    req["views"].append(second)
    views = run_request(req)["views"]
    assert views[0]["status"] == "failed"
    assert views[0]["metrics"]["error_code"] == "LAYOUT_FAILED"
    assert "boom" in views[0]["reason"]
    assert views[1]["status"] in ("updated", "unchanged")
