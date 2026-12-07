"""Environment for test subprocesses that start ``python -m pyArchimate...``.

CI installs the dependencies with ``poetry install --no-root``, so the package itself is not
installed: a child Python finds ``pyArchimate`` only through ``src/`` on ``PYTHONPATH``.
"""

from __future__ import annotations

import os
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"


def src_env() -> dict[str, str]:
    """``os.environ`` with ``src/`` first on ``PYTHONPATH``."""
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(p for p in (str(SRC), env.get("PYTHONPATH", "")) if p)
    return env
