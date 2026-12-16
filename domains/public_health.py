"""Public Health domain: SIR epidemic on a grid. Two levers.

resource_multiplier is not declared here: Public Health never used it (it was a
reserved field in v1), and an undeclared lever is refused rather than ignored.
"""
from policy.policy_layer import LeverSpec
from domains._quadrants import quadrant_bounds


def levers(cfg: dict):
    lo, hi = quadrant_bounds(cfg)
    return [
        LeverSpec("closed_quadrants", "cells", (), lo=lo, hi=hi,
                  doc="Quadrants closed to movement (a set of (x, y) quadrant coordinates)"),
        LeverSpec("campaign_intensity", "float", 0.0, lo=0.0, hi=1.0,
                  doc="Strength of a behavioural information campaign"),
    ]


def indicators(cfg: dict):
    """Agents counted by health state. Plots the infected curve, as the v1 dashboard did."""
    from domains._sir import sir_indicators
    return sir_indicators(
        labels={"S": "Susceptible", "I": "Infected", "R": "Recovered"},
        docs={"S": "Agents not yet infected", "I": "Agents currently infected",
              "R": "Agents recovered"},
        primary="I",
        # A demo threshold near the peak of the 30-seed S1 mean curve (14.4 at tick 38);
        # not a paper result. The peak of the mean curve is not Table IV's mean of per-seed peaks.
        reference=("I", 14.0, "Reference threshold (demo)"))
