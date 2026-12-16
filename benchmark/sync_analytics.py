"""
benchmark/sync_analytics.py

Synchronous comparator architecture for the H3 scalability benchmark.

IMPORTANT SCOPE NOTE: the framework's actual Aggregator (see
analytics/telemetry.py) is interval-batched but single-threaded — it
is not a separate analytics thread. This benchmark therefore compares:

  Architecture A (Synchronous): full state-indicator aggregation recomputed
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

from collections import Counter


class SynchronousAggregator:
    """
    Architecture A. Recomputes the domain's state indicators from the full
    agent population every single tick, synchronously, inside the main loop:
    the conventional pattern the decoupled design is compared against.

    v2: generic. It takes the same IndicatorSpec list as the real Aggregator
    and counts, for each state indicator, the agents whose field equals its
    category. Window indicators describe events, not agents, so they are not
    computed here.
    """

    def __init__(self, indicators):
        self._state = [s for s in indicators if s.family == "state"]
        self._fields = list(dict.fromkeys(s.field for s in self._state))
        self.history: List[Dict[str, Any]] = []

    def step(self, tick: int, agents) -> None:
        """Called every tick. Performs the full aggregation work regardless of
        whether the result is used downstream, mirroring a synchronous
        architecture where KPI code is invoked from the simulation loop.

        One pass over the agents per state field, reading the field as a plain
        attribute, as v1's comparator did. The comparison then measures
        interval batching, not the cost of a generic field reader (DEC-025)."""
        row: Dict[str, Any] = {"tick": tick}
        for f in self._fields:
            tally = Counter(getattr(a, f, None) for a in agents)
            for s in self._state:
                if s.field == f:
                    row[s.name] = tally.get(s.category, 0)
        self.history.append(row)
