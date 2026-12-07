"""``python -m pyArchimate.bridge`` command line (feature 021, contracts/cli.md).

stdout carries only the JSON document; anything the library prints or logs while working is
sent to stderr, so the calling jArchi script can always parse stdout.

Exit codes: 0 processed (per-view failures are in the response), 2 request error,
3 internal error, 64 usage error.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from pathlib import Path
from typing import Any, NoReturn, TextIO

from .protocol import BAD_REQUEST, INTERNAL, OPERATIONS, PROTOCOL_VERSION, error_response, pyarchimate_version

EXIT_OK = 0
EXIT_REQUEST_ERROR = 2
EXIT_INTERNAL = 3
EXIT_USAGE = 64


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        sys.stderr.write(f"{self.prog}: error: {message}\n")
        raise SystemExit(EXIT_USAGE)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="python -m pyArchimate.bridge", description="pyArchimate layout/routing bridge for Archi")
    sub = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    run = sub.add_parser("run", help="process a request (JSON) and print the response (JSON)")
    run.add_argument("--in", dest="infile", type=Path, help="request file (default: stdin)")
    run.add_argument("--out", dest="outfile", type=Path, help="response file (default: stdout)")
    sub.add_parser("version", help="print the pyArchimate and protocol versions (JSON)")
    return parser


def _read_request(infile: Path | None) -> Any:
    text = infile.read_text(encoding="utf-8") if infile else sys.stdin.buffer.read().decode("utf-8")
    return json.loads(text)


def _exit_code(response: dict[str, Any]) -> int:
    if response["status"] == "ok":
        return EXIT_OK
    return EXIT_INTERNAL if response["error"]["code"] == INTERNAL else EXIT_REQUEST_ERROR


def _process(infile: Path | None) -> dict[str, Any]:
    try:
        data = _read_request(infile)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return error_response(BAD_REQUEST, f"cannot read request: {exc}")
    from . import run_request  # imported here so import-time output is redirected too

    return run_request(data)


def _write(doc: dict[str, Any], outfile: Path | None, stdout: TextIO) -> None:
    text = json.dumps(doc, ensure_ascii=False)
    if outfile:
        outfile.write_text(text, encoding="utf-8")
    else:
        stdout.write(text)
        stdout.flush()


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    real_stdout = sys.stdout
    if args.command == "version":
        _write(
            {
                "pyarchimate_version": pyarchimate_version(),
                "protocol": PROTOCOL_VERSION,
                "operations": list(OPERATIONS),
            },
            None,
            real_stdout,
        )
        return EXIT_OK
    try:
        with contextlib.redirect_stdout(sys.stderr):
            response = _process(args.infile)
    except Exception as exc:  # last resort: the script must still get a JSON answer
        response = error_response(INTERNAL, f"internal error: {type(exc).__name__}: {exc}")
    _write(response, args.outfile, real_stdout)
    return _exit_code(response)


if __name__ == "__main__":
    sys.exit(main())
