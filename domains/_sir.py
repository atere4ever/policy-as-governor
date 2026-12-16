"""Shared helper for domains whose agents are in one of three states, S, I or R.

The snapshot keys stay S, I and R in every such domain, because the v1 outputs
(CSV headers, replication tables) use them. A domain gives the three states
its own display names here; the Aggregator never sees the names.
"""
from analytics.indicators import IndicatorSpec


def sir_indicators(labels, docs, primary, reference=None):
    """Three state indicators over the `health_state` field of the v1 agent event.

    labels, docs: dicts keyed by "S", "I", "R". primary: the key the dashboard charts by default.
    reference: optional (key, value, label) for a dashed reference line.
    """
    out = []
    for key in ("S", "I", "R"):
        ref = reference if reference and reference[0] == key else None
        out.append(IndicatorSpec(
            key, "state", "health_state", "count_of", category=key,
            label=labels[key], doc=docs[key], primary=key == primary,
            reference=ref[1] if ref else None, reference_label=ref[2] if ref else ""))
    return out
