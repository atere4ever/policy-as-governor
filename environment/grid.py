"""
environment/grid.py

The World Space. Tracks spatial occupancy and exogenous epidemiological
constants (transmission_rate, recovery_rate are illustrative, not
calibrated — see Limitations). Enforces policy-driven quadrant closures
(Scenario 2 / top-down lever) without agents needing to know closure
logic themselves.
"""

from typing import List, Tuple, Set


class Grid:
    def __init__(
        self,
        width: int,
        height: int,
        transmission_rate: float = 0.15,
        recovery_rate: float = 0.05,
        quadrant_size: int = 5,
    ):
        self.width = width
        self.height = height
        self.transmission_rate = transmission_rate
        self.recovery_rate = recovery_rate
        self.quadrant_size = quadrant_size
        self._agents_by_cell = {}  # populated externally each tick by caller

    def _quadrant_of(self, x: int, y: int) -> Tuple[int, int]:
        return (x // self.quadrant_size, y // self.quadrant_size)

    def is_open(self, x: int, y: int, policy_state) -> bool:
        if not (0 <= x < self.width and 0 <= y < self.height):
            return False
        return self._quadrant_of(x, y) not in policy_state.closed_quadrants

    def adjacent_open_cells(self, x: int, y: int, policy_state) -> List[Tuple[int, int]]:
        candidates = [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        return [c for c in candidates if self.is_open(c[0], c[1], policy_state)]

    def refresh_occupancy(self, agents) -> None:
        """Call once per tick BEFORE agents step, to support neighbour
        lookups against last tick's positions."""
        self._agents_by_cell = {}
        for a in agents:
            self._agents_by_cell.setdefault((a.x, a.y), []).append(a)

    def has_infected_neighbour(self, x: int, y: int, exclude_id: int) -> bool:
        occupants = self._agents_by_cell.get((x, y), [])
        return any(o.health_state == "I" and o.id != exclude_id for o in occupants)
