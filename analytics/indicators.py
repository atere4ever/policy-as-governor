"""
analytics/indicators.py   (v2: domain-agnostic)

What a domain asks the Analytics layer to compute. A domain passes a list of
IndicatorSpec to the Aggregator; the Aggregator computes exactly those and
knows no state label, event type or measure of its own.

Two families:

  state   count_of: how many agents are in a given category, using each agent's
          last known value of the field (carried across intervals).
  window  mean | sum | max | min | count over the events of one interval that carry
          the field. `source="environment"` reads the one event per tick the
          environment pushes (a total such as a queue length, which cannot be
          rebuilt from agent events).

Missing values: a window indicator over an interval with no value is null for
`mean`, `max` and `min` (undefined) and 0 for `sum` and `count` (a true value).

Presentation fields (label, doc, primary, reference, reference_label) are served
to the dashboard and never affect a computed value.
"""
import math
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

FAMILIES = ("state", "window")
STATE_OPS = ("count_of",)
WINDOW_OPS = ("mean", "sum", "max", "min", "count")
SOURCES = ("agents", "environment")
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
RESERVED = ("tick",)


class IndicatorError(ValueError):
    """An indicator declaration or an event value that breaks the contract."""


def _json_safe(v: Any) -> Any:
    return v if v is None or isinstance(v, (str, int, float, bool)) else str(v)


@dataclass(frozen=True)
class IndicatorSpec:
    name: str
    family: str                      # "state" | "window"
    field: str                       # event field to read
    op: str                          # state: "count_of"; window: mean | sum | max | count
    category: Any = None             # count_of: the value to count; window count: optional filter
    source: str = "agents"           # "agents" | "environment"
    label: str = ""                  # display name; defaults to the name
    doc: str = ""
    primary: bool = False            # the dashboard charts this indicator by default (at most one per domain)
    reference: Optional[float] = None
    reference_label: str = ""

    def __post_init__(self):
        def bad(msg):
            raise IndicatorError(f"indicator {self.name!r}: {msg}")
        if not isinstance(self.name, str) or not _IDENT.match(self.name):
            raise IndicatorError(f"indicator name {self.name!r} must be an identifier")
        if self.name in RESERVED:
            bad(f"{self.name!r} is reserved for the snapshot")
        if self.family not in FAMILIES:
            bad(f"family must be one of {FAMILIES}, got {self.family!r}")
        if not isinstance(self.field, str) or not _IDENT.match(self.field):
            bad(f"field must be an identifier, got {self.field!r}")
        if self.source not in SOURCES:
            bad(f"source must be one of {SOURCES}, got {self.source!r}")
        if self.category is not None:
            try:
                hash(self.category)
            except TypeError:
                bad(f"category must be hashable, got {self.category!r}")
        if self.family == "state":
            if self.op not in STATE_OPS:
                bad(f"a state indicator's op must be one of {STATE_OPS}, got {self.op!r}")
            if self.category is None:
                bad("count_of needs a category to count")
            if self.source != "agents":
                bad("a state indicator reads agent events; use a window indicator for the environment")
        else:
            if self.op not in WINDOW_OPS:
                bad(f"a window indicator's op must be one of {WINDOW_OPS}, got {self.op!r}")
            if self.category is not None and self.op != "count":
                bad("a category is only meaningful for op 'count'")
        if not isinstance(self.primary, bool):
            bad("primary must be true or false")
        if self.reference is not None:
            r = self.reference
            if isinstance(r, bool) or not isinstance(r, (int, float)) or not math.isfinite(r):
                bad(f"reference must be a finite number, got {r!r}")

    @property
    def display_label(self) -> str:
        return self.label or self.name

    def initial(self) -> Any:
        """Value before the first snapshot: 0 for counts and sums, null otherwise."""
        return 0 if (self.family == "state" or self.op in ("sum", "count")) else None

    def describe(self) -> Dict[str, Any]:
        return {
            "name": self.name, "family": self.family, "field": self.field, "op": self.op,
            "category": _json_safe(self.category), "source": self.source,
            "label": self.display_label, "doc": self.doc, "primary": self.primary,
            "reference": self.reference, "reference_label": self.reference_label,
        }


def validate_indicators(indicators: Iterable[IndicatorSpec]) -> Tuple[IndicatorSpec, ...]:
    """The declaration as a tuple, or IndicatorError. Names must be unique."""
    specs = tuple(indicators)
    if not specs:
        raise IndicatorError("a domain must declare at least one indicator")
    seen: Dict[str, int] = {}
    for s in specs:
        if not isinstance(s, IndicatorSpec):
            raise IndicatorError(f"expected IndicatorSpec, got {type(s).__name__}")
        seen[s.name] = seen.get(s.name, 0) + 1
    if sum(s.primary for s in specs) > 1:
        raise IndicatorError("at most one indicator may be primary")
    dup = [n for n, c in seen.items() if c > 1]
    if dup:
        raise IndicatorError(f"duplicate indicator names: {', '.join(dup)}")
    return specs
