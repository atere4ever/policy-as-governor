"""
agents/agent.py

The Population. Agents are deliberately simple (SIR-style health state +
spatial movement) — heterogeneity in risk_tolerance/compliance is the
minimum needed to differentiate top-down vs bottom-up policy response
(H4), without claiming behavioural realism beyond a proof-of-concept.
"""

import random
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class AgentEvent:
    tick: int
    agent_id: int
    x: int
    y: int
    health_state: str


@dataclass
class Agent:
    id: int
    x: int
    y: int
    health_state: str          # "S" | "I" | "R"
    risk_tolerance: float
    compliance: float
    mobility_rate: float

    def _movement_probability(self, policy_state) -> float:
        # Bottom-up lever: campaign reduces movement, scaled by compliance
        # and the agent's own risk tolerance.
        dampening = policy_state.campaign_intensity * self.compliance
        return max(0.0, self.mobility_rate * self.risk_tolerance * (1 - dampening))

    def step(self, policy_state, grid, rng: random.Random) -> AgentEvent:
        # 1. Recovery (exogenous, not policy-controlled)
        if self.health_state == "I" and rng.random() < grid.recovery_rate:
            self.health_state = "R"

        # 2. Movement decision
        if rng.random() < self._movement_probability(policy_state):
            candidates = grid.adjacent_open_cells(self.x, self.y, policy_state)
            if candidates:
                self.x, self.y = rng.choice(candidates)

        # 3. Transmission (exogenous rate; co-location only)
        if self.health_state == "S":
            if grid.has_infected_neighbour(self.x, self.y, exclude_id=self.id):
                if rng.random() < grid.transmission_rate:
                    self.health_state = "I"

        return AgentEvent(
            tick=policy_state.tick,
            agent_id=self.id,
            x=self.x,
            y=self.y,
            health_state=self.health_state,
        )


class AgentPopulation:
    def __init__(self, agents: List[Agent], seed: Optional[int] = None):
        self.agents = agents
        # Single shared, seeded RNG for all per-tick stochastic decisions.
        # Using ONE Agent's worth of global random state (rather than the
        # unseeded `random` module) is what makes two runs with the same
        # config/seed produce identical trajectories — required for the
        # controlled S1 vs S2 vs S3 comparison underpinning H4.
        self._rng = random.Random(seed)

    def step_all(self, policy_state, grid) -> List[AgentEvent]:
        """Step agents sequentially in list (ID) order.

        Within-tick semantics are therefore order-dependent, not
        synchronous: occupancy reflects last tick's positions, but
        health_state is read live from shared agent objects, so an agent
        infected or recovered early in the tick affects cellmates who
        step later in the same tick. This is the semantics the published
        runs used; documented here and in README Limitations, and
        deliberately not changed so results remain comparable.
        """
        events = [a.step(policy_state, grid, self._rng) for a in self.agents]
        return events

    def counts(self) -> dict:
        out = {"S": 0, "I": 0, "R": 0}
        for a in self.agents:
            out[a.health_state] += 1
        return out


def build_initial_agents(
    n_agents: int,
    grid_width: int,
    grid_height: int,
    n_seed_infected: int = 3,
    seed: Optional[int] = None,
) -> List[Agent]:
    """
    Builds two sub-populations (Compliant / Resistant) per
    AGENT_STATE_SPEC.md heterogeneity justification.
    """
    rng = random.Random(seed)
    agents = []
    for i in range(n_agents):
        compliant = i % 2 == 0  # 50/50 split, deterministic for reproducibility
        compliance = rng.uniform(0.6, 1.0) if compliant else rng.uniform(0.0, 0.4)
        agents.append(
            Agent(
                id=i,
                x=rng.randrange(grid_width),
                y=rng.randrange(grid_height),
                health_state="S",
                risk_tolerance=rng.uniform(0.2, 1.0),
                compliance=compliance,
                mobility_rate=rng.uniform(0.3, 0.9),
            )
        )
    for i in range(n_seed_infected):
        agents[i].health_state = "I"
    return agents
