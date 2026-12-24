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

import math
import queue
from collections.abc import Mapping
from typing import List, Optional, Dict, Any, Iterable

from analytics.indicators import IndicatorError, IndicatorSpec, validate_indicators

_MISSING = object()
_IS_MAPPING: Dict[type, bool] = {}   # per event type: is it a Mapping? (cached; the check is the slow part)


def _hk(v):
    """A hashable stand-in for an event value (an unhashable value is keyed by its repr)."""
    try:
        hash(v)
        return v
    except TypeError:
        return ("unhashable", repr(v))


def read_field(event, field: str):
    """The value of `field` on an event, or _MISSING.

    An object is read as an attribute first, then as a key (v1 events carry
    attributes and need no change). A Mapping is read by key only, because its
    attributes are methods (`values`, `items`, `count`) and would shadow a field.
    A value of None counts as absent.
    """
    if isinstance(event, Mapping):
        v = event.get(field, _MISSING)
    else:
        v = getattr(event, field, _MISSING)
        if v is _MISSING:
            try:
                v = event[field]
            except (KeyError, TypeError, IndexError):
                v = _MISSING
    return _MISSING if v is None else v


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
    """Computes the domain's declared indicators every `interval_ticks`.

    Agent events are pushed with collect(); one environment event per tick, for
    indicators with source="environment", with collect_environment(). Nothing is
    computed until maybe_aggregate() reaches an interval boundary, which keeps
    the interval-batching pattern of v1.

    The snapshot is {"tick": t, <indicator name>: value, ...} in declaration
    order. State indicators use each agent's last known value of their field,
    carried across intervals; window indicators use the events of the interval
    that carry the field.

    Cost: one pass over the interval's agent events keeps the latest event per
    agent (the v1 loop); state counts are then updated only for agents whose
    value changed, so a state-only domain costs about what v1 did.
    """

    def __init__(self, indicators: Iterable[IndicatorSpec], buffer=None, interval_ticks: int = 10):
        if hasattr(indicators, "push") or hasattr(indicators, "drain"):
            raise TypeError("Aggregator(indicators, buffer, interval_ticks): pass the domain's "
                            "IndicatorSpec list first, as PolicyLayer(levers, config) does")
        if isinstance(interval_ticks, bool) or not isinstance(interval_ticks, int) or interval_ticks < 1:
            raise IndicatorError(f"interval_ticks must be an integer >= 1, got {interval_ticks!r}")
        self.buffer = buffer
        self.indicators = validate_indicators(indicators)
        self.interval_ticks = interval_ticks
        self._pending: List = []
        self._pending_env: List = []
        self._state_fields = sorted({i.field for i in self.indicators if i.family == "state"})
        self._has_agent_window = any(i.family == "window" and i.source == "agents" for i in self.indicators)
        self._known: Dict[str, Dict[Any, Any]] = {f: {} for f in self._state_fields}   # field -> agent -> value key
        self._count: Dict[str, Dict[Any, int]] = {f: {} for f in self._state_fields}   # field -> value key -> agents
        self._categories = {f: {_hk(i.category) for i in self.indicators if i.family == "state" and i.field == f}
                            for f in self._state_fields}
        # Same shape as a computed snapshot from the start: tick is None
        # until the first aggregation, rather than the key being absent.
        self._last_snapshot: Dict[str, Any] = {"tick": None,
                                               **{i.name: i.initial() for i in self.indicators}}
        # Agents whose last value of a state field matches no declared category
        # (field -> count), as of the latest snapshot. Empty when the domain's
        # categories are complete; a diagnostic, never part of the snapshot.
        self.unclassified: Dict[str, int] = {}

    @property
    def latest_metrics(self) -> Dict[str, Any]:
        """The most recently computed snapshot. Used by the API server
        (/status) without re-aggregating on every HTTP request. A copy is
        returned, so a reader on another thread sees a whole snapshot and
        no caller can mutate the stored one through the dict it was handed.
        Before the first aggregation the snapshot is {"tick": None, ...}
        with each indicator's initial value."""
        return dict(self._last_snapshot)

    def describe_indicators(self) -> List[Dict[str, Any]]:
        """The declared indicators, JSON-friendly, in declaration order."""
        return [i.describe() for i in self.indicators]

    def collect(self, events: List) -> None:
        self._pending.extend(events)

    def collect_environment(self, events: List) -> None:
        self._pending_env.extend(events)

    def maybe_aggregate(self, current_tick: int) -> Optional[Dict[str, Any]]:
        if current_tick % self.interval_ticks != 0:
            return None
        if not self._pending and not self._pending_env:
            return None

        if self._state_fields:
            self._fold_state()
        values: Dict[str, Any] = {}
        for ind in self.indicators:
            if ind.family == "state":
                values[ind.name] = self._count[ind.field].get(_hk(ind.category), 0)
            else:
                values[ind.name] = self._window(ind)

        snapshot = {"tick": current_tick, **values}
        self._last_snapshot = snapshot  # replaced whole: safe for a reader on another thread
        self._pending = []
        self._pending_env = []
        # Hand out a copy: the stored snapshot must not be mutable through
        # the dict a caller received.
        return dict(snapshot)

    # -- state ---------------------------------------------------------------------------

    def _fold_state(self) -> None:
        """Bring each state field's per-agent values and counts up to the end of the interval."""
        cache = _IS_MAPPING
        latest: Dict[Any, Any] = {}     # agent -> its latest event this interval (the v1 loop)
        anonymous: List = []            # events with no agent_id: cannot be attributed to an agent
        for e in self._pending:
            m = cache.get(type(e))
            if m is None:
                m = cache[type(e)] = isinstance(e, Mapping)
            a = e.get("agent_id", _MISSING) if m else getattr(e, "agent_id", _MISSING)
            if a is _MISSING:
                a = read_field(e, "agent_id")
                if a is _MISSING:
                    anonymous.append(e)
                    continue
            latest[a] = e
        for e in anonymous:
            for f in self._state_fields:
                if read_field(e, f) is not _MISSING:
                    raise IndicatorError(f"an event carrying {f!r} has no agent_id")

        for f in self._state_fields:
            known, count = self._known[f], self._count[f]
            absent = set()              # agents whose latest event lacks the field
            for a, e in latest.items():
                v = e.get(f, _MISSING) if cache[type(e)] else getattr(e, f, _MISSING)
                if v is _MISSING:
                    v = read_field(e, f)
                if v is _MISSING:
                    absent.add(a)
                    continue
                self._set(known, count, a, _hk(v))
            if absent:
                # An earlier event of the interval may carry the field; the last one wins.
                for e in self._pending:
                    a = read_field(e, "agent_id")
                    if a in absent:
                        v = read_field(e, f)
                        if v is not _MISSING:
                            self._set(known, count, a, _hk(v))
            cats = self._categories[f]
            n = sum(c for k, c in count.items() if k not in cats)
            if n:
                self.unclassified[f] = n
            else:
                self.unclassified.pop(f, None)

    @staticmethod
    def _set(known, count, agent, key) -> None:
        old = known.get(agent, _MISSING)
        if old is not _MISSING:
            if old == key:
                return
            count[old] -= 1
        count[key] = count.get(key, 0) + 1
        known[agent] = key

    # -- window --------------------------------------------------------------------------

    def _window(self, ind: IndicatorSpec):
        events = self._pending_env if ind.source == "environment" else self._pending
        vals = []
        for e in events:
            v = read_field(e, ind.field)
            if v is _MISSING:
                continue
            if ind.op == "count":
                if ind.category is None or v == ind.category:
                    vals.append(v)
                continue
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise IndicatorError(
                    f"indicator {ind.name!r}: {ind.field!r} must be a finite number, got {v!r}")
            vals.append(v)
        if ind.op == "count":
            return len(vals)
        if ind.op == "sum":
            return sum(vals)
        if not vals:
            return None
        if ind.op == "max":
            return max(vals)
        return min(vals) if ind.op == "min" else sum(vals) / len(vals)
