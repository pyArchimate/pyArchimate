"""``python -m pyArchimate.bridge`` command line (feature 021, contracts/cli.md).

``run`` reads the request on stdin and writes the response on stdout; it takes no file path,
so it never reads or writes a file the caller names. stdout carries only the JSON document;
anything the library prints or logs while working is sent to stderr, so the calling jArchi
script can always parse stdout.

Exit codes: 0 processed (per-view failures are in the response), 2 request error,
3 internal error, 64 usage error.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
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
    sub.add_parser("run", help="read a request (JSON) on stdin and print the response (JSON)")
    sub.add_parser("version", help="print the pyArchimate and protocol versions (JSON)")
    return parser


def _read_request() -> Any:
    return json.loads(sys.stdin.buffer.read().decode("utf-8"))


def _exit_code(response: dict[str, Any]) -> int:
    if response["status"] == "ok":
        return EXIT_OK
    return EXIT_INTERNAL if response["error"]["code"] == INTERNAL else EXIT_REQUEST_ERROR


def _process() -> dict[str, Any]:
    try:
        data = _read_request()
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return error_response(BAD_REQUEST, f"cannot read request: {exc}")
    from . import run_request  # imported here so import-time output is redirected too

    return run_request(data)


def _write(doc: dict[str, Any], stdout: TextIO) -> None:
    stdout.write(json.dumps(doc, ensure_ascii=False))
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
            real_stdout,
        )
        return EXIT_OK
    try:
        with contextlib.redirect_stdout(sys.stderr):
            response = _process()
    except Exception as exc:  # last resort: the script must still get a JSON answer
        response = error_response(INTERNAL, f"internal error: {type(exc).__name__}: {exc}")
    _write(response, real_stdout)
    return _exit_code(response)


if __name__ == "__main__":
    sys.exit(main())
