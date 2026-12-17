"""
replication/explore_mobility_legs.py   (Urban Mobility, M6; EXPLORATORY, DEC-038)

Not part of the frozen evaluation plan and not a test of any hypothesis. Written
after the M6 results were seen, to understand one of them: under M3 mean car trip
time rose, against the pre-registered expectation. It re-runs the frozen M1 and
M3 configurations unchanged and splits the final-window trips by leg (morning,
home to work; evening, work to home) and by mode, and reads each commuter's learned
expectations (car delay, transit time) when a trip starts, to see whether the one
set of expectations each commuter keeps across both legs is moving. Nothing here
changes a confirmatory result.

Usage:  python replication/explore_mobility_legs.py [n_seeds, default 30]
Writes replication/outputs_mobility/exploratory_M3_legs.md (two tables)
"""
import os
import sys
from collections import defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from policy.policy_layer import PolicyLayer
from domains.urban_mobility import levers
from scenarios.run_scenario_mobility import load, build
import agents.commuter as commuter


def legs(name, seed):
    """Final-window trip times by (leg, mode), and the expectations commuters held as each
    final-window trip started, by leg. The start hook only reads; it is removed afterwards."""
    cfg = load(os.path.join(ROOT, "config", "mobility", f"{name}.yaml"))
    r = cfg["run"]; cycle = r["cycle_ticks"]; lo, hi = (r["n_cycles"] - 1) * cycle, r["n_cycles"] * cycle
    net, transit, pop = build(cfg, seed); pol = PolicyLayer(levers(cfg), cfg)
    out, exp = defaultdict(list), defaultdict(list)
    cls = commuter.CommuterPopulation
    original = cls._start_trip

    def start(self, a, state, tick, events):
        if lo <= tick < hi:
            exp["morning" if a.place == commuter.HOME else "evening"].append((a.exp_car_delay, a.exp_transit))
        return original(self, a, state, tick, events)

    cls._start_trip = start
    try:
        for t in range(hi):
            for e in pop.step_all(pol.get_state(t), t):
                if lo <= e["tick"] < hi and "trip_time" in e:
                    out[("morning" if e["commuter_state"] == "work" else "evening", e["trip_mode"])].append(e["trip_time"])
    finally:
        cls._start_trip = original
    return out, exp


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    lines = ["# Exploratory: M3 against M1 by leg and mode (not pre-registered)", "",
             f"Final window, {n} paired seeds. Trips per seed and mean trip time in ticks.", "",
             "| Scenario | Leg | Mode | Trips per seed | Mean trip time |", "|---|---|---|---|---|"]
    exp_rows = []
    for name in ("M1_baseline", "M3_congestion_charge"):
        tot, ex = defaultdict(list), defaultdict(list)
        for s in range(n):
            o, e = legs(name, s)
            for k, v in o.items():
                tot[k] += v
            for k, v in e.items():
                ex[k] += v
        for (leg, mode) in sorted(tot):
            v = tot[(leg, mode)]
            lines.append(f"| {name} | {leg} | {mode} | {len(v) / n:.1f} | {sum(v) / len(v):.2f} |")
        for leg in ("morning", "evening"):
            v = ex[leg]
            exp_rows.append(f"| {name} | {leg} | {len(v) / n:.1f} | {sum(x[0] for x in v) / len(v):.2f} | {sum(x[1] for x in v) / len(v):.2f} |")
    lines += ["", "Expectations each commuter held as a final-window trip started, averaged over trips and seeds,",
              "in ticks. A commuter keeps one car-delay and one transit expectation across both legs.", "",
              "| Scenario | Leg | Trip starts per seed | Expected car delay | Expected transit time |", "|---|---|---|---|---|"] + exp_rows
    out = os.path.join(ROOT, "replication", "outputs_mobility", "exploratory_M3_legs.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
