# Contract: `pyArchimate.bridge` command line and Python API

**Feature**: 021-jarchi-layout-bridge | **Protocol**: 1

## Invocation

```text
python -m pyArchimate.bridge run     < request.json > response.json
python -m pyArchimate.bridge version
pyarchimate-bridge run|version ...           # same, via the console script
```

| Subcommand | Input | Output (stdout) |
|---|---|---|
| `run` | A `request` document (schema `#/$defs/request`) on stdin | A `response` document (`#/$defs/response`), UTF-8 JSON, one object |
| `version` | — | `{"pyarchimate_version": "2.5.0", "protocol": 1, "operations": ["route", "layout"]}` |

## Exit codes

| Code | When | stdout |
|---|---|---|
| 0 | Request processed. **Per-view failures still exit 0**; they are reported in `views[].status`. | response, `status: "ok"` |
| 2 | Request-level error: `BAD_REQUEST`, `PROTOCOL_MISMATCH`, `INVALID_SETTING` | response, `status: "error"` |
| 3 | `INTERNAL` (unexpected exception) | response, `status: "error"` when it can still be written |
| 64 | Usage error (unknown subcommand or flag) | — (argparse message on stderr) |

- stdout carries **only** the JSON document. All logging goes to stderr. Library warnings
  raised during the run are copied into `views[].warnings`.
- The bridge takes no file path: it never reads or writes a file, and never contacts the
  network. (Versions up to 2.5.0 also accepted `--in FILE` / `--out FILE`; they were removed
  because SonarCloud rule S8707 flags file paths taken from the command line, and the Archi
  scripts never used them.)

## Python API

```python
from pyArchimate.bridge import PROTOCOL_VERSION, run_request

response: dict = run_request(request: dict)   # never raises; errors are in the response
```

`run_request` is what the CLI calls. Tests and other integrations (for example the MCP
server) use it directly.

## Guarantees

1. **Parity (FR-008)**: for a view `V` read from an `.archimate` file by `Model.read`, let
   `R` be the request `to_request(V)` that the test helper `tests/helpers/bridge_request.py`
   builds. Applying `run_request(R)` to `V`'s file gives the same node bounds and the same
   `<bendpoint>` offsets as `apply_layout(V)` / `auto_route(V)` followed by `Model.write`.
2. **Route-only (FR-005)**: for `operation: "route"`, every `ViewResult.nodes` is empty.
3. **No model edits (FR-007)**: results carry only bounds and bendpoints. Ids are never
   created or deleted.
4. **Determinism**: the same request gives the same response, except `metrics.layout_time_ms`.
5. **Compatibility**: a v1 request is accepted by every pyArchimate release that reports
   `protocol: 1`. A breaking change raises the protocol number. The bridge then answers a
   request for another protocol with `PROTOCOL_MISMATCH` and `details.supported`.
