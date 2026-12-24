"""
policy/policy_layer.py   (v2: domain-agnostic)

The Governor. Translates configuration / runtime overrides into an
immutable PolicyState snapshot consumed by Agents and the Environment.

v2 contract: this file contains NO lever names and NO domain names. A domain
declares its levers as a list of LeverSpec and passes them in:

    policy = PolicyLayer(levers, scenario_config)

The layer validates every schedule entry when it is constructed and every
override when it is injected, publishes the declared levers in each
PolicyState, and records an append-only audit log. Adding a lever, or a
whole domain, touches only the domain package.

What v1 guaranteed, and v2 keeps unchanged:
  * one immutable PolicyState per tick, built by get_state(tick);
  * an override issued during tick k is first seen at tick k+1, and a
    snapshot already handed out is never changed;
  * pending overrides are read as ONE consistent copy under a lock, so a
    multi-field override is seen all-or-nothing;
  * precedence: override, then the cumulative merge of every scheduled
    entry with tick <= now (later entries win per lever, earlier levers
    persist), then the default;
  * audit events override_issued / override_applied / schedule_active, with
    the tick of the snapshot that actually contained the change.

What v2 adds:
  * levers come from LeverSpec, so defaults, types and ranges live in the
    domain, not here;
  * unknown levers, wrong types and out-of-range values are refused at
    construction (schedules) and at inject_override (overrides). A refused
    override is recorded as an `override_refused` event, is never queued,
    and never reaches a snapshot;
  * the audit log serialises levers in declaration order, so every domain
    produces the same JSON shape.
"""

import copy
import json
import keyword
import math
import numbers
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

LEVER_KINDS = ("float", "int", "bool", "choice", "cells")
_RESERVED_NAMES = frozenset({"tick", "values"})


class LeverError(ValueError):
    """A schedule entry or override that does not satisfy the declared levers."""


def _is_int(v: Any) -> bool:
    return isinstance(v, numbers.Integral) and not isinstance(v, bool)


@dataclass(frozen=True)
class LeverSpec:
    """
    One policy lever, declared by a domain.

    kind     float | int | bool | choice | cells
    default  the value when neither a schedule entry nor an override applies
    lo, hi   inclusive bounds. For float/int: the value. For cells: each
             coordinate of each cell. Not allowed for bool or choice.
    choices  allowed values (kind == "choice" only)
    doc      one line, shown in the API and dashboard

    A "cells" lever holds a set of (x, y) integer cells, normalised to a
    frozenset of tuples. The default is validated by the same rules as any
    other value, so a spec whose default is invalid cannot be constructed.
    """
    name: str
    kind: str
    default: Any
    lo: Optional[float] = None
    hi: Optional[float] = None
    choices: Tuple = ()
    doc: str = ""

    def __post_init__(self):
        if (not isinstance(self.name, str) or not self.name.isidentifier()
                or keyword.iskeyword(self.name) or self.name.startswith("_")
                or self.name in _RESERVED_NAMES):
            raise LeverError(f"invalid lever name {self.name!r}")
        if self.kind not in LEVER_KINDS:
            raise LeverError(f"lever {self.name!r}: kind must be one of {LEVER_KINDS}, got {self.kind!r}")
        if self.kind in ("bool", "choice") and (self.lo is not None or self.hi is not None):
            raise LeverError(f"lever {self.name!r}: lo/hi are not allowed for kind {self.kind!r}")
        if self.kind == "choice":
            if not self.choices:
                raise LeverError(f"lever {self.name!r}: a choice lever needs choices")
        elif self.choices:
            raise LeverError(f"lever {self.name!r}: choices are only allowed for kind 'choice'")
        for b in (self.lo, self.hi):
            if b is not None and (isinstance(b, bool) or not isinstance(b, numbers.Real) or not math.isfinite(b)):
                raise LeverError(f"lever {self.name!r}: bounds must be finite numbers")
        if self.lo is not None and self.hi is not None and self.lo > self.hi:
            raise LeverError(f"lever {self.name!r}: lo must not exceed hi")
        object.__setattr__(self, "choices", tuple(self.choices))
        object.__setattr__(self, "default", self.validate(self.default))

    # ------------------------------------------------------------ validation

    def validate(self, value: Any) -> Any:
        """Return the normalised value, or raise LeverError."""
        k = self.kind
        if k == "float":
            if isinstance(value, bool) or not isinstance(value, numbers.Real):
                raise LeverError(f"{self.name}: expected a number, got {type(value).__name__}")
            v = float(value)
            if not math.isfinite(v):
                raise LeverError(f"{self.name}: must be finite")
            return self._bounded(v)
        if k == "int":
            if not _is_int(value):
                raise LeverError(f"{self.name}: expected an integer, got {type(value).__name__}")
            return self._bounded(int(value))
        if k == "bool":
            if not isinstance(value, bool):
                raise LeverError(f"{self.name}: expected true or false, got {type(value).__name__}")
            return value
        if k == "choice":
            for c in self.choices:
                if value == c and type(value) is type(c):
                    return c
            raise LeverError(f"{self.name}: {value!r} is not one of {list(self.choices)}")
        # cells
        if isinstance(value, (str, bytes, Mapping)) or not hasattr(value, "__iter__"):
            raise LeverError(f"{self.name}: expected a list of (x, y) cells")
        cells = set()
        for c in value:
            if (isinstance(c, (str, bytes, Mapping)) or not hasattr(c, "__iter__")):
                raise LeverError(f"{self.name}: each cell must be an (x, y) pair, got {c!r}")
            c = tuple(c)
            if len(c) != 2 or not all(_is_int(i) for i in c):
                raise LeverError(f"{self.name}: each cell must be two integers, got {c!r}")
            c = (int(c[0]), int(c[1]))
            for i in c:
                if (self.lo is not None and i < self.lo) or (self.hi is not None and i > self.hi):
                    raise LeverError(f"{self.name}: cell {c} is outside the allowed range {self.lo} to {self.hi}")
            cells.add(c)
        return frozenset(cells)

    def _bounded(self, v):
        if self.lo is not None and v < self.lo:
            raise LeverError(f"{self.name}: {v} is below the minimum {self.lo}")
        if self.hi is not None and v > self.hi:
            raise LeverError(f"{self.name}: {v} is above the maximum {self.hi}")
        return v

    # ----------------------------------------------------------- presentation

    def to_json(self, value: Any) -> Any:
        """JSON-friendly form of a validated value (cells become sorted lists)."""
        if self.kind == "cells":
            return sorted([list(c) for c in value])
        return value

    def describe(self) -> Dict[str, Any]:
        return {
            "name": self.name, "kind": self.kind, "default": self.to_json(self.default),
            "lo": self.lo, "hi": self.hi, "choices": list(self.choices), "doc": self.doc,
        }


class FrozenValues(Mapping):
    """Read-only mapping of lever name to value, in declaration order."""
    __slots__ = ("_d",)

    def __init__(self, d: Mapping):
        object.__setattr__(self, "_d", dict(d))

    def __setattr__(self, name, value):
        raise AttributeError("FrozenValues is immutable")

    def __getitem__(self, k): return self._d[k]
    def __iter__(self): return iter(self._d)
    def __len__(self): return len(self._d)
    # Order-free, to match Mapping equality (equal mappings must hash equal).
    def __hash__(self): return hash(frozenset(self._d.items()))
    def __repr__(self): return f"FrozenValues({self._d!r})"
    # Immutable, so sharing is safe; dataclasses.asdict() and copy rely on this.
    def __copy__(self): return self
    def __deepcopy__(self, memo): return self
    def __reduce__(self): return (FrozenValues, (self._d,))


@dataclass(frozen=True)
class PolicyState:
    """
    Immutable per-tick policy snapshot. Agents and Environment may READ this;
    nothing downstream may mutate it. Immutability is the architectural
    evidence for Property A / H1: policy changes never require touching agent
    or environment code, only this object's construction.

    `values` holds the declared levers. Each lever is also set as a plain
    instance attribute, so existing code that reads policy_state.<lever>
    works unchanged and costs the same as a dataclass field.
    """
    tick: int
    values: Mapping = field(default_factory=lambda: FrozenValues({}))

    def __post_init__(self):
        v = self.values if isinstance(self.values, FrozenValues) else FrozenValues(self.values)
        object.__setattr__(self, "values", v)
        for name, val in v.items():
            object.__setattr__(self, name, val)

    def __hash__(self):
        return hash((self.tick, self.values))


_UNSET = object()


def _jsonable(v: Any) -> Any:
    """Best-effort JSON form of an arbitrary rejected value, for the audit log."""
    if isinstance(v, (set, frozenset)):
        try:
            return sorted([list(x) if isinstance(x, tuple) else x for x in v])
        except TypeError:
            return repr(v)
    try:
        json.dumps(v)
        return copy.deepcopy(v)
    except (TypeError, ValueError):
        return repr(v)


class PolicyLayer:
    """
    Owns the authoritative policy configuration for a run. Exposes the
    current PolicyState; supports runtime override injection from either
    a human operator (dashboard, interactive mode) or a scripted schedule
    (batch scenario mode).

    Override semantics: inject_override() validates and records a pending
    override; it takes effect the next time get_state() builds a snapshot.
    The simulation loop calls get_state() once at the start of each tick, so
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

    def __init__(self, levers: Sequence[LeverSpec], scenario_config: Dict[str, Any]):
        specs = tuple(levers)
        names = [s.name for s in specs]
        if len(set(names)) != len(names):
            dup = sorted({n for n in names if names.count(n) > 1})
            raise LeverError(f"duplicate lever names: {dup}")
        self._specs: Tuple[LeverSpec, ...] = specs
        self._by_name: Dict[str, LeverSpec] = {s.name: s for s in specs}
        self._defaults: Dict[str, Any] = {s.name: s.default for s in specs}
        self._config = scenario_config

        # Schedules are validated once, here, so a bad config fails before
        # tick 0. Keys are normalised to int ("30" and 30 behave the same),
        # but parsing is strict: a float key is never truncated, duplicate
        # keys after normalisation are refused rather than overwritten, and
        # an entry must be a mapping. A malformed schedule is a config error
        # to surface, not something to repair silently.
        raw_schedule = scenario_config.get("policy_schedule")
        if raw_schedule is None:
            raw_schedule = {}
        if not isinstance(raw_schedule, Mapping):
            raise LeverError(
                f"policy_schedule: expected a mapping of tick to entry, "
                f"got {type(raw_schedule).__name__}")
        self._schedule: Dict[int, Dict[str, Any]] = {}
        for t, entry in raw_schedule.items():
            tick = self._schedule_tick(t)
            if tick in self._schedule:
                raise LeverError(
                    f"policy_schedule: duplicate entries for tick {tick} "
                    f"(keys that normalise to the same tick are refused)")
            if not isinstance(entry, Mapping):
                raise LeverError(
                    f"policy_schedule[{t!r}]: expected a mapping of lever "
                    f"to value, got {type(entry).__name__}")
            self._schedule[tick] = self._validate(dict(entry), f"policy_schedule[{t}]")

        self._overrides: Dict[str, Any] = {}
        self._lock = threading.Lock()

        # --- audit trail (append-only) ---
        self._events: List[Dict[str, Any]] = []
        self._pending: List[int] = []        # override_ids not yet in a snapshot
        self._next_override_id = 1
        self._last_tick: Optional[int] = None  # last tick a snapshot was built for
        self._last_schedule_key: Any = _UNSET

    # --------------------------------------------------------------- the levers

    @property
    def levers(self) -> Tuple[LeverSpec, ...]:
        return self._specs

    def describe_levers(self) -> List[Dict[str, Any]]:
        """The declared levers, JSON-friendly, in declaration order."""
        return [s.describe() for s in self._specs]

    def state_dict(self, state: PolicyState) -> Dict[str, Any]:
        """JSON-friendly view of a snapshot: tick, then levers in declaration order."""
        out: Dict[str, Any] = {"tick": state.tick}
        for s in self._specs:
            out[s.name] = s.to_json(state.values[s.name])
        return out

    @staticmethod
    def _schedule_tick(t: Any) -> int:
        """A schedule key as an int tick, or LeverError. Ints and decimal
        strings only: 30.9 must not silently become 30."""
        if _is_int(t):
            return int(t)
        if isinstance(t, str) and t.strip() and (
                t.strip().isdigit()
                or (t.strip()[0] in "+-" and t.strip()[1:].isdigit())):
            return int(t.strip())
        raise LeverError(
            f"policy_schedule: tick keys must be integers or integer "
            f"strings, got {t!r}")

    def _validate(self, fields_: Dict[str, Any], where: str) -> Dict[str, Any]:
        """Normalised copy of `fields_`, or LeverError naming every problem."""
        problems, clean = [], {}
        for name, value in fields_.items():
            spec = self._by_name.get(name)
            if spec is None:
                problems.append(f"unknown lever {name!r}")
                continue
            try:
                clean[name] = spec.validate(value)
            except LeverError as e:
                problems.append(str(e))
        if problems:
            declared = ", ".join(self._by_name) or "none"
            raise LeverError(f"{where}: " + "; ".join(problems) + f" (declared levers: {declared})")
        return clean

    # ------------------------------------------------------------------ writes

    def inject_override(self, **kwargs) -> Dict[str, Any]:
        """
        Single mutation entry point. Called by the dashboard (human-in-
        the-loop path) or directly by a scenario runner for batch mode.
        Applied to the next snapshot built, not to snapshots already issued.

        Returns the recorded 'override_issued' event (a copy). An invalid
        override raises LeverError after recording an 'override_refused'
        event; nothing is queued and no override_id is consumed. A multi-field
        override with one invalid field is refused whole. An empty override
        is refused the same way: it would otherwise create issued/applied
        audit events for a change that never happened.
        """
        try:
            if not kwargs:
                raise LeverError("override: at least one lever must be given")
            clean = self._validate(kwargs, "override")
        except LeverError as e:
            with self._lock:
                self._events.append({
                    "event_id": len(self._events) + 1,
                    "type": "override_refused",
                    "fields": {k: _jsonable(v) for k, v in kwargs.items()},
                    "reason": str(e),
                    "issued_during_tick": self._last_tick,
                    "wall_time": time.time(),
                })
            raise

        with self._lock:
            # Values in force for these fields just before this override.
            before = self._build(
                self._last_tick if self._last_tick is not None else 0,
                dict(self._overrides),
            )
            previous = {k: self._by_name[k].to_json(before.values[k]) for k in clean}

            self._overrides.update(clean)

            override_id = self._next_override_id
            self._next_override_id += 1
            event = {
                "event_id": len(self._events) + 1,
                "type": "override_issued",
                "override_id": override_id,
                "fields": {k: self._by_name[k].to_json(v) for k, v in clean.items()},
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
        The cumulative merge of every schedule entry with tick <= current
        tick, in tick order, so a policy change (e.g. closures declared at
        tick 30) persists when a later entry (a campaign at tick 60) adds
        another lever, instead of silently reverting the earlier one. A
        later entry wins per lever it names; to end an earlier intervention
        a later entry must set that lever back explicitly. Falls back to {}
        if nothing has been scheduled yet at this point in the run.
        """
        merged: Dict[str, Any] = {}
        for t in sorted(self._schedule):
            if t > tick:
                break
            merged.update(self._schedule[t])
        return merged

    def _build(self, tick: int, overrides: Dict[str, Any]) -> PolicyState:
        scheduled = self._active_schedule_entry(tick)
        values = {}
        for s in self._specs:
            n = s.name
            if n in overrides:
                values[n] = overrides[n]
            elif n in scheduled:
                values[n] = scheduled[n]
            else:
                values[n] = self._defaults[n]
        return PolicyState(tick, FrozenValues(values))

    def peek_state(self, tick: int) -> PolicyState:
        """Pure read for observers. Records nothing, consumes nothing."""
        with self._lock:
            return self._build(tick, dict(self._overrides))

    def get_state(self, tick: int, *, allow_replay: bool = False) -> PolicyState:
        """
        The simulation's per-tick snapshot, called once per tick by the
        simulation loop. Builds the snapshot from one consistent copy of the
        pending overrides, then records the audit events for this tick.

        Ticks must strictly increase: a duplicate or backwards tick would
        record applied_at_tick / schedule_active against a snapshot the run
        had already passed, so it raises LeverError and records nothing.
        Callers that legitimately re-drive ticks on one layer (benchmarks,
        replay harnesses) pass allow_replay=True to opt out explicitly;
        observers should use peek_state(), which records nothing.
        """
        if not _is_int(tick):
            raise LeverError(f"get_state: tick must be an integer, got {tick!r}")
        tick = int(tick)
        with self._lock:
            if (not allow_replay and self._last_tick is not None
                    and tick <= self._last_tick):
                raise LeverError(
                    f"get_state: tick {tick} does not follow the last built "
                    f"tick {self._last_tick}; ticks must strictly increase "
                    f"(pass allow_replay=True only for benchmarks/replay)")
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
                    "state": self.state_dict(state),
                })
            self._last_schedule_key = key

        for override_id in self._pending:
            self._events.append({
                "event_id": len(self._events) + 1,
                "type": "override_applied",
                "override_id": override_id,
                # The tick of the first snapshot that contained this override.
                "applied_at_tick": tick,
                "state": self.state_dict(state),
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
