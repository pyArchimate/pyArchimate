"""Bridge protocol parsing and validation (feature 021, data-model.md)."""

import copy

import pytest

from src.pyArchimate.bridge import protocol as p


def _request(**overrides):
    req = {
        "protocol": 1,
        "operation": "route",
        "views": [
            {
                "id": "v1",
                "name": "View 1",
                "nodes": [
                    {
                        "id": "n1",
                        "kind": "element",
                        "element_id": "e1",
                        "element_type": "business-actor",
                        "name": "Customer",
                        "parent": None,
                        "bounds": {"x": 10, "y": 20, "width": 120, "height": 55},
                    }
                ],
                "connections": [],
            }
        ],
    }
    req.update(overrides)
    return req


def _error(req) -> p.BridgeRequestError:
    with pytest.raises(p.BridgeRequestError) as exc:
        p.BridgeRequest.from_dict(req)
    return exc.value


def test_valid_minimal_request_parses_with_defaults():
    req = p.BridgeRequest.from_dict(_request())
    assert req.protocol == p.PROTOCOL_VERSION == 1
    assert req.operation == "route"
    assert req.settings == p.Settings()
    view = req.views[0]
    assert view.id == "v1"
    node = view.nodes[0]
    assert node.kind == "element"
    assert node.parent is None
    assert node.bounds == p.Bounds(10, 20, 120, 55)
    assert view.connections == ()


def test_settings_defaults_match_layout_config():
    s = p.Settings()
    assert (s.spacing, s.layer_direction, s.grid_size, s.margin) == (50, "vertical", 80, 20)
    assert s.default_size == (120, 55)
    assert s.routing == {}


@pytest.mark.parametrize("payload", [None, [], "x", 3])
def test_non_object_request_is_bad_request(payload):
    assert _error(payload).code == p.BAD_REQUEST


@pytest.mark.parametrize("missing", ["protocol", "operation", "views"])
def test_missing_required_field_is_bad_request(missing):
    req = _request()
    del req[missing]
    err = _error(req)
    assert err.code == p.BAD_REQUEST
    assert missing in err.message


def test_empty_views_is_bad_request():
    assert _error(_request(views=[])).code == p.BAD_REQUEST


def test_unknown_operation_is_bad_request():
    assert _error(_request(operation="explode")).code == p.BAD_REQUEST


def test_unsupported_protocol_is_mismatch_with_supported_list():
    err = _error(_request(protocol=2))
    assert err.code == p.PROTOCOL_MISMATCH
    assert err.details == {"supported": [1]}


@pytest.mark.parametrize("protocol", [True, 1.0, "1"])
def test_protocol_must_be_the_integer_1(protocol):
    assert _error(_request(protocol=protocol)).code == p.PROTOCOL_MISMATCH


def test_duplicate_view_ids_are_bad_request():
    req = _request()
    req["views"].append(copy.deepcopy(req["views"][0]))
    assert _error(req).code == p.BAD_REQUEST


def test_malformed_node_is_bad_request():
    req = _request()
    del req["views"][0]["nodes"][0]["bounds"]
    assert _error(req).code == p.BAD_REQUEST


@pytest.mark.parametrize(
    ("settings", "setting"),
    [
        ({"foo": 1}, "foo"),
        ({"routing": {"foo": 1}}, "routing.foo"),
        ({"spacing": -1}, "spacing"),
        ({"layer_direction": "diagonal"}, "layer_direction"),
        ({"grid_size": 0}, "grid_size"),
        ({"default_size": {"width": 0, "height": 55}}, "default_size"),
        ({"default_size": {"width": 120}}, "default_size"),
        ({"routing": {"node_clearance": -5}}, "routing.node_clearance"),
        ({"routing": {"reduce_crossings": "yes"}}, "routing.reduce_crossings"),
    ],
)
def test_invalid_settings_are_reported_by_name(settings, setting):
    err = _error(_request(settings=settings))
    assert err.code == p.INVALID_SETTING
    assert err.details["setting"] == setting


def test_layout_config_error_text_is_passed_through():
    err = _error(_request(settings={"layer_direction": "diagonal"}))
    assert "layer_direction" in err.message


def test_settings_map_to_configs():
    req = p.BridgeRequest.from_dict(
        _request(
            settings={
                "spacing": 120,
                "layer_direction": "horizontal",
                "grid_size": 100,
                "margin": 30,
                "default_size": {"width": 140, "height": 60},
                "routing": {"node_clearance": 15, "reduce_crossings": False, "min_segment_gap": 12},
            }
        )
    )
    lc = req.settings.to_layout_config()
    assert (lc.spacing, lc.layer_direction, lc.grid_size, lc.margin) == (120, "horizontal", 100, 30)
    rc = req.settings.to_routing_config()
    assert (rc.node_clearance, rc.reduce_crossings, rc.min_segment_gap) == (15, False, 12)
    assert req.settings.default_size == (140, 60)


def test_duplicate_node_ids_are_not_a_request_error():
    req = _request()
    req["views"][0]["nodes"].append(copy.deepcopy(req["views"][0]["nodes"][0]))
    parsed = p.BridgeRequest.from_dict(req)  # view-level INVALID_VIEW is raised later by the builder
    assert len(parsed.views[0].nodes) == 2


def test_connection_bendpoints_parse():
    req = _request()
    req["views"][0]["connections"] = [
        {
            "id": "c1",
            "source": "n1",
            "target": "n1",
            "relationship_id": None,
            "relationship_type": None,
            "bendpoints": [{"startX": 1, "startY": 2, "endX": 3, "endY": 4}],
        }
    ]
    conn = p.BridgeRequest.from_dict(req).views[0].connections[0]
    assert conn.bendpoints == (p.Bendpoint(1, 2, 3, 4),)
    assert conn.bendpoints[0].to_dict() == {"startX": 1, "startY": 2, "endX": 3, "endY": 4}


def test_response_to_dict_has_all_required_fields():
    resp = p.BridgeResponse(
        operation="route",
        views=[
            p.ViewResult(
                id="v1",
                status=p.STATUS_UPDATED,
                connections=[p.ConnectionResult("c1", (p.Bendpoint(1, 2, 3, 4),))],
                nodes=[p.NodeResult("n1", p.Bounds(1, 2, 3, 4))],
            )
        ],
    )
    d = resp.to_dict()
    assert d["protocol"] == 1
    assert d["status"] == "ok"
    assert d["error"] is None
    assert isinstance(d["pyarchimate_version"], str)
    assert d["pyarchimate_version"]
    v = d["views"][0]
    for key in ("id", "status", "reason", "nodes", "connections", "skipped_connections", "warnings", "metrics"):
        assert key in v
    assert v["connections"][0] == {"id": "c1", "bendpoints": [{"startX": 1, "startY": 2, "endX": 3, "endY": 4}]}
    assert v["nodes"][0] == {"id": "n1", "bounds": {"x": 1, "y": 2, "width": 3, "height": 4}}


def test_error_response_shape():
    d = p.error_response(p.PROTOCOL_MISMATCH, "nope", {"supported": [1]}, operation="route")
    assert d["status"] == "error"
    assert d["views"] == []
    assert d["error"] == {"code": "PROTOCOL_MISMATCH", "message": "nope", "details": {"supported": [1]}}


def test_explicit_settings_are_tracked_but_do_not_affect_equality():
    req = p.BridgeRequest.from_dict(_request(settings={"spacing": 60, "grid_size": 100}))
    assert req.settings.explicit == frozenset({"spacing", "grid_size"})
    assert p.Settings(spacing=60, grid_size=100) == req.settings


def test_explicit_is_not_a_settable_key():
    assert _error(_request(settings={"explicit": ["x"]})).code == p.INVALID_SETTING


# --------------------------------------------------------------------------- feature 022


def test_crossing_ordering_defaults_on():
    req = p.BridgeRequest.from_dict(_request())
    assert req.settings.to_layout_config().crossing_ordering is True


def test_crossing_ordering_false_reaches_layout_config():
    req = p.BridgeRequest.from_dict(_request(settings={"crossing_ordering": False}))
    assert req.settings.to_layout_config().crossing_ordering is False
    assert "crossing_ordering" in req.settings.explicit


@pytest.mark.parametrize("value", ["no", 1, 0, None])
def test_crossing_ordering_must_be_boolean(value):
    err = _error(_request(settings={"crossing_ordering": value}))
    assert err.code == p.INVALID_SETTING
    assert err.message == "Invalid setting crossing_ordering: must be true or false"
    assert err.details == {"setting": "crossing_ordering"}
