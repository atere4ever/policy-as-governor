"""
policy/policy_layer.py

The Governor. Translates configuration / runtime overrides into an
immutable PolicyState snapshot consumed by Agents and the Environment.

Audit trail: every runtime override and every scheduled-policy change is
recorded in an append-only event log (see PolicyLayer.events()), stamped
with the tick of the PolicyState snapshot that actually contained it, so
"when did the policy change take effect" is a recorded fact, not an
assumption about tick boundaries.
"""

import copy
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional


@dataclass(frozen=True)
class PolicyState:
    """
    Immutable per-tick policy snapshot. Agents and Environment may READ
    this; nothing downstream may mutate it. Immutability is the
    architectural evidence for Property A / H1: policy changes never
    require touching agent or environment code, only this object's
    construction.
    """
    tick: int
    closed_quadrants: frozenset = field(default_factory=frozenset)
    campaign_intensity: float = 0.0   # 0.0 = no campaign, 1.0 = max
    resource_multiplier: float = 1.0  # Economic Shock subsidy lever (S4); unused by Public Health


def _state_dict(state: PolicyState) -> Dict[str, Any]:
    """JSON-friendly view of a snapshot, for the event log."""
    return {
        "tick": state.tick,
        "closed_quadrants": sorted([list(q) for q in state.closed_quadrants]),
        "campaign_intensity": state.campaign_intensity,
        "resource_multiplier": state.resource_multiplier,
    }


_UNSET = object()


class PolicyLayer:
    """
    Owns the authoritative policy configuration for a run. Exposes the
    current PolicyState; supports runtime override injection from either
    a human operator (dashboard, interactive mode) or a scripted schedule
    (batch scenario mode).

    Override semantics: inject_override() records a pending override; it
    takes effect the next time get_state() builds a snapshot. The
    simulation loop calls get_state() once at the start of each tick, so
    an override issued during tick k is first seen at tick k+1, and a
    snapshot already handed out is never changed. get_state() reads the
    pending overrides as ONE consistent copy under a lock, so an override
    that sets several fields is seen all-or-nothing, never half-applied,
    even when inject_override() runs on the API server thread.

    Two read paths:
      get_state(tick)   the SIMULATION's per-tick snapshot. It marks the
                        tick as "built" and records which pending
                        overrides first appeared in it.
      peek_state(tick)  a pure read for observers (the /status endpoint).
                        It records nothing and consumes nothing.
    """

    def __init__(self, scenario_config: Dict[str, Any]):
        self._config = scenario_config
        # Normalise schedule keys to int once, so JSON-style string keys
        # ("30") and integer keys (30) behave the same.
        self._schedule: Dict[int, Dict[str, Any]] = {
            int(t): entry
            for t, entry in scenario_config.get("policy_schedule", {}).items()
        }
        self._overrides: Dict[str, Any] = {}
        self._lock = threading.Lock()

        # --- audit trail (append-only) ---
        self._events: List[Dict[str, Any]] = []
        self._pending: List[int] = []        # override_ids not yet in a snapshot
        self._next_override_id = 1
        self._last_tick: Optional[int] = None  # last tick a snapshot was built for
        self._last_schedule_key: Any = _UNSET

    # ------------------------------------------------------------------ writes

    def inject_override(self, **kwargs) -> Dict[str, Any]:
        """
        Single mutation entry point. Called by the dashboard (human-in-
        the-loop path) or directly by a scenario runner for batch mode.
        Applied to the next snapshot built, not to snapshots already issued.

        Returns the recorded 'override_issued' event (a copy). Callers that
        ignore the return value behave exactly as before.
        """
        with self._lock:
            # Values in force for these fields just before this override.
            before = self._build(
                self._last_tick if self._last_tick is not None else 0,
                dict(self._overrides),
            )
            previous = {k: _state_dict(before).get(k) for k in kwargs}

            self._overrides.update(kwargs)

            override_id = self._next_override_id
            self._next_override_id += 1
            event = {
                "event_id": len(self._events) + 1,
                "type": "override_issued",
                "override_id": override_id,
                "fields": copy.deepcopy(kwargs),
                "previous_in_force": previous,
                # Tick of the last snapshot the simulation built: the override
                # arrived DURING that tick, so it is first seen the tick after.
                # None = before the first tick (first seen at tick 0).
                "issued_during_tick": self._last_tick,
                "wall_time": time.time(),
            }
            self._events.append(event)
            self._pending.append(override_id)
            return copy.deepcopy(event)

    # ------------------------------------------------------------------- reads

    def _active_schedule_key(self, tick: int) -> Optional[int]:
        applicable = [t for t in self._schedule if t <= tick]
        return max(applicable) if applicable else None

    def _active_schedule_entry(self, tick: int) -> Dict[str, Any]:
        """
        Returns the schedule entry for the LATEST scheduled tick <= current
        tick, so a policy change (e.g. a lockdown declared at tick 30)
        persists in subsequent ticks rather than reverting to defaults
        immediately after. Falls back to {} if nothing has been scheduled
        yet at this point in the run.
        """
        key = self._active_schedule_key(tick)
        return self._schedule[key] if key is not None else {}

    def _build(self, tick: int, overrides: Dict[str, Any]) -> PolicyState:
        scheduled = self._active_schedule_entry(tick)
        merged = {
            "closed_quadrants": frozenset(
                tuple(q) for q in overrides.get(
                    "closed_quadrants",
                    scheduled.get("closed_quadrants", []),
                )
            ),
            "campaign_intensity": overrides.get(
                "campaign_intensity",
                scheduled.get("campaign_intensity", 0.0),
            ),
            "resource_multiplier": overrides.get(
                "resource_multiplier",
                scheduled.get("resource_multiplier", 1.0),
            ),
        }
        return PolicyState(tick=tick, **merged)

    def peek_state(self, tick: int) -> PolicyState:
        """Pure read for observers. Records nothing, consumes nothing."""
        with self._lock:
            return self._build(tick, dict(self._overrides))

    def get_state(self, tick: int) -> PolicyState:
        """
        The simulation's per-tick snapshot, called once per tick by the
        simulation loop. Builds the snapshot from one consistent copy of the
        pending overrides, then records the audit events for this tick.
        """
        with self._lock:
            state = self._build(tick, dict(self._overrides))
            self._record(tick, state)
        return state

    def _record(self, tick: int, state: PolicyState) -> None:
        """Audit events for the snapshot just built (lock held)."""
        self._last_tick = tick

        key = self._active_schedule_key(tick)
        if key != self._last_schedule_key:
            if key is not None:
                self._events.append({
                    "event_id": len(self._events) + 1,
                    "type": "schedule_active",
                    "schedule_tick": key,
                    "first_state_tick": tick,
                    "state": _state_dict(state),
                })
            self._last_schedule_key = key

        for override_id in self._pending:
            self._events.append({
                "event_id": len(self._events) + 1,
                "type": "override_applied",
                "override_id": override_id,
                # The tick of the first snapshot that contained this override.
                "applied_at_tick": tick,
                "state": _state_dict(state),
            })
        self._pending = []

    # ------------------------------------------------------------- audit trail

    def events(self) -> List[Dict[str, Any]]:
        """Append-only audit log (a deep copy; JSON-serialisable)."""
        with self._lock:
            return copy.deepcopy(self._events)

    def transitions(self) -> List[Dict[str, Any]]:
        """
        Overrides joined to the snapshot that first contained them:
        override_id, fields, previous_in_force, issued_during_tick,
        applied_at_tick (None while still pending).
        """
        events = self.events()
        applied = {e["override_id"]: e for e in events if e["type"] == "override_applied"}
        out = []
        for e in events:
            if e["type"] != "override_issued":
                continue
            a = applied.get(e["override_id"])
            out.append({
                "override_id": e["override_id"],
                "fields": e["fields"],
                "previous_in_force": e["previous_in_force"],
                "issued_during_tick": e["issued_during_tick"],
                "applied_at_tick": a["applied_at_tick"] if a else None,
            })
        return out
