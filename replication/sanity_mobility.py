"""
replication/sanity_mobility.py   (Urban Mobility, M5 gate B-506)

Runs the M1 baseline and checks the sanity criteria fixed before calibration
began (DEC-034). Only M1 is ever run here: no intervention scenario.

  --calibration   the 30 calibration seeds 1000-1029, the only ones the baseline
                  may be tuned on (DEC-033)
  (default)       the 30 experiment seeds 0-29, checked once the baseline is set

Criteria, over the cycles after warm-up (cycles 3 to 6), on every seed:
  C1 no gridlock        commuters still on the network at the last tick of each cycle <= 5%
  C2 trips complete     >= 95% of completed trips took no more than one cycle, and trips completed
                        >= 90% of the two-trips-a-day maximum (2 x commuters x 4 cycles)
  C3 congestion exists  car trip time >= 1.25 x its free-flow time, and the transit queue is
                        not always empty
  C4 both modes used    car share between 25% and 75%
  C5 nothing fails      no failed trip in the baseline
  C6 enough trips       trips completed in the final window >= min_final_trips (pre-registered
                        in the config; runs below it are reported, never dropped)

Usage:  python replication/sanity_mobility.py [--calibration] [--config config/mobility/M1_baseline.yaml]
Writes replication/outputs_mobility/M1_sanity_<seeds>.csv and exits non-zero if any criterion fails.
"""
import argparse
import csv
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from scenarios.run_scenario_mobility import load, simulate

CALIBRATION_SEEDS = list(range(1000, 1030))
EXPERIMENT_SEEDS = list(range(30))


def criteria(cfg, s):
    n, r = cfg["population"]["n_agents"], cfg["run"]
    post_cycles = r["n_cycles"] - r["warmup_cycles"]
    return {
        "C1_no_gridlock": s["post_max_on_network_at_cycle_end"] <= 0.05,
        "C2_trips_complete": (s["post_share_within_cycle"] or 0) >= 0.95
                             and s["post_trips_completed"] >= 0.9 * 2 * n * post_cycles,
        "C3_congestion": (s["post_congestion_ratio"] or 0) >= 1.25 and s["post_peak_transit_queue"] > 0,
        "C4_both_modes": s["post_car_share"] is not None and 0.25 <= s["post_car_share"] <= 0.75,
        "C5_no_failures": s["post_trips_failed"] == 0,
        "C6_enough_trips": s["final_trips_completed"] >= r["min_final_trips"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--calibration", action="store_true")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "mobility", "M1_baseline.yaml"))
    a = ap.parse_args()
    cfg = load(a.config)
    if cfg["policy_schedule"]:
        sys.exit("sanity checks run on the baseline only: the config has a policy schedule")
    seeds = CALIBRATION_SEEDS if a.calibration else EXPERIMENT_SEEDS
    rows, failed = [], []
    for seed in seeds:
        s = simulate(cfg, seed, keep_snapshots=False)["summary"]
        c = criteria(cfg, s)
        rows.append({"seed": seed, **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in s.items()},
                     **{k: int(v) for k, v in c.items()}})
        if not all(c.values()):
            failed.append((seed, [k for k, v in c.items() if not v]))
    tag = "calibration" if a.calibration else "experiment"
    out = os.path.join(ROOT, "replication", "outputs_mobility", f"M1_sanity_{tag}.csv")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    keys = ["post_max_on_network_at_cycle_end", "post_share_within_cycle", "post_trips_completed",
            "post_congestion_ratio", "post_peak_transit_queue", "post_car_share", "post_trips_failed",
            "final_trips_completed", "final_mean_trip_time"]
    print(f"M1 baseline, {len(seeds)} {tag} seeds (min / mean / max):")
    for k in keys:
        v = [r[k] for r in rows]
        print(f"  {k:36s} {min(v):>9} {sum(v) / len(v):>10.3f} {max(v):>9}")
    ok = {k: sum(r[k] for r in rows) for k in rows[0] if k.startswith("C")}
    for k, v in ok.items():
        print(f"  {'PASS' if v == len(rows) else 'FAIL'} {k}: {v} of {len(rows)} seeds")
    print(f"written to {os.path.relpath(out, ROOT)}")
    print("ALL CRITERIA MET" if not failed else f"FAILED on {len(failed)} seeds, e.g. {failed[:3]}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
