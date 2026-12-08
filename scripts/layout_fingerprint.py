#!/usr/bin/env python
"""Fingerprint auto_layout node positions over the routing acceptance corpus (feature 022).

Lays out every corpus case (seeded random views + every ecommerce view) and the tutorial, in
both layer directions, and records a SHA-256 of the resulting node positions per
``(case, direction)``. Used to prove that ``LayoutConfig(crossing_ordering=False)`` reproduces
the pre-022 layout exactly (FR-006, SC-005).

Usage:
    poetry run python scripts/layout_fingerprint.py --write PATH [--config-kw key=value ...]
    poetry run python scripts/layout_fingerprint.py --check PATH [--config-kw key=value ...]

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
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "examples"))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from routing_fingerprint import _cases  # noqa: E402

from src.pyArchimate.view.layout import LayoutConfig, auto_layout  # noqa: E402

DIRECTIONS = ("vertical", "horizontal")


def _parse_kw(items: list[str]) -> dict[str, Any]:
    """Parse ``key=value`` pairs, keeping only keys that exist on LayoutConfig.

    Unknown keys are skipped so the script runs on code that predates an option (baseline capture).
    """
    known = {f.name for f in dataclasses.fields(LayoutConfig)}
    out: dict[str, Any] = {}
    for item in items:
        key, _, raw = item.partition("=")
        if key not in known:
            continue
        low = raw.lower()
        if low in ("true", "yes", "false", "no"):
            out[key] = low in ("true", "yes")
        else:
            number = float(raw)
            out[key] = int(number) if number.is_integer() and "." not in raw else number
    return out


def _digest(view: Any) -> str:
    h = hashlib.sha256()
    for node in view.nodes:  # view order is deterministic; uuids are random per run
        h.update(f"{int(node.x)},{int(node.y)};".encode())
    return h.hexdigest()


def _tutorial(direction: str, kw: dict[str, Any]) -> str:
    import tutorial_auto_layout_routing as tut  # pyright: ignore[reportMissingImports]  # on sys.path at run time

    with contextlib.redirect_stdout(io.StringIO()):
        _model, view = tut.build_messy_model()[:2]
        tut.run_auto_layout(view, layer_direction=direction, **kw)
    return _digest(view)


def fingerprint(kw: dict[str, Any]) -> dict[str, str]:
    """Return ``{"case|direction": sha256}`` of node positions after auto_layout."""
    prints: dict[str, str] = {}
    for direction in DIRECTIONS:
        for case, build in _cases():
            _model, view = build()
            with contextlib.redirect_stdout(io.StringIO()):
                result = auto_layout(view, LayoutConfig(layer_direction=direction, **kw))
            if not result.success:
                raise RuntimeError(f"auto_layout failed on {case}: {result.error_message}")
            prints[f"{case}|{direction}"] = _digest(view)
        prints[f"tutorial|{direction}"] = _tutorial(direction, kw)
    return prints


def check(path: Path, kw: dict[str, Any]) -> list[str]:
    """Keys whose fingerprint differs from the JSON file at ``path``."""
    expected = json.loads(path.read_text())
    prints = fingerprint(kw)
    return sorted(k for k in expected.keys() | prints.keys() if expected.get(k) != prints.get(k))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", type=Path)
    mode.add_argument("--check", type=Path)
    parser.add_argument("--config-kw", action="append", default=[], metavar="KEY=VALUE")
    args = parser.parse_args(argv)
    kw = _parse_kw(args.config_kw)
    if args.write:
        prints = fingerprint(kw)
        args.write.parent.mkdir(parents=True, exist_ok=True)
        args.write.write_text(json.dumps(prints, indent=1, sort_keys=True) + "\n")
        print(f"laid out {len(prints)} cases, wrote {args.write}")
        return 0
    if not args.check.exists():
        print(f"no such file: {args.check}", file=sys.stderr)
        return 2
    diff = check(args.check, kw)
    for key in diff:
        print(f"MISMATCH {key}")
    print(f"{len(diff)} mismatching case(s)")
    return 1 if diff else 0


if __name__ == "__main__":
    sys.exit(main())
