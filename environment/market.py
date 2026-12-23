"""
environment/market.py

The World Space (Economic Shock domain). Firms occupy a discrete
sector/tier grid — x = industry sector, y = size-tier band — exactly
mirroring Grid's (x, y) occupancy model in environment/grid.py. This is
a deliberate structural choice, NOT a coincidence: it lets Market
implement the identical interface contract (is_open, adjacent_open_
cells, has_infected_neighbour) that Agent.step() already depends on,
so the Agent/Environment substitution described in the paper's Section
III-H ("Cross-Domain Extensibility") can be demonstrated concretely
rather than only asserted.

Financial-contagion framing: firm distress spreading to trading
counterparties is a well-established SIR-style analogy in the systemic-
risk literature (firms are Solvent / Distressed / Restructured, mirroring
S / I / R). This is why analytics/telemetry.py's Aggregator can be reused
completely unchanged — it aggregates whatever three-category health_state
values events carry, regardless of what those categories mean physically.

Policy-lever reinterpretation (PolicyState fields are reused verbatim,
not renamed):
  closed_quadrants     -> closed sectors (top-down trade restriction)
  campaign_intensity   -> business-support/compliance campaign intensity
                          (bottom-up, dampens risky trading behaviour)
  resource_multiplier  -> subsidy multiplier, scales a distressed firm's
                          restructuring (recovery) rate. This field was
                          declared "reserved for future module" in the
                          original policy_layer.py and is exercised here
                          for the first time — no change to that file
                          was required.
"""

from typing import List, Tuple, Set


class Market:
    def __init__(
        self,
        width: int,
        height: int,
        transmission_rate: float = 0.15,
        recovery_rate: float = 0.05,
        quadrant_size: int = 5,
    ):
        # Field names deliberately match Grid's constructor so the
        # orchestrator (run_scenario_economic.py) can build either
        # environment from the same config shape.
        self.width = width
        self.height = height
        self.transmission_rate = transmission_rate  # distress-spread rate
        self.recovery_rate = recovery_rate           # baseline restructuring rate
        self.quadrant_size = quadrant_size            # sector block size
        self._agents_by_cell = {}  # populated externally each tick by caller

    def _quadrant_of(self, x: int, y: int) -> Tuple[int, int]:
        return (x // self.quadrant_size, y // self.quadrant_size)

    def is_open(self, x: int, y: int, policy_state) -> bool:
        """A sector/tier cell is 'open' (tradeable) unless its sector
        block has been shut down via policy_state.closed_quadrants."""
        if not (0 <= x < self.width and 0 <= y < self.height):
            return False
        return self._quadrant_of(x, y) not in policy_state.closed_quadrants

    def adjacent_open_cells(self, x: int, y: int, policy_state) -> List[Tuple[int, int]]:
        """Candidate counterparty cells a firm could shift trading
        activity toward — identical adjacency rule to Grid, reinterpreted
        as 'neighbouring sector/tier' rather than physical adjacency."""
        candidates = [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        return [c for c in candidates if self.is_open(c[0], c[1], policy_state)]

    def refresh_occupancy(self, agents) -> None:
        """Call once per tick BEFORE firms step, to support counterparty
        lookups against last tick's positions.

        Only positions are snapshotted; distress state is read live as
        firms step sequentially in list order, so within-tick contagion
        and restructuring are order-dependent (see Grid.refresh_occupancy
        and README Limitations). Documented, not changed, to keep the
        published runs comparable.
        """
        self._agents_by_cell = {}
        for a in agents:
            self._agents_by_cell.setdefault((a.x, a.y), []).append(a)

    def has_infected_neighbour(self, x: int, y: int, exclude_id: int) -> bool:
        """True if a distressed ('I') firm currently occupies the same
        sector/tier cell — the contagion channel for financial distress,
        structurally identical to Grid's disease-transmission check."""
        occupants = self._agents_by_cell.get((x, y), [])
        return any(o.health_state == "I" and o.id != exclude_id for o in occupants)
