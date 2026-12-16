"""Economic Shock domain: firm distress in a market. Three levers."""
from policy.policy_layer import LeverSpec
from domains._quadrants import quadrant_bounds


def levers(cfg: dict):
    lo, hi = quadrant_bounds(cfg)
    return [
        LeverSpec("closed_quadrants", "cells", (), lo=lo, hi=hi,
                  doc="Market quadrants closed to trade (sector shutdown)"),
        LeverSpec("campaign_intensity", "float", 0.0, lo=0.0, hi=1.0,
                  doc="Strength of a business-support and compliance campaign"),
        LeverSpec("resource_multiplier", "float", 1.0, lo=0.0,
                  doc="Subsidy multiplier on the restructuring (recovery) rate"),
    ]


def indicators(cfg: dict):
    """Firms counted by financial state. The snapshot keys stay S, I and R (v1 outputs use them)."""
    from domains._sir import sir_indicators
    return sir_indicators(
        labels={"S": "Solvent", "I": "Distressed", "R": "Restructured"},
        docs={"S": "Firms solvent", "I": "Firms in financial distress", "R": "Firms restructured"},
        primary="I")
