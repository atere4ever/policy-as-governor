"""
environment/road_network.py   (Urban Mobility domain)

A city on the grid geometry of environment/grid.py: road cells with one lane per
direction of travel (north, east, south, west), each with a capacity, a river of impassable rows crossed only by bridges, and zones (square
blocks of cells) that a closure removes from the network.

Only the geometry of Grid is used (width, height, the zone of a cell); none of
its contagion parts. Routes are shortest paths on the open road cells, computed
once per set of closed zones and per destination, and cached (spec: route
caching), so routing cost does not grow with agents or ticks.

Cells are numbered c = y * width + x.
"""
from collections import deque
from typing import Dict, FrozenSet, List, Optional, Tuple

from environment.grid import Grid

UNREACHABLE = -1


class RoadNetwork(Grid):
    def __init__(self, width: int, height: int, zone_size: int, river_rows, bridge_columns,
                 road_capacity: int, bridge_capacity: int):
        super().__init__(width, height, quadrant_size=zone_size)
        self.zone_size = zone_size
        self.river_rows = tuple(sorted(river_rows))
        self.bridge_columns = tuple(sorted(bridge_columns))
        self.n_cells = width * height
        river, bridges = set(self.river_rows), set(self.bridge_columns)
        self.passable = [not (y in river and x not in bridges) for y in range(height) for x in range(width)]
        self.capacity = [0] * self.n_cells
        for y in range(height):
            for x in range(width):
                c = y * width + x
                if self.passable[c]:
                    self.capacity[c] = bridge_capacity if y in river else road_capacity
        # Neighbours in a fixed order (N, E, S, W): the order never depends on the run.
        self.neighbours: List[Tuple[int, ...]] = []
        for y in range(height):
            for x in range(width):
                nb = []
                for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < width and 0 <= ny < height:
                        nb.append(ny * width + nx)
                self.neighbours.append(tuple(nb))
        self.zone_of_cell = [self._quadrant_of(c % width, c // width) for c in range(self.n_cells)]
        self._open: Dict[FrozenSet, List[bool]] = {}
        self._dist: Dict[Tuple[FrozenSet, int], List[int]] = {}
        self.routes_computed = 0            # distance fields built (tests check the cache)

    # -- geometry -------------------------------------------------------------------
    def cell(self, x: int, y: int) -> int:
        return y * self.width + x

    def xy(self, c: int) -> Tuple[int, int]:
        return c % self.width, c // self.width

    def bank(self, c: int) -> str:
        y = c // self.width
        return "north" if y < self.river_rows[0] else "south" if y > self.river_rows[-1] else "river"

    def open_cells(self, closed_zones: FrozenSet) -> List[bool]:
        key = frozenset(closed_zones)
        o = self._open.get(key)
        if o is None:
            o = [self.passable[c] and self.zone_of_cell[c] not in key for c in range(self.n_cells)]
            self._open[key] = o
        return o

    def is_cell_open(self, c: int, closed_zones: FrozenSet) -> bool:
        return self.open_cells(closed_zones)[c]

    # -- routing --------------------------------------------------------------------
    def distances_to(self, dest: int, closed_zones: FrozenSet) -> List[int]:
        """Road distance from every cell to `dest` on the open network (UNREACHABLE if none). Cached."""
        key = (frozenset(closed_zones), dest)
        d = self._dist.get(key)
        if d is not None:
            return d
        is_open = self.open_cells(key[0])
        d = [UNREACHABLE] * self.n_cells
        if is_open[dest]:
            d[dest] = 0
            q = deque([dest])
            nb = self.neighbours
            while q:
                c = q.popleft()
                nd = d[c] + 1
                for n in nb[c]:
                    if d[n] == UNREACHABLE and is_open[n]:
                        d[n] = nd
                        q.append(n)
        self._dist[key] = d
        self.routes_computed += 1
        return d

    def route_length(self, origin: int, dest: int, closed_zones: FrozenSet) -> Optional[int]:
        d = self.distances_to(dest, closed_zones)[origin]
        return None if d == UNREACHABLE else d

    def lane(self, c: int, n: int) -> int:
        """The lane of cell n used by a move from c into n: n * 4 + heading (0 N, 1 E, 2 S, 3 W).
        Opposing flows use different lanes, so they cannot block each other (DEC-035)."""
        d = n - c
        return n * 4 + (0 if d == -self.width else 1 if d == 1 else 2 if d == self.width else 3)

    def next_hop(self, c: int, dist: List[int], spread: int) -> int:
        """The neighbour one step closer to the destination. Among equally short
        steps, `spread` (the agent's id) picks one, so equal routes share the load."""
        target = dist[c] - 1
        cands = [n for n in self.neighbours[c] if dist[n] == target]
        return cands[spread % len(cands)]
