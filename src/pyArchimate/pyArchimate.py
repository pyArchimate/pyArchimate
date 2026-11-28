# ruff: noqa: N999  # legacy module name preserved for API compatibility
"""Compatibility shim that re-exports legacy and modular APIs."""

import math  # noqa: F401 - re-exported for legacy callers that do `from pyArchimate import *`

# All imports below are intentional re-exports — this file is a public API shim.
from .constants import (
    ARCHI_CATEGORY as archi_category,  # noqa: F401,N811  # lowercase alias is the stable public API name
)
from .constants import (
    ARIS_TYPE_MAP as ARIS_type_map,  # noqa: F401,N811  # lowercase alias used by aris_aml_reader standalone fallback
)
from .constants import (
    DEFAULT_THEME as default_theme,  # noqa: F401,N811  # lowercase alias is the stable public API name
)
from .constants import RGBA as RGBA
from .derivation import DerivedRelationship as DerivedRelationship
from .derivation import DuplicateFinding as DuplicateFinding
from .derivation import derive_between as derive_between
from .derivation import find_duplicate_relationships as find_duplicate_relationships
from .element import Element as Element
from .element import set_id as set_id
from .enums import AccessType as AccessType
from .enums import ArchiType as ArchiType
from .enums import Readers as Readers
from .enums import TextAlignment as TextAlignment
from .enums import TextPosition as TextPosition
from .enums import Writers as Writers
from .exceptions import ArchimateConceptTypeError as ArchimateConceptTypeError
from .exceptions import ArchimateRelationshipError as ArchimateRelationshipError
from .helpers.diagram import apply_profile_styles as apply_profile_styles
from .helpers.diagram import get_or_create_connection as get_or_create_connection
from .helpers.diagram import get_or_create_node as get_or_create_node
from .helpers.logging import log as log
from .helpers.logging import log_set_level as log_set_level
from .helpers.logging import log_to_file as log_to_file
from .helpers.logging import log_to_stderr as log_to_stderr
from .helpers.properties import check_invalid_conn as check_invalid_conn
from .helpers.properties import check_invalid_nodes as check_invalid_nodes
from .helpers.properties import embed_props as embed_props
from .helpers.properties import expand_props as expand_props
from .model import Model as Model
from .model import default_color as default_color
from .relationship import Relationship as Relationship
from .relationship import check_valid_relationship as check_valid_relationship
from .relationship import get_default_rel_type as get_default_rel_type
from .view import Connection as Connection
from .view import Node as Node
from .view import Point as Point
from .view import Position as Position
from .view import Profile as Profile
from .view import View as View
from .writers import register_writer as register_writer

__all__ = [name for name in globals() if not name.startswith("_")]  # pyright: ignore[reportUnsupportedDunderAll]
