#!/usr/bin/env python
"""Validate connection routing in .archimate, .xml (Open Group exchange) or .svg files.

Every connection must be orthogonal and attach to each node edge inside the allowed
fraction range ``[p, 1 - p]`` with ``p = max(corner_clearance_pct, 0.05)`` (feature 018).

The report ends with a crossings line (total, straight-line reference, excess, double/near-edge;
feature 019).

Usage:
    poetry run python scripts/validate_routing.py FILE [FILE ...]
        [--anchor-model {projection,orthogonal,chopbox}] [--corner-clearance-pct PCT]
        [--range LO HI] [--view NAME]

Exit codes:
    0  every connection in every file passes
    1  at least one violation
    2  usage error (missing file, unsupported type, invalid option)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from pyArchimate.view.layout import RoutingConfig  # noqa: E402
from pyArchimate.view.layout.routing.validation import validate_routing  # noqa: E402

EXIT_OK, EXIT_VIOLATIONS, EXIT_USAGE = 0, 1, 2


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    p.add_argument("files", nargs="+", type=Path, help=".archimate, .xml or .svg file(s) to validate")
    p.add_argument("--anchor-model", choices=("projection", "orthogonal", "chopbox"), default="projection")
    p.add_argument("--corner-clearance-pct", type=float, default=None, help="RoutingConfig.corner_clearance_pct")
    p.add_argument("--range", nargs=2, type=float, metavar=("LO", "HI"), default=None, help="explicit edge range")
    p.add_argument("--view", default=None, help="only validate the view with this name")
    return p


def main(argv: list[str] | None = None) -> int:
    """Run the validator; return the process exit code."""
    args = _parser().parse_args(argv)
    try:
        config = (
            RoutingConfig()
            if args.corner_clearance_pct is None
            else RoutingConfig(corner_clearance_pct=args.corner_clearance_pct)
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    worst = EXIT_OK
    for path in args.files:
        if not path.is_file():
            print(f"error: {path}: no such file", file=sys.stderr)
            return EXIT_USAGE
        try:
            report = validate_routing(
                path,
                view_name=args.view,
                anchor_model=args.anchor_model,
                config=config,
                edge_range=tuple(args.range) if args.range else None,
            )
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return EXIT_USAGE
        print(f"{path}:")
        print(report.format())
        if not report.ok:
            worst = EXIT_VIOLATIONS
    return worst


if __name__ == "__main__":
    sys.exit(main())
