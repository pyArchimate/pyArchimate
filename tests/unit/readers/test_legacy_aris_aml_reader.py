"""DEPRECATED: Legacy ARIS AML format reader tests.

This module contains tests for the deprecated ARIS format reader.
The ARIS format is no longer actively maintained or supported
and will be removed in a future version.

These tests are kept for backward compatibility but are not executed
by default. Use tests for archimateReader or archiReader instead.
"""

import pytest
from lxml import etree

from src.pyArchimate.pyArchimate import Model
from src.pyArchimate.readers.aris_aml_reader import _id_of, aris_reader


def test_id_of_generates_expected_prefix():
    assert _id_of("group.123") == "id-123"
    assert _id_of("single") == "id-single"


def test_aris_reader_handles_empty_tree():
    root = etree.Element("document")
    model = Model("empty")
    with pytest.raises(SystemExit) as exc:
        aris_reader(model, root)
    assert exc.value.code == 1
