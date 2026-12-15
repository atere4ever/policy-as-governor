"""
policy/policy_layer.py

The Governor. Translates configuration / runtime overrides into an
immutable PolicyState snapshot consumed by Agents and the Environment.
"""

from dataclasses import dataclass, field
from typing import Set, Tuple, Dict, Any


@dataclass(frozen=True)
class PolicyState:
    """
    Immutable per-tick policy snapshot. Agents and Environment may READ
    this; nothing downstream may mutate it. Immutability is the
    architectural evidence for C1/H1: policy changes never require
    touching agent or environment code, only this object's construction.
    """
    tick: int
    closed_quadrants: frozenset = field(default_factory=frozenset)
    campaign_intensity: float = 0.0   # 0.0 = no campaign, 1.0 = max
    resource_multiplier: float = 1.0  # reserved for future module


class PolicyLayer:
    """
    Owns the authoritative policy configuration for a run. Exposes the
    current PolicyState; supports runtime override injection from either
    a human operator (dashboard, interactive mode) or a scripted schedule
    (batch scenario mode).
    """

    def __init__(self, scenario_config: Dict[str, Any]):
        self._config = scenario_config
        self._schedule = scenario_config.get("policy_schedule", {})
        self._overrides: Dict[str, Any] = {}

    def inject_override(self, **kwargs) -> None:
        """
        Single mutation entry point. Called by the dashboard (human-in-
        the-loop path) or directly by a scenario runner for batch mode.
        """
        self._overrides.update(kwargs)

    def _active_schedule_entry(self, tick: int) -> Dict[str, Any]:
        """
        Returns the schedule entry for the LATEST scheduled tick <= current
        tick, so a policy change (e.g. a lockdown declared at tick 30)
        persists in subsequent ticks rather than reverting to defaults
        immediately after. Falls back to {} if nothing has been scheduled
        yet at this point in the run.
        """
        applicable_ticks = [int(t) for t in self._schedule.keys() if int(t) <= tick]
        if not applicable_ticks:
            return {}
        latest = max(applicable_ticks)
        return self._schedule[str(latest)]

    def get_state(self, tick: int) -> PolicyState:
        """Pure read, called once per tick by the simulation loop."""
        scheduled = self._active_schedule_entry(tick)
        merged = {
            "closed_quadrants": frozenset(
                tuple(q) for q in self._overrides.get(
                    "closed_quadrants",
                    scheduled.get("closed_quadrants", []),
                )
            ),
            "campaign_intensity": self._overrides.get(
                "campaign_intensity",
                scheduled.get("campaign_intensity", 0.0),
            ),
            "resource_multiplier": self._overrides.get(
                "resource_multiplier",
                scheduled.get("resource_multiplier", 1.0),
            ),
        }
        return PolicyState(tick=tick, **merged)
