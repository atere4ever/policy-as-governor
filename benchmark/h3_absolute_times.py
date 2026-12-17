"""
benchmark/h3_absolute_times.py   (M7, EVD-012 and QA-019)

Reads a trials file written by benchmark/h3_v2_vs_v1.py and prints, for each population size, how much slower
v2 is than v1.0.0 in absolute time on the same seed: the mean over trials of v2 / v1 - 1, for the synchronous
path (which includes the lever lookup and each tree's own comparator) and for the decoupled path. If the
decoupled difference is larger than the synchronous one, the extra overhead lies in the analytics path.
A size where either tree's synchronous time varied by more than NOISY_CV_PCT across trials (the gate of
DEC-042) is marked noisy and should not be read.

Usage:  python benchmark/h3_absolute_times.py [label, default linux-sandbox]
Reads benchmark/outputs/h3_v2_vs_v1_<label>_trials.csv
"""
import csv
import os
import statistics
import sys

HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NOISY_CV_PCT = 3.0   # DEC-042


def main():
    label = sys.argv[1] if len(sys.argv) > 1 else "linux-sandbox"
    path = os.path.join(HERE, "benchmark", "outputs", f"h3_v2_vs_v1_{label}_trials.csv")
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    print(f"{label}: v2 time against v1.0.0 on the same seed, mean over trials of v2 / v1 - 1")
    print("| Agents | Synchronous | Decoupled | Difference | Quiet enough |")
    print("|---|---|---|---|---|")
    for n in sorted({int(r["n_agents"]) for r in rows}):
        by = {t: {int(r["trial"]): r for r in rows if r["tree"] == t and int(r["n_agents"]) == n} for t in ("v1", "v2")}
        trials = sorted(by["v1"])
        sync = [float(by["v2"][k]["sync_s"]) / float(by["v1"][k]["sync_s"]) - 1 for k in trials]
        dec = [float(by["v2"][k]["decoupled_s"]) / float(by["v1"][k]["decoupled_s"]) - 1 for k in trials]
        cvs = [100 * statistics.stdev(float(by[t][k]["sync_s"]) for k in trials) / statistics.mean(float(by[t][k]["sync_s"]) for k in trials)
               for t in ("v1", "v2")]
        quiet = max(cvs) <= NOISY_CV_PCT
        print(f"| {n:,} | {100 * statistics.mean(sync):+.1f}% | {100 * statistics.mean(dec):+.1f}% | "
              f"{100 * (statistics.mean(dec) - statistics.mean(sync)):+.1f} points | {'yes' if quiet else 'no (noisy)'} |")


if __name__ == "__main__":
    main()
