"""Core layout classes: LayoutConfig, RoutingConfig, LayoutResult, and base algorithm interface."""

import warnings
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

# Feature 020: LayoutConfig.algorithm and LayoutConfig.routing_style have no effect on
# apply_layout (grid layout and orthogonal routing always run). Setting either one warns.
_ALGORITHM_DEPRECATED = (
    "LayoutConfig.algorithm is deprecated and ignored: apply_layout always runs the "
    "layer-ordered grid layout (auto_layout + auto_route). It will be removed in "
    "pyArchimate 3.0.0. To use another layout, call ForceDirectedLayout or "
    "HierarchicalLayout from pyArchimate.view.layout.algorithms directly."
)
# Feature 022: crossing-aware node ordering inside each layer band (LayoutConfig.ordering_passes).
DEFAULT_ORDERING_PASSES = 8
MAX_ORDERING_PASSES = 50

_ROUTING_STYLE_DEPRECATED = (
    "LayoutConfig.routing_style is deprecated and ignored: routing is always orthogonal. "
    "It will be removed in pyArchimate 3.0.0. Remove the argument."
)


class RoutingInvariantError(RuntimeError):
    """Raised by auto_route (with RoutingConfig.strict_invariants) when a stage breaks orthogonality."""

    def __init__(self, stage: str, detail: str) -> None:
        """Store the offending stage name and a human-readable detail."""
        self.stage = stage
        self.detail = detail
        super().__init__(f"routing invariant violated after {stage}: {detail}")


@dataclass
class NodeMove:
    """Records a single node repositioning made by routing-driven node move (FR-023).

    Callers can audit or undo moves by comparing old and new coordinates.
    """

    uuid: str
    old_x: float
    old_y: float
    new_x: float
    new_y: float


@dataclass
class LayoutConfig:
    """Configuration for auto_layout operations.

    - algorithm: Deprecated since 2.4.0 and ignored (see below); default None (not set)
    - spacing: Minimum space between nodes (pixels)
    - margin: Margin around canvas edges (pixels)
    - alignment: "free" (no snapping) or "grid" (snap to grid)
    - excluded_element_ids: List of element IDs to exclude from repositioning
    - node_size_constraints: Dict with min/max constraints for node sizing
    - routing_style: Deprecated since 2.4.0 and ignored (see below); default None (not set)
    - layer_priority: "mandatory" (enforce layer constraints) or "soft"
    - grid_size: Grid cell size in pixels for coarse-grid snapping (default 80). Nodes larger than
      one cell widen their column/row to whole multiples of the cell (layout_engine._track_offsets).
    - layer_direction: "vertical" (Business top) or "horizontal" (Business left)
    - high_degree_threshold: Nodes with connection degree >= this value get isolated to their own
      sub-row (padded 1 cell on each side) to reduce routing bottlenecks (default 5)
    - crossing_ordering: When True (default), reorder the nodes inside each layer band so that
      connected nodes line up and fewer connections cross (feature 022). The order with the lowest
      score wins, the input order included, so it is never worse on that score. The score is the
      straight-line crossings between node centres plus a small penalty for each line that passes
      through another node, so the winner may trade one crossing for several fewer such lines.
      False keeps the input order: the layout before feature 022, exactly.
    - ordering_passes: Number of reordering passes when crossing_ordering is True (default 8,
      an integer from 1 to 50). More passes can lower crossings further at a small time cost.

    .. deprecated:: 2.4.0
       ``algorithm`` and ``routing_style`` have no effect: ``apply_layout`` always runs the
       layer-ordered grid layout and orthogonal routing. Setting either one, to any valid
       value, emits a ``DeprecationWarning``; both are removed in 3.0.0. To use the
       force-directed or hierarchical layout, call ``ForceDirectedLayout`` or
       ``HierarchicalLayout`` from ``pyArchimate.view.layout.algorithms`` directly.
    """

    algorithm: str | None = None  # deprecated (feature 020)
    spacing: float = 50.0
    margin: float = 20.0
    alignment: str = "free"
    excluded_element_ids: list[int] = field(default_factory=list)
    node_size_constraints: dict[str, Any] = field(default_factory=dict)
    routing_style: str | None = None  # deprecated (feature 020)
    layer_priority: str = "mandatory"
    grid_size: float = 80.0
    layer_direction: str = "vertical"
    high_degree_threshold: int = 5
    crossing_ordering: bool = True
    ordering_passes: int = DEFAULT_ORDERING_PASSES

    def _validate_spacing_and_margin(self) -> None:
        if self.spacing <= 0:
            raise ValueError("spacing must be positive (>0)")
        if self.spacing > 500:
            raise ValueError("spacing should not exceed 500 pixels")
        if self.margin < 0:
            raise ValueError("margin must be non-negative (>=0)")
        if self.margin > 500:
            raise ValueError("margin should not exceed 500 pixels")

    def _validate_alignment_and_grid(self) -> None:
        if self.alignment not in ("free", "grid"):
            raise ValueError(f"Invalid alignment: {self.alignment} (must be 'free' or 'grid')")
        if self.alignment == "grid" and self.grid_size <= 0:
            raise ValueError("grid_size must be positive when alignment='grid'")

    def _validate_node_size_constraints(self) -> None:
        if not self.node_size_constraints:
            return
        allowed_keys = {"min_width", "max_width", "min_height", "max_height"}
        invalid_keys = set(self.node_size_constraints.keys()) - allowed_keys
        if invalid_keys:
            raise ValueError(f"Invalid node_size_constraints keys: {invalid_keys}")
        min_w = self.node_size_constraints.get("min_width", 0)
        max_w = self.node_size_constraints.get("max_width", float("inf"))
        min_h = self.node_size_constraints.get("min_height", 0)
        max_h = self.node_size_constraints.get("max_height", float("inf"))
        if min_w < 0 or max_w < 0 or min_h < 0 or max_h < 0:
            raise ValueError("node_size_constraints values must be non-negative")
        if min_w > max_w or min_h > max_h:
            raise ValueError("node_size_constraints min cannot exceed max")

    def _validate_ordering(self) -> None:
        if not isinstance(self.crossing_ordering, bool):
            raise ValueError("crossing_ordering must be True or False")
        passes = self.ordering_passes
        if isinstance(passes, bool) or not isinstance(passes, int) or not 1 <= passes <= MAX_ORDERING_PASSES:
            raise ValueError(f"ordering_passes must be an integer from 1 to {MAX_ORDERING_PASSES}")

    def _validate_deprecated_options(self) -> None:
        if self.algorithm is not None and self.algorithm not in ("force_directed", "hierarchical"):
            raise ValueError(f"Unknown algorithm: {self.algorithm}")
        if self.routing_style is not None and self.routing_style not in ("orthogonal", "mixed_45"):
            raise ValueError(f"Invalid routing_style: {self.routing_style} (must be 'orthogonal' or 'mixed_45')")

    def _warn_deprecated_options(self) -> None:
        # stacklevel 4: this method -> __post_init__ -> dataclass __init__ -> caller
        if self.algorithm is not None:
            warnings.warn(_ALGORITHM_DEPRECATED, DeprecationWarning, stacklevel=4)
        if self.routing_style is not None:
            warnings.warn(_ROUTING_STYLE_DEPRECATED, DeprecationWarning, stacklevel=4)

    def __post_init__(self) -> None:
        """Validate LayoutConfig parameters after initialization."""
        self._validate_deprecated_options()
        self._validate_spacing_and_margin()
        self._validate_alignment_and_grid()
        if self.layer_priority not in ("mandatory", "soft"):
            raise ValueError(f"Invalid layer_priority: {self.layer_priority} (must be 'mandatory' or 'soft')")
        if self.layer_direction not in ("vertical", "horizontal"):
            raise ValueError(f"Invalid layer_direction: {self.layer_direction} (must be 'vertical' or 'horizontal')")
        self._validate_node_size_constraints()
        self._validate_ordering()
        if not isinstance(self.excluded_element_ids, list):
            raise ValueError("excluded_element_ids must be a list")
        self._warn_deprecated_options()


@dataclass
class RoutingConfig:
    """Configuration for auto_route operations (Phase 2 updated).

    - node_clearance: Avoidance zone around each node side (px); default 25 (FR-013)
    - min_segment_gap: Minimum separation between collinear segments of different connections (px); default 20 (FR-015)
    - min_turn_segment: Minimum segment length after each L-turn (px); default 40 (FR-024)
    - corner_clearance_pct: Fraction of edge length reserved at each corner (0 < pct <= 0.50)
    - corner_clearance_min: Absolute floor for corner clearance in px
    - crossing_penalty: Cost weight applied in BFS when crossing an already-routed segment
    - max_routing_passes: Maximum number of re-routing passes for conflict resolution
    - allow_node_move: Opt-in last-resort: shift a blocking node ≤ max_node_displacement
      cells to open a routing corridor. Off by default (preserves SC-010).
    - max_node_displacement: Max cells a node may be shifted per move (default 1)
    - strict_invariants: When True, auto_route asserts every waypoint list stays strictly
      orthogonal after each post-processing stage and raises RoutingInvariantError (feature 018)
    - reduce_crossings: When True (default), order edge fans, untangle double crossings and
      edge fans after routing (feature 019). When False, routes are identical to feature 018.
    """

    node_clearance: int = 25
    min_segment_gap: float = 20.0
    min_turn_segment: int = 40
    corner_clearance_pct: float = 0.10
    corner_clearance_min: float = 4.0
    crossing_penalty: float = 3.0
    max_routing_passes: int = 3
    allow_node_move: bool = False
    max_node_displacement: int = 1
    strict_invariants: bool = False
    reduce_crossings: bool = True

    def __post_init__(self) -> None:
        """Validate RoutingConfig parameters after initialization."""
        if self.node_clearance < 0:
            raise ValueError("node_clearance must be >= 0")
        if self.min_segment_gap < 0:
            raise ValueError("min_segment_gap must be >= 0")
        if not (0 < self.min_turn_segment <= 500):
            raise ValueError("min_turn_segment must be in range (0, 500]")
        if not (0 < self.corner_clearance_pct <= 0.50):
            raise ValueError("corner_clearance_pct must be in range (0, 0.50]")
        if self.corner_clearance_min < 0:
            raise ValueError("corner_clearance_min must be >= 0")
        if self.crossing_penalty < 0:
            raise ValueError("crossing_penalty must be >= 0")
        if self.max_routing_passes < 1:
            raise ValueError("max_routing_passes must be >= 1")
        if self.max_node_displacement < 1:
            raise ValueError("max_node_displacement must be >= 1")


@dataclass
class LayoutResult:
    """Result of a layout or routing operation."""

    success: bool
    view_id: str
    algorithm_used: str
    elements_processed: int
    connections_processed: int
    layout_time_ms: float
    quality_metrics: dict[str, Any] = field(default_factory=dict)
    error_message: str | None = None
    warnings: list[str] = field(default_factory=list)
    node_moves: list[NodeMove] = field(default_factory=list)


class LayoutAlgorithm(ABC):
    """Base class for layout algorithms."""

    @abstractmethod
    def apply(self, view: Any, config: LayoutConfig) -> LayoutResult:
        """Apply layout algorithm to a view."""
        pass
