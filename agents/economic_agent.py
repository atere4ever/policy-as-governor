"""
agents/economic_agent.py

The Population (Economic Shock domain). Firms are deliberately simple —
financial-distress state ("S"=Solvent / "I"=Distressed / "R"=Restructured)
plus heterogeneity in leverage_ratio/regulatory_compliance — the minimum
needed to differentiate top-down (sector shutdown) vs bottom-up (business-
support campaign) policy response (H4 analogue), without claiming
macroeconomic realism beyond a proof-of-concept. This mirrors the
Public Health domain's agents/agent.py Agent/AgentPopulation design
exactly; only the domain semantics differ.

Health-state reuse note: "health_state" values are still literally "S",
"I", "R" (not renamed) so that analytics/telemetry.py's Aggregator —
which aggregates on the health_state attribute — can be imported and
used completely unchanged for this domain. See environment/market.py's
module docstring for why this reuse is principled rather than a hack.
"""

import random
from dataclasses import dataclass
from typing import List, Optional

# Reuse the exact same event type used by the Public Health domain.
# AgentEvent only carries (tick, agent_id, x, y, health_state) — nothing
# in it is Public-Health-specific, so no domain-specific event class is
# needed here.
from agents.agent import AgentEvent


@dataclass
class Firm:
    id: int
    x: int                     # market sector index
    y: int                     # size-tier band
    health_state: str          # "S" Solvent | "I" Distressed | "R" Restructured
    leverage_ratio: float      # analogue of risk_tolerance: higher = more fragile
    regulatory_compliance: float  # analogue of compliance: uptake of support schemes
    trading_activity_rate: float  # analogue of mobility_rate

    def _reallocation_probability(self, policy_state) -> float:
        # Bottom-up lever: a business-support/compliance campaign reduces
        # risky trading reallocation, scaled by the firm's own compliance
        # and leverage (mirrors Agent._movement_probability exactly).
        dampening = policy_state.campaign_intensity * self.regulatory_compliance
        return max(
            0.0,
            self.trading_activity_rate * self.leverage_ratio * (1 - dampening),
        )

    def _effective_recovery_rate(self, market) -> float:
        # Economic-only lever: resource_multiplier (subsidy) scales the
        # baseline restructuring rate. This field exists in PolicyState
        # already (declared "reserved for future module") and required
        # no change to policy_layer.py to use.
        return market.recovery_rate  # multiplier applied by caller (see step())

    def step(self, policy_state, market, rng: random.Random) -> AgentEvent:
        # 1. Restructuring (exogenous baseline, scaled by subsidy lever)
        effective_recovery = market.recovery_rate * policy_state.resource_multiplier
        if self.health_state == "I" and rng.random() < effective_recovery:
            self.health_state = "R"

        # 2. Trading-counterparty reallocation decision
        if rng.random() < self._reallocation_probability(policy_state):
            candidates = market.adjacent_open_cells(self.x, self.y, policy_state)
            if candidates:
                self.x, self.y = rng.choice(candidates)

        # 3. Distress transmission (exogenous rate; co-location = shared
        #    counterparty exposure only)
        if self.health_state == "S":
            if market.has_infected_neighbour(self.x, self.y, exclude_id=self.id):
                if rng.random() < market.transmission_rate:
                    self.health_state = "I"

        return AgentEvent(
            tick=policy_state.tick,
            agent_id=self.id,
            x=self.x,
            y=self.y,
            health_state=self.health_state,
        )


class FirmPopulation:
    def __init__(self, agents: List[Firm], seed: Optional[int] = None):
        self.agents = agents
        # Single shared, seeded RNG — same reproducibility rationale as
        # AgentPopulation in the Public Health domain.
        self._rng = random.Random(seed)

    def step_all(self, policy_state, market) -> List[AgentEvent]:
        return [a.step(policy_state, market, self._rng) for a in self.agents]

    def counts(self) -> dict:
        out = {"S": 0, "I": 0, "R": 0}
        for a in self.agents:
            out[a.health_state] += 1
        return out


def build_initial_firms(
    n_agents: int,
    market_width: int,
    market_height: int,
    n_seed_distressed: int = 3,
    seed: Optional[int] = None,
) -> List[Firm]:
    """
    Builds two sub-populations (Resilient / Fragile firms), mirroring
    build_initial_agents' Compliant/Resistant split exactly.
    """
    rng = random.Random(seed)
    firms = []
    for i in range(n_agents):
        resilient = i % 2 == 0  # 50/50 split, deterministic for reproducibility
        compliance = rng.uniform(0.6, 1.0) if resilient else rng.uniform(0.0, 0.4)
        firms.append(
            Firm(
                id=i,
                x=rng.randrange(market_width),
                y=rng.randrange(market_height),
                health_state="S",
                leverage_ratio=rng.uniform(0.2, 1.0),
                regulatory_compliance=compliance,
                trading_activity_rate=rng.uniform(0.3, 0.9),
            )
        )
    for i in range(n_seed_distressed):
        firms[i].health_state = "I"
    return firms
