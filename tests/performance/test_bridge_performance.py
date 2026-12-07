"""Bridge run times through the command line (feature 021, SC-005, research R-13).

Each case starts ``python -m pyArchimate.bridge run`` in a subprocess, as the Archi scripts
do, so the times include Python start-up. Views are random scatters of 120 x 55 boxes
(``routing_corpus._scatter``), which are harder to route than grid-placed views.

SC-005 is met at 100 nodes and for 500-node layouts. 500-node auto-route takes about 100 s
(almost all in ``auto_route``), over the 60 s target: that case is checked against the
scripts' default ``TIMEOUT_SECONDS`` (300 s) instead, so users do not hit the timeout.

These are regression guards on a shared CI runner, not the SC-005 measurement (that is
taken in Archi, ``specs/021-jarchi-layout-bridge/acceptance.md``): 500-node layout takes
about 38 s on an Apple M2 Max but 55-66 s on a GitHub ubuntu runner, so its limit is 90 s.
"""

from __future__ import annotations

import json
import random
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, cast

import pytest

from src.pyArchimate import Model
from src.pyArchimate.view import View
from tests.helpers.bridge_request import to_request
from tests.helpers.subprocess_env import src_env
from tests.integration.routing_corpus import LAYER_TYPES, _scatter

# Wall-clock limits: run serially with the other slow gates, never next to parallel workers.
pytestmark = pytest.mark.slow

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DEFAULT_TIMEOUT_S = 300  # scripts/jarchi/pyarchimate-settings.js


def scattered_view(n_nodes: int, n_conns: int, seed: int = 21) -> View:
    rng = random.Random(seed)
    model = Model(f"bridge-perf-{n_nodes}")
    elements = [model.add(rng.choice(LAYER_TYPES[i % 3]), f"N{i:03d}") for i in range(n_nodes)]
    view = cast(View, model.add("View", f"Perf {n_nodes} nodes"))
    nodes = [view.add(e, x=x, y=y, w=120, h=55) for e, (x, y) in zip(elements, _scatter(rng, n_nodes, 40), strict=True)]
    pairs: set[tuple[int, int]] = set()
    while len(pairs) < n_conns:
        a, b = rng.sample(range(n_nodes), 2)
        if (a, b) in pairs or (b, a) in pairs:
            continue
        pairs.add((a, b))
        rel = model.add_relationship(source=elements[a], target=elements[b], rel_type="Association")
        view.add_connection(ref=rel, source=nodes[a], target=nodes[b])
    return view


def run_cli(request: dict[str, Any], timeout: float) -> tuple[float, dict[str, Any]]:
    start = time.perf_counter()
    done = subprocess.run(
        [sys.executable, "-m", "pyArchimate.bridge", "run"],
        input=json.dumps(request),
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=timeout,
        check=False,
        env=src_env(),
    )
    elapsed = time.perf_counter() - start
    assert done.returncode == 0, done.stderr[-2000:]
    return elapsed, json.loads(done.stdout)


@pytest.mark.parametrize(
    ("n_nodes", "n_conns", "operation", "budget_s"),
    [
        (100, 150, "route", 10),
        (100, 150, "layout", 10),
        (500, 750, "layout", 90),  # SC-005 (60 s) met in Archi; CI runners are slower
        (500, 750, "route", SCRIPTS_DEFAULT_TIMEOUT_S),  # SC-005 target (60 s) not met: R-13
    ],
)
def test_bridge_run_time(n_nodes: int, n_conns: int, operation: str, budget_s: float) -> None:
    request = to_request(scattered_view(n_nodes, n_conns), operation)

    elapsed, response = run_cli(request, timeout=budget_s * 2)

    view = response["views"][0]
    assert view["status"] == "updated", view
    assert len(view["connections"]) > 0
    assert elapsed < budget_s, f"{operation} on {n_nodes} nodes took {elapsed:.1f} s (budget {budget_s} s)"
