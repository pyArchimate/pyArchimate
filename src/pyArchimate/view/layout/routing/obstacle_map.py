"""Grid-inflated obstacle map with A* orthogonal path finding.

How a connection is routed:

* **Grid.** The view is rasterised into square cells of ``resolution`` px (10 px, or 20 px on
  large views). Every node rectangle, inflated by ``node_clearance`` on all sides, blocks the
  cells it overlaps (``_cells``). Cells used by routes already laid out are remembered in
  ``_routed`` (soft obstacles).
* **Search state.** A* explores ``(cell, direction)`` states, direction being "h" or "v"
  (or "n" at the start), so a turn can be priced.
* **Cost.** Each step costs one cell (``res``); entering a routed cell adds
  ``crossing_penalty x res`` (this prices running *along* another route the same as crossing
  it, which is why crossing reduction is done after routing - see feature 019 R-7); each
  90-degree turn adds ``_TURN_COST_FACTOR x res``, so straight runs win over staircases.
* **Heuristic.** Manhattan distance plus the turns still unavoidable (admissible); ties on f
  prefer the state closest to the goal, so open areas are not flooded.
* **Budget.** At most ~20x (36x without penalty) the Manhattan distance in visited states;
  a failed search with a penalty is retried without it, and callers fall back to a relaxed
  (clearance-0) twin map and finally to a geometric route around all nodes.
* **Result.** The cell path is turned back into points and collinear runs are merged, giving
  the route's corner points.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from typing import Any

from ..core import RoutingConfig
from ..utils.geometry import Point, Rectangle

_MAX_CANVAS = 4000  # default canvas bound when no obstacles provided


_TURN_COST_FACTOR = 0.1  # extra cost per 90° turn, as a fraction of one cell move


def _min_turns(cell: tuple[int, int], direction: str, goal: tuple[int, int]) -> int:
    """Lower bound on the 90° turns still needed to reach ``goal`` from ``cell`` heading ``direction``."""
    dx, dy = goal[0] - cell[0], goal[1] - cell[1]
    if dx and dy:
        return 1
    if dx and direction == "v":
        return 1
    if dy and direction == "h":
        return 1
    return 0


def _heuristic(cell: tuple[int, int], direction: str, goal: tuple[int, int], res: float) -> float:
    """Admissible A* heuristic: Manhattan distance plus the unavoidable turn penalty.

    Without the turn term every 0/1-turn state inside the start/goal rectangle has
    f below the goal's f and A* floods the rectangle, exhausting its budget on long
    connections (feature 018, RC-1).
    """
    manhattan = abs(goal[0] - cell[0]) + abs(goal[1] - cell[1])
    return (manhattan + _TURN_COST_FACTOR * _min_turns(cell, direction, goal)) * res


@dataclass
class ObstacleMap:
    """Rasterized obstacle map for orthogonal connection routing.

    Nodes are inflated by config.node_clearance (default 25px), then rasterized to grid cells.
    BFS with optional crossing-cost finds shortest orthogonal paths.
    """

    _obstacles: list[Rectangle]
    resolution: float = 10.0
    _cells: set[tuple[int, int]] = field(default_factory=set, init=False, repr=False)
    _routed: set[tuple[int, int]] = field(default_factory=set, init=False, repr=False)
    _canvas_w: int = field(default=0, init=False)
    _canvas_h: int = field(default=0, init=False)
    _node_clearance: float = field(default=25.0, init=False)

    def __init__(
        self, obstacles: list[Rectangle], resolution: float = 10.0, config: RoutingConfig | None = None
    ) -> None:
        """Initialize obstacle map with rasterized node clearance zones."""
        self._obstacles = obstacles
        self.resolution = resolution
        self._cells: set[tuple[int, int]] = set()
        self._routed: set[tuple[int, int]] = set()
        self.last_visited = 0  # states expanded by the most recent find_corridor call
        self._relaxed: ObstacleMap | None = None  # cached clearance-0 twin (feature 018)
        self.unroutable: set[str] = set()  # conn uuids that needed the geometric fallback
        self._passable: set[tuple[int, int]] = set()  # cells free for the current search only
        if config is None:
            config = RoutingConfig()
        self._node_clearance = config.node_clearance
        # Default canvas; will be updated in _build() based on actual obstacle extents
        self._canvas_w = max(10, int(_MAX_CANVAS / max(resolution, 1.0)))
        self._canvas_h = max(10, int(_MAX_CANVAS / max(resolution, 1.0)))
        self._build(obstacles)

    def _to_cell(self, x: float, y: float) -> tuple[int, int]:
        return (int(x / self.resolution), int(y / self.resolution))

    def _build(self, obstacles: list[Rectangle]) -> None:
        res = self.resolution
        clearance = self._node_clearance
        max_cx = max_cy = 0
        for obs in obstacles:
            x0 = obs.x - clearance
            y0 = obs.y - clearance
            x1 = obs.x + obs.width + clearance
            y1 = obs.y + obs.height + clearance
            # Block every cell that physically overlaps the inflated bbox.
            # Cell cx covers [cx*res, (cx+1)*res). It overlaps obstacle if cx*res < x1.
            # Equivalently, max cx is ceil(x1/res) - 1 = int((x1-eps)/res).
            cx0 = int(x0 / res)
            cy0 = int(y0 / res)
            cx1 = int(x1 / res)  # last cell whose left edge is < x1
            cy1 = int(y1 / res)
            for cx in range(cx0, cx1 + 1):
                for cy in range(cy0, cy1 + 1):
                    self._cells.add((cx, cy))
            max_cx = max(max_cx, cx1 + 10)
            max_cy = max(max_cy, cy1 + 10)
        if obstacles:
            self._canvas_w = max(max_cx, _MAX_CANVAS // int(res))
            self._canvas_h = max(max_cy, _MAX_CANVAS // int(res))

    def is_blocked(self, x: float, y: float) -> bool:
        """Return True if the point (x, y) is inside an inflated obstacle cell."""
        return self._to_cell(x, y) in self._cells

    def segment_blocked(self, p1: Point, p2: Point) -> bool:
        """Return True if the axis-aligned segment p1→p2 passes through any blocked cell."""
        res = self.resolution
        if abs(p1.y - p2.y) < 1e-6:
            # horizontal
            y = (p1.y + p2.y) / 2
            x_start = min(p1.x, p2.x)
            x_end = max(p1.x, p2.x)
            x = x_start
            while x <= x_end + res:
                if self._to_cell(x, y) in self._cells:
                    return True
                x += res
        else:
            # vertical
            x = (p1.x + p2.x) / 2
            y_start = min(p1.y, p2.y)
            y_end = max(p1.y, p2.y)
            y = y_start
            while y <= y_end + res:
                if self._to_cell(x, y) in self._cells:
                    return True
                y += res
        return False

    def mark_routed_segment(self, p1: Point, p2: Point) -> None:
        """Mark cells along a routed segment so future paths can account for crossings."""
        res = self.resolution
        if abs(p1.y - p2.y) < 1e-6:
            y = (p1.y + p2.y) / 2
            x = min(p1.x, p2.x)
            x_end = max(p1.x, p2.x)
            while x <= x_end + res:
                self._routed.add(self._to_cell(x, y))
                x += res
        else:
            x = (p1.x + p2.x) / 2
            y = min(p1.y, p2.y)
            y_end = max(p1.y, p2.y)
            while y <= y_end + res:
                self._routed.add(self._to_cell(x, y))
                y += res

    def unmark_routed_segment(self, p1: Point, p2: Point) -> None:
        """Remove cells along a previously routed segment from the routed set.

        Used by multi-pass routing to un-mark a connection's old path before
        re-routing it, so the path no longer acts as a soft obstacle.
        """
        res = self.resolution
        if abs(p1.y - p2.y) < 1e-6:
            y = (p1.y + p2.y) / 2
            x = min(p1.x, p2.x)
            x_end = max(p1.x, p2.x)
            while x <= x_end + res:
                self._routed.discard(self._to_cell(x, y))
                x += res
        else:
            x = (p1.x + p2.x) / 2
            y = min(p1.y, p2.y)
            y_end = max(p1.y, p2.y)
            while y <= y_end + res:
                self._routed.discard(self._to_cell(x, y))
                y += res

    def _get_obstacle_cells(self, rect: Rectangle) -> set[tuple[int, int]]:
        """Compute inflated AABB cells for a rectangle (node).

        Returns the set of grid cells that would be blocked by this rectangle
        when inflated by node_clearance.
        """
        res = self.resolution
        clearance = self._node_clearance
        x0 = rect.x - clearance
        y0 = rect.y - clearance
        x1 = rect.x + rect.width + clearance
        y1 = rect.y + rect.height + clearance
        cx0 = int(x0 / res)
        cy0 = int(y0 / res)
        cx1 = int(x1 / res)
        cy1 = int(y1 / res)
        cells = set()
        for cx in range(cx0, cx1 + 1):
            for cy in range(cy0, cy1 + 1):
                cells.add((cx, cy))
        return cells

    def relaxed_map(self, obstacles: list[Rectangle]) -> ObstacleMap:
        """Clearance-0 twin of this map sharing the routed-segment set (feature 018, RC-6).

        Used as a first fallback when an anchor sits inside a neighbour's clearance zone:
        the route still avoids every node body. Cached until nodes move.
        """
        if self._relaxed is None:
            twin = ObstacleMap(obstacles, resolution=self.resolution, config=RoutingConfig(node_clearance=0))
            twin._canvas_w, twin._canvas_h = self._canvas_w, self._canvas_h
            twin._routed = self._routed
            self._relaxed = twin
        return self._relaxed

    def rebuild_for_moved_nodes(self, node_moves: list[Any], nodes_dict: dict[str, Any]) -> None:
        """Update obstacle map after node repositioning.

        For each moved node, removes old inflated AABB cells and adds new ones.
        Called after _apply_node_move tentatively shifts nodes, before re-routing.

        Args:
            node_moves: List of NodeMove records with old/new positions and node uuid.
            nodes_dict: Dict mapping node uuid to node object with x, y, w, h attributes.
        """
        self._relaxed = None
        for move in node_moves:
            node = nodes_dict.get(move.uuid)
            if node is None:
                continue

            # Old rectangle at previous position
            old_rect = Rectangle(move.old_x, move.old_y, float(node.w), float(node.h))
            # New rectangle at current position
            new_rect = Rectangle(move.new_x, move.new_y, float(node.w), float(node.h))

            # Remove old cells
            old_cells = self._get_obstacle_cells(old_rect)
            self._cells.difference_update(old_cells)

            # Add new cells
            new_cells = self._get_obstacle_cells(new_rect)
            self._cells.update(new_cells)

    def _expand_neighbour(
        self,
        ncell: tuple[int, int],
        ndir: str,
        cost: float,
        direction: str,
        res: float,
        crossing_penalty: float,
        dist: dict[tuple[tuple[int, int], str], float],
        prev: dict[tuple[tuple[int, int], str], tuple[tuple[int, int], str] | None],
        heap: list[Any],
        cur_state: tuple[tuple[int, int], str],
    ) -> None:
        nx, ny = ncell
        if nx < 0 or ny < 0 or nx > self._canvas_w or ny > self._canvas_h:
            return
        if ncell in self._cells and ncell not in self._passable:
            return
        move_cost = res  # one cell
        if ncell in self._routed:
            move_cost += crossing_penalty * res  # soft obstacle: a cell another route already uses
        if direction not in ("n", ndir):
            move_cost += res * _TURN_COST_FACTOR  # a 90-degree turn
        new_g = cost + move_cost
        nstate = (ncell, ndir)
        inf = float("inf")
        if new_g < dist.get(nstate, inf):
            dist[nstate] = new_g
            prev[nstate] = cur_state
            # A* priority: f = g + Manhattan + minimum remaining turn cost (admissible).
            h = _heuristic(ncell, ndir, self._ec, res)
            # Tie-break equal f on LARGER g (stored negated): prefer states closer to the goal,
            # otherwise A* floods the whole Manhattan rectangle on open grids (feature 018, RC-1).
            heapq.heappush(heap, (new_g + h, -new_g, ncell, ndir))

    def _init_search(
        self,
        sc: tuple[int, int],
        ec: tuple[int, int],
        res: float,
    ) -> tuple[
        dict[tuple[tuple[int, int], str], float],
        dict[tuple[tuple[int, int], str], tuple[tuple[int, int], str] | None],
        list[Any],
    ]:
        """Initialise A* data structures and push start states onto the heap."""
        dist: dict[tuple[tuple[int, int], str], float] = {}
        prev: dict[tuple[tuple[int, int], str], tuple[tuple[int, int], str] | None] = {}
        heap: list[Any] = []
        hx, hy = ec
        for d in ("h", "v", "n"):
            state = (sc, d)
            dist[state] = 0.0
            prev[state] = None
            h0 = _heuristic(sc, d, (hx, hy), res)
            heapq.heappush(heap, (h0, -0.0, sc, d))
        return dist, prev, heap

    def find_corridor(
        self,
        start: Point,
        end: Point,
        crossing_penalty: float = 1.0,
        passable: set[tuple[int, int]] | None = None,
        budget_scale: float = 1.0,
    ) -> list[Point] | None:
        """Find shortest orthogonal path from start to end avoiding blocked cells.

        Uses A* with Manhattan heuristic and optional crossing_penalty.
        ``passable`` cells are treated as free for this search only (feature 018: obstacles
        that trap a connection's own end point, e.g. a note overlapping the element).
        ``budget_scale`` multiplies the visited-state budget (used for the last A* attempt
        before the geometric fallback).
        Returns None if no path exists or search exceeds the cell budget.
        """
        self._passable = passable or set()
        res = self.resolution
        sc = self._to_cell(start.x, start.y)
        ec = self._to_cell(end.x, end.y)

        if sc == ec:
            return [Point(start.x, start.y)]
        if ec in self._cells and ec not in self._passable:
            # _expand_neighbour never enters a blocked cell, so a blocked goal is unreachable:
            # fail fast instead of exhausting the search budget (feature 018).
            self.last_visited = 0
            return None

        # Budget: allow up to 36× Manhattan distance in visited states.
        # When crossing_penalty > 0, the fallback (penalty=0) guarantees a path is
        # found even if this budget is exceeded. 36× was empirically sufficient for
        # typical diagrams. Dense diagrams that exceed it fall back gracefully.
        # Minimum 500 ensures tiny connections always get enough budget.
        manhattan = abs(sc[0] - ec[0]) + abs(sc[1] - ec[1])
        if crossing_penalty > 0:
            max_visited = int(max(500, manhattan * 20) * budget_scale)
        else:
            max_visited = int(max(1000, manhattan * 36) * budget_scale)

        self._ec = ec  # store for heuristic access in _expand_neighbour
        dist, prev, heap = self._init_search(sc, ec, res)
        found_state, visited = self._search(ec, max_visited, crossing_penalty, dist, prev, heap)

        self.last_visited = visited
        if found_state is None and crossing_penalty > 0:
            # Fallback: retry without penalty to guarantee a path is always found.
            # This means the connection may share a corridor with another, but the
            # displacement pass will separate them afterward.
            return self.find_corridor(start, end, crossing_penalty=0.0, passable=passable, budget_scale=budget_scale)
        if found_state is None:
            return None

        return self._reconstruct_path(found_state, prev, res)

    def _search(
        self,
        ec: tuple[int, int],
        max_visited: int,
        crossing_penalty: float,
        dist: dict[tuple[tuple[int, int], str], float],
        prev: dict[tuple[tuple[int, int], str], tuple[tuple[int, int], str] | None],
        heap: list[Any],
    ) -> tuple[tuple[tuple[int, int], str] | None, int]:
        """Run the A* loop; return the goal state reached (None if not) and the states visited.

        A* with direction state to prefer straight segments. Heap entries: (f=g+h, g, cell,
        direction); dist stores g-values; the stale-entry check compares g with dist[state].
        """
        res = self.resolution
        inf = float("inf")
        found_state: tuple[tuple[int, int], str] | None = None
        visited = 0

        while heap:
            _f, neg_g, cell, direction = heapq.heappop(heap)
            g = -neg_g
            state = (cell, direction)
            if g > dist.get(state, inf):
                continue
            if cell == ec:
                found_state = state
                break
            visited += 1
            if visited > max_visited:
                break  # give up — connection is likely unroutable

            cx, cy = cell
            neighbours = [
                ((cx + 1, cy), "h"),
                ((cx - 1, cy), "h"),
                ((cx, cy + 1), "v"),
                ((cx, cy - 1), "v"),
            ]
            for ncell, ndir in neighbours:
                self._expand_neighbour(ncell, ndir, g, direction, res, crossing_penalty, dist, prev, heap, state)
        return found_state, visited

    def _reconstruct_path(
        self,
        found_state: tuple[tuple[int, int], str],
        prev: dict[tuple[tuple[int, int], str], tuple[tuple[int, int], str] | None],
        res: float,
    ) -> list[Point]:
        """Reconstruct waypoint list from A* prev-map and compress collinear runs."""
        cell_path: list[tuple[int, int]] = []
        cur: tuple[tuple[int, int], str] | None = found_state
        while cur is not None:
            cell_path.append(cur[0])
            cur = prev.get(cur)
        cell_path.reverse()
        raw = [Point(c[0] * res, c[1] * res) for c in cell_path]
        return _compress_waypoints(raw)


def _compress_waypoints(pts: list[Point]) -> list[Point]:
    """Collapse collinear sequences to just endpoints."""
    if len(pts) <= 2:
        return pts
    result = [pts[0]]
    for i in range(1, len(pts) - 1):
        prev_p = pts[i - 1]
        cur_p = pts[i]
        nxt_p = pts[i + 1]
        going_h = abs(cur_p.y - prev_p.y) < 1e-6
        next_h = abs(nxt_p.y - cur_p.y) < 1e-6
        if going_h != next_h:
            result.append(cur_p)
    result.append(pts[-1])
    return result
