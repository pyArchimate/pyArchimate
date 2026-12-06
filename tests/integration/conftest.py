"""Options for the feature-021 manual parity check (quickstart §6.2)."""

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("bridge", "jArchi bridge acceptance (feature 021)")
    group.addoption("--archi-saved", default=None, help="model saved by Archi after running Auto-Route")
    group.addoption("--original", default=None, help="the same model before Auto-Route")
