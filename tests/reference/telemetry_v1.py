"""
analytics/telemetry.py

The Aggregator. Decoupled from the simulation loop: events are pushed to
a buffer every tick, but KPI aggregation only happens every
`interval_ticks`. This is the architectural pattern supporting C3 —
demonstrated as a decoupling pattern at small scale, NOT as a
distributed-systems performance benchmark (that claim was deliberately
descoped; see Day 1 design note on H3).

Two buffer implementations are provided:

  TelemetryBuffer  — thread-safe (queue.Queue). Use when a second
                     thread or process will consume events concurrently.

  PlainListBuffer  — plain list, no locking. Use in single-threaded
                     contexts (benchmarks, tests) to isolate the
                     interval-batching pattern from lock overhead.
"""

import queue
from typing import List, Optional, Dict, Any


class TelemetryBuffer:
    def __init__(self):
        self._q: "queue.Queue" = queue.Queue()

    def push(self, event) -> None:
        self._q.put_nowait(event)

    def drain(self) -> List:
        out = []
        while not self._q.empty():
            out.append(self._q.get_nowait())
        return out


class PlainListBuffer:
    """
    Lock-free single-threaded buffer. Same interface as TelemetryBuffer
    but uses a plain list — no queue.Queue locking overhead. Use this
    in benchmarks and tests where there is no concurrent consumer.
    """
    def __init__(self):
        self._items: List = []

    def push(self, event) -> None:
        self._items.append(event)

    def drain(self) -> List:
        out = self._items
        self._items = []
        return out


class Aggregator:
    def __init__(self, buffer: TelemetryBuffer, interval_ticks: int = 10):
        self.buffer = buffer
        self.interval_ticks = interval_ticks
        self._pending: List = []
        self._last_snapshot: Dict[str, Any] = {"S": 0, "I": 0, "R": 0}

    @property
    def latest_metrics(self) -> Dict[str, Any]:
        """Returns the most recently computed KPI snapshot.
        Used by the API server (/status endpoint) without re-aggregating
        on every HTTP request."""
        return self._last_snapshot

    def collect(self, events: List) -> None:
        self._pending.extend(events)

    def maybe_aggregate(self, current_tick: int) -> Optional[Dict[str, Any]]:
        if current_tick % self.interval_ticks != 0:
            return None
        if not self._pending:
            return None

        counts = {"S": 0, "I": 0, "R": 0}
        latest_by_agent = {}
        for e in self._pending:
            latest_by_agent[e.agent_id] = e  # keep most recent state per agent

        for e in latest_by_agent.values():
            counts[e.health_state] += 1

        snapshot = {"tick": current_tick, **counts}
        self._last_snapshot = snapshot  # expose to API via latest_metrics
        self._pending = []
        return snapshot
