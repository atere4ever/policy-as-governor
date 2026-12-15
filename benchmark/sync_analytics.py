"""
benchmark/sync_analytics.py

Synchronous comparator architecture for the H3 scalability benchmark.

IMPORTANT SCOPE NOTE: the framework's actual Aggregator (see
analytics/telemetry.py) is interval-batched but single-threaded — it
is not a separate analytics thread. This benchmark therefore compares:

  Architecture A (Synchronous): full S/I/R aggregation recomputed
  EVERY tick, in the main simulation loop.

  Architecture B (Decoupled/batched): events pushed to a buffer every
  tick; full aggregation only recomputed every `interval_ticks`
  (matching the real Aggregator's actual behaviour).

This is an honest, narrower claim than "threaded vs synchronous." It
isolates the effect of interval-batching the aggregation work, which
is what the implemented architecture actually does. If a true
multi-threaded version is built later, this module should be extended
rather than having its claims silently widened.
"""

from typing import List, Dict, Any


class SynchronousAggregator:
    """
    Architecture A. Recomputes S/I/R counts from the full agent
    population every single tick, synchronously, inside the main loop
    — the conventional pattern this paper's C3 contribution argues
    against.
    """

    def __init__(self):
        self.history: List[Dict[str, Any]] = []

    def step(self, tick: int, agents) -> None:
        """Called every tick. Performs full aggregation work
        regardless of whether the result will be used downstream —
        this mirrors a synchronous architecture where rendering/KPI
        code is unconditionally invoked from the simulation loop."""
        counts = {"S": 0, "I": 0, "R": 0}
        for a in agents:
            counts[a.health_state] += 1
        self.history.append({"tick": tick, **counts})
