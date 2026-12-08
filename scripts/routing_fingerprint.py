#!/usr/bin/env python
"""Fingerprint auto_route output over the routing acceptance corpus (feature 019, R-8).

Routes every corpus case (seeded random views + every ecommerce view) under both pipelines
(``route`` and ``layout+route``) plus the tutorial, and records a SHA-256 of the resulting
bendpoints (rounded to 0.01 px) per ``(case, pipeline)``. Used to prove that
``RoutingConfig(reduce_crossings=False)`` reproduces the pre-019 routes exactly.

Usage:
    poetry run python scripts/routing_fingerprint.py --write PATH [--config-kw key=value ...]
    poetry run python scripts/routing_fingerprint.py --check PATH [--config-kw key=value ...]

Exit codes:
    0  fingerprint written, or check matched
    1  check found differing cases
    2  usage error
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import hashlib
import io
import json
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "examples"))

from src.pyArchimate.view.layout import LayoutConfig, RoutingConfig, auto_layout, auto_route  # noqa: E402
from tests.integration.routing_corpus import ecommerce_view, ecommerce_view_count, random_view  # noqa: E402

RANDOM_COUNT = 50
PIPELINES = ("route", "layout+route")


def _coerce(raw: str) -> Any:
    """Turn a CLI value into bool / float, as RoutingConfig expects."""
    low = raw.lower()
    if low in ("true", "yes", "false", "no"):
        return low in ("true", "yes")
    return float(raw)


def _parse_kw(items: list[str]) -> dict[str, Any]:
    """Parse ``key=value`` pairs, keeping only keys that exist on RoutingConfig."""
    fields = {f.name: f.type for f in dataclasses.fields(RoutingConfig)}
    out: dict[str, Any] = {}
    for item in items:
        key, _, raw = item.partition("=")
        if key not in fields:
            continue  # run on code that predates the option (baseline capture)
        out[key] = _coerce(raw)
    return out


def _digest(view: Any) -> str:
    h = hashlib.sha256()
    for conn in view.conns:  # view order is deterministic; uuids are random per run
        for bp in conn.get_all_bendpoints():
            h.update(f"{round(float(bp.x), 2):.2f},{round(float(bp.y), 2):.2f};".encode())
        h.update(b"|")
    return h.hexdigest()


def _cases() -> list[tuple[str, Any]]:
    cases: list[tuple[str, Any]] = [(f"random-{i:02d}", lambda i=i: random_view(i)) for i in range(RANDOM_COUNT)]
    cases += [(f"ecommerce-{i}", lambda i=i: ecommerce_view(i)) for i in range(ecommerce_view_count())]
    return cases


def _tutorial(kw: dict[str, Any]) -> tuple[str, float]:
    import tutorial_auto_layout_routing as tut  # pyright: ignore[reportMissingImports]  # on sys.path at run time

    with contextlib.redirect_stdout(io.StringIO()):
        _model, view = tut.build_messy_model()[:2]
        tut.run_auto_layout(view, crossing_ordering=False)  # feature 022: routing baseline uses the pre-022 layout
        cfg = dataclasses.replace(tut.routing_config(), **kw)
        start = time.perf_counter()
        auto_route(view, cfg)
    return _digest(view), (time.perf_counter() - start) * 1000


def fingerprint(kw: dict[str, Any]) -> tuple[dict[str, str], float]:
    """Return ``{"case|pipeline": sha256}`` and the summed auto_route time in ms."""
    prints: dict[str, str] = {}
    total_ms = 0.0
    for case, build in _cases():
        for pipeline in PIPELINES:
            _model, view = build()
            with contextlib.redirect_stdout(io.StringIO()):
                if pipeline == "layout+route":
                    auto_layout(view, LayoutConfig(crossing_ordering=False))  # pre-022 layout (feature 022)
                start = time.perf_counter()
                auto_route(view, RoutingConfig(allow_node_move=False, **kw))
                total_ms += (time.perf_counter() - start) * 1000
            prints[f"{case}|{pipeline}"] = _digest(view)
    digest, ms = _tutorial(kw)
    prints["tutorial|layout+route"] = digest
    return prints, total_ms + ms


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", type=Path)
    mode.add_argument("--check", type=Path)
    parser.add_argument("--config-kw", action="append", default=[], metavar="KEY=VALUE")
    args = parser.parse_args(argv)

    prints, total_ms = fingerprint(_parse_kw(args.config_kw))
    print(f"routed {len(prints)} cases, auto_route total {total_ms:.0f} ms")
    if args.write:
        args.write.parent.mkdir(parents=True, exist_ok=True)
        args.write.write_text(json.dumps(prints, indent=1, sort_keys=True) + "\n")
        print(f"wrote {args.write}")
        return 0
    if not args.check.exists():
        print(f"no such file: {args.check}", file=sys.stderr)
        return 2
    expected = json.loads(args.check.read_text())
    diff = sorted(k for k in expected.keys() | prints.keys() if expected.get(k) != prints.get(k))
    for key in diff:
        print(f"MISMATCH {key}")
    print(f"{len(diff)} mismatching case(s)")
    return 1 if diff else 0


if __name__ == "__main__":
    sys.exit(main())
