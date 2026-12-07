"""jArchi kebab-case type names <-> pyArchimate ArchiType (feature 021)."""

import pytest

from src.pyArchimate.bridge.type_names import from_jarchi, to_jarchi
from src.pyArchimate.constants import ARCHI_CATEGORY

_JUNCTIONS = {"Junction", "AndJunction", "OrJunction"}
ELEMENT_TYPES = sorted(
    k for k, v in ARCHI_CATEGORY.items() if v not in ("Relationship", "View") and k not in _JUNCTIONS
)
RELATIONSHIP_TYPES = sorted(k for k, v in ARCHI_CATEGORY.items() if v == "Relationship")


@pytest.mark.parametrize(
    ("archi", "jarchi"),
    [
        ("BusinessActor", "business-actor"),
        ("ApplicationComponent", "application-component"),
        ("CourseOfAction", "course-of-action"),
        ("SystemSoftware", "system-software"),
        ("Grouping", "grouping"),
        ("Serving", "serving-relationship"),
        ("Influence", "influence-relationship"),
        ("Specialization", "specialization-relationship"),
    ],
)
def test_known_pairs(archi, jarchi):
    assert to_jarchi(archi) == jarchi
    assert from_jarchi(jarchi) == archi


@pytest.mark.parametrize("archi", ELEMENT_TYPES + RELATIONSHIP_TYPES)
def test_every_type_round_trips(archi):
    assert from_jarchi(to_jarchi(archi)) == archi


def test_relationships_get_suffix_and_elements_do_not():
    assert all(to_jarchi(t).endswith("-relationship") for t in RELATIONSHIP_TYPES)
    assert not any(to_jarchi(t).endswith("-relationship") for t in ELEMENT_TYPES)


@pytest.mark.parametrize("archi", sorted(_JUNCTIONS))
def test_all_junctions_map_to_junction(archi):
    assert to_jarchi(archi) == "junction"


def test_junction_maps_back_to_generic_junction():
    assert from_jarchi("junction") == "Junction"


@pytest.mark.parametrize("name", ["", "business-actorz", "BusinessActor", "diagram-model-note", "serving"])
def test_unknown_name_raises_with_name(name):
    with pytest.raises(ValueError, match=repr(name) if name else "''"):
        from_jarchi(name)
