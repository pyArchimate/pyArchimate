"""Bridge between Archi scripts (jArchi ``.ajs``) and pyArchimate layout/routing (feature 021).

A jArchi script sends a JSON request describing one or more views; the bridge rebuilds each
view in memory, runs the existing ``auto_route`` or ``apply_layout`` on it, and returns
Archi-ready geometry: parent-relative node bounds and Archi relative bendpoints.

The wire format is versioned by ``PROTOCOL_VERSION``; see
``specs/021-jarchi-layout-bridge/contracts/``. ``run_request`` is the in-process entry point;
``python -m pyArchimate.bridge`` wraps it as a command line.
"""

from __future__ import annotations

import logging
import warnings
from typing import Any

from ..view.layout import apply_layout, auto_route
from ..view.layout.core import LayoutResult
from .protocol import (
    INTERNAL,
    INVALID_VIEW,
    LAYOUT_FAILED,
    PROTOCOL_VERSION,
    STATUS_FAILED,
    STATUS_SKIPPED,
    BridgeRequest,
    BridgeRequestError,
    BridgeResponse,
    ViewDescription,
    ViewResult,
    error_response,
)
from .result_extractor import extract
from .view_builder import BuiltView, InvalidViewError, build_view

__all__ = ["PROTOCOL_VERSION", "run_request"]

_log = logging.getLogger(__name__)

REASON_EMPTY = "view is empty"
REASON_NOTHING_TO_ROUTE = "no connection to route"
WARNING_ROUTING_IGNORED = "routing settings are not used by layout: apply_layout routes with the default settings"
WARNING_SPACING_IGNORED = (
    "spacing is not used: apply_layout places nodes on a grid; set grid_size to change the space between nodes"
)


def run_request(data: Any) -> dict[str, Any]:
    """Process a bridge request and return the response; never raises.

    Args:
        data: The decoded JSON request (protocol 1): ``operation`` (``"route"`` or
            ``"layout"``), optional ``settings`` and the ``views`` to process.

    Returns:
        The response document. ``status`` is ``"ok"`` with one entry per view in ``views``
        (``updated``, ``unchanged``, ``skipped`` or ``failed``), or ``"error"`` with an
        ``error`` object (``BAD_REQUEST``, ``PROTOCOL_MISMATCH``, ``INVALID_SETTING`` or
        ``INTERNAL``) when the whole request is rejected.

    Example:
        >>> from pyArchimate.bridge import run_request
        >>> run_request({"protocol": 1, "operation": "route", "views": []})["error"]["code"]
        'BAD_REQUEST'
    """
    try:
        request = BridgeRequest.from_dict(data)
    except BridgeRequestError as exc:
        return error_response(exc.code, exc.message, exc.details, _operation_of(data))
    except Exception as exc:  # pragma: no cover - defensive: parsing bugs must not crash the script
        _log.exception("bridge request parsing failed")
        return error_response(INTERNAL, f"internal error: {exc}", None, _operation_of(data))
    return BridgeResponse(request.operation, [_run_view(view, request) for view in request.views]).to_dict()


def _operation_of(data: Any) -> str | None:
    op = data.get("operation") if isinstance(data, dict) else None
    return op if isinstance(op, str) else None


def _failed(view_id: str, code: str, reason: str) -> ViewResult:
    return ViewResult(id=view_id, status=STATUS_FAILED, reason=reason, error_code=code)


def _run_view(desc: ViewDescription, request: BridgeRequest) -> ViewResult:
    """One view, isolated: its own model, its own errors (US3)."""
    if not desc.nodes:
        return ViewResult(id=desc.id, status=STATUS_SKIPPED, reason=REASON_EMPTY)
    try:
        built = build_view(desc, request.settings)
    except InvalidViewError as exc:
        return _failed(desc.id, INVALID_VIEW, str(exc))
    if request.operation == "route" and not built.view.conns:
        return ViewResult(
            id=desc.id, status=STATUS_SKIPPED, reason=REASON_NOTHING_TO_ROUTE, skipped_connections=built.skipped
        )
    try:
        result, caught = _compute(built, request)
    except Exception as exc:
        _log.exception("layout failed for view %s", desc.id)
        return _failed(desc.id, LAYOUT_FAILED, f"{type(exc).__name__}: {exc}")
    if not result.success:
        return _failed(desc.id, LAYOUT_FAILED, result.error_message or "layout failed")
    view_result = extract(built, desc, request.operation, result)
    view_result.warnings.extend(w for w in caught if w not in view_result.warnings)
    if request.operation == "layout" and request.settings.routing:
        view_result.warnings.append(WARNING_ROUTING_IGNORED)
    if "spacing" in request.settings.explicit:
        view_result.warnings.append(WARNING_SPACING_IGNORED)
    return view_result


def _compute(built: BuiltView, request: BridgeRequest) -> tuple[LayoutResult, list[str]]:
    """Run the existing pyArchimate function; collect Python warnings raised meanwhile."""
    with warnings.catch_warnings(record=True) as records:
        warnings.simplefilter("always")
        if request.operation == "layout":
            result = apply_layout(built.view, request.settings.to_layout_config())
        else:
            result = auto_route(built.view, request.settings.to_routing_config())
    return result, [str(r.message) for r in records]
