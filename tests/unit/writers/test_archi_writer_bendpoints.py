"""Feature 018: .archimate bendpoint offsets use Archi's integer reference point (T034, revised)."""

from __future__ import annotations

import zipfile

import pytest
from lxml import etree

from src.pyArchimate import ArchiType, Model
from src.pyArchimate.view import Point as ViewPoint


def _model():
    model = Model("bp")
    a = model.add(ArchiType.ApplicationComponent, "A")
    b = model.add(ArchiType.ApplicationComponent, "B")
    rel = model.add_relationship(source=a, target=b, rel_type="Serving")
    view = model.add(ArchiType.View, "V")
    na = view.add(a, x=40, y=40, w=120, h=55)  # Archi centre (100, 67); exact centre (100, 67.5)
    nb = view.add(b, x=400, y=300, w=121, h=55)  # Archi centre (460, 327)
    conn = view.add_connection(ref=rel, source=na, target=nb)
    conn.add_bendpoint(ViewPoint(173, 52), ViewPoint(450, 52), ViewPoint(450, 287))
    return model


def _bendpoints(path) -> list[dict[str, int]]:
    with zipfile.ZipFile(path) as z:
        root = etree.fromstring(z.read("model.xml"))
    return [{str(k): int(v) for k, v in bp.attrib.items()} for bp in root.iter("bendpoint")]


def test_offsets_relative_to_integer_centre(tmp_path) -> None:
    path = tmp_path / "m.archimate"
    _model().write(str(path))
    first, *_, last = _bendpoints(path)
    assert (first["startX"], first["startY"]) == (173 - 100, 52 - 67)
    assert (last["endX"], last["endY"]) == (450 - 460, 287 - 327)


def test_round_trip_is_exact(tmp_path) -> None:
    path = tmp_path / "m.archimate"
    _model().write(str(path))
    back = Model("r")
    back.read(str(path))
    view = next(iter(back.views))
    assert [(p.x, p.y) for p in view.conns[0].bendpoints] == [(173, 52), (450, 52), (450, 287)]


@pytest.mark.parametrize(("value", "expected"), [(27.5, 28), (-27.5, -28), (2.4, 2), (-2.6, -3), (0.5, 1), (-0.5, -1)])
def test_round_half_away_from_zero(value: float, expected: int) -> None:
    from src.pyArchimate.writers.archiWriter import _round_offset

    assert _round_offset(value) == expected
