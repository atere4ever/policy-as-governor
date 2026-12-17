"""Urban Mobility domain: commuters on a road network with a river, bridges and transit. Four levers.

A capacity-constrained flow model, not a contagion: congestion emerges when many
commuters want the same road cells at the same time. The model is in
environment/road_network.py, environment/transit.py and agents/commuter.py; this
module only declares what the shared core needs (levers and indicators).
"""
import math

from policy.policy_layer import LeverSpec
from analytics.indicators import IndicatorSpec


def zone_bounds(cfg: dict):
    c = cfg["city"]
    n = math.ceil(max(c["width"], c["height"]) / c["zone_size"])
    return 0, n - 1


def levers(cfg: dict):
    lo, hi = zone_bounds(cfg)
    return [
        LeverSpec("closed_zones", "cells", (), lo=lo, hi=hi,
                  doc="Zones closed to traffic and transit (a set of (x, y) zone coordinates)"),
        LeverSpec("congestion_charge", "float", 0.0, lo=0.0, hi=100.0,
                  doc="Charge for driving into the charged zones, in money units per trip"),
        LeverSpec("transit_capacity", "float", 1.0, lo=0.1, hi=5.0,
                  doc="Multiplier on transit boardings per tick"),
        LeverSpec("offpeak_campaign", "float", 0.0, lo=0.0, hi=1.0,
                  doc="Strength of a campaign to travel outside the peaks, scaled by each commuter's compliance"),
    ]


def indicators(cfg: dict):
    """Where commuters are, and what their trips did in each interval. Mean trip time is the
    primary metric of the evaluation plan, so the dashboard charts it by default."""
    return [
        IndicatorSpec("at_home", "state", "commuter_state", "count_of", category="home", label="At home",
                      doc="Commuters at home"),
        IndicatorSpec("travelling", "state", "commuter_state", "count_of", category="travelling",
                      label="Travelling", doc="Commuters moving on the road or riding transit"),
        IndicatorSpec("held_up", "state", "commuter_state", "count_of", category="waiting", label="Waiting",
                      doc="Commuters waiting: for a full road cell, or at the transit station"),
        IndicatorSpec("at_work", "state", "commuter_state", "count_of", category="work", label="At work",
                      doc="Commuters at their workplace"),
        IndicatorSpec("mean_trip_time", "window", "trip_time", "mean", label="Mean trip time",
                      doc="Mean time of the trips completed in the interval, in ticks (both modes)", primary=True),
        IndicatorSpec("trips_completed", "window", "trip_time", "count", label="Trips completed",
                      doc="Trips completed in the interval"),
        IndicatorSpec("trips_failed", "window", "trip_failed", "sum", label="Trips failed",
                      doc="Trips that could not be made (no road route and no open station) or were cut off"),
        IndicatorSpec("car_trips", "window", "trip_mode", "count", category="car", label="Car trips",
                      doc="Trips completed by car in the interval"),
        IndicatorSpec("mean_car_trip_time", "window", "car_trip_time", "mean", label="Mean car trip time",
                      doc="Mean time of the car trips completed in the interval, in ticks"),
        IndicatorSpec("mean_transit_trip_time", "window", "transit_trip_time", "mean",
                      label="Mean transit trip time", doc="Mean time of the transit trips completed, in ticks"),
        IndicatorSpec("peak_road_queue", "window", "queue_length", "max", source="environment",
                      label="Peak road queue", doc="Most cars waiting for a full road cell in any tick of the interval"),
        IndicatorSpec("peak_transit_queue", "window", "transit_queue", "max", source="environment",
                      label="Peak transit queue", doc="Longest transit station queue in any tick of the interval"),
    ]
