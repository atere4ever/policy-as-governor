"""
replication/run_replication_mobility.py   (Urban Mobility, M6)

Runs M1 to M5 on the 30 paired seeds 0-29 and writes one summary row per run.
Refuses to run unless every file of the frozen evaluation plan matches its
manifest and, in a git checkout, the commit tagged m5-freeze
(replication/mobility_freeze.py, DEC-036). Then:
    python replication/analyse_mobility.py

Writes replication/outputs_mobility/<scenario>_runs.csv.
Usage:  python replication/run_replication_mobility.py
"""
import csv
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from replication.mobility_freeze import plan_differences
from scenarios.run_scenario_mobility import load, simulate

SCENARIOS = ["M1_baseline", "M2_zone_closure", "M3_congestion_charge", "M4_transit_capacity", "M5_offpeak_campaign"]
SEEDS = list(range(30))
OUT = os.path.join(ROOT, "replication", "outputs_mobility")


def main():
    d = plan_differences()
    if d:
        sys.exit("refusing to run: the evaluation plan does not match its freeze\n  " + "\n  ".join(d))
    os.makedirs(OUT, exist_ok=True)
    for name in SCENARIOS:
        cfg = load(os.path.join(ROOT, "config", "mobility", f"{name}.yaml"))
        rows = []
        for seed in SEEDS:
            s = simulate(cfg, seed, keep_snapshots=False)["summary"]
            rows.append({"scenario": name, "seed": seed,
                         **{k: (round(v, 6) if isinstance(v, float) else v) for k, v in s.items()}})
        path = os.path.join(OUT, f"{name}_runs.csv")
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
        print(f"{name}: {len(rows)} runs -> {os.path.relpath(path, ROOT)}")


if __name__ == "__main__":
    main()
