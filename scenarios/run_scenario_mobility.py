"""
scenarios/run_scenario_mobility.py

Orchestrator (Urban Mobility domain). Same wiring as the other two domains: the
shared PolicyLayer and Aggregator, unchanged, with this domain's levers and
indicators. The environment pushes one event per tick (road and transit queue
lengths) through collect_environment().

simulate(cfg, seed) returns the Aggregator snapshots and the per-run summary the
evaluation plan uses. The final-window figures are computed from the trip events
themselves, by the tick each trip ended, so the window is exactly the last full
cycle whatever the aggregation interval.

Usage:
    python scenarios/run_scenario_mobility.py config/mobility/M1_baseline.yaml [--seed N]
"""
import argparse
import csv
import os
import sys
import time

import yaml

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from policy.policy_layer import PolicyLayer
from analytics.telemetry import TelemetryBuffer, Aggregator
from domains.urban_mobility import levers as domain_levers, indicators as domain_indicators
from environment.road_network import RoadNetwork
from environment.transit import Transit
from agents.commuter import CommuterPopulation, TRAVELLING, QUEUED


def load(path):
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def build(cfg, seed):
    c, t = cfg["city"], cfg["travel"]
    net = RoadNetwork(c["width"], c["height"], c["zone_size"], c["river_rows"], c["bridge_columns"],
                      c["road_capacity"], c["bridge_capacity"])
    transit = Transit(t["transit_base_capacity"], t["transit_speed"], t["transit_access_ticks"])
    return net, transit, CommuterPopulation(cfg, net, transit, seed)


def simulate(cfg, seed, keep_snapshots=True):
    r = cfg["run"]
    cycle, n_cycles = r["cycle_ticks"], r["n_cycles"]
    n_ticks = cycle * n_cycles
    policy = PolicyLayer(domain_levers(cfg), cfg)
    net, transit, pop = build(cfg, seed)
    buf = TelemetryBuffer()
    agg = Aggregator(domain_indicators(cfg), buf, interval_ticks=r["aggregate_interval"])
    snapshots, trips = [], []
    road_q, transit_q = [0] * n_ticks, [0] * n_ticks
    on_network_at_cycle_end = []
    for tick in range(n_ticks):
        state = policy.get_state(tick)
        events = pop.step_all(state, tick)
        for e in events:
            buf.push(e)
            if "trip_time" in e or "trip_failed" in e:
                trips.append(e)
        road_q[tick], transit_q[tick] = pop.road_queued, len(transit.queue)
        agg.collect(buf.drain())
        agg.collect_environment([{"tick": tick, "queue_length": road_q[tick], "transit_queue": transit_q[tick]}])
        snap = agg.maybe_aggregate(tick)
        if snap and keep_snapshots:
            snapshots.append(snap)
        if tick % cycle == cycle - 1:
            on_network_at_cycle_end.append(sum(1 for a in pop.agents if a.state in (TRAVELLING, QUEUED)))
    return {"snapshots": snapshots, "summary": summarise(cfg, trips, road_q, transit_q, on_network_at_cycle_end,
                                                         len(pop.agents)), "routes_computed": net.routes_computed}


def _mean(xs):
    return sum(xs) / len(xs) if xs else None


def summarise(cfg, trips, road_q, transit_q, on_net_end, n_agents):
    """Per-run figures: the final window (last full cycle), plus the quantities the sanity criteria use,
    over the cycles after warm-up."""
    r = cfg["run"]
    cycle, n_cycles, warm = r["cycle_ticks"], r["n_cycles"], r["warmup_cycles"]
    lo_final, hi = (n_cycles - 1) * cycle, n_cycles * cycle
    lo_post = warm * cycle
    done = [e for e in trips if "trip_time" in e]
    failed = [e for e in trips if "trip_failed" in e]
    fin = [e for e in done if lo_final <= e["tick"] < hi]
    post = [e for e in done if lo_post <= e["tick"] < hi]
    car_post = [e for e in post if e["trip_mode"] == "car"]
    out = {
        "final_mean_trip_time": _mean([e["trip_time"] for e in fin]),
        "final_trips_completed": len(fin),
        "final_trips_failed": sum(1 for e in failed if lo_final <= e["tick"] < hi),
        "final_car_share": (sum(1 for e in fin if e["trip_mode"] == "car") / len(fin)) if fin else None,
        "final_mean_car_trip_time": _mean([e["car_trip_time"] for e in fin if "car_trip_time" in e]),
        "final_mean_transit_trip_time": _mean([e["transit_trip_time"] for e in fin if "transit_trip_time" in e]),
        "final_peak_road_queue": max(road_q[lo_final:hi]),
        "final_peak_transit_queue": max(transit_q[lo_final:hi]),
        # sanity quantities, cycles after warm-up
        "post_trips_completed": len(post),
        "post_trips_failed": sum(1 for e in failed if lo_post <= e["tick"] < hi),
        "post_share_within_cycle": (sum(1 for e in post if e["trip_time"] <= cycle) / len(post)) if post else None,
        "post_max_on_network_at_cycle_end": max(on_net_end[warm:]) / n_agents,
        "post_car_share": (len(car_post) / len(post)) if post else None,
        "post_congestion_ratio": (sum(e["car_trip_time"] for e in car_post) / sum(e["free_flow_time"] for e in car_post))
        if car_post else None,
        "post_peak_transit_queue": max(transit_q[lo_post:hi]),
        "post_peak_road_queue": max(road_q[lo_post:hi]),
    }
    return out


def write_snapshots(snapshots, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(snapshots[0].keys()))
        w.writeheader()
        for s in snapshots:
            w.writerow(s)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--seed", type=int, default=None)
    a = ap.parse_args()
    cfg = load(a.config)
    seed = cfg["population"]["seed"] if a.seed is None else a.seed
    t0 = time.perf_counter()
    res = simulate(cfg, seed)
    out = os.path.join("outputs", "mobility", f"{cfg['scenario_name']}_seed{seed}.csv")
    write_snapshots(res["snapshots"], out)
    print(f"{cfg['scenario_name']} seed {seed}: {time.perf_counter() - t0:.1f}s; snapshots written to {out}")
    for k, v in res["summary"].items():
        print(f"  {k}: {round(v, 3) if isinstance(v, float) else v}")
