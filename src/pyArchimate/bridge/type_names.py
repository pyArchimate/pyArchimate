"""jArchi type names <-> pyArchimate ``ArchiType`` names (feature 021).

jArchi names ArchiMate concepts in kebab case: elements as ``business-actor``, relationships
with a ``-relationship`` suffix (``serving-relationship``), and every junction as ``junction``.
"""

from __future__ import annotations

import re

from ..constants import ARCHI_CATEGORY

_JUNCTION = "junction"
_REL_SUFFIX = "-relationship"
_NOT_CONCEPTS = ("View",)


def _kebab(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()


def _jarchi_name(archi: str) -> str:
    category = ARCHI_CATEGORY.get(archi)
    if category == "Junction":
        return _JUNCTION
    if category == "Relationship":
        return _kebab(archi) + _REL_SUFFIX
    return _kebab(archi)


_TO_JARCHI: dict[str, str] = {t: _jarchi_name(t) for t in ARCHI_CATEGORY if t not in _NOT_CONCEPTS}
_FROM_JARCHI: dict[str, str] = {j: a for a, j in _TO_JARCHI.items() if ARCHI_CATEGORY[a] != "Junction"}
_FROM_JARCHI[_JUNCTION] = "Junction"


def to_jarchi(archi_type: str) -> str:
    """``ArchiType`` name (``"BusinessActor"``) -> jArchi name (``"business-actor"``)."""
    try:
        return _TO_JARCHI[str(archi_type)]
    except KeyError:
        raise ValueError(f"Unknown ArchiMate type {str(archi_type)!r}") from None


def from_jarchi(jarchi_type: str) -> str:
    """jArchi name (``"serving-relationship"``) -> ``ArchiType`` name (``"Serving"``)."""
    try:
        return _FROM_JARCHI[jarchi_type]
    except KeyError:
        raise ValueError(f"Unknown jArchi type {jarchi_type!r}") from None


def is_relationship(archi_type: str) -> bool:
    """True when ``archi_type`` is an ArchiMate relationship type."""
    return ARCHI_CATEGORY.get(str(archi_type)) == "Relationship"
