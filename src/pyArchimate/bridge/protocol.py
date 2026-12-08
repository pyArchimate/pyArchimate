"""Bridge wire format, protocol version 1 (feature 021).

Request and response documents exchanged with jArchi scripts; the normative schema is
``specs/021-jarchi-layout-bridge/contracts/bridge-protocol.schema.json`` and the field rules
are in ``data-model.md``. Parsing never trusts the input: every field is type-checked and
unknown settings are rejected, so a malformed request fails before any layout work starts.
"""

from __future__ import annotations

import importlib.metadata
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from typing import Any

from ..view.layout.core import LayoutConfig, RoutingConfig

PROTOCOL_VERSION = 1
OPERATIONS = ("route", "layout")

# Error codes (data-model.md, "Error codes").
BAD_REQUEST = "BAD_REQUEST"
PROTOCOL_MISMATCH = "PROTOCOL_MISMATCH"
INVALID_SETTING = "INVALID_SETTING"
INVALID_VIEW = "INVALID_VIEW"
LAYOUT_FAILED = "LAYOUT_FAILED"
INTERNAL = "INTERNAL"

# View result statuses.
STATUS_UPDATED = "updated"
STATUS_UNCHANGED = "unchanged"
STATUS_SKIPPED = "skipped"
STATUS_FAILED = "failed"

# Request node kinds -> pyArchimate node_type.
NODE_KINDS: dict[str, str] = {"element": "Element", "group": "Container", "note": "Label", "reference": "Model"}

DEFAULT_SIZE = (120, 55)
_LAYOUT_SETTINGS = ("spacing", "layer_direction", "grid_size", "margin")
_ROUTING_SETTINGS = ("node_clearance", "min_segment_gap", "min_turn_segment", "reduce_crossings", "crossing_penalty")
_ROUTING_BOOLS = ("reduce_crossings",)
_ROUTING_INTS = ("node_clearance", "min_turn_segment")


class BridgeRequestError(Exception):
    """A request-level problem: the whole request is refused with ``code``."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


def pyarchimate_version() -> str:
    """Installed pyArchimate version, or ``"unknown"`` when running from a source tree."""
    try:
        return importlib.metadata.version("pyArchimate")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


# --------------------------------------------------------------------------- field readers


def _bad(message: str) -> BridgeRequestError:
    return BridgeRequestError(BAD_REQUEST, message)


def _obj(value: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise _bad(f"{where} must be a JSON object")
    return value


def _req(d: Mapping[str, Any], key: str, where: str) -> Any:
    if key not in d:
        raise _bad(f"missing field '{key}' in {where}")
    return d[key]


def _int(value: Any, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise _bad(f"{where} must be an integer")
    return value


def _str(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value:
        raise _bad(f"{where} must be a non-empty string")
    return value


def _opt_str(value: Any, where: str) -> str | None:
    return None if value is None else _str(value, where)


def _list(value: Any, where: str) -> list[Any]:
    if not isinstance(value, list):
        raise _bad(f"{where} must be a JSON array")
    return value


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


# --------------------------------------------------------------------------- geometry


@dataclass(frozen=True)
class Bounds:
    """Archi bounds: parent-relative in requests and results; ``-1`` sizes only in requests."""

    x: int
    y: int
    width: int
    height: int

    @classmethod
    def from_dict(cls, value: Any, where: str) -> Bounds:
        d = _obj(value, where)
        return cls(*(_int(_req(d, k, where), f"{where}.{k}") for k in ("x", "y", "width", "height")))

    def to_dict(self) -> dict[str, int]:
        return {"x": self.x, "y": self.y, "width": self.width, "height": self.height}


@dataclass(frozen=True)
class Bendpoint:
    """Archi relative bendpoint: offsets from the source and target reference points."""

    start_x: int
    start_y: int
    end_x: int
    end_y: int

    @classmethod
    def from_dict(cls, value: Any, where: str) -> Bendpoint:
        d = _obj(value, where)
        return cls(*(_int(_req(d, k, where), f"{where}.{k}") for k in ("startX", "startY", "endX", "endY")))

    @classmethod
    def from_offsets(cls, offsets: Mapping[str, int]) -> Bendpoint:
        return cls(offsets["startX"], offsets["startY"], offsets["endX"], offsets["endY"])

    def to_dict(self) -> dict[str, int]:
        return {"startX": self.start_x, "startY": self.start_y, "endX": self.end_x, "endY": self.end_y}


# --------------------------------------------------------------------------- settings


def _invalid(setting: str, message: str) -> BridgeRequestError:
    return BridgeRequestError(INVALID_SETTING, f"Invalid setting {setting}: {message}", {"setting": setting})


def _check_layout_setting(key: str, value: Any) -> None:
    if key == "layer_direction":
        if not isinstance(value, str):
            raise _invalid(key, "must be 'vertical' or 'horizontal'")
    elif not _is_number(value):
        raise _invalid(key, "must be a number")
    elif key == "grid_size" and value <= 0:
        raise _invalid(key, "grid_size must be positive (>0)")
    kwargs: dict[str, Any] = {key: value}
    try:
        LayoutConfig(**kwargs)
    except ValueError as exc:
        raise _invalid(key, str(exc)) from None


def _check_routing_setting(key: str, value: Any) -> None:
    name = f"routing.{key}"
    if key not in _ROUTING_SETTINGS:
        raise _invalid(name, f"unknown routing setting (allowed: {', '.join(_ROUTING_SETTINGS)})")
    if key in _ROUTING_BOOLS:
        if not isinstance(value, bool):
            raise _invalid(name, "must be true or false")
        return
    if not _is_number(value) or (key in _ROUTING_INTS and not isinstance(value, int)):
        raise _invalid(name, "must be an integer" if key in _ROUTING_INTS else "must be a number")
    kwargs: dict[str, Any] = {key: value}
    try:
        RoutingConfig(**kwargs)
    except ValueError as exc:
        raise _invalid(name, str(exc)) from None


def _default_size(value: Any) -> tuple[int, int]:
    if not isinstance(value, Mapping) or set(value) != {"width", "height"}:
        raise _invalid("default_size", "must be an object with integer 'width' and 'height'")
    w, h = value["width"], value["height"]
    if any(isinstance(v, bool) or not isinstance(v, int) or v < 1 for v in (w, h)):
        raise _invalid("default_size", "width and height must be integers >= 1")
    return w, h


@dataclass(frozen=True)
class Settings:
    """User-adjustable layout and routing settings (data-model.md, "Settings")."""

    spacing: float = 50.0
    layer_direction: str = "vertical"
    grid_size: float = 80.0
    margin: float = 20.0
    crossing_ordering: bool = True  # feature 022: order nodes inside each layer to cut crossings
    default_size: tuple[int, int] = DEFAULT_SIZE
    routing: Mapping[str, Any] = field(default_factory=dict)
    explicit: frozenset[str] = field(default=frozenset(), compare=False)
    """Names of the settings the request set explicitly (used for warnings only)."""

    @classmethod
    def from_dict(cls, value: Any) -> Settings:
        if value is None:
            return cls()
        if not isinstance(value, Mapping):
            raise _invalid("settings", "must be a JSON object")
        kwargs: dict[str, Any] = {}
        for key, item in value.items():
            if key == "explicit":
                raise _invalid(key, "unknown setting")
            kwargs[key] = cls._parse_one(key, item)
        return cls(**kwargs, explicit=frozenset(kwargs))

    @staticmethod
    def _parse_one(key: str, item: Any) -> Any:
        if key in _LAYOUT_SETTINGS:
            _check_layout_setting(key, item)
            return item
        if key == "crossing_ordering":
            if not isinstance(item, bool):
                raise _invalid(key, "must be true or false")
            return item
        if key == "default_size":
            return _default_size(item)
        if key == "routing":
            routing = _obj(item, "settings.routing") if isinstance(item, Mapping) else None
            if routing is None:
                raise _invalid("routing", "must be a JSON object")
            for r_key, r_value in routing.items():
                _check_routing_setting(r_key, r_value)
            return dict(routing)
        allowed = ", ".join(f.name for f in fields(Settings) if f.name != "explicit")
        raise _invalid(key, f"unknown setting (allowed: {allowed})")

    def to_layout_config(self) -> LayoutConfig:
        return LayoutConfig(
            spacing=self.spacing,
            layer_direction=self.layer_direction,
            grid_size=self.grid_size,
            margin=self.margin,
            crossing_ordering=self.crossing_ordering,
        )

    def to_routing_config(self) -> RoutingConfig:
        return RoutingConfig(**dict(self.routing))


# --------------------------------------------------------------------------- views


@dataclass(frozen=True)
class NodeDescription:
    """One diagram object of a view, as the script collected it."""

    id: str
    kind: str
    element_id: str | None
    element_type: str | None
    name: str
    parent: str | None
    bounds: Bounds

    @classmethod
    def from_dict(cls, value: Any, where: str) -> NodeDescription:
        d = _obj(value, where)
        kind = _req(d, "kind", where)
        if kind not in NODE_KINDS:
            raise _bad(f"{where}.kind must be one of {', '.join(NODE_KINDS)}")
        name = d.get("name") or ""
        if not isinstance(name, str):
            raise _bad(f"{where}.name must be a string")
        return cls(
            id=_str(_req(d, "id", where), f"{where}.id"),
            kind=kind,
            element_id=_opt_str(d.get("element_id"), f"{where}.element_id"),
            element_type=_opt_str(d.get("element_type"), f"{where}.element_type"),
            name=name,
            parent=_opt_str(d.get("parent"), f"{where}.parent"),
            bounds=Bounds.from_dict(_req(d, "bounds", where), f"{where}.bounds"),
        )


@dataclass(frozen=True)
class ConnectionDescription:
    """One diagram connection of a view, as the script collected it."""

    id: str
    source: str
    target: str
    relationship_id: str | None = None
    relationship_type: str | None = None
    bendpoints: tuple[Bendpoint, ...] = ()

    @classmethod
    def from_dict(cls, value: Any, where: str) -> ConnectionDescription:
        d = _obj(value, where)
        bps = _list(d.get("bendpoints", []), f"{where}.bendpoints")
        return cls(
            id=_str(_req(d, "id", where), f"{where}.id"),
            source=_str(_req(d, "source", where), f"{where}.source"),
            target=_str(_req(d, "target", where), f"{where}.target"),
            relationship_id=_opt_str(d.get("relationship_id"), f"{where}.relationship_id"),
            relationship_type=_opt_str(d.get("relationship_type"), f"{where}.relationship_type"),
            bendpoints=tuple(Bendpoint.from_dict(b, f"{where}.bendpoints[{i}]") for i, b in enumerate(bps)),
        )


@dataclass(frozen=True)
class ViewDescription:
    """One view: nodes in Archi document order (parent first), then its connections."""

    id: str
    name: str
    nodes: tuple[NodeDescription, ...]
    connections: tuple[ConnectionDescription, ...]

    @classmethod
    def from_dict(cls, value: Any, where: str) -> ViewDescription:
        d = _obj(value, where)
        nodes = _list(_req(d, "nodes", where), f"{where}.nodes")
        conns = _list(_req(d, "connections", where), f"{where}.connections")
        name = d.get("name") or ""
        return cls(
            id=_str(_req(d, "id", where), f"{where}.id"),
            name=name if isinstance(name, str) else str(name),
            nodes=tuple(NodeDescription.from_dict(n, f"{where}.nodes[{i}]") for i, n in enumerate(nodes)),
            connections=tuple(
                ConnectionDescription.from_dict(c, f"{where}.connections[{i}]") for i, c in enumerate(conns)
            ),
        )


@dataclass(frozen=True)
class BridgeRequest:
    """A whole request: one operation applied to one or more views."""

    protocol: int
    operation: str
    settings: Settings
    views: tuple[ViewDescription, ...]
    client: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, value: Any) -> BridgeRequest:
        d = _obj(value, "request")
        protocol = _req(d, "protocol", "request")
        if isinstance(protocol, bool) or not isinstance(protocol, int) or protocol != PROTOCOL_VERSION:
            raise BridgeRequestError(
                PROTOCOL_MISMATCH,
                f"Unsupported protocol {protocol!r}; this pyArchimate supports protocol {PROTOCOL_VERSION}",
                {"supported": [PROTOCOL_VERSION]},
            )
        operation = _req(d, "operation", "request")
        if operation not in OPERATIONS:
            raise _bad(f"operation must be one of {', '.join(OPERATIONS)}")
        raw_views = _list(_req(d, "views", "request"), "request.views")
        if not raw_views:
            raise _bad("request.views must contain at least one view")
        views = tuple(ViewDescription.from_dict(v, f"views[{i}]") for i, v in enumerate(raw_views))
        _reject_duplicate_view_ids(views)
        client = d.get("client") or {}
        return cls(PROTOCOL_VERSION, operation, Settings.from_dict(d.get("settings")), views, _obj(client, "client"))


def _reject_duplicate_view_ids(views: tuple[ViewDescription, ...]) -> None:
    seen: set[str] = set()
    for view in views:
        if view.id in seen:
            raise _bad(f"duplicate view id {view.id!r}")
        seen.add(view.id)


# --------------------------------------------------------------------------- results


@dataclass(frozen=True)
class NodeResult:
    id: str
    bounds: Bounds

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "bounds": self.bounds.to_dict()}


@dataclass(frozen=True)
class ConnectionResult:
    id: str
    bendpoints: tuple[Bendpoint, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "bendpoints": [b.to_dict() for b in self.bendpoints]}


@dataclass(frozen=True)
class SkippedConnection:
    id: str
    reason: str

    def to_dict(self) -> dict[str, str]:
        return {"id": self.id, "reason": self.reason}


@dataclass
class ViewResult:
    """Outcome for one view (data-model.md, state transitions)."""

    id: str
    status: str
    reason: str | None = None
    nodes: list[NodeResult] = field(default_factory=list)
    connections: list[ConnectionResult] = field(default_factory=list)
    skipped_connections: list[SkippedConnection] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    error_code: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "id": self.id,
            "status": self.status,
            "reason": self.reason,
            "nodes": [n.to_dict() for n in self.nodes],
            "connections": [c.to_dict() for c in self.connections],
            "skipped_connections": [s.to_dict() for s in self.skipped_connections],
            "warnings": list(self.warnings),
            "metrics": dict(self.metrics),
        }
        if self.error_code is not None:
            d["metrics"]["error_code"] = self.error_code
        return d


@dataclass
class BridgeResponse:
    """A successful response: one ``ViewResult`` per requested view, in request order."""

    operation: str
    views: list[ViewResult]

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol": PROTOCOL_VERSION,
            "pyarchimate_version": pyarchimate_version(),
            "operation": self.operation,
            "status": "ok",
            "error": None,
            "views": [v.to_dict() for v in self.views],
        }


def error_response(
    code: str, message: str, details: Mapping[str, Any] | None = None, operation: str | None = None
) -> dict[str, Any]:
    """A request-level failure: ``status`` is ``"error"`` and no view is processed."""
    return {
        "protocol": PROTOCOL_VERSION,
        "pyarchimate_version": pyarchimate_version(),
        "operation": operation or "",
        "status": "error",
        "error": {"code": code, "message": message, "details": dict(details or {})},
        "views": [],
    }
