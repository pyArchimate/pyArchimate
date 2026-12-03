"""Feature 020: deprecation of LayoutConfig.algorithm and LayoutConfig.routing_style."""

import dataclasses
import warnings

import pytest

from src.pyArchimate.view.layout.core import LayoutConfig

_ALGO_MATCH = r"LayoutConfig\.algorithm is deprecated"
_STYLE_MATCH = r"LayoutConfig\.routing_style is deprecated"


def _record(**kwargs: object) -> tuple[LayoutConfig, list[warnings.WarningMessage]]:
    """Build a LayoutConfig and return it with every warning raised meanwhile."""
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        config = LayoutConfig(**kwargs)  # type: ignore[arg-type]
    return config, list(record)


@pytest.mark.parametrize("value", ["force_directed", "hierarchical"])
def test_algorithm_warns(value: str) -> None:
    """Any explicit algorithm, including the old default, warns once (FR-001, FR-003)."""
    with pytest.warns(DeprecationWarning, match=_ALGO_MATCH) as record:
        LayoutConfig(algorithm=value)
    assert len(record) == 1
    message = str(record[0].message)
    assert "3.0.0" in message
    assert "ForceDirectedLayout" in message


@pytest.mark.parametrize("value", ["orthogonal", "mixed_45"])
def test_routing_style_warns(value: str) -> None:
    """Any explicit routing style, including the old default, warns once (FR-002, FR-003)."""
    with pytest.warns(DeprecationWarning, match=_STYLE_MATCH) as record:
        LayoutConfig(routing_style=value)
    assert len(record) == 1
    assert "3.0.0" in str(record[0].message)


def test_both_options_warn_twice_in_order() -> None:
    """Setting both options gives two warnings: algorithm first, then routing_style."""
    _, record = _record(algorithm="hierarchical", routing_style="orthogonal")
    deprecations = [w for w in record if issubclass(w.category, DeprecationWarning)]
    assert len(deprecations) == 2
    assert "LayoutConfig.algorithm" in str(deprecations[0].message)
    assert "LayoutConfig.routing_style" in str(deprecations[1].message)


def test_warning_points_at_caller() -> None:
    """The warning is attributed to the line that builds the config (FR-004)."""
    _, record = _record(algorithm="hierarchical")
    assert len(record) == 1
    # _record() is in this file, so the caller frame must be this file, not core.py
    assert record[0].filename == __file__


def test_explicit_value_reads_back() -> None:
    """A value the caller set reads back unchanged."""
    with pytest.warns(DeprecationWarning, match=_ALGO_MATCH):
        assert LayoutConfig(algorithm="hierarchical").algorithm == "hierarchical"
    with pytest.warns(DeprecationWarning, match=_STYLE_MATCH):
        assert LayoutConfig(routing_style="mixed_45").routing_style == "mixed_45"


def test_replace_rewarns_only_when_set() -> None:
    """dataclasses.replace warns again only if the original set an option."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        dataclasses.replace(LayoutConfig(), spacing=60)
    with pytest.warns(DeprecationWarning, match=_ALGO_MATCH):
        with_algorithm = LayoutConfig(algorithm="hierarchical")
    with pytest.warns(DeprecationWarning, match=_ALGO_MATCH) as record:
        dataclasses.replace(with_algorithm, spacing=60)
    assert len(record) == 1


def test_no_warning_when_unset() -> None:
    """Leaving both options unset, or passing None, emits nothing (FR-005)."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        default = LayoutConfig()
        explicit_none = LayoutConfig(algorithm=None, routing_style=None)
    for config in (default, explicit_none):
        assert config.algorithm is None
        assert config.routing_style is None


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"algorithm": "spring"}, "Unknown algorithm"),
        ({"routing_style": "diagonal"}, "Invalid routing_style"),
    ],
)
def test_invalid_values_raise_without_warning(kwargs: dict[str, str], match: str) -> None:
    """Invalid values keep the existing error and warn nothing (FR-006)."""
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        with pytest.raises(ValueError, match=match):
            LayoutConfig(**kwargs)  # type: ignore[arg-type]
    assert not [w for w in record if issubclass(w.category, DeprecationWarning)]
